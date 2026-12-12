"""Generate title explanations in a resumable, locally backed-up batch."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config
import database
from explicacion_service import (
    _generate,
    _has_current_record,
    generation_lock,
    listar_titulos_unicos,
)
from explicacion_titulos import (
    ExplicacionError,
    OllamaTituloClient,
    _accusation_terms_in_title,
    cargar_glosario,
)

LOGGER = logging.getLogger("generar_explicaciones")


def crear_copia_verificada(db_path: Path, backup_dir: Path) -> Path:
    if not db_path.is_file():
        raise FileNotFoundError(f"Base de datos no encontrada: {db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination_path = backup_dir / f"{db_path.name}.{timestamp}.explanations.bak"
    with sqlite3.connect(db_path) as source:
        checkpoint = source.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint is None or checkpoint[0] != 0:
            raise RuntimeError("No se pudo completar wal_checkpoint(TRUNCATE).")
        before = database._logical_database_sums(source)
        with sqlite3.connect(destination_path) as destination:
            source.backup(destination)
            integrity = destination.execute("PRAGMA integrity_check").fetchone()
            foreign_keys = destination.execute("PRAGMA foreign_key_check").fetchall()
            after = database._logical_database_sums(destination)
    if integrity is None or integrity[0] != "ok" or foreign_keys or before != after:
        raise RuntimeError(f"La copia SQLite no superó la verificación: {destination_path}")
    for table, (row_count, checksum) in sorted(before.items()):
        LOGGER.info(
            "Copia verificada: tabla=%s filas=%d suma_lógica=%s",
            table,
            row_count,
            checksum,
        )
    LOGGER.info(
        "Copia verificada %s; tablas=%d, filas=%d",
        destination_path,
        len(before),
        sum(rows for rows, _ in before.values()),
    )
    return destination_path


def _include_values(value: str) -> tuple[str, ...]:
    selected = tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
    invalid = set(selected) - {"normas", "votaciones"}
    if not selected or invalid:
        raise argparse.ArgumentTypeError(
            "Use una combinación de normas,votaciones."
        )
    return selected


def ejecutar(args: argparse.Namespace) -> int:
    backup = crear_copia_verificada(config.DB_PATH, config.BACKUP_DB_DIR)
    items = listar_titulos_unicos(args.incluir)
    client = OllamaTituloClient(model=args.modelo or config.OLLAMA_MODEL)
    glossary_version, glossary = cargar_glosario()
    if args.solo_pendientes:
        items = [
            item
            for item in items
            if item.respaldo_directo
            or not _has_current_record(item, client.model, glossary_version)
        ]
    if args.limite is not None:
        items = items[:args.limite]

    totals = {"ok": 0, "rechazado": 0, "error": 0, "respaldo": 0, "omitido": 0}
    rejected: list[tuple[str, str]] = []
    accusations: list[tuple[str, str, str]] = []
    started = time.monotonic()
    LOGGER.info(
        "Lote: %d títulos; modelo=%s; copia=%s",
        len(items),
        client.model,
        backup,
    )
    with generation_lock(blocking=True):
        try:
            client.prewarm()
        except ExplicacionError:
            LOGGER.warning("No se pudo precalentar Ollama; el lote continuará", exc_info=True)
        for index, item in enumerate(items, start=1):
            elapsed = time.monotonic() - started
            remaining = elapsed / max(index - 1, 1) * (len(items) - index + 1)
            LOGGER.info(
                "[%d/%d] %s; transcurrido %.1fs; estimado restante %.1fs",
                index,
                len(items),
                item.hash[:12],
                elapsed,
                remaining,
            )
            terms = _accusation_terms_in_title(item.titulo)
            try:
                result = _generate(
                    item,
                    client,
                    glossary_version,
                    glossary,
                )
            except (ExplicacionError, OSError, sqlite3.Error, ValueError):
                LOGGER.exception("Fallo al procesar el título %s", item.hash)
                totals["error"] += 1
                if terms:
                    accusations.append((item.titulo, ", ".join(terms), "error"))
                continue
            if result.estado in totals:
                totals[result.estado] += 1
            else:
                totals["error"] += 1
            if result.estado == "rechazado":
                rejected.append((item.titulo, result.motivo or "rechazo sin diagnóstico"))
            if terms:
                accusations.append((item.titulo, ", ".join(terms), result.estado))

    duration = time.monotonic() - started
    LOGGER.info(
        "Resumen: %s; tiempo_total=%.1fs",
        ", ".join(f"{key}={value}" for key, value in totals.items()),
        duration,
    )
    for title, terms, state in accusations:
        LOGGER.info("Regla de acusación: estado=%s términos=%s título=%s", state, terms, title)
    for title, reason in rejected:
        LOGGER.warning("Rechazo: %s; título=%s", reason, title)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limite", type=int)
    parser.add_argument("--incluir", type=_include_values, default=("normas", "votaciones"))
    parser.add_argument("--solo-pendientes", action="store_true")
    parser.add_argument("--modelo")
    args = parser.parse_args()
    if args.limite is not None and args.limite < 1:
        parser.error("--limite debe ser mayor que cero.")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        return ejecutar(args)
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        LOGGER.error("No se pudo completar el lote: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
