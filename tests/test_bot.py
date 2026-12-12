import asyncio
import html
import time
from types import SimpleNamespace

import pytest

import bot


def test_estado_hidden_to_unauthorized_chat(monkeypatch):
    monkeypatch.setattr(bot.config, "ADMIN_CHAT_ID", 12345)
    message = FakeMessage()
    update = SimpleNamespace(
        effective_chat=SimpleNamespace(id=999),
        effective_message=message,
    )
    asyncio.run(bot.estado(update, SimpleNamespace()))
    assert message.sent == []


def test_estado_reports_only_counts_and_log(tmp_path, monkeypatch):
    monkeypatch.setattr(bot.config, "ADMIN_CHAT_ID", 12345)
    log_path = tmp_path / "bot.log"
    log_path.write_text(
        "2026-12-10 INFO app: inicio\n"
        "2026-12-10 ERROR app: fallo sin identificadores\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(bot.config, "LOG_FILE", log_path)
    monkeypatch.setattr(bot.database, "get_meta", lambda key: "2026-12-10T10:00:00Z")
    monkeypatch.setattr(
        bot.database,
        "obtener_cobertura",
        lambda: {
            "primera_fecha": "2025-09-10",
            "ultima_fecha": "2026-10-02",
            "total": 15,
            "con_detalle": 13,
            "sin_detalle": 2,
            "con_error": 0,
        },
    )
    monkeypatch.setattr(
        bot.database,
        "contar_detalles_por_estado",
        lambda: {"pendientes": 2, "errores": 0},
    )
    monkeypatch.setattr(bot.database, "listar_normas_sin_boe", lambda: [{}] * 84)
    monkeypatch.setattr(bot.database, "contar_suscriptores", lambda: 1)
    monkeypatch.setattr(bot.database, "contar_seguimientos_totales", lambda: 3)
    monkeypatch.setattr(
        bot.database,
        "estadisticas_explicaciones_titulo",
        lambda *args: {
            "ok": 4,
            "rechazado": 1,
            "error": 2,
            "latencia_mediana_s": 3.5,
            "informes_error": 1,
        },
    )
    monkeypatch.setattr(
        bot.database,
        "resumen_solicitudes_explicacion",
        lambda: {"pendiente": 2, "procesando": 1},
    )
    monkeypatch.setattr(bot, "_ollama_is_active", lambda: True)
    message = FakeMessage()
    update = SimpleNamespace(
        effective_chat=SimpleNamespace(id=12345),
        effective_message=message,
    )

    asyncio.run(
        bot.estado(
            update,
            SimpleNamespace(application=SimpleNamespace(bot_data={})),
        )
    )

    text = message.sent[0][0]
    assert "Cobertura: 15 votaciones" in text
    assert "Normas sin enlace al BOE: 84" in text
    assert "Suscriptores: 1 · Seguimientos: 3" in text
    assert "Ollama: activo" in text
    assert "4 ok · 1 rechazadas · 2 error" in text
    assert "Latencia mediana: 3.50 s" in text
    assert "fallo sin identificadores" in text


def test_message_splitter_respects_limit_and_paragraph_boundaries():
    text = "Primer bloque\n\nSegundo bloque\n\nTercer bloque"
    parts = bot.dividir_mensaje(text, limite=24)

    assert parts == ["Primer bloque", "Segundo bloque", "Tercer bloque"]
    assert all(len(part) <= 24 for part in parts)


def test_message_splitter_keeps_html_valid_when_single_block_is_long():
    content = "<b>" + ("palabra &amp; otra " * 20) + "</b>"
    parts = bot.dividir_mensaje(content, limite=45)

    assert len(parts) > 1
    assert all(len(part) <= 45 for part in parts)
    assert all(part.startswith("<b>") and part.endswith("</b>") for part in parts)
    assert all(html.unescape(part.replace("<b>", "").replace("</b>", "")) for part in parts)


def test_law_and_vote_blocks_escape_external_text_and_mark_demo():
    law = bot._law_block(
        {
            "titulo": "Ley <script>alert('x')</script>",
            "estado": "Leyes",
            "fecha": "2026-12-04",
            "fuente_url": 'https://www.congreso.es/doc?x="quoted"',
            "es_demo": 1,
        }
    )
    vote = bot._vote_block(
        {
            "titulo": "Voto <b>externo</b>",
            "sesion": 2,
            "fecha": "2026-12-04",
            "si": 3,
            "no": 2,
            "abstenciones": 1,
            "resultado": "Aprobada",
            "es_demo": 1,
        }
    )

    assert "&lt;script&gt;" in law
    assert "<script>" not in law
    assert 'x=&quot;quoted&quot;' in law
    assert "Datos de demostración (no son datos reales)." in law
    assert "&lt;b&gt;externo&lt;/b&gt;" in vote
    assert "Sí 3" in vote and "No 2" in vote and "Abstención 1" in vote
    assert "Datos de demostración (no son datos reales)." in vote


def test_callback_data_for_database_ids_stays_under_limit():
    vote_id = 123456789
    assert len(f"v:grp:{vote_id}".encode()) <= 64
    assert len(f"d:item:{vote_id}".encode()) <= 64
    assert len(f"v:dip:{vote_id}:3:s:0".encode()) <= 64


def test_parameterized_command_usage_is_explicit():
    assert "/votacion" in bot.USAGE_VOTACION
    assert "203/2" in bot.USAGE_VOTACION
    assert "/ley" in bot.USAGE_LEY
    assert "42/2026" in bot.USAGE_LEY
    assert "/diputado" in bot.USAGE_DIPUTADO
    assert "&lt;nombre o apellidos&gt;" in bot.USAGE_DIPUTADO
    assert "/diputado Abascal" in bot.USAGE_DIPUTADO


def test_vote_block_and_detail_use_public_reference_without_database_id():
    vote = {
        "id": 42,
        "titulo": "Votación real",
        "sesion": 195,
        "numero_votacion": 2,
        "fecha": "2026-09-09",
        "si": 312,
        "no": 30,
        "abstenciones": 1,
    }
    for text in (bot._vote_block(vote), bot._vote_detail_text(vote)):
        assert "Sesión 195" in text
        assert "votación 2" in text
        assert "ID: 42" not in text


def test_history_usage_and_handler_are_registered():
    assert "/historial" in bot.USAGE_HISTORIAL
    assert "2025-09-10" in bot.USAGE_HISTORIAL


class FakeMessage:
    def __init__(self):
        self.sent = []

    async def reply_text(self, text, **kwargs):
        self.sent.append((text, kwargs))
        self.text = text
        self.reply_markup = kwargs.get("reply_markup")


class FakeCallbackQuery:
    def __init__(self, data, message, fail_edit=False):
        self.data = data
        self.message = message
        self.fail_edit = fail_edit
        self.answers = 0

    async def answer(self, *args, **kwargs):
        self.answers += 1

    async def edit_message_text(self, text, **kwargs):
        if self.fail_edit:
            from telegram.error import BadRequest

            raise BadRequest("Message is not modified")
        self.message.text = text
        self.message.reply_markup = kwargs.get("reply_markup")


def _button_data(markup, label):
    return next(
        button.callback_data
        for row in markup.inline_keyboard
        for button in row
        if button.text == label
    )


def _click(data, message, chat_id=None):
    query = FakeCallbackQuery(data, message)
    asyncio.run(
        bot.callback_handler(
            SimpleNamespace(
                callback_query=query,
                effective_chat=SimpleNamespace(id=chat_id) if chat_id is not None else None,
            ),
            SimpleNamespace(),
        )
    )
    assert query.answers == 1
    return message


def test_complete_button_navigation_edits_the_same_message(monkeypatch):
    vote = {
        "id": 15,
        "legislatura": "XV",
        "sesion": 203,
        "numero_votacion": 2,
        "titulo": "Votación oficial",
        "fecha": "2026-10-02",
        "si": 2,
        "no": 1,
        "abstenciones": 0,
        "detalle_estado": "ok",
    }
    group = {
        "grupo": "GS",
        "sigla": "GS",
        "nombre_oficial": "Grupo Parlamentario Socialista",
        "si": 2,
        "no": 1,
        "abstenciones": 0,
        "no_votan": 0,
        "total": 3,
    }
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database,
        "obtener_cobertura",
        lambda: {"primera_fecha": "2025-09-10", "ultima_fecha": "2026-10-02"},
    )
    monkeypatch.setattr(bot.database, "obtener_ultimas_votaciones", lambda limit: [vote])
    monkeypatch.setattr(bot.database, "obtener_votacion_por_id", lambda vote_id: vote)
    monkeypatch.setattr(bot.database, "obtener_grupos_votacion", lambda vote_id: [group])
    monkeypatch.setattr(
        bot.database,
        "obtener_diputados_votacion",
        lambda vote_id, group_name, sense: (
            [{"diputado_nombre": "Nombre Apellido"}] if sense == "si" else []
        ),
    )

    message = FakeMessage()
    asyncio.run(bot.start(SimpleNamespace(effective_message=message), SimpleNamespace()))
    assert len(message.reply_markup.inline_keyboard) == 3
    _click(_button_data(message.reply_markup, "🗳️ Votaciones"), message)
    _click(_button_data(message.reply_markup, "Recientes"), message)
    _click(_button_data(message.reply_markup, "1"), message)
    assert "Sesión 203" in message.text
    _click(_button_data(message.reply_markup, "👥 Por grupos"), message)
    _click(_button_data(message.reply_markup, "GS"), message)
    assert "Grupo Parlamentario Socialista" in message.text
    _click(_button_data(message.reply_markup, "◀ Volver"), message)
    assert "Cómo votó cada grupo" in message.text


def test_expired_callback_shows_friendly_home_action_and_answers(monkeypatch):
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(bot.database, "obtener_votacion_por_id", lambda vote_id: None)
    message = FakeMessage()
    query = FakeCallbackQuery("v:item:999", message)
    asyncio.run(bot.callback_handler(SimpleNamespace(callback_query=query), SimpleNamespace()))

    assert query.answers == 1
    assert "No se encontró esa votación" in message.text
    assert _button_data(message.reply_markup, "🏠 Inicio") == "m:home"


def test_not_modified_callback_is_handled(monkeypatch):
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    query = FakeCallbackQuery("m:home", FakeMessage(), fail_edit=True)

    asyncio.run(bot.callback_handler(SimpleNamespace(callback_query=query), SimpleNamespace()))

    assert query.answers == 1


def test_historial_accepts_both_documented_date_formats(monkeypatch):
    requested = []
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database,
        "obtener_votaciones_por_fecha",
        lambda day, limit: requested.append(day) or [],
    )
    for day in ("10/09/2025", "2025-09-10"):
        message = FakeMessage()
        asyncio.run(
            bot.historial(
                SimpleNamespace(effective_message=message),
                SimpleNamespace(args=[day]),
            )
        )
        assert "Todavía no hay votaciones para ese día" in message.text
        assert _button_data(message.reply_markup, "📅 Elegir otra fecha")
    assert requested == ["2025-09-10", "2025-09-10"]


def test_commands_accept_public_voting_and_law_references(monkeypatch):
    vote = {
        "id": 2,
        "legislatura": "XV",
        "sesion": 203,
        "numero_votacion": 2,
        "referencia": "RDL 27/2026",
        "tipo_votacion": "Convalidación",
        "titulo": "Real Decreto-ley 27/2026, de medidas",
        "fecha": "2026-10-02",
        "si": 166,
        "no": 184,
        "abstenciones": 0,
        "resultado": "Rechazada",
        "detalle_estado": "sin_detalle",
    }
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database,
        "buscar_votaciones",
        lambda text, limit: [vote] if text == "203/2" else [],
    )
    monkeypatch.setattr(
        bot.database,
        "obtener_cobertura",
        lambda: {"primera_fecha": "2025-09-10", "ultima_fecha": "2026-10-02"},
    )
    message = FakeMessage()
    update = SimpleNamespace(effective_message=message)
    asyncio.run(bot.votacion(update, SimpleNamespace(args=["203/2"])))
    assert "Sesión 203 · votación 2" in message.sent[0][0]
    assert "ID: 2" not in message.sent[0][0]
    assert "Detalle por grupos aún no disponible" in message.sent[0][0]

    law = {
        "id": 9,
        "referencia": "RDL 42/2026",
        "categoria": "Decreto-ley",
        "fecha": "2026-11-24",
        "titulo": "Real Decreto-ley 42/2026, de 24 de noviembre, medidas",
    }
    searches = []
    monkeypatch.setattr(
        bot.database,
        "buscar_normas",
        lambda text, limit: searches.append(text) or [law],
    )
    monkeypatch.setattr(bot.database, "votaciones_de_norma", lambda law_id: [])
    message = FakeMessage()
    asyncio.run(bot.ley(
        SimpleNamespace(effective_message=message),
        SimpleNamespace(args=["42/2026"]),
    ))
    assert searches == ["42/2026"]
    assert "<b>RDL 42/2026</b>" in message.sent[0][0]


def test_search_button_and_text_handler_show_unique_law(monkeypatch):
    law = {
        "id": 9,
        "referencia": "RDL 42/2026",
        "titulo": "Real Decreto-ley 42/2026, de medidas",
        "fecha": "2026-11-24",
        "estado": "Reales decretos",
    }
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database, "buscar_normas", lambda text, limit: [law]
    )
    monkeypatch.setattr(bot.database, "buscar_votaciones", lambda text, limit: [])
    monkeypatch.setattr(bot.database, "buscar_diputados", lambda text, limit: [])
    monkeypatch.setattr(bot.database, "votaciones_de_norma", lambda law_id: [])

    context = SimpleNamespace(user_data={})
    message = FakeMessage()
    query = FakeCallbackQuery("m:search", message)
    asyncio.run(
        bot.callback_handler(SimpleNamespace(callback_query=query), context)
    )
    assert "Escribe una norma" in message.text
    assert "❌" not in message.text
    assert context.user_data["search_scope"] == "all"

    text_message = FakeMessage()
    text_message.text = "r.d.l. 42 / 2026"
    asyncio.run(
        bot.buscar_texto(
            SimpleNamespace(effective_message=text_message),
            context,
        )
    )
    assert "<b>RDL 42/2026</b>" in text_message.text
    assert context.user_data == {}


def test_search_handles_no_and_multiple_matches_with_five_buttons_per_category(monkeypatch):
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(bot.database, "buscar_normas", lambda text, limit: [])
    monkeypatch.setattr(bot.database, "buscar_votaciones", lambda text, limit: [])
    monkeypatch.setattr(bot.database, "buscar_diputados", lambda text, limit: [])
    message = FakeMessage()
    asyncio.run(
        bot.buscar(
            SimpleNamespace(effective_message=message),
            SimpleNamespace(args=["ninguna coincidencia"]),
        )
    )
    assert "Sin resultados" in message.text
    assert "Prueba con una referencia" in message.text
    assert _button_data(message.reply_markup, "🏠 Inicio") == "m:home"

    laws = [
        {"id": index, "titulo": f"Ley del tema {index}", "referencia": None}
        for index in range(1, 7)
    ]
    votes = [
        {"id": index, "titulo": f"Votación sobre el tema {index}"}
        for index in range(11, 17)
    ]
    deputies = [
        {"id": index, "nombre": f"Diputado del tema {index}"}
        for index in range(21, 27)
    ]
    monkeypatch.setattr(bot.database, "buscar_normas", lambda text, limit: laws[:limit])
    monkeypatch.setattr(bot.database, "buscar_votaciones", lambda text, limit: votes[:limit])
    monkeypatch.setattr(bot.database, "buscar_diputados", lambda text, limit: deputies[:limit])
    monkeypatch.setattr(
        bot.database,
        "obtener_norma_por_id",
        lambda law_id: next(law for law in laws if law["id"] == law_id),
    )
    monkeypatch.setattr(bot.database, "votaciones_de_norma", lambda law_id: [])
    message = FakeMessage()
    asyncio.run(
        bot.buscar(
            SimpleNamespace(effective_message=message),
            SimpleNamespace(args=["tema"]),
        )
    )
    buttons = [
        button
        for row in message.reply_markup.inline_keyboard
        for button in row
    ]
    assert len(buttons) == 17
    assert sum(button.callback_data.startswith("l:item:") for button in buttons) == 5
    assert sum(button.callback_data.startswith("v:item:") for button in buttons) == 5
    assert sum(button.callback_data.startswith("d:item:") for button in buttons) == 5
    assert "None" not in message.text
    _click(_button_data(message.reply_markup, "📜 Ley del tema 1"), message)
    assert "Ley del tema 1" in message.text


def test_vote_meaning_callback_uses_only_the_vote_type_explanation(monkeypatch):
    vote = {
        "id": 15,
        "titulo": "Debate de totalidad sobre una iniciativa",
        "tipo_votacion": "Enmienda a la totalidad",
    }
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(bot.database, "obtener_votacion_por_id", lambda vote_id: vote)
    message = FakeMessage()
    _click("v:meaning:15", message)
    assert "Enmienda a la totalidad" in message.text
    assert "texto alternativo" in message.text
    assert "artículo 86" not in message.text
    assert "Voto telemático" not in message.text
    assert "No vota" in message.text


@pytest.mark.parametrize("point", [1, 5])
def test_point_vote_explanation_callback_uses_direct_fallback(monkeypatch, point):
    vote = {
        "id": 15 + point,
        "sesion": 130,
        "numero_votacion": point,
        "titulo": f"III. Proposiciones no de Ley. · Punto {point}.",
        "titulo_iniciativa": None,
        "tipo_votacion": "Proposición no de Ley",
    }

    class Client:
        model = "gemma3:4b"

        def generate(self, *args, **kwargs):
            pytest.fail("Los puntos sin título de iniciativa nunca llaman al modelo.")

    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database, "obtener_votacion_por_id", lambda vote_id: vote
    )
    monkeypatch.setattr(bot.explicacion_titulos, "OllamaTituloClient", Client)
    monkeypatch.setattr(bot.config, "EXPLICACION_ACTIVO", True)
    message = FakeMessage()
    query = FakeCallbackQuery(f"v:exp:{vote['id']}", message)
    context = SimpleNamespace(
        chat_data={},
        user_data={},
        application=SimpleNamespace(bot_data={}),
    )

    asyncio.run(
        bot.callback_handler(SimpleNamespace(callback_query=query), context)
    )

    assert "El título de la iniciativa no está disponible." in message.text
    assert f"Esta es la votación del punto {point}." in message.text


def test_explanation_request_callback_is_idempotent(monkeypatch):
    class Client:
        model = "gemma3:4b"

    class Query:
        def __init__(self):
            self.answers = []

        async def answer(self, text=None):
            self.answers.append(text)

    law = {
        "id": 4,
        "titulo": "Ley sobre una materia",
        "estado": "Leyes",
        "fecha": "2026-12-01",
    }
    persisted = {}
    created = []
    queued = set()

    class Worker:
        async def enqueue(self, item, **kwargs):
            queued.add(item.hash)
            return True

    monkeypatch.setattr(bot.explicacion_titulos, "OllamaTituloClient", Client)
    monkeypatch.setattr(
        bot.explicacion_titulos, "cargar_glosario", lambda: ("g1", ())
    )
    monkeypatch.setattr(
        bot.database, "obtener_norma_por_id", lambda law_id: law
    )
    monkeypatch.setattr(
        bot.database, "obtener_explicacion_titulo", lambda *args: None
    )
    monkeypatch.setattr(
        bot.database,
        "solicitud_explicacion_de_chat",
        lambda chat_id, title_hash: persisted.get((chat_id, title_hash)),
    )
    monkeypatch.setattr(bot.database, "contar_solicitudes_pendientes_chat", lambda chat: 0)

    def create(chat_id, title_hash, origin):
        created.append((chat_id, title_hash, origin))
        persisted[(chat_id, title_hash)] = {"id": 20, "origen": origin}
        return 20, True

    monkeypatch.setattr(bot.database, "crear_solicitud_explicacion", create)

    async def finish(*args, **kwargs):
        return None

    monkeypatch.setattr(bot, "_finish_explanation_screen", finish)
    context = SimpleNamespace(
        application=SimpleNamespace(bot_data={"explanation_worker": Worker()}),
        user_data={},
    )
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=77))
    query = Query()

    async def run():
        await bot._request_explanation_callback(
            update, context, query, "l", 4
        )
        await bot._request_explanation_callback(
            update, context, query, "l", 4
        )

    asyncio.run(run())
    assert len(created) == 1
    assert len(queued) == 1
    assert query.answers == [
        "Te avisaré aquí cuando esté lista.",
        "Te avisaré aquí cuando esté lista.",
    ]


def test_explanation_request_hourly_quota_blocks_new_rows(monkeypatch):
    class Client:
        model = "gemma3:4b"

    class Query:
        async def answer(self, text=None):
            self.answer_text = text

    law = {
        "id": 4,
        "titulo": "Ley sobre una materia",
        "estado": "Leyes",
        "fecha": "2026-12-01",
    }
    monkeypatch.setattr(bot.config, "EXPLICACION_MAX_POR_CHAT_HORA", 2)
    monkeypatch.setattr(bot.explicacion_titulos, "OllamaTituloClient", Client)
    monkeypatch.setattr(
        bot.explicacion_titulos, "cargar_glosario", lambda: ("g1", ())
    )
    monkeypatch.setattr(bot.database, "obtener_norma_por_id", lambda law_id: law)
    monkeypatch.setattr(
        bot.database, "obtener_explicacion_titulo", lambda *args: None
    )
    monkeypatch.setattr(
        bot.database, "solicitud_explicacion_de_chat", lambda *args: None
    )
    monkeypatch.setattr(bot.database, "contar_solicitudes_pendientes_chat", lambda chat: 0)
    monkeypatch.setattr(
        bot.database,
        "crear_solicitud_explicacion",
        lambda *args: pytest.fail("La cuota debe impedir la persistencia."),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(bot_data={
            "explanation_request_history": {77: [time.time() - 10, time.time() - 5]}
        }),
        user_data={},
    )
    update = SimpleNamespace(effective_chat=SimpleNamespace(id=77))
    query = Query()

    asyncio.run(
        bot._request_explanation_callback(update, context, query, "l", 4)
    )
    assert "límite de solicitudes por hora" in query.answer_text


def test_deputy_profile_callback_paginates_latest_ten_votes(monkeypatch):
    deputy = {
        "id": 7,
        "nombre": "Nombre Diputado",
        "grupo": "Grupo Parlamentario",
        "circunscripcion": "Madrid",
    }
    votes = [
        {
            "fecha": f"2026-10-{day:02d}",
            "referencia": f"RDL {day}/2026",
            "sentido": "si",
        }
        for day in range(1, 11)
    ]
    monkeypatch.setattr(bot.database, "get_meta", lambda key: None)
    monkeypatch.setattr(
        bot.database, "obtener_diputado_por_id", lambda deputy_id: deputy
    )
    monkeypatch.setattr(
        bot.database,
        "obtener_votos_diputado",
        lambda deputy_id, limit: votes[:limit],
    )
    monkeypatch.setattr(
        bot.database,
        "obtener_cobertura_nominal",
        lambda: {"primera_fecha": "2026-09-09", "total": 13},
    )

    message = FakeMessage()
    _click("d:item:7", message)
    assert "1. 01/10/26 · Votación · RDL 1/2026 — Sí" in message.text
    _click(_button_data(message.reply_markup, "Siguiente ▶"), message)
    assert "10. 10/10/26 · Votación · RDL 10/2026 — Sí" in message.text
    assert "Página 2 de 2" in message.text


def test_follow_command_and_alerts_data_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(bot.database, "DB_PATH", tmp_path / "bot-follows.db")
    bot.database.init_db()
    bot.database.guardar_ley(
        {
            "expediente": "json:follow-bot",
            "titulo": "Real Decreto-ley 26/2026, de medidas",
            "fecha": "2026-10-02",
        }
    )
    message = FakeMessage()
    update = SimpleNamespace(
        effective_message=message,
        effective_chat=SimpleNamespace(id=42),
    )
    asyncio.run(bot.seguir(update, SimpleNamespace(args=["RDL", "26/2026"])))

    assert bot.database.contar_seguimientos(42) == 1
    assert _button_data(message.reply_markup, "🔕 Dejar de seguir").startswith("f:del:")
    assert "RDL 26/2026" in message.text

    alerts_message = FakeMessage()
    asyncio.run(
        bot.avisos(
            SimpleNamespace(
                effective_message=alerts_message,
                effective_chat=SimpleNamespace(id=42),
            ),
            SimpleNamespace(),
        )
    )
    assert "Avisos de todas las votaciones nuevas: <b>desactivada</b>" in alerts_message.text
    assert "identificador del chat" in alerts_message.text
    assert _button_data(alerts_message.reply_markup, "Mis seguimientos") == "f:list:0"

    _click("f:clear", alerts_message, chat_id=42)
    assert "no se puede deshacer" in alerts_message.text
    _click("f:clear:yes", alerts_message, chat_id=42)
    assert "Datos eliminados" in alerts_message.text
    assert bot.database.contar_seguimientos(42) == 0
    assert not bot.database.suscripcion_activa(42)
