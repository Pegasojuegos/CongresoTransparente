import asyncio
import sqlite3
from datetime import date, timedelta

import database
import decision
import main
from scripts.backup_db import backup_database


def test_backup_database_creates_timestamped_copy_and_retains_limit(tmp_path):
    db_path = tmp_path / "test.db"
    backup_dir = tmp_path / "backups"
    database.init_db(db_path)
    with sqlite3.connect(db_path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS prueba (valor TEXT)")
        connection.execute("INSERT INTO prueba VALUES ('ok')")

    first = backup_database(db_path, backup_dir, 2)
    second = backup_database(db_path, backup_dir, 2)

    assert first.is_file()
    assert second.is_file()
    assert len(list(backup_dir.glob("test.db.*.bak"))) == 2


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)


def test_explanation_notification_forbidden_removes_temporary_request(
    tmp_path, monkeypatch
):
    from telegram.error import Forbidden

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "forbidden.db")
    database.init_db()
    title_hash = "b" * 64
    database.crear_solicitud_explicacion(77, title_hash, "l:1")

    class BlockedBot:
        async def send_message(self, **kwargs):
            raise Forbidden("bot blocked")

    request = database.listar_solicitudes_explicacion(title_hash)[0]
    delivered = asyncio.run(
        main._notificar_solicitud_explicacion(BlockedBot(), request, "ok")
    )

    assert delivered
    assert database.listar_solicitudes_explicacion(title_hash) == []


def test_rejected_explanation_notification_is_fixed_and_has_no_button():
    bot = FakeBot()
    request = {"chat_id": 77, "origen": "l:1"}

    delivered = asyncio.run(
        main._notificar_solicitud_explicacion(bot, request, "rechazado")
    )

    assert delivered
    assert bot.sent[0]["text"] == (
        "No se ha podido generar una explicación automática; "
        "se mantiene la descripción básica."
    )
    assert bot.sent[0]["reply_markup"] is None


def test_initial_snapshot_suppresses_history_then_notifies_new_records(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "main-test.db")
    database.init_db()
    bot = FakeBot()

    initial = {
        "leyes": [
            {
                "expediente": "json:initial-law",
                "titulo": "Iniciativa inicial",
                "fecha": None,
                "fuente_url": "https://www.congreso.es/ley.pdf",
            }
        ],
        "votaciones": [
            {
                "expediente": "130/000001",
                "sesion": 1,
                "titulo": "Votación inicial",
                "fecha": "2026-12-01",
                "si": 4,
                "no": 1,
                "abstenciones": 0,
                "resultado": "Aprobada",
            }
        ],
        "ok": True,
    }
    monkeypatch.setattr(main.scraper, "obtener_noticias_o_leyes", lambda: initial)
    monkeypatch.setattr(main.scraper, "obtener_diputados_oficiales", lambda: [])
    monkeypatch.setattr(main, "_process_recent_votes", lambda: [])
    database.anadir_suscriptor(123)

    assert asyncio.run(main.actualizar_datos(bot))
    assert bot.sent == []
    assert database.get_meta(main.BASELINE_META_KEY) == "1"
    assert database.existe_ley("json:initial-law")
    database.set_meta("congreso_proximo_reintento", "")

    database.anadir_suscriptor(123)
    later = {
        "leyes": [
            {
                "expediente": "json:new-law",
                "titulo": "Nueva iniciativa",
                "fecha": None,
                "fuente_url": "https://www.congreso.es/nueva.pdf",
            }
        ],
        "votaciones": [
            {
                "expediente": "130/000002",
                "sesion": 2,
                "titulo": "Nueva votación",
                "fecha": date.today().isoformat(),
                "si": 1,
                "no": 2,
                "abstenciones": 0,
                "resultado": "Rechazada",
            }
        ],
        "ok": True,
    }
    monkeypatch.setattr(main.scraper, "obtener_noticias_o_leyes", lambda: later)

    assert asyncio.run(main.actualizar_datos(bot))
    assert len(bot.sent) == 2
    assert all(message["chat_id"] == 123 for message in bot.sent)
    assert any("Nueva iniciativa" in message["text"] for message in bot.sent)
    assert any("Nueva votación" in message["text"] for message in bot.sent)


def test_follow_and_global_vote_alerts_share_one_event_key(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "dedupe.db")
    database.init_db()
    database.guardar_ley(
        {
            "expediente": "json:rdl-26",
            "titulo": "Real Decreto-ley 26/2026, de medidas",
            "fecha": date.today().isoformat(),
            "estado": "Reales decretos",
        }
    )
    law = database.obtener_ultimas_leyes(1)[0]
    database.agregar_seguimiento(10, law["id"])
    database.anadir_suscriptor(10)
    database.anadir_suscriptor(11)
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 2,
            "fecha": date.today().isoformat(),
            "titulo": (
                "Convalidación o derogación de reales decretos-leyes · "
                "Real Decreto-ley 26/2026"
            ),
            "si": 172,
            "no": 178,
            "abstenciones": 0,
            "resultado": "Rechazada",
        }
    )
    vote = database.obtener_votacion("XV", 203, 2)
    assert vote is not None
    norm = database.norma_de_votacion(vote["id"])
    event = decision.crear_evento_votacion(vote, norm)
    assert event is not None
    bot = FakeBot()

    async def no_pause(_seconds):
        return None

    asyncio.run(main._notify_events(bot, [event, event], pause=no_pause))

    assert [message["chat_id"] for message in bot.sent] == [10, 11]
    followed = bot.sent[0]
    assert "Novedad en una norma que sigues" in followed["text"]
    assert "RDL 26/2026" in followed["text"]
    assert "Convalidación: Rechazada" in followed["text"]
    assert "Sí 172 · No 178 · Abstención 0" in followed["text"]
    assert "None" not in followed["text"]
    assert len(followed["text"]) <= 4096
    assert all(
        len(button.callback_data.encode("utf-8")) <= 64
        for row in followed["reply_markup"].inline_keyboard
        for button in row
        if button.callback_data
    )
    with sqlite3.connect(tmp_path / "dedupe.db") as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM avisos_enviados WHERE evento_clave='votacion:1'"
        ).fetchone()[0] == 2


def test_unreferenced_vote_is_sent_only_to_global_subscribers(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "unreferenced.db")
    database.init_db()
    database.guardar_ley(
        {
            "expediente": "json:unrelated-law",
            "titulo": "Ley 7/2026, de otra materia",
        }
    )
    law = database.obtener_ultimas_leyes(1)[0]
    database.agregar_seguimiento(20, law["id"])
    database.anadir_suscriptor(21)
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 3,
            "fecha": date.today().isoformat(),
            "titulo": "Proposición no de ley sobre transporte",
            "si": 1,
            "no": 0,
            "abstenciones": 0,
        }
    )
    vote = database.obtener_votacion("XV", 203, 3)
    assert vote is not None and vote["referencia"] is None
    event = decision.crear_evento_votacion(vote)
    assert event is not None
    bot = FakeBot()
    asyncio.run(main._notify_events(bot, [event], pause=lambda _: asyncio.sleep(0)))
    assert [message["chat_id"] for message in bot.sent] == [21]


def test_blocked_chat_is_purged_and_other_recipients_still_receive(tmp_path, monkeypatch):
    from telegram.error import Forbidden

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "blocked.db")
    database.init_db()
    database.guardar_ley(
        {
            "expediente": "json:boe-law",
            "titulo": "Real Decreto-ley 42/2026, de medidas",
            "boe_url": "https://www.boe.es/eli/es/rdl/2026/11/25/42",
            "boe_fecha": "2026-11-25",
            "boe_detectado_en": "2026-11-26T00:00:00+00:00",
        }
    )
    law = database.obtener_ultimas_leyes(1)[0]
    for chat_id in (30, 31):
        database.agregar_seguimiento(chat_id, law["id"])
        database.anadir_suscriptor(chat_id)
    event = decision.crear_evento_boe(law)
    assert event is not None

    class BlockingBot(FakeBot):
        async def send_message(self, **kwargs):
            if kwargs["chat_id"] == 30:
                raise Forbidden("bot blocked")
            await super().send_message(**kwargs)

    bot = BlockingBot()

    async def no_pause(_seconds):
        return None

    asyncio.run(main._notify_events(bot, [event], pause=no_pause))

    assert [message["chat_id"] for message in bot.sent] == [31]
    assert not database.suscripcion_activa(30)
    assert database.contar_seguimientos(30) == 0
    assert database.suscripcion_activa(31)
    assert database.contar_seguimientos(31) == 1
    assert "Norma publicada en el BOE" in bot.sent[0]["text"]
    assert "25 nov 2026" in bot.sent[0]["text"]


def test_notification_format_escapes_values_and_recent_window_is_bounded():
    event = {
        "votacion": {
            "id": 9,
            "referencia": "<RDL 26/2026>",
            "tipo_votacion": "Convalidación <x>",
            "resultado": "Rechazada & observada",
            "si": 172,
            "no": 178,
            "abstenciones": 0,
            "fecha": date.today().isoformat(),
            "sesion": 203,
        },
        "norma": None,
    }
    text = decision.construir_aviso_votacion(event, True)
    assert "&lt;RDL 26/2026&gt;" in text
    assert "Convalidación &lt;x&gt;" in text
    assert "Rechazada &amp; observada" in text
    assert "None" not in text
    assert len(text) <= 4096

    assert decision.votacion_en_ventana_reciente(
        {"fecha": date.today().isoformat()}, 7
    )
    assert not decision.votacion_en_ventana_reciente(
        {"fecha": (date.today() - timedelta(days=7)).isoformat()},
        7,
    )
    assert not decision.votacion_en_ventana_reciente(
        {"fecha": "fecha incorrecta"}, 7
    )


def test_empty_scrape_preserves_existing_data_and_timestamp(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "empty-scrape.db")
    database.init_db()
    database.guardar_ley({"expediente": "json:existing", "titulo": "Persistente"})
    database.set_meta("ultima_actualizacion", "antes")
    monkeypatch.setattr(
        main.scraper,
        "obtener_noticias_o_leyes",
        lambda: {"leyes": [], "votaciones": [], "ok": False},
    )
    boe_checks = []
    monkeypatch.setattr(
        main,
        "_process_pending_boe_links",
        lambda: boe_checks.append("checked") or {
            "pendientes": 0,
            "revisadas": 0,
            "peticiones_sumario": 0,
            "enlazadas": 0,
        },
    )

    assert not asyncio.run(main.actualizar_datos(FakeBot()))
    assert boe_checks == ["checked"]
    assert database.existe_ley("json:existing")
    assert database.get_meta("ultima_actualizacion") == "antes"


def test_detail_network_failure_does_not_delete_saved_nominal_rows(tmp_path, monkeypatch):
    db_path = tmp_path / "network-failure.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    database.init_db()
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 1,
            "fecha": "2026-10-02",
            "si": 1,
            "no": 0,
            "abstenciones": 0,
            "no_votan": 0,
        }
    )
    vote = database.obtener_votacion("XV", 203, 1)
    assert vote is not None
    database.guardar_detalle_votacion(
        vote["id"],
        {
            "totales": {
                "presentes": 1,
                "si": 1,
                "no": 0,
                "abstenciones": 0,
                "no_votan": 0,
            },
            "grupos": [
                {
                    "grupo": "GP",
                    "si": 1,
                    "no": 0,
                    "abstenciones": 0,
                    "no_votan": 0,
                    "total": 1,
                }
            ],
            "diputados": [
                {
                    "diputado_nombre": "Diputado de prueba",
                    "grupo": "GP",
                    "sentido": "si",
                }
            ],
        },
    )
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE votaciones SET detalle_estado = 'pendiente' WHERE id = ?",
            (vote["id"],),
        )

    monkeypatch.setattr(main.config, "VOTACIONES_DIAS_ATRAS", 0)
    monkeypatch.setattr(
        main.scraper,
        "obtener_detalle_votacion",
        lambda *args: (None, "error_red"),
    )
    assert main._process_recent_votes() == []

    with sqlite3.connect(db_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM votos_diputado WHERE votacion_id = ?",
            (vote["id"],),
        ).fetchone()[0] == 1


def test_boe_network_failure_preserves_law_and_respects_cycle_limit(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "boe-network.db")
    database.init_db()
    today = date.today().isoformat()
    for number in range(1, 4):
        database.guardar_ley(
            {
                "expediente": f"json:boe-{number}",
                "titulo": f"Ley {number}/2026, de 1 de enero, disposición",
                "fecha": today,
                "estado": "Leyes",
                "fuente_url": f"https://www.congreso.es/{number}.pdf",
            }
        )
    monkeypatch.setattr(main.config, "MAX_BOE_SUMARIOS_POR_CICLO", 2)
    calls = []

    def network_error(title, law_date, *, max_peticiones):
        calls.append((title, law_date, max_peticiones))
        return None, 1

    monkeypatch.setattr(main.scraper, "buscar_datos_publicacion_boe", network_error)

    stats = main._process_pending_boe_links()

    assert stats == {
        "pendientes": 3,
        "revisadas": 2,
        "peticiones_sumario": 2,
        "enlazadas": 0,
        "normas_publicadas": [],
    }
    assert len(calls) == 2
    saved = next(
        row
        for row in database.obtener_ultimas_leyes(20)
        if row["expediente"] == "json:boe-1"
    )
    assert saved["fuente_url"] == "https://www.congreso.es/1.pdf"
    assert saved["boe_url"] is None


def test_403_congreso_activa_backoff_sin_actualizar_meta(tmp_path, monkeypatch):
    db_path = tmp_path / "congreso-block.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    database.init_db(db_path)
    database.set_meta("ultima_actualizacion", "2026-12-10T12:00:00+00:00")

    monkeypatch.setattr(
        main.scraper,
        "obtener_noticias_o_leyes",
        lambda: {
            "leyes": [],
            "votaciones": [],
            "ok": False,
            "acceso": {
                "bloqueado": True,
                "codigo": 403,
                "referencia": "Reference #18.5.1",
            },
        },
    )

    notified = []
    monkeypatch.setattr(main, "_notify_subscribers", lambda *args: notified.append(args))

    class FakeBot:
        pass

    assert not asyncio.run(main.actualizar_datos(FakeBot()))
    assert database.get_meta("ultima_actualizacion") == "2026-12-10T12:00:00+00:00"
    assert database.get_meta("congreso_403_consecutivos") == "1"
    assert database.get_meta("congreso_bloqueo_referencia") == "Reference #18.5.1"
    assert database.get_meta("congreso_proximo_reintento")
    assert notified == []


def test_backoff_consecutivo_crece_y_exito_vuelve_a_una_hora(tmp_path, monkeypatch):
    db_path = tmp_path / "backoff.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    database.init_db(db_path)

    assert main._backoff_seconds(1) == 3600
    assert main._backoff_seconds(2) == 10800
    assert main._backoff_seconds(3) == 21600
    assert main._backoff_seconds(4) == 86400

    main.registrar_bloqueo_congreso(403, "Reference #1")
    first = database.get_meta(main.CONGRESO_NEXT_RETRY)
    main.registrar_bloqueo_congreso(403, "Reference #2")
    second = database.get_meta(main.CONGRESO_NEXT_RETRY)
    assert first != second

    main.registrar_exito_congreso()
    assert database.get_meta(main.CONGRESO_CONSECUTIVE_403 if hasattr(main, "CONGRESO_CONSECUTIVE_403") else "congreso_403_consecutivos") == "0"
    assert database.get_meta("congreso_bloqueo_referencia") == ""


def test_ciclo_programado_respeta_proximo_reintento(tmp_path, monkeypatch):
    db_path = tmp_path / "scheduled-block.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)
    database.init_db(db_path)
    from datetime import datetime, timezone, timedelta
    database.set_meta("congreso_proximo_reintento", (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())

    called = []
    monkeypatch.setattr(main.scraper, "obtener_noticias_o_leyes", lambda: called.append(True))

    class FakeBot:
        pass

    assert not asyncio.run(main.actualizar_datos(FakeBot()))
    assert called == []
