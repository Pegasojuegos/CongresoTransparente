"""Probe a local Ollama server, Spanish output, structured output, and context."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

LOGGER = logging.getLogger("probar_ollama")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DEFAULT_TEXT = ROOT / "tests" / "fixtures" / "boe-BOE-A-2026-24700.html"
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "de_que_trata": {"type": "string"},
        "medidas": {
            "type": "array",
            "items": {"type": "string"},
            "maxItems": 4,
        },
    },
    "required": ["de_que_trata", "medidas"],
    "additionalProperties": False,
}
load_dotenv(ROOT / ".env")


def _document_text(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"No existe la muestra BOE: {path}")
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    panel = soup.select_one("#DOdocText")
    if panel is None:
        raise ValueError(f"La muestra no contiene el texto oficial #DOdocText: {path}")
    text = panel.get_text("\n", strip=True)
    if not text:
        raise ValueError(f"La muestra BOE no contiene texto: {path}")
    return text


def _request_json(
    session: requests.Session,
    method: str,
    url: str,
    *,
    timeout: float,
    **kwargs: Any,
) -> dict[str, Any]:
    response = session.request(method, url, timeout=timeout, **kwargs)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"Respuesta JSON inesperada de Ollama: {url}")
    return payload


def _chat(
    session: requests.Session,
    endpoint: str,
    *,
    model: str,
    messages: list[dict[str, str]],
    options: dict[str, int | float],
    timeout: float,
    keep_alive: str,
    think: bool,
    output_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": keep_alive,
        "options": options,
    }
    if output_format is not None:
        payload["format"] = output_format
    if model.split(":", maxsplit=1)[0].startswith("qwen3"):
        payload["think"] = think

    started = time.perf_counter()
    result = _request_json(
        session,
        "POST",
        urljoin(endpoint, "/api/chat"),
        timeout=timeout,
        json=payload,
    )
    result["_elapsed_s"] = time.perf_counter() - started
    return result


def _model_context(model: dict[str, Any]) -> int:
    details = model.get("details", {})
    context = details.get("context_length")
    return int(context) if isinstance(context, int) and context > 0 else 8192


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", help="Modelo a probar; por defecto se prueban los generativos.")
    parser.add_argument(
        "--texto-largo",
        type=Path,
        default=DEFAULT_TEXT,
        help="HTML oficial BOE para comprobar el conteo del contexto.",
    )
    parser.add_argument("--omitir-contexto", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    endpoint = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/"
    timeout = float(os.getenv("OLLAMA_TIMEOUT", "240"))
    keep_alive = os.getenv("OLLAMA_KEEP_ALIVE", "5m")
    temperature = float(os.getenv("OLLAMA_TEMPERATURE", "0.1"))
    seed = int(os.getenv("OLLAMA_SEED", "42"))
    configured_context = os.getenv("OLLAMA_NUM_CTX")
    configured_model = os.getenv("OLLAMA_MODEL", "").strip()
    think_raw = os.getenv("OLLAMA_THINK", "0").strip().lower()
    if think_raw not in {"0", "1", "true", "false"}:
        parser.error("OLLAMA_THINK debe ser 0/1 o true/false.")
    think = think_raw in {"1", "true"}

    try:
        timeout_version = min(timeout, 10.0)
        with requests.Session() as session:
            version = _request_json(
                session,
                "GET",
                urljoin(endpoint, "/api/version"),
                timeout=timeout_version,
            )
            tags = _request_json(
                session,
                "GET",
                urljoin(endpoint, "/api/tags"),
                timeout=timeout_version,
            )
            models = tags.get("models")
            if not isinstance(models, list):
                raise ValueError("Ollama no devolvió la lista de modelos.")
            LOGGER.info("Ollama %s en %s", version.get("version", "versión desconocida"), endpoint)
            LOGGER.info(
                "OLLAMA_THINK=%s; qwen3 recibirá think=%s",
                int(think),
                think,
            )
            for item in models:
                details = item.get("details", {})
                LOGGER.info(
                    "Modelo instalado: %s; familia=%s; parámetros=%s; cuantización=%s; "
                    "contexto publicado=%s; capacidades=%s",
                    item.get("name", item.get("model", "desconocido")),
                    details.get("family", "desconocida"),
                    details.get("parameter_size", "desconocido"),
                    details.get("quantization_level", "desconocida"),
                    details.get("context_length", "desconocido"),
                    ", ".join(item.get("capabilities", [])),
                )

            if args.modelo:
                selected = [item for item in models if item.get("name") == args.modelo]
            elif configured_model:
                selected = [item for item in models if item.get("name") == configured_model]
            else:
                selected = [
                    item
                    for item in models
                    if "embedding" not in item.get("capabilities", [])
                    and item.get("details", {}).get("family") not in {"nomic-bert", "bert"}
                ]
            if not selected:
                raise ValueError(
                    "No hay un modelo generativo disponible que coincida con --modelo/OLLAMA_MODEL."
                )

            sample = _document_text(args.texto_largo)
            sample_short = sample[:3000]
            context_sample = sample[:16000]
            for item in selected:
                model = item.get("name", item.get("model"))
                if not isinstance(model, str) or not model:
                    LOGGER.warning("Se omite una entrada de modelo sin nombre.")
                    continue
                context = (
                    int(configured_context)
                    if configured_context
                    else _model_context(item)
                )
                if context <= 0:
                    raise ValueError("OLLAMA_NUM_CTX debe ser mayor que cero.")
                options = {
                    "num_ctx": context,
                    "temperature": temperature,
                    "seed": seed,
                    "num_predict": 300,
                }
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "Resume únicamente el texto oficial recibido. No añadas datos "
                            "externos ni valoraciones; no incluyas fechas, años, referencias "
                            "normativas ni expresiones de vigencia. Devuelve un JSON con "
                            "de_que_trata y medidas (máximo cuatro)."
                        ),
                    },
                    {"role": "user", "content": f"<TEXTO_BOE>{sample_short}</TEXTO_BOE>"},
                ]
                result = _chat(
                    session,
                    endpoint,
                    model=model,
                    messages=messages,
                    options=options,
                    timeout=timeout,
                    keep_alive=keep_alive,
                    think=think,
                    output_format=OUTPUT_SCHEMA,
                )
                message = result.get("message", {})
                content = message.get("content", "")
                eval_count = int(result.get("eval_count", 0) or 0)
                eval_duration = float(result.get("eval_duration", 0) or 0) / 1e9
                tps = eval_count / eval_duration if eval_duration > 0 else 0.0
                prompt_count = int(result.get("prompt_eval_count", 0) or 0)
                prompt_duration = (
                    float(result.get("prompt_eval_duration", 0) or 0) / 1e9
                )
                prompt_tps = (
                    prompt_count / prompt_duration if prompt_duration > 0 else 0.0
                )
                try:
                    parsed = json.loads(content)
                    structured_ok = (
                        isinstance(parsed, dict)
                        and isinstance(parsed.get("de_que_trata"), str)
                        and isinstance(parsed.get("medidas"), list)
                        and len(parsed["medidas"]) <= 4
                        and all(isinstance(item, str) for item in parsed["medidas"])
                        and set(parsed) == {"de_que_trata", "medidas"}
                    )
                except (TypeError, json.JSONDecodeError):
                    structured_ok = False
                LOGGER.info(
                    "%s: latencia=%.2fs; prompt_eval_count=%s; prompt=%.2fs/%.2f "
                    "tokens/s; eval_count=%s; generación=%.2fs/%.2f tokens/s; "
                    "num_ctx=%s; think=%s; pensamiento_devuelto=%s; "
                    "salida estructurada válida=%s; salida=%s",
                    model,
                    result["_elapsed_s"],
                    prompt_count,
                    prompt_duration,
                    prompt_tps,
                    eval_count,
                    eval_duration,
                    tps,
                    context,
                    think if model.startswith("qwen3") else "no aplica",
                    bool(message.get("thinking")),
                    structured_ok,
                    content,
                )

                if args.omitir_contexto:
                    continue
                LOGGER.info(
                    "%s: la prueba de contexto usa un fragmento de %s caracteres "
                    "de los %s extraídos del BOE.",
                    model,
                    len(context_sample),
                    len(sample),
                )
                context_options = {
                    **options,
                    "temperature": 0.0,
                    "num_predict": 4,
                }
                context_result = _chat(
                    session,
                    endpoint,
                    model=model,
                    messages=[
                        {
                            "role": "system",
                            "content": "Lee el texto oficial recibido y responde únicamente «OK».",
                        },
                        {
                            "role": "user",
                            "content": f"<TEXTO_BOE>{context_sample}</TEXTO_BOE>",
                        },
                    ],
                    options=context_options,
                    timeout=timeout,
                    keep_alive=keep_alive,
                    think=think,
                )
                prompt_count = int(context_result.get("prompt_eval_count", 0) or 0)
                fits = 0 < prompt_count < context
                LOGGER.info(
                    "%s contexto: texto=%s caracteres; prompt_eval_count=%s/%s; "
                    "latencia=%.2fs; no truncado según el conteo=%s",
                    model,
                    len(context_sample),
                    prompt_count,
                    context,
                    context_result["_elapsed_s"],
                    fits,
                )
                if not fits:
                    return 1

    except (
        OSError,
        requests.RequestException,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        LOGGER.error("No se pudo completar la prueba de Ollama: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
