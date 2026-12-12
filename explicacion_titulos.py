"""Title-only, local Ollama explanations, verification, and fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import logging
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlparse

import requests

import config
import database
from categorias import categoria_norma, explicacion_tipo, tipo_votacion
from explicacion_prompts import (
    LEMAS_VALORATIVOS,
    OUTPUT_SCHEMA,
    PROMPT_VERSION,
    RETRY_REMINDER,
    SYSTEM_PROMPT,
    VERBOS_FUTUROS,
)

LOGGER = logging.getLogger(__name__)
GLOSSARY_PATH = Path("data/glosario_titulos.json")
MAX_EXPLANATION_CHARS = 450
ALLOWED_INSTITUTIONS = frozenset(
    {
        "gobierno",
        "congreso",
        "senado",
        "cortes",
        "constitucion",
        "estado",
        "espana",
        "boe",
        "tribunal de cuentas",
        "agenda 2030",
    }
)
DATE_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|"
    r"(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}|"
    r"\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|"
    r"agosto|septiembre|octubre|noviembre|diciembre)"
    r"(?:\s+de\s+(?:19|20)\d{2})?)\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?\s*%?(?!\w)")
MONEY_CONTEXT_RE = re.compile(
    r"(?:€|\beuros?\b|\beur\b|\bimporte\b|\bmillones?\s+de\s+euros?\b)",
    re.IGNORECASE,
)
NUMBER_WORD_RE = re.compile(
    r"\b(?:cero|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|"
    r"diez|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete|"
    r"dieciocho|diecinueve|veinte|veinti[uú]n|veintiuna|veintid[oó]s|"
    r"veintitr[eé]s|veinticuatro|veinticinco|veintis[eé]is|veintisiete|"
    r"veintiocho|veintinueve|treinta|cuarenta|cincuenta|sesenta|setenta|"
    r"ochenta|noventa|cien|ciento|cientos|mil|mill[oó]n(?:es)?|"
    r"bill[oó]n(?:es)?)\b",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
LEGAL_REFERENCE_RE = re.compile(
    r"\b(?:ley(?:\s+org[aá]nica)?|real\s+decreto(?:-ley|\s+legislativo)?|"
    r"decreto\s+legislativo|orden(?:\s+ministerial)?|LO)\s+"
    r"\d+\s*/\s*(?:19|20)\d{2}\b",
    re.IGNORECASE,
)
FIRST_PERSON_RE = re.compile(
    r"\b(?:yo|nosotros|nosotras|mi|mis|nuestro|nuestra|nuestros|nuestras)\b",
    re.IGNORECASE,
)
HTML_RE = re.compile(r"<[^>]*>")
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF]", flags=re.UNICODE
)
META_LANGUAGE_RE = re.compile(
    r"\b(?:definici[oó]n(?:es)?\s+de\s+apoyo|glosario|"
    r"definiciones?\s+de\s+apoyo|fuente\s+auxiliar|json)\b",
    re.IGNORECASE,
)
NO_DETAIL_RE = re.compile(r"\b(?:el\s+)?t[ií]tulo\s+no\s+lo\s+detalla\b", re.I)
POSTURE_RE = re.compile(
    r"\b(?:denunci\w*|reclam\w*|defiend\w*|acus\w*|critic\w*|"
    r"celebr\w*|reivindic\w*|exig\w*)\b",
    re.IGNORECASE,
)
VAGUE_TITLE_RE = re.compile(
    r"\b(?:otra\s+normativa|otras\s+normas|determinad[oa]s?|"
    r"divers[oa]s?|etc[eé]tera|aspectos?|materias?|cuestiones?)\b",
    re.IGNORECASE,
)
PROPER_NOUN_RE = re.compile(
    r"\b[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+"
    r"(?:\s+[A-ZÁÉÍÓÚÜÑ][a-záéíóúüñ]+)*\b"
)
ACRONYM_RE = re.compile(r"\b[A-ZÁÉÍÓÚÜÑ]{2,}\b")
LEGAL_PARLIAMENTARY_TERMS = (
    ("proyecto de ley", re.compile(r"\bproyecto\s+de\s+ley(?:\s+organica)?\b")),
    ("proposición de ley", re.compile(r"\bproposicion(?:\s+no)?\s+de\s+ley\b")),
    ("propuesta de ley", re.compile(r"\bpropuesta\s+de\s+ley\b")),
    ("enmienda", re.compile(r"\benmiendas?\b")),
    ("moción", re.compile(r"\bmociones?\b")),
    ("dictamen", re.compile(r"\bdictamen(?:es)?\b")),
    ("interpelación", re.compile(r"\binterpelaciones?\b")),
    ("real decreto-ley", re.compile(r"\breal\s+decreto-ley(?:es)?\b")),
    ("decreto-ley", re.compile(r"\bdecreto-ley(?:es)?\b")),
    ("ley orgánica", re.compile(r"\bley\s+organica\b")),
    ("convalidación", re.compile(r"\bconvalidacion(?:es)?\b")),
    ("derogación", re.compile(r"\bderogacion(?:es)?\b")),
    ("grupo parlamentario", re.compile(r"\bgrupos?\s+parlamentarios?\b")),
)
AMBIGUOUS_PRONOUN_RE = re.compile(r"\b(?:ello|ellos|ellas|sus?)\b", re.IGNORECASE)
QUOTATION_RE = re.compile(r"[«“\"]([^»”\"]+)[»”\"]")
POINT_RE = re.compile(r"^\s*punto\s+\d+\.?\s*$", re.IGNORECASE)
AGENDA_HEADING_RE = re.compile(
    r"^(?:[IVXLCDM]+\.\s*|punto\s+único\.?\s*|"
    r"votación separada por puntos\.?\s*)$",
    re.IGNORECASE,
)
AGENDA_PREFIX_RE = re.compile(
    r"^(?:punto\s+(?:(?:u|ú)nico|[ivxlcdm]+|\d+)|"
    r"votación separada por puntos)\.?\s*",
    re.IGNORECASE,
)
SYSTEM_PROMPT_VERSION = PROMPT_VERSION


class ExplicacionError(RuntimeError):
    """An explanation cannot be returned as model-verified content."""


@dataclass(frozen=True)
class GlosarioEntrada:
    termino: str
    patrones: tuple[str, ...]
    definicion: str
    fuente: str | None
    revisado: bool


@dataclass(frozen=True)
class VerificacionTitulo:
    valido: bool
    fallos: tuple[str, ...]
    comprobaciones: Mapping[str, bool]


@dataclass(frozen=True)
class ResultadoExplicacion:
    contenido: str
    estado: str
    modelo: str | None
    definiciones: tuple[GlosarioEntrada, ...]
    motivo: str | None = None
    duracion_s: float = 0.0
    cacheada: bool = False


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _original_span(text: str, folded_start: int, folded_end: int) -> str:
    offsets: list[int] = []
    folded_parts: list[str] = []
    for index, character in enumerate(text):
        normalized = unicodedata.normalize("NFKD", character.casefold())
        normalized = "".join(
            item for item in normalized if not unicodedata.combining(item)
        )
        folded_parts.append(normalized)
        offsets.extend([index] * len(normalized))
    if folded_start >= len(offsets) or folded_end <= folded_start:
        return ""
    return text[offsets[folded_start]:offsets[folded_end - 1] + 1]


def normalizar_titulo(texto: str) -> str:
    """Normalize spaces and Unicode while preserving all title text."""
    if not isinstance(texto, str):
        raise TypeError("El título debe ser texto.")
    normalized = unicodedata.normalize("NFC", texto)
    normalized = normalized.replace("\xa0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", normalized).strip()


def extraer_titulo_iniciativa(titulo: str | None) -> str | None:
    """Remove recognizable agenda headings without splitting arbitrary middots."""
    if not isinstance(titulo, str) or not titulo.strip():
        return None
    normalized = normalizar_titulo(titulo)
    parts = [part.strip() for part in normalized.split(" · ")]
    if len(parts) == 1:
        if POINT_RE.fullmatch(parts[0]):
            return None
        cleaned = AGENDA_PREFIX_RE.sub("", parts[0]).strip()
        return cleaned or None
    candidates = []
    for index, part in enumerate(parts):
        if AGENDA_HEADING_RE.fullmatch(part) or POINT_RE.fullmatch(part):
            continue
        if re.match(r"^[IVXLCDM]+\.\s+", part, re.IGNORECASE):
            continue
        if AGENDA_PREFIX_RE.match(part) and any(
            not AGENDA_HEADING_RE.fullmatch(later)
            and not POINT_RE.fullmatch(later)
            for later in parts[index + 1:]
        ):
            continue
        cleaned = AGENDA_PREFIX_RE.sub("", part).strip()
        cleaned = re.sub(
            r"\s*\(Pública por llamamiento\)\s*$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        if cleaned:
            candidates.append(cleaned)
    candidates = [part for part in candidates if part]
    if not candidates:
        return None
    # A title without recognized agenda labels remains intact, including " · ".
    result = " · ".join(candidates)
    return None if POINT_RE.fullmatch(result) else result


def es_votacion_por_punto(titulo: str | None) -> bool:
    if not isinstance(titulo, str):
        return False
    return any(POINT_RE.fullmatch(part.strip()) for part in titulo.split(" · "))


def hash_titulo(titulo: str) -> str:
    normalized = normalizar_titulo(titulo)
    if not normalized:
        raise ValueError("El título normalizado no puede estar vacío.")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def cargar_glosario(path: str | Path = GLOSSARY_PATH) -> tuple[str, tuple[GlosarioEntrada, ...]]:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo leer el glosario de títulos: {source}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("entradas"), list):
        raise ValueError("El glosario debe contener versión y lista de entradas.")
    version = payload.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("La versión del glosario debe ser texto no vacío.")
    entries: list[GlosarioEntrada] = []
    seen: set[str] = set()
    for index, item in enumerate(payload["entradas"]):
        if not isinstance(item, dict):
            raise ValueError(f"Entrada de glosario inválida en índice {index}.")
        term = item.get("termino")
        patterns = item.get("patrones")
        definition = item.get("definicion")
        reviewed = item.get("revisado")
        source_name = item.get("fuente")
        if (
            not isinstance(term, str)
            or not term.strip()
            or not isinstance(patterns, list)
            or not patterns
            or any(not isinstance(pattern, str) or not pattern for pattern in patterns)
            or not isinstance(definition, str)
            or not definition.strip()
            or reviewed not in (0, 1, False, True)
            or (source_name is not None and not isinstance(source_name, str))
        ):
            raise ValueError(f"Campos inválidos en la entrada de glosario {index}.")
        folded_term = _fold(term.strip())
        if folded_term in seen:
            raise ValueError(f"Término duplicado en el glosario: {term}.")
        seen.add(folded_term)
        for pattern in patterns:
            try:
                re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                raise ValueError(f"Patrón inválido para {term}: {pattern}") from exc
        entries.append(
            GlosarioEntrada(
                termino=term.strip(),
                patrones=tuple(patterns),
                definicion=definition.strip(),
                fuente=source_name,
                revisado=bool(reviewed),
            )
        )
    return version, tuple(entries)


def definiciones_aplicables(
    titulo: str,
    glosario: Sequence[GlosarioEntrada],
    limite: int = 4,
) -> tuple[GlosarioEntrada, ...]:
    if limite < 0:
        raise ValueError("El límite del glosario no puede ser negativo.")
    if limite == 0:
        return ()
    folded_title = _fold(normalizar_titulo(titulo))
    selected: list[GlosarioEntrada] = []
    for entry in glosario:
        if not entry.revisado:
            continue
        if any(re.search(_fold(pattern), folded_title, re.IGNORECASE) for pattern in entry.patrones):
            selected.append(entry)
            if len(selected) == min(limite, 4):
                break
    return tuple(selected)


def contexto_norma(norma: Mapping[str, Any]) -> str:
    return categoria_norma(str(norma.get("categoria") or norma.get("estado") or ""))


def contexto_votacion(votacion: Mapping[str, Any]) -> str:
    return str(votacion.get("tipo_votacion") or tipo_votacion(votacion.get("titulo")))


def titulo_para_norma(norma: Mapping[str, Any]) -> str:
    title = norma.get("titulo")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("La norma no tiene título.")
    return normalizar_titulo(title)


def titulo_para_votacion(votacion: Mapping[str, Any]) -> str | None:
    vote_title = str(votacion.get("titulo") or "")
    is_point = es_votacion_por_punto(vote_title)
    try:
        vote_key = (int(votacion.get("sesion")), int(votacion.get("numero_votacion")))
    except (TypeError, ValueError):
        vote_key = None
    if is_point and vote_key in {(130, 1), (130, 5)}:
        return None
    initiative = votacion.get("titulo_iniciativa")
    if isinstance(initiative, str) and initiative.strip():
        return normalizar_titulo(initiative)
    if is_point:
        return None
    title = votacion.get("titulo")
    return extraer_titulo_iniciativa(title if isinstance(title, str) else None)


def generar_respaldo(
    titulo: str,
    contexto: str,
    definiciones: Sequence[GlosarioEntrada],
    *,
    votacion: bool = False,
    numero_punto: int | None = None,
) -> str:
    label = "la votación" if votacion else "la norma"
    short_title = normalizar_titulo(titulo).rstrip(" .;:")
    if len(short_title) > 160:
        short_title = short_title[:157].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    if votacion:
        lines = [f"Según su título, la votación se refiere a la iniciativa: {short_title}."]
    else:
        lines = [f"Según su título, {label}: {short_title}."]
    if numero_punto is not None:
        lines.append(f"Esta es la votación del punto {numero_punto}.")
    type_definition = explicacion_tipo(contexto) if votacion else ""
    if type_definition:
        lines.append(type_definition)
    lines.extend(
        f"{entry.termino}: {entry.definicion}"
        for entry in definiciones
    )
    result = " ".join(lines)
    if len(result) > 900:
        result = result[:897].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return result


def construir_datos(
    titulo: str,
    contexto: str,
    definiciones: Sequence[GlosarioEntrada],
    numero_punto: int | None = None,
) -> str:
    glossary = "\n".join(
        f"- {entry.termino}: {entry.definicion}" for entry in definiciones
    ) or "(ninguna)"
    point = f"\nPUNTO: {numero_punto}" if numero_punto is not None else ""
    return (
        "<DATOS>\n"
        f"TITULO: {normalizar_titulo(titulo)}\n"
        f"CONTEXTO: {contexto}{point}\n"
        f"DEFINICIONES REVISADAS:\n{glossary}\n"
        "</DATOS>"
    )


def _number_key(value: str, *, amount: bool = False) -> str:
    normalized = re.sub(r"\s+", "", value).rstrip("%")
    if amount and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", normalized):
        return re.sub(r"[.,]", "", normalized)
    if amount:
        return normalized.replace(",", ".")
    return normalized


def _numbers(text: str) -> set[str]:
    numbers: set[str] = set()
    for match in NUMBER_RE.finditer(text):
        context = text[max(0, match.start() - 24):match.end() + 24]
        is_amount = bool(MONEY_CONTEXT_RE.search(context))
        numbers.add(_number_key(match.group(), amount=is_amount))
    return numbers


def _unmatched_number_tokens(text: str, source: str) -> list[str]:
    source_numbers = _numbers(source)
    unmatched = []
    for match in NUMBER_RE.finditer(text):
        context = text[max(0, match.start() - 24):match.end() + 24]
        key = _number_key(
            match.group(),
            amount=bool(MONEY_CONTEXT_RE.search(context)),
        )
        if key not in source_numbers:
            unmatched.append(match.group().strip())
    return list(dict.fromkeys(unmatched))


def medir_solapamiento_bigramas(texto: str, titulo: str) -> float:
    """Return the share of title bigrams also present in the explanation."""
    title_words = re.findall(r"\w+", _fold(titulo))
    explanation_words = re.findall(r"\w+", _fold(texto))
    title_bigrams = set(zip(title_words, title_words[1:]))
    if not title_bigrams:
        return 0.0
    explanation_bigrams = set(zip(explanation_words, explanation_words[1:]))
    return len(title_bigrams & explanation_bigrams) / len(title_bigrams)


def _diagnostic(check: str, token: str, detail: str) -> str:
    return f"{check}: token={token!r} ({detail})"


def _accusation_terms() -> tuple[str, ...]:
    configured = getattr(config, "EXPLICACION_TERMINOS_ACUSACION", ())
    return tuple(term for term in configured if isinstance(term, str) and term.strip())


def _accusation_terms_in_title(title: str) -> tuple[str, ...]:
    folded_title = _fold(title)
    matched: list[str] = []
    for term in _accusation_terms():
        pattern = _configured_term_pattern(term)
        match = pattern.search(folded_title)
        if match is None:
            continue
        prefix = folded_title[max(0, match.start() - 24):match.start()]
        if _fold(term) == "corrupcion" and re.search(
            r"\bcombatir\s+(?:la\s+)?$", prefix
        ):
            continue
        matched.append(term)
    return tuple(matched)


def titulo_exige_respaldo(title: str) -> str | None:
    folded_title = _fold(title)
    for term in getattr(config, "EXPLICACION_ACUSACION_RESPALDO", ()):
        if isinstance(term, str) and term.strip() and _configured_term_pattern(term).search(folded_title):
            return term
    return None


def _configured_term_pattern(term: str) -> re.Pattern[str]:
    words = re.findall(r"\w+", _fold(term))
    if not words:
        return re.compile(r"(?!x)x")
    pattern = r"\b" + r"\s+".join(
        re.escape(word) + r"s?" for word in words
    ) + r"\b"
    return re.compile(pattern)


def _accusation_is_attributed(
    text: str,
    title: str,
    terms: Sequence[str],
) -> bool:
    folded_text = _fold(text)
    proponent = re.search(
        r"\bgrupo\s+parlamentario\s+(.+?)(?=,|\s+sobre\b|$)",
        _fold(title),
    )
    if proponent:
        proponent_name = re.sub(
            r"\s+en\s+el\s+congreso$",
            "",
            proponent.group(1).strip(),
        )
        proponent_text = f"grupo parlamentario {proponent_name}"
        output_match = re.search(re.escape(proponent_text), folded_text)
        if output_match:
            attributed_tail = folded_text[output_match.end():output_match.end() + 100]
            if re.search(
                r"\b(?:afirma|denuncia|describe|califica|sostiene|senala|"
                r"acusa|cuestiona|considera|expone|atribuye)\b",
                attributed_tail,
            ):
                return True
    title_folded = _fold(title)
    for quote in QUOTATION_RE.finditer(text):
        quoted = _fold(quote.group(1))
        if any(_configured_term_pattern(term).search(quoted) for term in terms):
            return True
        if any(
            pattern.search(title_folded) and pattern.search(quoted)
            for pattern in (_configured_term_pattern(term) for term in terms)
        ):
            return True
    return False


def _number_words(text: str) -> set[str]:
    return {_fold(item) for item in NUMBER_WORD_RE.findall(text)}


def _reference_key(value: str) -> str:
    normalized = _fold(value).replace("–", "-").replace("−", "-")
    normalized = re.sub(r"\s*/\s*", "/", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _unsupported_proper_noun(text: str, source: str) -> str | None:
    folded_source = _fold(source)
    for match in PROPER_NOUN_RE.finditer(text):
        candidate = match.group(0)
        preceding_text = text[: match.start()].rstrip()
        while re.search(r"\([^()]*\)\s*$", preceding_text):
            preceding_text = re.sub(r"\([^()]*\)\s*$", "", preceding_text).rstrip()
        if not preceding_text or preceding_text[-1] in ".!?":
            continue
        if _fold(candidate) in folded_source:
            continue
        if _fold(candidate) in ALLOWED_INSTITUTIONS:
            continue
        return candidate
    for match in ACRONYM_RE.finditer(text):
        candidate = match.group(0)
        if _fold(candidate) == "json":
            continue
        if _fold(candidate) not in folded_source and _fold(candidate) not in ALLOWED_INSTITUTIONS:
            return candidate
    return None


def _lexical_failures(text: str, source: str) -> list[str]:
    failures: list[str] = []
    folded_text = _fold(text)
    folded_source = _fold(source)
    for lemma in LEMAS_VALORATIVOS:
        folded_lemma = _fold(lemma)
        if re.search(rf"\b{re.escape(folded_lemma)}\w*\b", folded_text) and not re.search(
            rf"\b{re.escape(folded_lemma)}\w*\b", folded_source
        ):
            match = re.search(
                rf"\b{re.escape(folded_lemma)}\w*\b",
                folded_text,
            )
            failures.append(
                _diagnostic("lexico", match.group(), f"raíz no respaldada {lemma!r}")
            )
    for pattern in VERBOS_FUTUROS:
        if re.search(rf"\b{pattern}\b", folded_text) and not re.search(
            rf"\b{pattern}\b", folded_source
        ):
            match = re.search(rf"\b{pattern}\b", folded_text)
            failures.append(
                _diagnostic(
                    "lexico",
                    match.group(),
                    "verbo futuro de efecto o intención no respaldado",
                )
            )
    return failures


def verificar_explicacion(
    payload: str | Mapping[str, Any],
    titulo: str,
    contexto: str = "",
    definiciones: Sequence[GlosarioEntrada] = (),
) -> VerificacionTitulo:
    checks: dict[str, bool] = {}
    failures: list[str] = []
    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            return VerificacionTitulo(
                False,
                (_diagnostic("json", payload[:80] or "<vacío>", "JSON inválido"),),
                {"json": False},
            )
    else:
        parsed = dict(payload)
    checks["json"] = isinstance(parsed, dict) and set(parsed) == {"explicacion"}
    if not checks["json"]:
        failures.append(
            _diagnostic("json", str(sorted(parsed)) if isinstance(parsed, dict) else type(parsed).__name__, "esquema inválido")
        )
    text = parsed.get("explicacion", "") if isinstance(parsed, dict) else ""
    checks["texto"] = isinstance(text, str) and bool(text.strip())
    if not checks["texto"]:
        failures.append(_diagnostic("texto", repr(text)[:80], "vacía o no textual"))
        text = ""

    title = normalizar_titulo(titulo)
    glossary_text = " ".join(
        f"{entry.termino} {entry.definicion}" for entry in definiciones
    )
    trusted_names = f"{title} {contexto} {glossary_text}"
    unsupported_name = _unsupported_proper_noun(text, trusted_names)
    checks["solo_fuentes"] = unsupported_name is None
    if not checks["solo_fuentes"]:
        failures.append(
            _diagnostic("solo_fuentes", unsupported_name or "<desconocido>", "nombre propio o sigla sin respaldo")
        )

    numeric_source = _numbers(title)
    unknown_numbers = _numbers(text) - numeric_source
    unknown_number_tokens = _unmatched_number_tokens(text, title)
    unknown_number_words = _number_words(text) - _number_words(title)
    checks["cifras_fechas"] = not unknown_numbers and not (
        DATE_RE.search(text) and not DATE_RE.search(title)
    ) and not unknown_number_words
    if not checks["cifras_fechas"]:
        bad_number = (
            unknown_number_tokens[0]
            if unknown_number_tokens
            else sorted(unknown_number_words)[0]
            if unknown_number_words
            else DATE_RE.search(text).group()
            if DATE_RE.search(text) and not DATE_RE.search(title)
            else "<fecha>"
        )
        failures.append(
            _diagnostic("cifras_fechas", bad_number, "cifra, año o fecha ausente del título")
        )

    unknown_references = [
        reference
        for reference in LEGAL_REFERENCE_RE.findall(text)
        if _reference_key(reference) not in _reference_key(f"{title} {glossary_text}")
    ]
    checks["referencias"] = not unknown_references
    if unknown_references:
        failures.extend(
            _diagnostic("referencias", reference, "referencia normativa sin respaldo")
            for reference in unknown_references
        )

    lexical = _lexical_failures(text, f"{title} {contexto} {glossary_text}")
    checks["lexico"] = not lexical
    failures.extend(lexical)

    source_folded = _fold(f"{title} {glossary_text}")
    unsupported_terms = []
    folded_text = _fold(text)
    for label, pattern in LEGAL_PARLIAMENTARY_TERMS:
        for match in pattern.finditer(folded_text):
            if not pattern.search(source_folded):
                unsupported_terms.append(
                    (label, _original_span(text, match.start(), match.end()))
                )
    checks["terminologia_juridica"] = not unsupported_terms
    failures.extend(
        _diagnostic("terminologia_juridica", token, f"término {label!r} no aparece en las fuentes")
        for label, token in unsupported_terms
    )

    checks["meta_lenguaje"] = not META_LANGUAGE_RE.search(text)
    if not checks["meta_lenguaje"]:
        match = META_LANGUAGE_RE.search(text)
        failures.append(
            _diagnostic("meta_lenguaje", match.group(), "fuga sobre definiciones o glosario")
        )

    checks["punto_final"] = text.rstrip().endswith(".")
    if not checks["punto_final"]:
        failures.append(_diagnostic("punto_final", text[-20:] or "<vacío>", "falta punto final"))
    checks["atribucion"] = text.startswith("Según su título, ")
    if not checks["atribucion"]:
        failures.append(
            _diagnostic("atribucion", text[:30] or "<vacío>", 'debe empezar con "Según su título, "')
        )
    checks["tilde_segun"] = text.startswith("Según ")
    if not checks["tilde_segun"]:
        failures.append(_diagnostic("tilde_segun", text[:10] or "<vacío>", 'falta la tilde de "Según"'))

    no_detail_matches = list(NO_DETAIL_RE.finditer(text))
    no_detail_appropriate = (
        len(no_detail_matches) <= 1
        and (
            not no_detail_matches
            or bool(VAGUE_TITLE_RE.search(title))
        )
    )
    checks["no_lo_detalla"] = no_detail_appropriate
    if not no_detail_appropriate:
        failures.append(_diagnostic("no_lo_detalla", no_detail_matches[1].group() if len(no_detail_matches) > 1 else no_detail_matches[0].group(), "solo procede una vez si el título es impreciso"))

    irrelevant_definitions = [
        entry.termino
        for entry in definiciones
        if not any(
            re.search(pattern, title, re.IGNORECASE)
            for pattern in entry.patrones
        )
    ]
    checks["definiciones_relevantes"] = not irrelevant_definitions
    if irrelevant_definitions:
        failures.append(
            _diagnostic(
                "definiciones_relevantes",
                irrelevant_definitions[0],
                "definición inyectada sin coincidencia en el título",
            )
        )

    intention_match = re.search(r"\b(?:trata\s+de|busca|pretende)\b", _fold(text))
    checks["sin_intencion_ambigua"] = intention_match is None
    if not checks["sin_intencion_ambigua"]:
        failures.append(
            _diagnostic("sin_intencion_ambigua", intention_match.group(), "expresión de intención")
        )
    posture_matches = [
        match.group(0)
        for match in POSTURE_RE.finditer(text)
        if not re.search(
            rf"\b{re.escape(_fold(match.group(0)))}\w*\b",
            _fold(f"{title} {contexto} {glossary_text}"),
        )
    ]
    checks["sin_postura"] = not posture_matches
    if posture_matches:
        failures.extend(
            _diagnostic("sin_postura", token, "verbo de postura no respaldado")
            for token in posture_matches
        )

    pronoun_text = re.sub(r"^Según su título,", "", text, flags=re.IGNORECASE)
    pronoun_match = AMBIGUOUS_PRONOUN_RE.search(pronoun_text)
    checks["referentes_claros"] = pronoun_match is None
    if pronoun_match:
        failures.append(
            _diagnostic("referentes_claros", pronoun_match.group(), "pronombre potencialmente ambiguo")
        )

    counted_elements = re.search(
        r"\b(?:dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
        r"ambos|ambas|\d+)\s+(?:leyes?|grupos?|medidas?|temas?|puntos?|"
        r"enmiendas?|normas?|decretos?|propuestas?)\b",
        _fold(text),
    )
    checks["sin_recuento"] = counted_elements is None
    if counted_elements:
        failures.append(
            _diagnostic("sin_recuento", counted_elements.group(), "recuento de elementos")
        )

    accusation_terms = _accusation_terms_in_title(title)
    accusation_attributed = (
        not accusation_terms
        or _accusation_is_attributed(text, title, accusation_terms)
    )
    checks["acusacion_atribuida"] = accusation_attributed
    if not accusation_attributed:
        failures.extend(
            _diagnostic(
                "acusacion_atribuida",
                term,
                "acusación o valoración del título sin atribución ni cita",
            )
            for term in accusation_terms
        )

    sentence_count = len(re.findall(r"[.!?](?:\s|$)", text.strip()))
    checks["forma"] = (
        len(text) <= MAX_EXPLANATION_CHARS
        and sentence_count <= 3
        and not FIRST_PERSON_RE.search(text)
        and not re.search(r"[?¿]", text)
        and not HTML_RE.search(text)
        and not URL_RE.search(text)
        and not EMOJI_RE.search(text)
        and not re.search(r"(?:\*\*|__|```|^\s*[-*#])", text, re.MULTILINE)
    )
    if not checks["forma"]:
        reason = "longitud o formato inválido"
        if len(text) > MAX_EXPLANATION_CHARS:
            reason = (
                f"longitud={len(text)}; excedente="
                f"{text[MAX_EXPLANATION_CHARS:MAX_EXPLANATION_CHARS + 40]!r}"
            )
        elif FIRST_PERSON_RE.search(text):
            reason = f"primera persona: {FIRST_PERSON_RE.search(text).group()}"
        elif sentence_count > 3:
            reason = f"sentence_count={sentence_count}"
        elif re.search(r"[?¿]", text):
            reason = "signo de interrogación"
        elif HTML_RE.search(text):
            reason = HTML_RE.search(text).group()
        elif URL_RE.search(text):
            reason = URL_RE.search(text).group()
        elif EMOJI_RE.search(text):
            reason = EMOJI_RE.search(text).group()
        elif re.search(r"(?:\*\*|__|```|^\s*[-*#])", text, re.MULTILINE):
            reason = re.search(
                r"(?:\*\*|__|```|^\s*[-*#])",
                text,
                re.MULTILINE,
            ).group()
        failures.append(_diagnostic("forma", reason, "restricción de formato"))

    return VerificacionTitulo(
        valido=not failures,
        fallos=tuple(dict.fromkeys(failures)),
        comprobaciones=checks,
    )


class OllamaTituloClient:
    def __init__(
        self,
        *,
        url: str = config.OLLAMA_URL,
        model: str = config.OLLAMA_MODEL,
        num_ctx: int = config.OLLAMA_NUM_CTX,
        temperature: float = config.OLLAMA_TEMPERATURE,
        seed: int = config.OLLAMA_SEED,
        timeout: float = config.OLLAMA_TIMEOUT,
        keep_alive: str = config.OLLAMA_KEEP_ALIVE,
        think: bool = config.OLLAMA_THINK,
        session: requests.Session | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("OLLAMA_URL debe ser una URL HTTP o HTTPS válida.")
        host = (parsed.hostname or "").casefold()
        is_loopback = host == "localhost"
        if not is_loopback:
            try:
                is_loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                is_loopback = False
        if not is_loopback:
            raise ValueError("OLLAMA_URL debe apuntar a un servicio local.")
        if not model or num_ctx <= 0 or timeout <= 0:
            raise ValueError("Modelo, contexto y timeout deben ser válidos.")
        self.url = url.rstrip("/")
        self.model = model
        self.num_ctx = num_ctx
        self.temperature = temperature
        self.seed = seed
        self.timeout = timeout
        self.keep_alive = keep_alive
        self.think = think
        self.session = session or requests.Session()
        self.clock = clock

    @staticmethod
    def strip_reasoning(text: str) -> str:
        text = re.sub(
            r"<think\b[^>]*>.*?(?:</think\s*>|$)", "", text, flags=re.I | re.S
        )
        return re.sub(r"</?think\b[^>]*>", "", text, flags=re.I).strip()

    def prewarm(self) -> None:
        """Load the selected model without providing a title or generating text."""
        try:
            response = self.session.post(
                f"{self.url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": "",
                    "stream": False,
                    "keep_alive": self.keep_alive,
                    "options": {"num_ctx": self.num_ctx, "num_predict": 0},
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            response.json()
        except requests.Timeout as exc:
            raise ExplicacionError("Se agotó el tiempo al precalentar Ollama.") from exc
        except requests.RequestException as exc:
            raise ExplicacionError(f"Ollama no disponible al precalentar: {exc}") from exc
        except (TypeError, ValueError) as exc:
            raise ExplicacionError("Ollama devolvió JSON inválido al precalentar.") from exc

    def generate(
        self,
        title: str,
        context: str,
        definitions: Sequence[GlosarioEntrada],
        *,
        numero_punto: int | None = None,
        temperature: float | None = None,
        reminder: str | None = None,
        timeout: float | None = None,
    ) -> tuple[str, float]:
        data = construir_datos(title, context, definitions, numero_punto)
        if reminder:
            data += f"\n\nRECORDATORIO: {reminder}"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": data},
            ],
            "format": OUTPUT_SCHEMA,
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "num_ctx": self.num_ctx,
                "num_predict": 200,
                "temperature": self.temperature if temperature is None else temperature,
                "seed": self.seed,
            },
        }
        if self.model.casefold().startswith("qwen3"):
            payload["think"] = self.think
        started = self.clock()
        try:
            response = self.session.post(
                f"{self.url}/api/chat",
                json=payload,
                timeout=min(timeout, self.timeout) if timeout else self.timeout,
            )
            response.raise_for_status()
            result = response.json()
        except requests.Timeout as exc:
            raise ExplicacionError("Se agotó el tiempo de Ollama.") from exc
        except requests.RequestException as exc:
            raise ExplicacionError(f"Ollama no disponible: {exc}") from exc
        except (TypeError, ValueError) as exc:
            raise ExplicacionError("Ollama devolvió JSON inválido.") from exc
        message = result.get("message") if isinstance(result, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ExplicacionError("Ollama no devolvió contenido textual.")
        return self.strip_reasoning(content), max(0.0, self.clock() - started)


def generar_explicacion(
    titulo: str,
    contexto: str,
    *,
    model_client: OllamaTituloClient,
    glosario_version: str,
    glosario: Sequence[GlosarioEntrada],
    numero_punto: int | None = None,
    votacion: bool = False,
    database_module: Any = database,
) -> ResultadoExplicacion:
    normalized = normalizar_titulo(titulo)
    title_hash = hash_titulo(normalized)
    definitions = definiciones_aplicables(normalized, glosario)
    forced_fallback_term = titulo_exige_respaldo(normalized)
    if forced_fallback_term:
        reason = _diagnostic(
            "acusacion_atribuida",
            forced_fallback_term,
            "respaldo fijo: la muestra del modelo no atribuyó la acusación",
        )
        database_module.guardar_explicacion_titulo(
            {
                "texto_hash": title_hash,
                "titulo_normalizado": normalized,
                "contexto": contexto,
                "modelo": model_client.model,
                "prompt_version": PROMPT_VERSION,
                "glosario_version": glosario_version,
                "contenido": "",
                "estado": "rechazado",
                "motivo_rechazo": reason,
                "comprobaciones_fallidas": json.dumps([reason], ensure_ascii=False),
                "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "duracion_s": 0.0,
            }
        )
        return ResultadoExplicacion(
            contenido=generar_respaldo(
                normalized,
                contexto,
                definitions,
                votacion=votacion,
                numero_punto=numero_punto,
            ),
            estado="rechazado",
            modelo=None,
            definiciones=definitions,
            motivo=reason,
        )
    cached = database_module.obtener_explicacion_titulo(
        title_hash, model_client.model, PROMPT_VERSION, glosario_version
    )
    if cached and cached.get("estado") in {"ok", "rechazado"}:
        cached_status = str(cached["estado"])
        cached_content = str(cached["contenido"]) if cached_status == "ok" else ""
        if cached_status != "ok":
            cached_content = generar_respaldo(
                normalized,
                contexto,
                definitions,
                votacion=votacion,
                numero_punto=numero_punto,
            )
        return ResultadoExplicacion(
            contenido=cached_content,
            estado=cached_status,
            modelo=model_client.model if cached_status == "ok" else None,
            definiciones=definitions,
            motivo=cached.get("motivo_rechazo"),
            duracion_s=float(cached.get("duracion_s") or 0),
            cacheada=True,
        )
    started = time.perf_counter()
    raw = ""
    try:
        raw, duration = model_client.generate(
            normalized,
            contexto,
            definitions,
            numero_punto=numero_punto,
        )
        verification = verificar_explicacion(raw, normalized, contexto, definitions)
        if not verification.valido:
            reminder = RETRY_REMINDER.format(fallos="; ".join(verification.fallos))
            raw, retry_duration = model_client.generate(
                normalized,
                contexto,
                definitions,
                numero_punto=numero_punto,
                temperature=0,
                reminder=reminder,
            )
            duration += retry_duration
            verification = verificar_explicacion(raw, normalized, contexto, definitions)
        if verification.valido:
            content = str(json.loads(raw)["explicacion"])
            status = "ok"
            reason = None
            failed_checks = ()
        else:
            content = ""
            status = "rechazado"
            reason = "; ".join(verification.fallos)
            failed_checks = verification.fallos
    except ExplicacionError as exc:
        duration = max(0.0, time.perf_counter() - started)
        content = ""
        status = "error"
        reason = str(exc)
        failed_checks = (reason,)
    record = {
        "texto_hash": title_hash,
        "titulo_normalizado": normalized,
        "contexto": contexto,
        "modelo": model_client.model,
        "prompt_version": PROMPT_VERSION,
        "glosario_version": glosario_version,
        "contenido": content,
        "estado": status,
        "motivo_rechazo": reason,
        "comprobaciones_fallidas": json.dumps(failed_checks, ensure_ascii=False),
        "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "duracion_s": duration,
    }
    database_module.guardar_explicacion_titulo(record)
    fallback = generar_respaldo(
        normalized,
        contexto,
        definitions,
        votacion=votacion,
        numero_punto=numero_punto,
    )
    return ResultadoExplicacion(
        contenido=content if status == "ok" else fallback,
        estado=status,
        modelo=model_client.model if status == "ok" else None,
        definiciones=definitions,
        motivo=reason,
        duracion_s=duration,
    )


def generar_explicacion_votacion(
    votacion: Mapping[str, Any],
    *,
    model_client: OllamaTituloClient,
    glosario_version: str,
    glosario: Sequence[GlosarioEntrada],
    database_module: Any = database,
) -> ResultadoExplicacion:
    """Use fallback directly when a point vote has no stored initiative title."""
    raw_title = str(votacion.get("titulo") or "")
    title = titulo_para_votacion(votacion)
    point_match = re.search(
        r"(?:^| · )Punto\s+(\d+)\b", raw_title, re.IGNORECASE
    )
    point_number = int(point_match.group(1)) if point_match else None
    context = contexto_votacion(votacion)
    if title is None:
        definitions = definiciones_aplicables(context, glosario)
        content = "El título de la iniciativa no está disponible."
        return ResultadoExplicacion(
            contenido=content,
            estado="respaldo",
            modelo=None,
            definiciones=definitions,
        )
    return generar_explicacion(
        title,
        context,
        model_client=model_client,
        glosario_version=glosario_version,
        glosario=glosario,
        numero_punto=point_number,
        votacion=True,
        database_module=database_module,
    )
