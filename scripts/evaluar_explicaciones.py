"""Compare local title explanations with and without reviewed glossary entries."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
import database
from explicacion_prompts import PROMPT_VERSION
from explicacion_service import (
    ExplicacionItem,
    generation_lock,
    listar_titulos_unicos,
)
from explicacion_titulos import (
    GlosarioEntrada,
    OllamaTituloClient,
    _accusation_terms_in_title,
    cargar_glosario,
    definiciones_aplicables,
    extraer_titulo_iniciativa,
    generar_explicacion,
    generar_explicacion_votacion,
    medir_solapamiento_bigramas,
    normalizar_titulo,
    verificar_explicacion,
)

LOGGER = logging.getLogger("evaluar_explicaciones")
CALIBRATION_REPORT = ROOT / "docs" / "prototipo_explicaciones_titulos.md"
OLD_PROMPT_VERSION = "explicacion-titulos-5"
REQUIRED_HOLDOUT = 15
REQUIRED_REJECTED = 5
REQUIRED_LONG = 5
REQUIRED_VOTES = 3
REQUIRED_TYPE_COVERAGE = (
    "decreto-ley",
    "ley",
    "ley orgánica",
    "enmienda",
    "moción",
    "PNL",
    "dictamen",
)


class _EvaluationCache:
    """Keep evaluator runs independent from the production explanation cache."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    def obtener_explicacion_titulo(self, *args: Any) -> None:
        return None

    def guardar_explicacion_titulo(self, record: dict[str, Any]) -> None:
        self.records.append(dict(record))


class _CapturingClient(OllamaTituloClient):
    def __init__(self, client: OllamaTituloClient) -> None:
        self.client = client
        self.model = client.model
        self.outputs: list[str] = []
        self.durations: list[float] = []

    def prewarm(self) -> None:
        self.client.prewarm()

    def generate(self, *args: Any, **kwargs: Any) -> tuple[str, float]:
        output, duration = self.client.generate(*args, **kwargs)
        self.outputs.append(output)
        self.durations.append(duration)
        return output, duration


def _evaluation_type(item: ExplicacionItem) -> str:
    title = item.titulo.casefold()
    if re.search(r"\bproposici(?:ón|ones)\s+no\s+de\s+ley\b", title):
        return "PNL"
    if re.search(r"\bmoci[oó]n\b", title):
        return "moción"
    if re.search(r"\benmienda\b", title):
        return "enmienda"
    if re.search(r"\bdictamen\b", title):
        return "dictamen"
    if re.search(r"\binterpelaci[oó]n\b", title):
        return "interpelación"
    if re.search(r"\bley\s+org[aá]nica\b", title):
        return "ley orgánica"
    if re.search(r"\bdecreto-ley\b", title):
        return "decreto-ley"
    if re.search(r"\bley\b", title):
        return "ley"
    return "otros"


def _calibration_hashes(items: Sequence[ExplicacionItem]) -> set[str]:
    try:
        document = CALIBRATION_REPORT.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(
            f"No se puede identificar el conjunto de ajuste: {CALIBRATION_REPORT}"
        ) from exc
    titles = re.findall(
        r"^###\s+\d+\.\s+(?:Norma|Votacion)\s+—\s+(.+)$",
        document,
        re.MULTILINE,
    )
    hashes = set()
    for title in titles:
        initiative = extraer_titulo_iniciativa(title) or title
        hashes.add(
            hashlib.sha256(
                normalizar_titulo(initiative).encode("utf-8")
            ).hexdigest()
        )
    return hashes


def _previously_rejected_hashes() -> set[str]:
    with database._connection() as connection:
        rows = connection.execute(
            "SELECT DISTINCT texto_hash FROM explicaciones_titulo "
            "WHERE prompt_version=? AND estado='rechazado'",
            (OLD_PROMPT_VERSION,),
        ).fetchall()
    return {str(row["texto_hash"]) for row in rows}


def seleccionar_muestra() -> list[dict[str, Any]]:
    items = listar_titulos_unicos()
    calibration_hashes = _calibration_hashes(items)
    rejected_hashes = _previously_rejected_hashes()
    holdout = [item for item in items if item.hash not in calibration_hashes]
    chosen: list[ExplicacionItem] = []
    seen: set[str] = set()

    def add(candidates: Sequence[ExplicacionItem], count: int) -> None:
        added = 0
        for item in candidates:
            if item.hash in seen:
                continue
            chosen.append(item)
            seen.add(item.hash)
            added += 1
            if added >= count:
                break

    rejected = [item for item in holdout if item.hash in rejected_hashes]
    long_titles = [item for item in holdout if len(item.titulo) > 400]
    votes = [item for item in holdout if item.tipo == "votacion"]
    for kind in REQUIRED_TYPE_COVERAGE:
        candidates = [
            item
            for item in holdout
            if _evaluation_type(item) == kind and not item.respaldo_directo
        ]
        if not candidates:
            candidates = [
                item
                for item in items
                if _evaluation_type(item) == kind and not item.respaldo_directo
            ]
        add(candidates, 1)
    add(rejected, REQUIRED_REJECTED)
    add(long_titles, REQUIRED_LONG)
    add(votes, REQUIRED_VOTES)
    add(holdout, 30)

    sample = chosen[:30]
    counts = {
        "holdout": sum(item.hash not in calibration_hashes for item in sample),
        "rejected": sum(item.hash in rejected_hashes for item in sample),
        "long": sum(len(item.titulo) > 400 for item in sample),
        "votes": sum(item.tipo == "votacion" for item in sample),
    }
    required = {
        "holdout": REQUIRED_HOLDOUT,
        "rejected": REQUIRED_REJECTED,
        "long": REQUIRED_LONG,
        "votes": REQUIRED_VOTES,
    }
    failures = [
        f"{key}={counts[key]} (mínimo {minimum})"
        for key, minimum in required.items()
        if counts[key] < minimum
    ]
    if len(sample) != 30 or failures:
        raise RuntimeError(
            "La base no permite una muestra de 30 que cumpla los criterios: "
            + ", ".join(failures or [f"solo {len(sample)} títulos"])
        )
    missing_types = [
        kind
        for kind in REQUIRED_TYPE_COVERAGE
        if not any(_evaluation_type(item) == kind for item in sample)
    ]
    if missing_types:
        raise RuntimeError(
            "La muestra no cubre los tipos requeridos: " + ", ".join(missing_types)
        )
    return [
        {
            "item": item,
            "holdout": item.hash not in calibration_hashes,
            "previously_rejected": item.hash in rejected_hashes,
            "long": len(item.titulo) > 400,
        }
        for item in sample
    ]


def _checks_for(
    raw: str,
    item: ExplicacionItem,
    glossary: Sequence[GlosarioEntrada],
) -> tuple[dict[str, bool], float | None]:
    applicable_glossary = (
        definiciones_aplicables(item.titulo, glossary) if glossary else ()
    )
    verification = verificar_explicacion(
        raw,
        item.titulo,
        item.contexto,
        applicable_glossary,
    )
    overlap: float | None = None
    try:
        parsed = json.loads(raw)
        explanation = parsed.get("explicacion")
        if isinstance(explanation, str):
            overlap = medir_solapamiento_bigramas(explanation, item.titulo)
    except json.JSONDecodeError:
        pass
    return dict(verification.comprobaciones), overlap


def _run_variant(
    item: ExplicacionItem,
    client: OllamaTituloClient,
    glossary_version: str,
    glossary: Sequence[GlosarioEntrada],
    *,
    use_glossary: bool,
) -> dict[str, Any]:
    capture = _CapturingClient(client)
    chosen_glossary = glossary if use_glossary else ()
    version = glossary_version if use_glossary else f"{glossary_version}-sin-glosario"
    if item.respaldo_directo:
        result = generar_explicacion_votacion(
            {
                "titulo": item.titulo,
                "tipo_votacion": item.contexto,
                "sesion": 130,
                "numero_votacion": item.numero_punto,
            },
            model_client=capture,
            glosario_version=version,
            glosario=chosen_glossary,
            database_module=_EvaluationCache(),
        )
    else:
        result = generar_explicacion(
            item.titulo,
            item.contexto,
            model_client=capture,
            glosario_version=version,
            glosario=chosen_glossary,
            numero_punto=item.numero_punto,
            votacion=item.tipo == "votacion",
            database_module=_EvaluationCache(),
        )
    raw = capture.outputs[-1] if capture.outputs else None
    checks, overlap = (
        _checks_for(raw, item, chosen_glossary)
        if raw is not None
        else ({}, None)
    )
    return {
        "estado": result.estado,
        "contenido": result.contenido,
        "motivo": result.motivo,
        "intentos": list(capture.outputs),
        "comprobaciones": checks,
        "solapamiento": overlap,
        "duracion": result.duracion_s,
        "llamadas": len(capture.outputs),
    }


def _fmt_checks(checks: dict[str, bool]) -> str:
    if not checks:
        return "No aplica (respaldo directo; modelo no invocado)"
    return ", ".join(
        f"{name}={'P' if passed else 'F'}"
        for name, passed in checks.items()
    )


def _md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def _build_report(
    sample: Sequence[dict[str, Any]],
    results: Sequence[dict[str, Any]],
    model: str,
    glossary_version: str,
) -> str:
    acceptance: dict[str, Counter[str]] = defaultdict(Counter)
    for result in results:
        acceptance[result["tipo"]][result["con_glosario"]["estado"]] += 1
    lines = [
        "# Evaluación humana de explicaciones de títulos",
        "",
        f"- Fecha: {datetime.now(timezone.utc).isoformat(timespec='minutes')}",
        f"- Modelo local: `{model}`; prompt `{PROMPT_VERSION}`; glosario `{glossary_version}`.",
        "- Comparación: mismo título y prompt con las definiciones revisadas aplicables, y sin definiciones.",
        "- No se escribieron resultados en la caché de producción ni se consultaron fuentes de red.",
        "- La rúbrica queda intencionalmente en blanco; la verificación automática no mide fidelidad ni utilidad semántica.",
        "",
        "## Aceptación automática por tipo",
        "",
        "| Tipo | Con glosario: ok / rechazado / error / respaldo | Sin glosario: ok / rechazado / error / respaldo |",
        "|---|---:|---:|",
    ]
    for kind in sorted(acceptance):
        counts = acceptance[kind]
        without = Counter(
            result["sin_glosario"]["estado"]
            for result in results
            if result["tipo"] == kind
        )
        lines.append(
            f"| {_md_cell(kind)} | {counts['ok']} / {counts['rechazado']} / "
            f"{counts['error']} / {counts['respaldo']} | "
            f"{without['ok']} / {without['rechazado']} / "
            f"{without['error']} / {without['respaldo']} |"
        )
    lines.extend(
        [
            "",
            "## Resultados por título",
            "",
            "| # | Tipo | Selección | Título | Con glosario | Sin glosario |",
            "|---:|---|---|---|---|---|",
        ]
    )
    for index, result in enumerate(results, start=1):
        item = result["item"]
        flags = []
        if result["holdout"]:
            flags.append("no usado al ajustar prompt")
        if result["previously_rejected"]:
            flags.append("rechazado con prompt 5")
        if result["long"]:
            flags.append(f"largo ({len(item.titulo)} caracteres)")
        if item.tipo == "votacion":
            flags.append("votación")
        lines.append(
            f"| {index} | {_md_cell(result['tipo'])} | {_md_cell('; '.join(flags))} | "
            f"{_md_cell(item.titulo)} | {result['con_glosario']['estado']} | "
            f"{result['sin_glosario']['estado']} |"
        )
    lines.extend(["", "## Salidas y controles", ""])
    rubric_rows: list[str] = []
    for index, result in enumerate(results, start=1):
        for variant_key, label in (
            ("con_glosario", "Con glosario"),
            ("sin_glosario", "Sin glosario"),
        ):
            variant = result[variant_key]
            lines.extend(
                [
                    f"### {index}. {label} — {_md_cell(result['item'].titulo)}",
                    "",
                    f"- Resultado: `{variant['estado']}`; latencia {variant['duracion']:.2f} s; "
                    f"llamadas {variant['llamadas']}; bigramas compartidos: "
                    f"{variant['solapamiento']:.1%}" if variant["solapamiento"] is not None
                    else f"- Resultado: `{variant['estado']}`; latencia {variant['duracion']:.2f} s; llamadas {variant['llamadas']}; sin salida del modelo.",
                    f"- Controles: {_fmt_checks(variant['comprobaciones'])}",
                    f"- Rechazo: {_md_cell(variant['motivo'] or 'Ninguno')}",
                ]
            )
            for attempt, raw in enumerate(variant["intentos"], start=1):
                lines.extend(
                    [
                        f"- Salida cruda {attempt}:",
                        "```json",
                        raw,
                        "```",
                    ]
                )
            lines.append(f"- Texto mostrado: {_md_cell(variant['contenido'])}")
            lines.append("")
            rubric_rows.append(
                f"| {index} | {label} |  |  |  |  |"
            )
    lines.extend(
        [
            "## Rúbrica humana (rellenar)",
            "",
            "| # | Variante | Fidelidad (1–5) | Claridad (1–5) | Neutralidad (1–5) | Utilidad (1–5) |",
            "|---:|---|---:|---:|---:|---:|",
            *rubric_rows,
            "",
            "La evaluación automática solo comprueba restricciones de formato y consistencia superficial. "
            "No certifica que la explicación sea fiel, clara o útil; se debe contrastar cada variante con el título.",
            "",
        ]
    )
    return "\n".join(lines)


def ejecutar(output: Path, model: str | None = None) -> Path:
    sample = seleccionar_muestra()
    glossary_version, glossary = cargar_glosario()
    client = OllamaTituloClient(model=model or config.OLLAMA_MODEL)
    LOGGER.info(
        "Evaluando 30 títulos con %s; %d no se usaron en el ajuste del prompt",
        client.model,
        sum(entry["holdout"] for entry in sample),
    )
    results = []
    with generation_lock(blocking=True):
        client.prewarm()
        for index, selected in enumerate(sample, start=1):
            item = selected["item"]
            LOGGER.info("[%d/30] %s", index, item.hash[:12])
            if index % 2:
                with_glossary = _run_variant(
                    item, client, glossary_version, glossary, use_glossary=True
                )
                without_glossary = _run_variant(
                    item, client, glossary_version, glossary, use_glossary=False
                )
            else:
                without_glossary = _run_variant(
                    item, client, glossary_version, glossary, use_glossary=False
                )
                with_glossary = _run_variant(
                    item, client, glossary_version, glossary, use_glossary=True
                )
            results.append(
                {
                    **selected,
                    "tipo": _evaluation_type(item),
                    "con_glosario": with_glossary,
                    "sin_glosario": without_glossary,
                }
            )
    report = _build_report(sample, results, client.model, glossary_version)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    LOGGER.info("Informe escrito en %s", output)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--salida",
        type=Path,
        default=ROOT / "docs" / "evaluacion_explicaciones.md",
    )
    parser.add_argument("--modelo")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        ejecutar(args.salida, args.modelo)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        LOGGER.error("No se pudo completar la evaluación: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
