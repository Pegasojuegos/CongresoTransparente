from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest

import callbacks
import presentacion
import teclados


ROOT = Path(__file__).parent
UPDATED = "2026-12-09T21:05:00+00:00"
LAW = {
    "id": 9,
    "referencia": "RDL 42/2026",
    "categoria": "Decreto-ley",
    "estado": "Reales decretos",
    "fecha": "2026-11-24",
    "titulo": (
        "Real Decreto-ley 42/2026, de 24 de noviembre de 2026, "
        "por el que se actualiza la jornada laboral y se amplían los permisos."
    ),
}
VOTE = {
    "id": 15,
    "legislatura": "XV",
    "sesion": 203,
    "numero_votacion": 2,
    "referencia": "RDL 42/2026",
    "tipo_votacion": "Convalidación",
    "fecha": "2026-10-02",
    "titulo": (
        "PUNTO UNICO. Convalidación o derogación de Reales Decretos-leyes. · "
        "Real Decreto-ley 42/2026, de 24 de noviembre de 2026, "
        "por el que se actualiza la jornada laboral."
    ),
    "resultado": "Aprobada",
    "si": 172,
    "no": 178,
    "abstenciones": 0,
    "no_votan": None,
    "detalle_estado": "ok",
}
GROUPS = [
    {
        "grupo": "GS",
        "sigla": "GS",
        "nombre_oficial": "Grupo Parlamentario Socialista",
        "si": 2,
        "no": 2,
        "abstenciones": 1,
        "no_votan": 0,
        "total": 4,
    },
    {
        "grupo": "GP",
        "sigla": "GP",
        "nombre_oficial": "Grupo Parlamentario Popular",
        "si": 4,
        "no": 0,
        "abstenciones": 0,
        "no_votan": 0,
        "total": 4,
    },
]
GROUP = {
    **GROUPS[1],
    "diputados": 4,
}
DEPUTIES = {
    "si": [
        {"diputado_nombre": "Apellidos, Nombre"},
        {"diputado_nombre": "López, Ana"},
    ],
    "no": [{"diputado_nombre": "Pérez, Luis"}],
    "abstencion": [],
    "no_vota": [],
}


class MarkupValidator(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        assert tag in {"a", "b", "i", "pre"}
        if tag == "a":
            href = dict(attrs).get("href", "")
            assert href.startswith("https://")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        assert self.stack
        assert self.stack.pop() == tag


def _screens():
    return {
        "lista_normas": presentacion.lista_normas([LAW], actualizado=UPDATED),
        "ficha_votacion": presentacion.ficha_votacion(VOTE, UPDATED),
        "vista_grupos": presentacion.vista_grupos(VOTE, GROUPS, UPDATED),
        "pantalla_grupo": presentacion.pantalla_grupo(
            VOTE, GROUP, DEPUTIES, actualizado=UPDATED
        ),
        "como_funciona": presentacion.pantalla_como_funciona(UPDATED),
        "glosario": presentacion.pantalla_glosario(UPDATED),
        "significado": presentacion.significado_votacion(VOTE, UPDATED),
        "ficha_diputado": presentacion.ficha_diputado(
            {
                "nombre": "López, Ana",
                "grupo": "Grupo Parlamentario Socialista",
                "circunscripcion": "Madrid",
                "formacion_electoral": "Partido Socialista",
            },
            [
                {
                    "fecha": "2026-10-02",
                    "sesion": 203,
                    "numero_votacion": 2,
                    "referencia": "RDL 42/2026",
                    "sentido": "si",
                },
                {
                    "fecha": "2026-09-09",
                    "sesion": 195,
                    "numero_votacion": 1,
                    "referencia": "RDL 26/2026",
                    "sentido": "no",
                },
            ],
            UPDATED,
            cobertura={"primera_fecha": "2026-09-09", "total": 13},
        ),
        "resultados_busqueda": presentacion.lista_resultados_busqueda(
            "proteccion",
            [{"titulo": "Ley de protección pública"}],
            [VOTE],
            [{"nombre": "López, Ana"}],
            UPDATED,
        ),
    }


def test_vote_context_reuses_base_screen_and_adds_deputy_line():
    context = {
        "diputado": {
            "id": 7,
            "nombre": "Boada Danés, Júlia",
            "grupo": "Grupo Parlamentario Plurinacional SUMAR",
        },
        "sentido": "si",
        "sense_code": "s",
        "page": 1,
    }
    base = presentacion.ficha_votacion(VOTE, UPDATED)
    contextual = presentacion.ficha_votacion(
        VOTE, UPDATED, contexto=context
    )
    assert "Voto de Boada Danés, Júlia" in contextual
    for block in (
        "<b>", "Aprobada", "Sí 172", "Datos del Congreso",
    ):
        assert block in base
        assert block in contextual
    markup = teclados.ficha_votacion(VOTE, contexto=context)
    labels = [button.text for row in markup.inline_keyboard for button in row]
    assert "🙋 Ver ficha" in labels
    assert "👥 Su grupo en esta votación" in labels
    assert any("Volver a la lista de Boada" in label for label in labels)


def test_title_trimming_and_locale_independent_dates():
    title = "palabra " * 25
    trimmed = presentacion.recortar_titulo(title, 40)
    assert len(trimmed) <= 40
    assert trimmed.endswith("…")
    assert not trimmed[:-1].endswith(" ")
    assert presentacion.formatear_fecha("2026-10-02") == "2 oct 2026"
    assert presentacion.formatear_fecha("02/10/2026") == "2 oct 2026"
    assert presentacion.formatear_actualizacion(UPDATED) == (
        "actualizado el 9 dic 2026, 22:05"
    )
    assert presentacion.formatear_actualizacion("bad timestamp") is None


def test_screens_are_escaped_well_formed_short_and_neutral():
    hostile = {**LAW, "titulo": "Ley <script>ninguna & otra</script>"}
    screens = {
        **_screens(),
        "inicio": presentacion.pantalla_inicio(UPDATED),
        "como_funciona": presentacion.pantalla_como_funciona(UPDATED),
        "fuentes": presentacion.pantalla_fuentes(UPDATED),
        "glosario": presentacion.pantalla_glosario(UPDATED),
        "significado": presentacion.significado_votacion(VOTE, UPDATED),
        "mensaje": presentacion.pantalla_mensaje("Aviso", "Texto breve", UPDATED),
        "titulo_completo": presentacion.titulo_completo(
            "Ley 4/2026, título oficial completo", UPDATED
        ),
        "ficha_norma": presentacion.ficha_norma(hostile, actualizado=UPDATED),
        "lista_votaciones": presentacion.lista_votaciones([VOTE], actualizado=UPDATED),
        "diputado": presentacion.ficha_diputado(
            {"nombre": "Nombre <b>externo</b>", "grupo": "Grupo"},
            [{"fecha": "2026-10-02", "sentido": "si"}],
            UPDATED,
        ),
        "lista_diputados": presentacion.lista_diputados(
            [{"nombre": "Pérez, Ana", "grupo": "GP"}], actualizado=UPDATED
        ),
        "ficha_diputado": presentacion.ficha_diputado(
            {
                "nombre": "López <Ana> & Compañía",
                "grupo": "Grupo Parlamentario",
                "circunscripcion": "Madrid",
                "formacion_electoral": "Coalición",
            },
            [{"fecha": "2026-10-02", "sentido": "si"}],
            UPDATED,
            cobertura={"primera_fecha": "2026-09-09", "total": 13},
        ),
        "calendario": presentacion.calendario("202610", [], UPDATED),
        "empty": presentacion.estado_vacio("Sin <script>datos</script>", actualizado=UPDATED),
        "error": presentacion.error_amable("Dato <externo> & texto"),
    }
    for name, text in screens.items():
        parser = MarkupValidator()
        parser.feed(text)
        parser.close()
        assert parser.stack == [], name
        assert len(text) <= 4096, name
        assert "None" not in text, name
        assert not any(
            symbol in text
            for symbol in (
                "✅", "❌", "👍", "👎", "🔴", "🟠", "🟡",
                "🟢", "🔵", "🟣", "⚫", "⚪", "✔️", "☑️",
            )
        )
    assert "&lt;script&gt;" in screens["ficha_norma"]
    assert "<script>" not in screens["ficha_norma"]
    assert "&lt;Ana&gt; &amp; Compañía" in screens["ficha_diputado"]


def test_search_and_glossary_screens_are_neutral_and_escape_external_text():
    screen = presentacion.lista_resultados_busqueda(
        "Ana <script>",
        [],
        [],
        [{"nombre": "López & <Ana>"}],
    )
    assert "Ana &lt;script&gt;" in screen
    assert "López &amp; &lt;Ana&gt;" in screen
    assert "None" not in screen
    glossary = presentacion.pantalla_glosario()
    for term in (
        "Convalidación",
        "Enmienda a la totalidad",
        "Abstención",
        "No vota",
        "Voto telemático",
        "Expediente",
        "Decreto-ley",
        "Proyecto o proposición de ley",
        "Grupo parlamentario",
    ):
        assert term in glossary
    assert "resultado de ningún caso concreto" in glossary


def test_deputy_profile_paginates_ten_nominal_votes_without_comparison():
    deputy = {
        "nombre": "Nombre <oficial>",
        "grupo": "Grupo actual",
        "circunscripcion": "Madrid",
    }
    votes = [
        {
            "fecha": f"2026-10-{day:02d}",
            "sesion": 203,
            "numero_votacion": day,
            "referencia": "RDL 42/2026",
            "sentido": "si",
        }
        for day in range(1, 11)
    ]
    first = presentacion.ficha_diputado(
        deputy, votes, pagina=0,
        cobertura={"primera_fecha": "2026-09-09", "total": 13},
    )
    second = presentacion.ficha_diputado(
        deputy, votes, pagina=1,
        cobertura={"primera_fecha": "2026-09-09", "total": 13},
    )
    assert "&lt;oficial&gt;" in first
    assert "Votaciones con detalle: 13" in first
    assert "Página 1 de 2" in first
    assert "Página 2 de 2" in second
    assert "1. 01/10/26 · Votación · RDL 42/2026 — Sí" in first
    assert "10/10/26" not in first
    assert "10/10/26" in second
    assert all(
        phrase not in first + second
        for phrase in ("disciplina de voto", "coherencia", "comparado con")
    )


def test_no_detail_is_reported_once_and_groups_button_is_suppressed():
    vote = {**VOTE, "detalle_estado": "sin_detalle"}
    text = presentacion.ficha_votacion(vote)
    keyboard = teclados.ficha_votacion(vote)
    assert text.count("Detalle por grupos aún no disponible") == 1
    assert all(
        "v:grp:" not in button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data
    )
    assert any(
        button.callback_data == "v:meaning:15"
        for row in keyboard.inline_keyboard
        for button in row
    )


def test_missing_values_never_render_as_none():
    vote = {
        "titulo": "None",
        "referencia": "None",
        "tipo_votacion": "None",
        "resultado": "None",
        "fecha": "None",
        "sesion": None,
        "numero_votacion": None,
        "si": None,
        "no": None,
        "abstenciones": None,
        "no_votan": None,
        "detalle_estado": "sin_detalle",
    }
    law = {
        "titulo": "None",
        "referencia": "None",
        "categoria": "None",
        "fecha": "None",
        "boe_fecha": None,
    }
    screens = (
        presentacion.ficha_votacion(vote),
        presentacion.ficha_norma(law),
        presentacion.lista_votaciones([vote]),
        presentacion.lista_normas([law]),
    )
    assert all("None" not in text for text in screens)


def test_alerts_screen_is_escaped_and_within_telegram_limit():
    law = {
        "id": 9,
        "referencia": "<RDL 26/2026>",
        "categoria": "Decreto-ley",
        "titulo": "Ley <script>alert(1)</script>",
    }
    text = presentacion.pantalla_avisos(False, [law], 0, 1)
    assert "&lt;script&gt;" in text
    assert "<script>" not in text
    assert "None" not in text
    assert "identificador del chat" in text
    assert len(text) <= 4096


def test_group_order_names_and_table_width_are_stable():
    text = presentacion.vista_grupos(VOTE, GROUPS)
    table = text.split("<pre>", 1)[1].split("</pre>", 1)[0]
    assert table.index("GP") < table.index("GS")
    assert all(len(line) <= 32 for line in table.splitlines())
    assert len({len(line) for line in table.splitlines()}) == 1
    group_screen = presentacion.pantalla_grupo(VOTE, GROUP, DEPUTIES)
    assert "Grupo Parlamentario Popular (GP)" in group_screen
    assert "<b>Sí (2)</b>: Apellidos, Nombre · López, Ana" in group_screen
    assert "<b>No (1)</b>: Pérez, Luis" in group_screen


def test_diario_url_is_never_labelled_as_a_vote_pdf():
    vote = {
        **VOTE,
        "detalle_estado": "sin_detalle",
        "pdf_url": "https://www.congreso.es/public_oficiales/L15/diario.pdf",
    }
    keyboard = teclados.ficha_votacion(vote)
    labels = [
        button.text
        for row in keyboard.inline_keyboard
        for button in row
    ]
    assert "📄 Diario de Sesiones" in labels
    assert "📄 Detalle de la votación (PDF)" not in labels


def test_callbacks_encode_decode_within_telegram_limit():
    samples = (
        ("home", (), "m:home"),
        ("search", (), "m:search"),
        ("deputy_search", (), "m:deputies"),
        ("alerts", (), "m:alerts"),
        ("glossary", (), "m:glossary"),
        ("law_menu", (), "l:menu"),
        ("law_list", ("dec", 0), "l:list:dec:0"),
        ("law_item", (123,), "l:item:123"),
        ("law_full_title", (123,), "l:full:123"),
        ("law_votes", (123,), "l:votes:123"),
        ("vote_menu", (), "v:menu"),
        ("vote_item", (45,), "v:item:45"),
        ("vote_full_title", (45,), "v:full:45"),
        ("vote_meaning", (45,), "v:meaning:45"),
        ("vote_groups", (45,), "v:grp:45"),
        ("vote_date", ("20260909", 1), "v:date:20260909:1"),
        ("vote_group", (45, 3), "v:group:45:3"),
        ("vote_deputies", (45, 3, "s", 0), "v:dip:45:3:s:0"),
        ("deputy_item", (7,), "d:item:7"),
        ("deputy_votes", (7, 1), "d:votes:7:1"),
        ("deputy_filter", (7, "s", 2), "d:f:7:s:2"),
        ("deputy_vote", (45, 7, "s", 2), "v:dv:45:7:s:2"),
        ("deputy_vote_groups", (45, 7, "s", 2), "v:dg:45:7:s:2"),
        ("group_deputies", (45, 3, 7, "s", 2), "v:dl:45:3:7:s:2"),
        ("group_deputy", (7, 45, 3, "s", 2), "d:g:7:45:3:s:2"),
        ("norma_vote", (45, 123), "v:n:45:123"),
        ("date_months", (1,), "d:months:1"),
        ("calendar", ("202609",), "d:cal:202609"),
        ("calendar_day", ("20260909",), "d:day:20260909"),
        ("help", (), "i:help"),
        ("help_detail", (), "i:help:detail"),
        ("sources", (), "i:sources"),
        ("sources_detail", (), "i:sources:detail"),
        ("follow_add", (123,), "f:add:123"),
        ("follow_remove", (123,), "f:del:123"),
        ("follow_list", (2,), "f:list:2"),
        ("follow_toggle", (), "f:toggle"),
        ("follow_clear", (), "f:clear"),
        ("follow_clear_confirm", (), "f:clear:yes"),
    )
    for action, args, expected in samples:
        payload = callbacks.codificar_callback(action, *args)
        assert payload == expected
        assert len(payload.encode("utf-8")) <= 64
        decoded = callbacks.decodificar_callback(payload)
        assert decoded is not None
        assert decoded.action == action
        assert decoded.args == tuple(map(str, args))
    with pytest.raises(ValueError, match="64 bytes"):
        callbacks.codificar_callback("law_item", "9" * 70)
    with pytest.raises(ValueError, match="Mes"):
        callbacks.codificar_callback("calendar", "202613")
    assert callbacks.decodificar_callback("d:cal:202613") is None
    assert callbacks.decodificar_callback("l:item:not-an-id") is None
    assert callbacks.decodificar_callback("x" * 65) is None


def test_all_keyboard_callbacks_fit_telegram_limit():
    keyboards = (
        teclados.inicio(),
        teclados.menu_normas(),
        teclados.menu_votaciones(),
        teclados.lista_normas([LAW]),
        teclados.ficha_norma(LAW),
        teclados.lista_votaciones([VOTE], fecha="2026-10-02"),
        teclados.lista_votaciones([], volver="date_months", volver_args=(0,),
                                  volver_label="📅 Elegir otra fecha"),
        teclados.ficha_votacion(VOTE),
        teclados.resultados_busqueda([LAW], [VOTE], [{"id": 7, "nombre": "Diputado"}]),
        teclados.grupos(15, GROUPS),
        teclados.diputados_grupo(15, 0, ["s"], pagina=0, paginas=2),
        teclados.diputados_grupo(15, 0, ["s"], volver_a_grupos=True),
        teclados.meses_calendario([{"mes": "2026-10"}]),
        teclados.calendario("202610", [{"fecha": "2026-10-02"}]),
        teclados.detalle("home", "help_detail"),
        teclados.navegacion("law_item", 9),
        teclados.inicio_error(),
        teclados.avisos(False, [LAW], 0, 1),
        teclados.avisos(True, [], 0, 0, mostrar_lista=False),
        teclados.confirmar_borrar_datos(),
        teclados.normas_para_seguir([LAW]),
        teclados.aviso_votacion(12, 9, True),
        teclados.aviso_boe({**LAW, "boe_url": "https://www.boe.es/test"}),
    )
    for markup in keyboards:
        assert markup is not None
        for row in markup.inline_keyboard:
            for button in row:
                if button.callback_data:
                    assert len(button.callback_data.encode("utf-8")) <= 64
                    assert callbacks.decodificar_callback(button.callback_data)


def test_all_non_home_screens_have_back_and_home_and_calendar_only_shows_data():
    home = teclados.inicio()
    assert sum(len(row) for row in home.inline_keyboard) == 7
    assert all(len(row) <= 3 for row in home.inline_keyboard)
    assert "🙋 Diputados" in [
        button.text for row in home.inline_keyboard for button in row
    ]

    keyboards = (
        teclados.menu_normas(),
        teclados.menu_votaciones(),
        teclados.lista_normas([LAW]),
        teclados.ficha_norma(LAW),
        teclados.lista_votaciones([VOTE]),
        teclados.ficha_votacion(VOTE),
        teclados.con_glosario("sources"),
        teclados.grupos(15, GROUPS),
        teclados.diputados_grupo(15, 0, ["s"]),
        teclados.meses_calendario([{"mes": "2026-10"}]),
        teclados.calendario(
            "202610",
            [{"fecha": "2026-10-02"}, {"fecha": "2026-10-05"}],
        ),
        teclados.detalle("home", "sources_detail"),
        teclados.con_glosario("sources"),
        teclados.navegacion(),
    )
    for markup in keyboards:
        labels = [
            button.text
            for row in markup.inline_keyboard
            for button in row
        ]
        assert "◀ Volver" in labels
        assert "🏠 Inicio" in labels
    for markup in (
        teclados.detalle("home", "help_detail"),
        teclados.detalle("home", "sources_detail"),
        teclados.con_glosario("sources"),
    ):
        assert any(
            button.callback_data == "m:glossary"
            for row in markup.inline_keyboard
            for button in row
        )

    calendar = teclados.calendario(
        "202610",
        [{"fecha": "2026-10-02"}, {"fecha": "2026-10-05"}],
    )
    day_callbacks = [
        button.callback_data
        for row in calendar.inline_keyboard
        for button in row
        if button.callback_data and button.callback_data.startswith("d:day:")
    ]
    assert day_callbacks == ["d:day:20261002", "d:day:20261005"]
    group_keyboard = teclados.grupos(15, GROUPS * 2)
    group_rows = [row for row in group_keyboard.inline_keyboard if row and row[0].text not in {"◀ Volver"}]
    assert all(len(row) <= 3 for row in group_rows)


@pytest.mark.parametrize(
    ("name", "rendered"),
    [
        ("lista_normas.html", lambda: _screens()["lista_normas"]),
        ("ficha_votacion.html", lambda: _screens()["ficha_votacion"]),
        ("vista_grupos.html", lambda: _screens()["vista_grupos"]),
        ("pantalla_grupo.html", lambda: _screens()["pantalla_grupo"]),
        ("como_funciona.html", lambda: _screens()["como_funciona"]),
        ("glosario.html", lambda: _screens()["glosario"]),
        ("significado_votacion.html", lambda: _screens()["significado"]),
        ("ficha_diputado.html", lambda: _screens()["ficha_diputado"]),
        ("resultados_busqueda.html", lambda: _screens()["resultados_busqueda"]),
    ],
)
def test_golden_screens(name, rendered):
    expected = (ROOT / "golden" / name).read_text(encoding="utf-8").rstrip("\n")
    assert rendered() == expected
