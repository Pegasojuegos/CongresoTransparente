import pytest

from categorias import (
    categoria_norma,
    etiqueta_resultado,
    explicacion_tipo,
    tipo_votacion,
)
from referencias import extraer_referencia, normalizar_busqueda


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Real Decreto-ley 42/2026, de medidas urgentes", "RDL 42/2026"),
        ("real decreto–ley 42 / 2026", "RDL 42/2026"),
        ("Decreto-ley 42/2026", "RDL 42/2026"),
        ("Ley Orgánica 1/2026, de protección", "LO 1/2026"),
        ("LEY ORGANICA 1/2026", "LO 1/2026"),
        ("Ley 3/2026, que modifica la Ley 1/1979", "Ley 3/2026"),
        (
            "Ley 2/2026, que modifica el Real Decreto Legislativo 8/2015",
            "Ley 2/2026",
        ),
        (
            "Corrección de errores de la Ley 1/2026, de 8 de abril",
            "Ley 1/2026",
        ),
        (
            "Real Decreto Legislativo 2/2015, de aprobación del texto refundido",
            "RDLeg 2/2015",
        ),
        (
            "Resolución del Congreso sobre la convalidación del Real Decreto-ley 42/2026",
            "RDL 42/2026",
        ),
        ("Título sin referencia normativa", None),
        ("Modelo 2/2015, sin tipo normativo", None),
        (None, None),
    ],
)
def test_extraer_referencia_uses_first_reference(title, expected):
    assert extraer_referencia(title) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("42/2026", ["RDL 42/2026", "LO 42/2026", "Ley 42/2026", "RDLeg 42/2026"]),
        ("RDL 42/2026", ["RDL 42/2026"]),
        ("rdl42/2026", ["RDL 42/2026"]),
        ("R.D.L. 42 / 2026", ["RDL 42/2026"]),
        ("ley 3/2026", ["Ley 3/2026", "LO 3/2026"]),
        ("decreto-ley 42/2026", ["RDL 42/2026"]),
        ("Ley Orgánica 3 / 2026", ["LO 3/2026"]),
        ("LO 3/2026", ["LO 3/2026"]),
        ("RDLeg 2/2015", ["RDLeg 2/2015"]),
        ("Real Decreto Legislativo 2/2015", ["RDLeg 2/2015"]),
        ("texto sin referencia", []),
    ],
)
def test_normalizar_busqueda(query, expected):
    assert normalizar_busqueda(query) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (
            "PUNTO UNICO. Convalidación o derogación de Reales Decretos-leyes.",
            "Convalidación",
        ),
        (
            "IV. Convalidación o derogación de Reales Decretos-leyes. · "
            "Tramitación como Proyecto de Ley por el procedimiento de urgencia.",
            "Tramitar como proyecto de ley",
        ),
        ("VIII. Debates de totalidad de iniciativas legislativas.", "Enmienda a la totalidad"),
        ("III. Proposiciones no de Ley. · Votación separada por puntos.", "Proposición no de ley"),
        ("CONVALIDACIÓN O DEROGACIÓN DE REALES DECRETOS-LEYES", "Convalidación"),
    ],
)
def test_tipo_votacion(title, expected):
    assert tipo_votacion(title) == expected


@pytest.mark.parametrize(
    ("source_type", "expected"),
    [
        ("Leyes organicas", "Ley orgánica"),
        ("Leyes", "Ley"),
        ("Reales decretos", "Decreto-ley"),
        ("Tipo no observado", "Otros"),
        (None, "Otros"),
    ],
)
def test_categoria_norma(source_type, expected):
    assert categoria_norma(source_type) == expected


def test_etiqueta_resultado_and_explicacion_are_neutral():
    assert etiqueta_resultado("Convalidación", "Rechazada") == "Convalidación: Rechazada"
    assert etiqueta_resultado("Tramitar como proyecto de ley", "Aprobada") == (
        "Tramitar como proyecto de ley: Aprobada"
    )
    assert etiqueta_resultado("Votación", "Empate") == "Empate"
    assert etiqueta_resultado("Votación", None) == "Resultado no disponible"
    assert "artículo 86" in explicacion_tipo("Convalidación")
    assert "decide si" in explicacion_tipo("Tramitar como proyecto de ley")
    assert explicacion_tipo("Votación").startswith("La votación registra")
