"""Configuration and neutral labels for legal and voting categories."""

import re
import unicodedata

TIPOS_VOTACION: tuple[tuple[str, str], ...] = (
    ("tramitacion como proyecto de ley", "Tramitar como proyecto de ley"),
    ("convalidacion o derogacion de reales decretos-leyes", "Convalidación"),
    ("debates de totalidad", "Enmienda a la totalidad"),
    ("dictamen", "Dictamen"),
    ("mociones consecuencia de interpelaciones urgentes", "Moción"),
    ("mocion", "Moción"),
    ("proposiciones no de ley", "Proposición no de ley"),
    ("proposicion no de ley", "Proposición no de ley"),
    ("declaracion", "Declaración"),
)

CATEGORIAS_NORMA: tuple[tuple[str, str], ...] = (
    ("leyes organicas", "Ley orgánica"),
    ("leyes", "Ley"),
    ("reales decretos", "Decreto-ley"),
)

_RESULTADOS = {
    "aprobada": "Aprobada",
    "rechazada": "Rechazada",
    "empate": "Empate",
}


def _normalizar(texto: str) -> str:
    folded = "".join(
        character
        for character in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(character)
    ).casefold()
    folded = re.sub(r"[\u2010-\u2015\u2212]", "-", folded)
    return re.sub(r"\s+", " ", folded).strip()


def tipo_votacion(titulo: str | None) -> str:
    """Classify a vote by the hierarchy-heading segments in its title."""
    if not isinstance(titulo, str):
        return "Votación"
    headings = [_normalizar(part) for part in titulo.split(" · ")]
    for phrase, label in TIPOS_VOTACION:
        if any(phrase in heading for heading in headings):
            return label
    return "Votación"


def categoria_norma(tipo_fuente: str | None) -> str:
    """Map the observed source type to a normalized law category."""
    if not isinstance(tipo_fuente, str):
        return "Otros"
    normalized = _normalizar(tipo_fuente)
    for source_type, category in CATEGORIAS_NORMA:
        if normalized == source_type:
            return category
    return "Otros"


def etiqueta_resultado(tipo: str | None, resultado: str | None) -> str:
    """Prefix outcomes whose meaning depends on the type of vote."""
    normalized_result = (
        _RESULTADOS.get(_normalizar(resultado), resultado.strip())
        if isinstance(resultado, str) and resultado.strip()
        else "Resultado no disponible"
    )
    if tipo in {"Convalidación", "Tramitar como proyecto de ley"}:
        return f"{tipo}: {normalized_result}"
    return normalized_result


def explicacion_tipo(tipo: str | None) -> str:
    """Return a short, neutral explanation of a voting type."""
    if tipo == "Convalidación":
        return (
            "El Congreso se pronuncia sobre la convalidación o derogación "
            "de un real decreto-ley dentro del plazo previsto en el artículo 86 "
            "de la Constitución."
        )
    if tipo == "Tramitar como proyecto de ley":
        return (
            "La votación decide si el real decreto-ley continúa su tramitación "
            "como proyecto de ley por el procedimiento de urgencia."
        )
    if tipo == "Enmienda a la totalidad":
        return (
            "La votación trata una enmienda a la totalidad, que propone la "
            "devolución o un texto alternativo a la iniciativa."
        )
    return "La votación registra la decisión adoptada sobre el asunto indicado."
