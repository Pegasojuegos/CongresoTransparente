from __future__ import annotations

import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

import bot
import callbacks
import database
import explicacion_service
import presentacion
import teclados
from explicacion_titulos import GlosarioEntrada
from scripts.generar_explicaciones import crear_copia_verificada


def test_explanation_lock_prevents_worker_and_batch_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(
        explicacion_service, "MODEL_LOCK", tmp_path / "model-generation.lock"
    )

    with explicacion_service.generation_lock(blocking=True) as batch_acquired:
        assert batch_acquired
        with explicacion_service.generation_lock(blocking=False) as worker_acquired:
            assert not worker_acquired

    with explicacion_service.generation_lock(blocking=False) as worker_acquired:
        assert worker_acquired


def test_worker_does_not_prewarm_while_batch_holds_the_model_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(
        explicacion_service, "MODEL_LOCK", tmp_path / "model-generation.lock"
    )

    class Client:
        called = False

        def prewarm(self):
            self.called = True

    client = Client()
    with explicacion_service.generation_lock(blocking=True):
        assert not explicacion_service._prewarm_if_available(client)
    assert not client.called


def test_worker_queue_prioritizes_newer_titles(monkeypatch):
    async def run():
        items = [
            explicacion_service.ExplicacionItem(
                "norma", 1, "Título antiguo", "Ley", "2026-01-01"
            ),
            explicacion_service.ExplicacionItem(
                "norma", 2, "Título reciente", "Ley", "2026-12-01"
            ),
        ]
        monkeypatch.setattr(explicacion_service, "cargar_glosario", lambda: ("g1", ()))
        monkeypatch.setattr(explicacion_service, "listar_titulos_unicos", lambda: items)
        monkeypatch.setattr(explicacion_service, "_has_current_record", lambda *args: False)
        worker = explicacion_service.ExplicacionWorker(
            client=SimpleNamespace(model="gemma3:4b"),
            startup_limit=2,
        )

        assert await worker.enqueue_recent(limit=2) == 2
        _, _, first = worker.queue.get_nowait()
        assert first.titulo == "Título reciente"

    asyncio.run(run())


def test_request_promotes_one_background_job_and_deduplicates_title(monkeypatch):
    async def run():
        monkeypatch.setattr(explicacion_service, "cargar_glosario", lambda: ("g1", ()))
        monkeypatch.setattr(
            explicacion_service, "_has_current_record", lambda *args: False
        )
        worker = explicacion_service.ExplicacionWorker(
            client=SimpleNamespace(model="gemma3:4b")
        )
        item = explicacion_service.ExplicacionItem(
            "norma", 1, "Ley sobre una materia", "Ley", "2026-12-01"
        )

        assert await worker.enqueue(item, newest=True)
        assert not await worker.enqueue(item, requested=True)

        assert worker.pending_queue_counts() == (0, 1)
        assert worker.queue.qsize() == 1
        assert worker.queue.get_nowait()[2].hash == item.hash

    asyncio.run(run())


def test_pending_requests_recover_after_restart_and_share_generation(
    tmp_path, monkeypatch
):
    async def run():
        monkeypatch.setattr(database, "DB_PATH", tmp_path / "requests.db")
        database.init_db()
        law = {
            "expediente": "request-law",
            "titulo": "Ley sobre una materia",
            "estado": "Leyes",
            "fecha": "2026-12-01",
        }
        database.guardar_ley(law)
        record = database.buscar_normas("Ley sobre una materia", 1)[0]
        item = bot._item_for_law(record)
        database.crear_solicitud_explicacion(77, item.hash, f"l:{record['id']}")
        database.crear_solicitud_explicacion(88, item.hash, f"l:{record['id']}")
        monkeypatch.setattr(
            explicacion_service, "cargar_glosario", lambda: ("g1", ())
        )
        worker = explicacion_service.ExplicacionWorker(
            client=SimpleNamespace(model="gemma3:4b")
        )

        await worker._recover_pending_requests()
        assert worker.queue.qsize() == 1
        assert worker.pending_queue_counts() == (0, 1)

        notified = []

        async def notifier(request, outcome):
            notified.append((request["chat_id"], outcome))
            return True

        worker.request_notifier = notifier
        await worker._notify_requests(item, "ok")
        assert notified == [(77, "ok"), (88, "ok")]
        assert database.listar_solicitudes_explicacion(item.hash) == []

    asyncio.run(run())


def test_worker_retries_model_errors_with_backoff(monkeypatch, tmp_path):
    async def run():
        attempts = 0
        completed = asyncio.Event()
        loop = asyncio.get_running_loop()
        delays = []

        class Client:
            model = "gemma3:4b"

        async def fake_sleep(delay):
            delays.append(delay)
            await asyncio.sleep(0)

        def generate(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return SimpleNamespace(
                    estado="error",
                    duracion_s=0,
                    motivo="Ollama no disponible",
                )
            loop.call_soon_threadsafe(completed.set)
            return SimpleNamespace(estado="ok", duracion_s=0.1)

        monkeypatch.setattr(explicacion_service, "cargar_glosario", lambda: ("g1", ()))
        monkeypatch.setattr(
            explicacion_service, "MODEL_LOCK", tmp_path / "worker-retry.lock"
        )
        monkeypatch.setattr(explicacion_service, "_prewarm_if_available", lambda client: True)
        monkeypatch.setattr(explicacion_service, "listar_titulos_unicos", lambda: [])
        monkeypatch.setattr(explicacion_service, "_has_current_record", lambda *args: False)
        monkeypatch.setattr(
            explicacion_service.database, "restablecer_solicitudes_explicacion",
            lambda: None,
        )
        monkeypatch.setattr(
            explicacion_service.database, "listar_solicitudes_explicacion",
            lambda *args: [],
        )
        monkeypatch.setattr(
            explicacion_service.database, "listar_solicitudes_explicacion_caducadas",
            lambda *args: [],
        )
        monkeypatch.setattr(
            explicacion_service.database, "actualizar_solicitudes_hash_explicacion",
            lambda *args: None,
        )
        monkeypatch.setattr(explicacion_service, "_generate", generate)
        worker = explicacion_service.ExplicacionWorker(
            client=Client(),
            backoff_initial=0.01,
            sleep=fake_sleep,
        )
        item = explicacion_service.ExplicacionItem(
            "norma", 1, "Título de prueba", "Ley", "2026-12-01"
        )
        task = worker.start()
        assert await worker.enqueue(item)
        await asyncio.wait_for(completed.wait(), timeout=2)
        await worker.stop()
        assert task.done()
        assert attempts == 2
        assert any(delay >= 0.01 for delay in delays)

    asyncio.run(run())


def test_batch_backup_uses_sqlite_backup_and_verifies_logical_contents(tmp_path):
    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, title TEXT)")
        connection.executemany(
            "INSERT INTO sample(title) VALUES(?)",
            [("Norma uno",), ("Votación dos",)],
        )

    backup = crear_copia_verificada(source, tmp_path / "backups")

    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 2


def test_explanation_screen_is_escaped_bounded_and_shows_all_supported_terms():
    result = SimpleNamespace(
        contenido="<b>Explicación válida.</b>",
        modelo="gemma3:4b",
        definiciones=(
            GlosarioEntrada(
                termino="decreto-ley",
                patrones=("decreto-ley",),
                definicion="Norma con rango de ley aprobada por el Gobierno.",
                fuente=None,
                revisado=True,
            ),
        ),
    )

    screen = presentacion.pantalla_explicacion_titulo(
        "En palabras sencillas",
        "RDL <44/2026>",
        result,
        generado_en="2026-12-10T12:00:00+00:00",
    )

    assert len(screen) <= 1000
    assert "&lt;44/2026&gt;" in screen
    assert "&lt;b&gt;Explicación válida.&lt;/b&gt;" in screen
    assert "decreto-ley" in screen
    assert "Explicación automática basada solo en el título. Función experimental: puede contener errores." in screen
    assert "None" not in screen


def test_point_vote_screen_names_the_point_without_model_output():
    result = SimpleNamespace(
        contenido="Según su título, trata de una votación.",
        modelo=None,
        definiciones=(),
    )

    screen = presentacion.pantalla_explicacion_titulo(
        "Explicación",
        "Convalidación · RDL 26/2026",
        result,
        tipo_votacion="Convalidación",
        punto=2,
    )

    assert "Esta es la votación del punto 2." in screen
    assert "Qué se vota" in screen
    assert "Cómo leer el resultado" in screen


def test_slow_explanation_does_not_edit_after_user_leaves_the_screen(monkeypatch):
    async def explanation(*args, **kwargs):
        return (
            SimpleNamespace(
                contenido="Según su título, se refiere a una norma.",
                estado="ok",
                modelo="gemma3:4b",
                definiciones=(),
            ),
            None,
        )

    edits = []

    async def edit(query, text, keyboard):
        edits.append((text, keyboard))

    monkeypatch.setattr(bot, "_explanation_for_screen", explanation)
    monkeypatch.setattr(bot, "_edit_screen", edit)
    context = SimpleNamespace()
    monkeypatch.setitem(bot._EXPLANATION_SCREEN_TOKENS, 999, 2)

    asyncio.run(
        bot._finish_explanation_screen(
            context,
            object(),
            SimpleNamespace(titulo="Ley 4/2026", contexto="Ley"),
            is_vote=False,
            record={"referencia": "Ley 4/2026", "categoria": "Ley"},
            token=1,
            updated=None,
            screen_chat_id=999,
        )
    )

    assert edits == []


def test_new_explanation_callbacks_fit_telegram_limit_and_decode():
    payloads = (
        callbacks.codificar_callback("law_explanation", 123),
        callbacks.codificar_callback("vote_explanation", 456),
        callbacks.codificar_callback("explanation_report", "v", 456),
    )

    for payload in payloads:
        assert len(payload.encode("utf-8")) <= 64
        assert callbacks.decodificar_callback(payload) is not None

    vote = {"id": 456, "detalle_estado": "pendiente"}
    keyboard = teclados.ficha_votacion(vote)
    assert any(
        button.text == "ℹ️ Explicación" and button.callback_data == "v:exp:456"
        for row in keyboard.inline_keyboard
        for button in row
    )


def test_explanation_buttons_are_hidden_when_feature_is_disabled(monkeypatch):
    monkeypatch.setattr(teclados.config, "EXPLICACION_ACTIVO", False)
    law_keyboard = teclados.ficha_norma({"id": 123})
    vote_keyboard = teclados.ficha_votacion({"id": 456})

    callbacks_data = [
        button.callback_data
        for keyboard in (law_keyboard, vote_keyboard)
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data
    ]
    assert "l:exp:123" not in callbacks_data
    assert "v:exp:456" not in callbacks_data


def test_request_button_is_only_available_for_missing_or_transient_results(monkeypatch):
    item = explicacion_service.ExplicacionItem(
        "norma", 9, "Ley sobre un tema", "Ley", "2026-12-01"
    )
    record = {"estado": "error", "motivo_rechazo": "Respuesta inválida"}
    monkeypatch.setattr(bot.config, "EXPLICACION_ACTIVO", True)
    monkeypatch.setattr(
        bot.database, "obtener_explicacion_titulo", lambda *args: record
    )
    monkeypatch.setattr(
        bot.database, "solicitud_explicacion_de_chat", lambda *args: None
    )

    async def check():
        return await bot._request_button_state(
            item, 77, SimpleNamespace(model="gemma3:4b"), "g1"
        )

    assert asyncio.run(check()) == (False, False)
    record["motivo_rechazo"] = "Ollama no disponible"
    assert asyncio.run(check()) == (True, False)
    record["estado"] = "rechazado"
    assert asyncio.run(check()) == (False, False)
    record["estado"] = "error"
    record["motivo_rechazo"] = ""
    item = explicacion_service.ExplicacionItem(
        "votacion",
        10,
        "Punto 1.",
        "Proposición no de Ley",
        "",
        numero_punto=1,
        respaldo_directo=True,
    )
    assert asyncio.run(check()) == (False, False)
