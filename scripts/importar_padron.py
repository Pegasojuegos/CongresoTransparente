"""Import or dry-run a manually downloaded Congreso deputy padron."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
import database

EXPECTED_KEYS = {
    "NOMBRE",
    "CIRCUNSCRIPCION",
    "FORMACIONELECTORAL",
    "FECHACONDICIONPLENA",
    "FECHAALTA",
    "GRUPOPARLAMENTARIO",
    "FECHAALTAENGRUPOPARLAMENTARIO",
}


def normalize(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name.casefold())
    ascii_name = "".join(c for c in folded if not unicodedata.combining(c))
    import re
    return re.sub(r"[^a-z0-9]+", " ", ascii_name).strip()


def load_json_files(folder: Path) -> list[dict]:
    files = sorted(folder.glob("*.json"))
    if not files:
        raise ValueError("No se encontraron archivos JSON en la carpeta.")
    records: list[dict] = []
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            raise ValueError(f"{path.name}: se esperaba una lista JSON.")
        for index, row in enumerate(payload):
            if not isinstance(row, dict):
                raise ValueError(f"{path.name}: fila {index} no es un objeto.")
            missing = EXPECTED_KEYS - set(row)
            if missing:
                raise ValueError(
                    f"{path.name}: faltan claves: {', '.join(sorted(missing))}"
                )
        records.extend(payload)
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--carpeta",
        type=Path,
        default=ROOT / "data" / "snapshots" / "diputados_XV_manual",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--db", type=Path, default=config.DB_PATH)
    args = parser.parse_args()

    try:
        records = load_json_files(args.carpeta)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 1

    hashes = []
    for path in sorted(args.carpeta.glob("*.json")):
        hashes.append((path.name, hashlib.sha256(path.read_bytes()).hexdigest()))
    print(f"Registros JSON válidos: {len(records)}")
    for name, sha in hashes:
        print(f"SHA256 {name}: {sha}")

    normalized = {}
    for row in records:
        name = str(row.get("NOMBRE") or "").strip()
        if name:
            normalized[normalize(name)] = row

    with sqlite3.connect(args.db) as connection:
        connection.row_factory = sqlite3.Row
        current = {
            normalize(row["nombre"]): dict(row)
            for row in connection.execute(
                "SELECT * FROM diputados WHERE legislatura='XV'"
            )
        }
    new_names = sorted(set(normalized) - set(current))
    common = set(normalized) & set(current)
    differences = []
    for key in sorted(common):
        row = normalized[key]
        old = current[key]
        expected = {
            "circunscripcion": row.get("CIRCUNSCRIPCION"),
            "formacion_electoral": row.get("FORMACIONELECTORAL"),
            "fecha_alta": row.get("FECHAALTA"),
            "fecha_condicion_plena": row.get("FECHACONDICIONPLENA"),
            "fecha_alta_grupo": row.get("FECHAALTAENGRUPOPARLAMENTARIO"),
            "grupo": row.get("GRUPOPARLAMENTARIO"),
            "fecha_baja": row.get("FECHABAJA"),
            "fecha_baja_grupo": row.get("FECHABAJAENGRUPOPARLAMENTARIO"),
        }
        for field, value in expected.items():
            if old.get(field) != value:
                differences.append((key, field, old.get(field), value))

    print(f"Altas presentes en padrón y BD: {len(common)}")
    print(f"Nombres nuevos: {len(new_names)}")
    print(f"Diferencias de campos: {len(differences)}")
    for key, field, old, new in differences[:20]:
        print(f"DIF {key} {field}: {old!r} -> {new!r}")

    if args.dry_run:
        print("Dry-run: no se modificó la base.")
        return 0

    database.DB_PATH = args.db
    converted = []
    for row in normalized.values():
        converted.append(
            {
                "legislatura": "XV",
                "nombre": row["NOMBRE"],
                "nombre_normalizado": normalize(row["NOMBRE"]),
                "circunscripcion": row.get("CIRCUNSCRIPCION"),
                "formacion_electoral": row.get("FORMACIONELECTORAL"),
                "fecha_alta": row.get("FECHAALTA"),
                "fecha_condicion_plena": row.get("FECHACONDICIONPLENA"),
                "fecha_alta_grupo": row.get("FECHAALTAENGRUPOPARLAMENTARIO"),
                "fecha_baja": row.get("FECHABAJA"),
                "fecha_baja_grupo": row.get("FECHABAJAENGRUPOPARLAMENTARIO"),
                "estado": "baja" if row.get("FECHABAJA") else "activo",
                "grupo": row.get("GRUPOPARLAMENTARIO"),
                "biografia": row.get("BIOGRAFIA"),
            }
        )
    database.init_db(args.db)
    count = database.cargar_diputados(converted)
    print(f"Cargados: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
