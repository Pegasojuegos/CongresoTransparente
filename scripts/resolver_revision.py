"""Resolve a reviewed deputy alias without deleting or duplicating votes."""

from __future__ import annotations

import argparse
import sqlite3
import sys
import unicodedata
from datetime import datetime, timezone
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
    parser.add_argument("--alias", required=True)
    parser.add_argument("--diputado-id", type=int, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--db", type=Path, default=config.DB_PATH)
    args = parser.parse_args()

    alias = normalize(args.alias)
    with sqlite3.connect(args.db) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        official = connection.execute(
            "SELECT id,nombre,origen,revision FROM diputados WHERE id=?",
            (args.diputado_id,),
        ).fetchone()
        provisional = connection.execute(
            "SELECT id,nombre,origen,revision FROM diputados "
            "WHERE nombre_normalizado=?",
            (alias,),
        ).fetchone()
        if official is None:
            print("ERROR: el diputado objetivo no existe.")
            return 1
        print(f"Alias normalizado: {alias}")
        print(f"Objetivo: id={official[0]} nombre={official[1]}")
        if provisional:
            print(
                f"Perfil provisional: id={provisional[0]} "
                f"nombre={provisional[1]}"
            )
            print(
                "Votos del provisional:",
                connection.execute(
                    "SELECT COUNT(*) FROM votos_diputado WHERE diputado_id=?",
                    (provisional[0],),
                ).fetchone()[0],
            )
        if args.dry_run:
            print("Dry-run: no se modificó la base.")
            return 0

        if provisional is None or provisional[0] == args.diputado_id:
            print("No hay perfil provisional distinto que fusionar.")
        else:
            connection.execute("BEGIN")
            connection.execute(
                "UPDATE votos_diputado SET diputado_id=? WHERE diputado_id=?",
                (args.diputado_id, provisional[0]),
            )
            connection.execute(
                "INSERT OR REPLACE INTO diputados_alias("
                "alias_normalizado,diputado_id,origen,verificado,creado_en"
                ") VALUES(?,?,?,?,?)",
                (
                    alias,
                    args.diputado_id,
                    "revision_manual",
                    1,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                ),
            )
            connection.execute(
                "UPDATE diputados SET revision=NULL WHERE id=?",
                (args.diputado_id,),
            )
            used = connection.execute(
                "SELECT COUNT(*) FROM votos_diputado WHERE diputado_id=?",
                (provisional[0],),
            ).fetchone()[0]
            if used == 0:
                connection.execute(
                    "DELETE FROM diputados WHERE id=?",
                    (provisional[0],),
                )
            connection.commit()
            print("Fusión manual aplicada: votos conservados sin duplicar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
