#!/usr/bin/env python3
"""Link saved legal instruments to unambiguous BOE publications."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database
import scraper

LOGGER = logging.getLogger(__name__)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Busca y guarda enlaces BOE para normas ya almacenadas."
    )
    parser.add_argument(
        "--desde",
        help="Procesa normas con fecha desde AAAA-MM-DD (inclusive).",
    )
    arguments = parser.parse_args()
    if arguments.desde:
        try:
            parsed_date = date.fromisoformat(arguments.desde)
        except ValueError as exc:
            parser.error("--desde debe tener formato AAAA-MM-DD.")
        if parsed_date.isoformat() != arguments.desde:
            parser.error("--desde debe tener formato AAAA-MM-DD.")
    return arguments


def main() -> None:
    arguments = _arguments()
    database.init_db()
    records = database.listar_normas_sin_boe(desde=arguments.desde)
    LOGGER.info("Normas sin enlace que se revisarán: %s", len(records))

    matches: list[tuple[dict[str, object], dict[str, str]]] = []
    for record in records:
        publication, _ = scraper.buscar_datos_publicacion_boe(
            str(record.get("titulo") or ""),
            str(record["fecha"]),
        )
        if publication is None:
            continue
        if database.guardar_enlace_boe(str(record["expediente"]), publication):
            matches.append((record, publication))

    LOGGER.info(
        "Nuevos enlaces BOE guardados: %s; normas revisadas: %s",
        len(matches),
        len(records),
    )
    for row in database.cobertura_boe_por_categoria():
        LOGGER.info(
            "Cobertura BOE %s: %s/%s",
            row["categoria"],
            row["con_boe"],
            row["total"],
        )
    LOGGER.info("Muestra de coincidencias (máximo 10):")
    for record, publication in matches[:10]:
        LOGGER.info(
            "%s | %s | %s | %s",
            record.get("categoria"),
            record.get("referencia"),
            publication["boe_id"],
            publication["boe_url"],
        )

    remaining = database.listar_normas_sin_boe(desde=arguments.desde)
    LOGGER.info("Normas sin enlace tras el lote: %s", len(remaining))
    for record in remaining:
        LOGGER.info(
            "Sin enlace: %s | %s | %s | %s",
            record.get("fecha"),
            record.get("categoria"),
            record.get("referencia"),
            record.get("titulo"),
        )


if __name__ == "__main__":
    main()
