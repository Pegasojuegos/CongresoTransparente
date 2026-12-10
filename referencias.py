"""Extraction and search normalization for Spanish legal references."""

import re
import unicodedata

_SEPARATOR = r"[\s\u00a0]*[-\u2010-\u2015\u2212][\s\u00a0]*"
_NUMBER = r"(?P<number>\d+)\s*/\s*(?P<year>\d{4})"
_PATTERN = re.compile(
    rf"""
    (?<!\w)(?P<kind>
        real\s+decreto{_SEPARATOR}ley
        | real\s+decreto\s+legislativo
        | ley\s+org[aá]nica
        | decreto{_SEPARATOR}ley
        | r\.?\s*d\.?\s*l\.?
        | rdleg
        | lo
        | ley
    )
    (?!\w)
    \s*{_NUMBER}
    """,
    re.IGNORECASE | re.VERBOSE,
)
_SEARCH_PATTERN = re.compile(
    rf"""
    ^\s*
    (?P<kind>
        real\s+decreto\s+legislativo
        | real\s+decreto{_SEPARATOR}ley
        | ley\s+org[aá]nica
        | decreto{_SEPARATOR}ley
        | r\.?\s*d\.?\s*l\.?
        | rdleg
        | lo
        | ley
    )?
    \s*{_NUMBER}\s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)
_KIND_PREFIXES = {
    "real decreto-ley": "RDL",
    "decreto-ley": "RDL",
    "rdl": "RDL",
    "real decreto legislativo": "RDLeg",
    "rdleg": "RDLeg",
    "ley organica": "LO",
    "lo": "LO",
    "ley": "Ley",
}


def _sin_acentos(texto: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(character)
    )


def _abreviatura(tipo: str) -> str:
    normalized = re.sub(r"\s+", " ", _sin_acentos(tipo).casefold()).strip()
    normalized = re.sub(r"[\u2010-\u2015\u2212]", "-", normalized)
    return _KIND_PREFIXES.get(normalized, "Ley")


def extraer_referencia(titulo: str | None) -> str | None:
    """Return the first legal reference in a title in normalized short form."""
    if not isinstance(titulo, str):
        return None
    match = _PATTERN.search(titulo)
    if match is None:
        return None
    return f"{_abreviatura(match.group('kind'))} {match.group('number')}/{match.group('year')}"


def normalizar_busqueda(texto: str | None) -> list[str]:
    """Return normalized reference candidates from a reference-like query."""
    if not isinstance(texto, str):
        return []
    match = _SEARCH_PATTERN.fullmatch(texto)
    if match is None:
        return []

    number = match.group("number")
    year = match.group("year")
    kind = match.group("kind")
    if kind is None:
        prefixes = ("RDL", "LO", "Ley", "RDLeg")
    else:
        normalized = re.sub(r"\s+", " ", _sin_acentos(kind).casefold()).strip()
        normalized = re.sub(r"[\u2010-\u2015\u2212]", "-", normalized)
        normalized = normalized.replace(".", "")
        if normalized == "ley":
            prefixes = ("Ley", "LO")
        else:
            prefixes = (_KIND_PREFIXES[normalized],)
    return [f"{prefix} {number}/{year}" for prefix in prefixes]
