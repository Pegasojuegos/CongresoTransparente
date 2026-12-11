"""Local, verifiable BOE explanations generated with Ollama."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import logging
import re
import time
import unicodedata
from typing import Any, Callable, Mapping

import requests

import config
import database
from boe_textos import BOEClient, DocumentoBOE
from resumen_prompts import (
    OUTPUT_SCHEMA,
    PALABRAS_VALORATIVAS,
    PROMPT_VERSION,
    RETRY_REMINDER,
    SYSTEM_PROMPT,
)

LOGGER = logging.getLogger(__name__)
CHARS_PER_TOKEN = 1 / 0.261
PROMPT_OVERHEAD_TOKENS = 900
OUTPUT_TOKENS_RESERVE = 450
MODEL_REQUEST_BASE_SECONDS = 15.0
FALLBACK_PROMPT_TOKENS_PER_SECOND = 130.0
FALLBACK_GENERATION_TOKENS_PER_SECOND = 3.0
DATE_PATTERNS = (
    re.compile(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b"),
    re.compile(r"\b(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\b"),
    re.compile(
        r"\b\d{1,2}\s+de\s+"
        r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|"
        r"octubre|noviembre|diciembre)(?:\s+de\s+(?:19|20)\d{2})?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|"
        r"octubre|noviembre|diciembre)\s+de\s+(?:19|20)\d{2}\b",
        re.IGNORECASE,
    ),
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
WRITTEN_YEAR_RE = re.compile(
    r"\b(?:mil novecientos|dos mil)\s+"
    r"(?:uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
    r"once|doce|trece|catorce|quince|dieciséis|diecisiete|dieciocho|"
    r"diecinueve|veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|"
    r"ochenta|noventa|cien|ciento|mil)\b",
    re.IGNORECASE,
)
VIGENCIA_RE = re.compile(
    r"\b(?:entrada\s+en\s+vigor|entra(?:rá|ra)?\s+en\s+vigor|vigencia)\b",
    re.IGNORECASE,
)
FIRST_PERSON_RE = re.compile(
    r"\b(?:yo|nosotros|nosotras|mi|mis|nuestro|nuestra|nuestros|nuestras)\b",
    re.IGNORECASE,
)
HTML_RE = re.compile(r"<[^>]*>")
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF]", flags=re.UNICODE
)
LEGAL_REFERENCE_RE = re.compile(
    r"\b(?:ley(?:\s+org[aá]nica)?|real\s+decreto(?:-ley|\s+legislativo)?|"
    r"decreto\s+legislativo|orden(?:\s+ministerial)?|LO)\s+\d+\s*/\s*"
    r"(?:19|20)\d{2}\b",
    re.IGNORECASE,
)
SPANISH_MARKERS = frozenset(
    "a al del de el la las los un una unos unas y en para por que se con "
    "sobre según norma establece regula modifica deroga medidas".split()
)
ENGLISH_MARKERS = frozenset(
    "a an and are as amends according by for from in is law of on or the this "
    "these those to with workers establishes regulates repeals it its their "
    "rights changes applies apply sets out rules services accessibility must "
    "should has have can will provides".split()
)


class ResumenError(RuntimeError):
    """A requested summary cannot be safely generated."""


class GeneracionDiferida(ResumenError):
    """The request must be handled by the low-priority batch queue."""


@dataclass(frozen=True)
class ResultadoOllama:
    contenido: str
    modelo: str
    num_ctx: int
    duracion_s: float
    prompt_eval_count: int
    prompt_eval_duration_s: float
    prompt_eval_tps: float
    eval_count: int
    eval_duration_s: float
    eval_tps: float


@dataclass(frozen=True)
class Verificacion:
    contenido: dict[str, Any]
    valido: bool
    fallos: tuple[str, ...]
    partes_validas: int
    caracteres: int


class OllamaClient:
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
        if not url.startswith(("http://", "https://")):
            raise ValueError("OLLAMA_URL debe ser una URL HTTP o HTTPS.")
        if not model:
            raise ValueError("OLLAMA_MODEL no puede estar vacío.")
        if num_ctx <= 0 or timeout <= 0:
            raise ValueError("num_ctx y timeout deben ser mayores que cero.")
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
        text = re.sub(r"<think\b[^>]*>.*?(?:</think\s*>|$)", "", text, flags=re.I | re.S)
        text = re.sub(r"</?think\b[^>]*>", "", text, flags=re.I)
        return text.strip()

    def generate(
        self,
        text: str,
        *,
        system_prompt: str = SYSTEM_PROMPT,
        temperature: float | None = None,
        num_predict: int = 300,
        output_format: Mapping[str, Any] | None = OUTPUT_SCHEMA,
        timeout: float | None = None,
    ) -> ResultadoOllama:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"<TEXTO_OFICIAL>\n{text}\n</TEXTO_OFICIAL>",
                },
            ],
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "num_ctx": self.num_ctx,
                "temperature": (
                    self.temperature if temperature is None else temperature
                ),
                "seed": self.seed,
                "num_predict": num_predict,
            },
        }
        if output_format is not None:
            payload["format"] = dict(output_format)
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
        except requests.RequestException as exc:
            raise ResumenError(f"Ollama no disponible: {exc}") from exc
        except (TypeError, ValueError) as exc:
            raise ResumenError("Ollama devolvió una respuesta JSON no válida.") from exc
        if not isinstance(result, dict):
            raise ResumenError("Ollama devolvió una respuesta JSON no válida.")
        message = result.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise ResumenError("Ollama no devolvió el contenido de la explicación.")
        content = self.strip_reasoning(message["content"])
        elapsed = max(0.0, self.clock() - started)

        def seconds(name: str) -> float:
            try:
                return max(0.0, float(result.get(name, 0) or 0) / 1e9)
            except (TypeError, ValueError):
                return 0.0

        def count(name: str) -> int:
            try:
                return max(0, int(result.get(name, 0) or 0))
            except (TypeError, ValueError):
                return 0

        prompt_duration = seconds("prompt_eval_duration")
        eval_duration = seconds("eval_duration")
        prompt_count = count("prompt_eval_count")
        eval_count = count("eval_count")
        return ResultadoOllama(
            contenido=content,
            modelo=self.model,
            num_ctx=self.num_ctx,
            duracion_s=elapsed,
            prompt_eval_count=prompt_count,
            prompt_eval_duration_s=prompt_duration,
            prompt_eval_tps=(
                prompt_count / prompt_duration if prompt_duration > 0 else 0.0
            ),
            eval_count=eval_count,
            eval_duration_s=eval_duration,
            eval_tps=eval_count / eval_duration if eval_duration > 0 else 0.0,
        )


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _digits(text: str) -> set[str]:
    result: set[str] = set()
    for token in re.findall(r"\d[\d.,]*", text):
        normalized = token.strip(".,").replace(".", "").replace(",", ".")
        if normalized:
            result.add(normalized)
    return result


def _contains_emoji(text: str) -> bool:
    return bool(EMOJI_RE.search(text))


def _is_english_like(text: str) -> bool:
    words = set(re.findall(r"\b\w+\b", _fold(text)))
    spanish_count = len(words & SPANISH_MARKERS)
    english_count = len(words & ENGLISH_MARKERS)
    return english_count >= 2 and english_count > spanish_count


def _normalize_reference(text: str) -> str:
    normalized = _fold(text).replace("–", "-").replace("−", "-")
    normalized = re.sub(r"\s*/\s*", "/", normalized)
    normalized = re.sub(r"\s*-\s*", "-", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


def _contains_date_or_year(text: str) -> bool:
    return bool(
        YEAR_RE.search(text)
        or WRITTEN_YEAR_RE.search(text)
        or any(pattern.search(text) for pattern in DATE_PATTERNS)
    )


def _candidate_failures(text: str, source: str) -> list[str]:
    failures: list[str] = []
    if not text.strip():
        return ["texto vacío"]
    if len(text) > 700:
        failures.append("supera el límite de 700 caracteres")
    if _is_english_like(text):
        failures.append("no está redactado en español")
    if _contains_date_or_year(text):
        failures.append("incluye una fecha o un año")
    if VIGENCIA_RE.search(text):
        failures.append("incluye una expresión de entrada en vigor o vigencia")
    if FIRST_PERSON_RE.search(text):
        failures.append("incluye primera persona")
    if "?" in text or "¿" in text:
        failures.append("incluye una pregunta")
    if HTML_RE.search(text):
        failures.append("incluye HTML")
    if any(mark in text for mark in ("**", "__", "```", "#", "•")):
        failures.append("incluye Markdown o formato")
    if _contains_emoji(text):
        failures.append("incluye un emoji")
    if "none" in text.casefold():
        failures.append("incluye el valor None")

    source_digits = _digits(source)
    unknown_digits = _digits(text) - source_digits
    if unknown_digits:
        failures.append("incluye cifras que no aparecen en el texto fuente")

    normalized_source = _normalize_reference(source)
    for reference in LEGAL_REFERENCE_RE.findall(text):
        if _normalize_reference(reference) not in normalized_source:
            failures.append(f"referencia normativa sin respaldo: {reference}")

    source_folded = _fold(source)
    for word in PALABRAS_VALORATIVAS:
        if re.search(rf"\b{re.escape(_fold(word))}\b", _fold(text)) and not re.search(
            rf"\b{re.escape(_fold(word))}\b", source_folded
        ):
            failures.append(f"léxico valorativo sin respaldo: {word}")
    return failures


def verificar_resumen(payload: str | Mapping[str, Any], source: str) -> Verificacion:
    fatal_failures: list[str] = []
    candidate_failures: list[str] = []
    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            return Verificacion({}, False, ("JSON inválido",), 0, 0)
    else:
        parsed = dict(payload)
    if not isinstance(parsed, dict):
        return Verificacion({}, False, ("la salida no es un objeto JSON",), 0, 0)
    if set(parsed) != {"de_que_trata", "medidas"}:
        fatal_failures.append("el esquema debe contener solo de_que_trata y medidas")

    description = parsed.get("de_que_trata")
    measures = parsed.get("medidas")
    if not isinstance(description, str):
        fatal_failures.append("de_que_trata debe ser texto")
        description = ""
    if not isinstance(measures, list) or len(measures) > 4:
        fatal_failures.append("medidas debe ser una lista de hasta cuatro textos")
        measures = []
    if any(not isinstance(item, str) for item in measures):
        fatal_failures.append("todas las medidas deben ser texto")
        measures = [item for item in measures if isinstance(item, str)]

    # Dates in any model output are disallowed, even if they match the source.
    all_text = " ".join(
        [description, *(item for item in measures)]
        + [
            item
            for key, value in parsed.items()
            if key not in {"de_que_trata", "medidas"}
            for item in (value if isinstance(value, list) else [value])
            if isinstance(item, str)
        ]
    )
    if _contains_date_or_year(all_text):
        fatal_failures.append(
            "la salida contiene una fecha o año, prohibidos en el texto generado"
        )
    if VIGENCIA_RE.search(all_text):
        fatal_failures.append(
            "la salida contiene expresiones de entrada en vigor o vigencia"
        )

    valid_description = ""
    description_failures = _candidate_failures(description, source)
    if description and not description_failures:
        valid_description = description.strip()
    elif description_failures:
        candidate_failures.extend(
            f"de_que_trata: {failure}" for failure in description_failures
        )

    valid_measures: list[str] = []
    for index, measure in enumerate(measures, start=1):
        item_failures = _candidate_failures(measure, source)
        if item_failures:
            candidate_failures.extend(
                f"medidas[{index}]: {failure}" for failure in item_failures
            )
        elif (
            len(valid_description)
            + sum(map(len, valid_measures))
            + len(measure.strip())
            <= 700
        ):
            valid_measures.append(measure.strip())
        else:
            candidate_failures.append(
                f"medidas[{index}]: el conjunto válido supera 700 caracteres"
            )
    valid_count = int(bool(valid_description)) + len(valid_measures)
    content = {
        "de_que_trata": valid_description,
        "medidas": valid_measures[:4],
    }
    characters = len(valid_description) + sum(map(len, valid_measures[:4]))
    if valid_count < 2:
        fatal_failures.append("quedan menos de dos partes válidas")
    failures = candidate_failures + fatal_failures
    return Verificacion(
        contenido=content,
        valido=valid_count >= 2 and not fatal_failures,
        fallos=tuple(dict.fromkeys(failures)),
        partes_validas=valid_count,
        caracteres=characters,
    )


def texto_preambulo_indice(document: DocumentoBOE) -> str:
    parts: list[str] = []
    if document.preambulo:
        parts.append(document.preambulo)
    if document.indice:
        parts.append("Índice de artículos y disposiciones:\n" + "\n".join(document.indice))
    for heading, body in document.articulos:
        if re.match(r"^artículo\b", heading, re.IGNORECASE) and re.search(
            r"\bobjeto\b", f"{heading} {body}", re.IGNORECASE
        ):
            parts.append(body)
        if re.match(r"^disposición final\b", heading, re.IGNORECASE) and re.search(
            r"entrada en vigor", f"{heading} {body}", re.IGNORECASE
        ):
            parts.append(body)
    return "\n\n".join(part for part in parts if part).strip()


def estimar_tokens(text: str) -> int:
    return int(len(text) * 0.261) + PROMPT_OVERHEAD_TOKENS


def seleccionar_base(
    document: DocumentoBOE, num_ctx: int
) -> tuple[str, str, int]:
    budget = max(
        1,
        int(num_ctx * 0.88) - OUTPUT_TOKENS_RESERVE - PROMPT_OVERHEAD_TOKENS,
    )
    full_tokens = int(len(document.texto) * 0.261)
    if full_tokens <= budget:
        return "completo", document.texto, full_tokens + PROMPT_OVERHEAD_TOKENS
    selected = texto_preambulo_indice(document)
    selected_tokens = int(len(selected) * 0.261)
    if selected and selected_tokens <= budget:
        return (
            "preambulo_indice",
            selected,
            selected_tokens + PROMPT_OVERHEAD_TOKENS,
        )
    return "por_bloques", document.texto, full_tokens + PROMPT_OVERHEAD_TOKENS


def estimar_duracion_segundos(
    prompt_tokens: int,
    *,
    prompt_tps: float = FALLBACK_PROMPT_TOKENS_PER_SECOND,
    generation_tps: float = FALLBACK_GENERATION_TOKENS_PER_SECOND,
    output_tokens: int = 200,
) -> float:
    if prompt_tokens < 0:
        raise ValueError("prompt_tokens no puede ser negativo.")
    return (
        MODEL_REQUEST_BASE_SECONDS
        + prompt_tokens / max(1.0, prompt_tps)
        + output_tokens / max(0.1, generation_tps)
    )


def dividir_en_bloques(text: str, num_ctx: int, max_blocks: int = 5) -> list[str]:
    max_chars = max(1000, int((num_ctx - 2500) / 0.261))
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    blocks: list[str] = []
    current: list[str] = []
    length = 0
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            fragments = [
                paragraph[index : index + max_chars]
                for index in range(0, len(paragraph), max_chars)
            ]
        else:
            fragments = [paragraph]
        for fragment in fragments:
            if current and length + len(fragment) + 2 > max_chars:
                blocks.append("\n\n".join(current))
                current, length = [], 0
            current.append(fragment)
            length += len(fragment) + 2
    if current:
        blocks.append("\n\n".join(current))
    if len(blocks) > max_blocks:
        raise ResumenError(
            f"El texto requiere {len(blocks)} bloques; el máximo es {max_blocks}."
        )
    return blocks


def _result_json(verification: Verificacion) -> str:
    return json.dumps(
        verification.contenido,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _normalise_map_output(raw: str) -> str:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ResumenError("Ollama devolvió JSON inválido al resumir un bloque.") from exc
    if not isinstance(parsed, dict):
        raise ResumenError("Ollama no devolvió un objeto al resumir un bloque.")
    description = parsed.get("de_que_trata", "")
    measures = parsed.get("medidas", [])
    if not isinstance(description, str) or not isinstance(measures, list):
        raise ResumenError("La estructura JSON de un bloque no es válida.")
    texts = [description, *(item for item in measures if isinstance(item, str))]
    compact = " ".join(item.strip() for item in texts if item.strip())
    if not compact:
        raise ResumenError("Ollama no produjo contenido útil para un bloque.")
    return compact


def _aggregate_metrics(results: list[ResultadoOllama]) -> dict[str, Any]:
    return {
        "prompt_eval_count": sum(item.prompt_eval_count for item in results),
        "prompt_eval_duration_s": sum(item.prompt_eval_duration_s for item in results),
        "prompt_eval_tps": (
            sum(item.prompt_eval_count for item in results)
            / max(
                0.001,
                sum(item.prompt_eval_duration_s for item in results),
            )
            if results
            else 0.0
        ),
        "eval_count": sum(item.eval_count for item in results),
        "eval_duration_s": sum(item.eval_duration_s for item in results),
        "eval_tps": (
            sum(item.eval_count for item in results)
            / max(0.001, sum(item.eval_duration_s for item in results))
            if results
            else 0.0
        ),
    }


def generar_explicacion(
    norma: Mapping[str, Any],
    *,
    boe_client: BOEClient | None = None,
    ollama: OllamaClient | None = None,
    db: Any = database,
    request_mode: bool = False,
    max_seconds: float | None = None,
    max_calls: int | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Generate/cache a summary. Request mode never starts a block/reduce job."""
    boe_id = str(norma.get("boe_id") or "")
    norma_id = int(norma["id"])
    url = str(norma.get("boe_url") or "")
    if not boe_id or not url:
        raise ResumenError("La norma no tiene una referencia oficial del BOE.")
    source_client = boe_client or BOEClient(database_module=db)
    model_client = ollama or OllamaClient()
    document, _, text_hash, _ = source_client.get_document(boe_id, url)
    cached = db.obtener_resumen_boe(
        norma_id, text_hash, model_client.model, PROMPT_VERSION
    )
    if cached and cached["estado"] in {"ok", "rechazado"}:
        return {
            "id": cached["id"],
            "estado": cached["estado"],
            "base": cached["base"],
            "contenido_json": cached["contenido_json"],
            "cached": True,
            "documento": document,
        }

    base, prompt_text, prompt_tokens = seleccionar_base(
        document, model_client.num_ctx
    )
    if request_mode and base == "por_bloques":
        raise GeneracionDiferida(
            "La explicación se está preparando para generación por lotes."
        )

    profile = db.perfil_rendimiento_resumen(model_client.model)
    estimate = estimar_duracion_segundos(
        prompt_tokens,
        prompt_tps=profile.get("prompt_tps") or FALLBACK_PROMPT_TOKENS_PER_SECOND,
        generation_tps=profile.get("generation_tps")
        or FALLBACK_GENERATION_TOKENS_PER_SECOND,
    )
    allowed_seconds = (
        max_seconds
        if max_seconds is not None
        else (
            config.RESUMEN_MAX_SEGUNDOS_PETICION
            if request_mode
            else config.RESUMEN_MAX_SEGUNDOS
        )
    )
    if request_mode and estimate > allowed_seconds:
        raise GeneracionDiferida(
            f"Tiempo estimado {estimate:.1f}s supera el máximo {allowed_seconds:.1f}s."
        )

    call_limit = (
        max_calls
        if max_calls is not None
        else config.RESUMEN_MAX_LLAMADAS
    )
    total_limit = min(
        allowed_seconds,
        config.RESUMEN_MAX_SEGUNDOS if not request_mode else allowed_seconds,
    )
    started = clock()
    deadline = started + total_limit
    results: list[ResultadoOllama] = []
    check_failures: list[str] = []
    verification: Verificacion | None = None
    state = "error"
    reason: str | None = None
    raw_output = ""
    try:
        if base == "por_bloques":
            blocks = dividir_en_bloques(
                prompt_text, model_client.num_ctx, max_blocks=max(1, call_limit - 2)
            )
            mapped: list[str] = []
            for block in blocks:
                remaining = deadline - clock()
                if remaining <= 0:
                    raise ResumenError("Se agotó el límite de tiempo de generación.")
                if len(results) >= call_limit - 2:
                    raise ResumenError("Se agotó el máximo de llamadas de generación.")
                mapped_result = model_client.generate(
                    block,
                    num_predict=220,
                    timeout=remaining,
                )
                results.append(mapped_result)
                mapped.append(_normalise_map_output(mapped_result.contenido))
            remaining = deadline - clock()
            if remaining <= 0 or len(results) >= call_limit:
                raise ResumenError("No queda tiempo o llamadas para combinar los bloques.")
            reduce_text = "\n".join(mapped)
            reduced = model_client.generate(
                reduce_text,
                num_predict=300,
                timeout=remaining,
            )
            results.append(reduced)
            raw_output = reduced.contenido
            verification = verificar_resumen(raw_output, document.texto)
            if not verification.valido:
                remaining = deadline - clock()
                if remaining > 0 and len(results) < call_limit:
                    retry = model_client.generate(
                        reduce_text,
                        system_prompt=SYSTEM_PROMPT + "\n\n" + RETRY_REMINDER,
                        temperature=0,
                        num_predict=300,
                        timeout=remaining,
                    )
                    results.append(retry)
                    check_failures.extend(verification.fallos)
                    verification = verificar_resumen(retry.contenido, document.texto)
                    raw_output = retry.contenido
        else:
            first = model_client.generate(
                prompt_text,
                num_predict=300,
                timeout=max(0.1, deadline - clock()),
            )
            results.append(first)
            raw_output = first.contenido
            verification = verificar_resumen(raw_output, document.texto)
            if not verification.valido:
                remaining = deadline - clock()
                if remaining > 0 and len(results) < call_limit:
                    retry = model_client.generate(
                        prompt_text,
                        system_prompt=SYSTEM_PROMPT + "\n\n" + RETRY_REMINDER,
                        temperature=0,
                        num_predict=300,
                        timeout=remaining,
                    )
                    results.append(retry)
                    raw_output = retry.contenido
                    second = verificar_resumen(raw_output, document.texto)
                    check_failures.extend(verification.fallos)
                    verification = second
            if verification.valido:
                state = "ok"
            else:
                state = "rechazado"
                reason = "; ".join(verification.fallos)
                check_failures.extend(verification.fallos)
        if base == "por_bloques":
            if verification and verification.valido:
                state = "ok"
            else:
                state = "rechazado"
                reason = "; ".join(verification.fallos if verification else ())
                check_failures.extend(
                    verification.fallos if verification else ("sin verificación final",)
                )
    except ResumenError as exc:
        state = "error"
        reason = str(exc)
        LOGGER.warning(
            "Generación local BOE fallida para norma %s: %s", norma_id, reason
        )

    duration = max(0.0, clock() - started)
    metrics = _aggregate_metrics(results)
    if verification is not None:
        check_failures.extend(verification.fallos)
    saved_content = (
        _result_json(verification)
        if verification and state == "ok"
        else json.dumps(
            {"de_que_trata": "", "medidas": []},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    saved_id = db.guardar_resumen_boe(
        {
            "norma_id": norma_id,
            "boe_id": boe_id,
            "texto_hash": text_hash,
            "modelo": model_client.model,
            "prompt_version": PROMPT_VERSION,
            "base": base,
            "contenido_json": saved_content,
            "estado": state,
            "motivo_rechazo": reason,
            "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "duracion_s": duration,
            "num_ctx": model_client.num_ctx,
            "prompt_eval_count": metrics["prompt_eval_count"],
            "prompt_eval_duration_s": metrics["prompt_eval_duration_s"],
            "prompt_eval_tps": metrics["prompt_eval_tps"],
            "eval_count": metrics["eval_count"],
            "eval_duration_s": metrics["eval_duration_s"],
            "eval_tps": metrics["eval_tps"],
            "comprobaciones_json": json.dumps(
                list(dict.fromkeys(check_failures)),
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        }
    )
    return {
        "id": saved_id,
        "estado": state,
        "motivo_rechazo": reason,
        "base": base,
        "contenido_json": saved_content,
        "comprobaciones": list(dict.fromkeys(check_failures)),
        "cached": False,
        "modelo": model_client.model,
        "num_ctx": model_client.num_ctx,
        "duracion_s": duration,
        "estimacion_s": estimate,
        **metrics,
        "documento": document,
    }
