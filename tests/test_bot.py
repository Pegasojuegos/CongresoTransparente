import html

import bot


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
    assert "⚠️ DATOS DE DEMOSTRACIÓN, no son reales" in law
    assert "&lt;b&gt;externo&lt;/b&gt;" in vote
    assert "Sí: 3" in vote and "No: 2" in vote and "Abstenciones: 1" in vote
    assert "⚠️ DATOS DE DEMOSTRACIÓN, no son reales" in vote
