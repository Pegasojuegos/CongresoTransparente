"""Reconcile source names to deputy profiles without fuzzy matching."""

from __future__ import annotations

import argparse
import sqlite3
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config


def normalize(name: str) -> str:
    folded = unicodedata.normalize("NFKD", name.casefold())
    ascii_name = "".join(c for c in folded if not unicodedata.combining(c))
    import re
    return re.sub(r"[^a-z0-9]+", " ", ascii_name).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(config.DB_PATH))
    parser.add_argument("--legislatura", default="XV")
    args = parser.parse_args()

    db = Path(args.db)
    connection = sqlite3.connect(db)
    connection.execute("PRAGMA foreign_keys=ON")
    before = connection.execute(
        "SELECT COUNT(*) FROM votos_diputado "
        "WHERE diputado_id IS NULL"
    ).fetchone()[0] if any(r[1] == "diputado_id" for r in connection.execute("PRAGMA table_info(votos_diputado)")) else 0
    rows = connection.execute(
        "SELECT DISTINCT diputado_nombre FROM votos_diputado"
        " WHERE diputado_nombre IS NOT NULL"
    ).fetchall()
    linked = 0
    unresolved: list[str] = []
    with connection:
        for (name,) in rows:
            normalized = normalize(name)
            candidates = connection.execute(
                "SELECT id FROM diputados "
                "WHERE legislatura=? AND nombre_normalizado=?",
                (args.legislatura, normalized),
            ).fetchall()
            if len(candidates) == 1:
                cursor = connection.execute(
                    "UPDATE votos_diputado SET diputado_id=? "
                    "WHERE diputado_nombre=? AND diputado_id IS NULL",
                    (candidates[0][0], name),
                )
                linked += cursor.rowcount
            elif len(candidates) == 0:
                existing = connection.execute(
                    "SELECT id FROM diputados "
                    "WHERE legislatura=? AND nombre_normalizado=?",
                    (args.legislatura, normalized),
                ).fetchone()
                if existing is None:
                    review = "por_revisar" if "cuesta rodriguez" in normalized else None
                    existing_id = connection.execute(
                        "INSERT INTO diputados("
                        "legislatura,nombre,nombre_normalizado,estado,origen,revision"
                        ") VALUES(?,?,?,?, 'votacion', ?)",
                        (args.legislatura, name, normalized, None, review),
                    ).lastrowid
                else:
                    existing_id = existing[0]
                cursor = connection.execute(
                    "UPDATE votos_diputado SET diputado_id=? "
                    "WHERE diputado_nombre=? AND diputado_id IS NULL",
                    (existing_id, name),
                )
                linked += cursor.rowcount
                unresolved.append(name)
    after = connection.execute(
        "SELECT COUNT(*) FROM votos_diputado "
        "WHERE diputado_id IS NULL"
    ).fetchone()[0]
    print(f"Filas antes: {before}; filas enlazadas: {linked}; "
          f"filas sin resolver: {after}; nombres sin resolver: {len(unresolved)}")
    connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
