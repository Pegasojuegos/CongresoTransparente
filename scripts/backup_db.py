"""Create and retain timestamped copies of the SQLite database."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config

LOGGER = logging.getLogger("backup_db")


def backup_database(db_path: Path, backup_dir: Path, retention: int) -> Path:
    if retention < 1:
        raise ValueError("La retención debe ser al menos 1.")
    if not db_path.is_file():
        raise FileNotFoundError(f"Base de datos no encontrada: {db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = backup_dir / f"{db_path.name}.{timestamp}.bak"
    with sqlite3.connect(db_path) as source, sqlite3.connect(backup_path) as destination:
        source.backup(destination)

    pattern = f"{db_path.name}.*.bak"
    copies = sorted(backup_dir.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True)
    for old_copy in copies[retention:]:
        old_copy.unlink()

    LOGGER.info("Copia creada: %s", backup_path)
    return backup_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Copia de seguridad SQLite")
    parser.add_argument("--db", type=Path, default=config.DB_PATH)
    parser.add_argument("--dir", type=Path, default=config.BACKUP_DB_DIR)
    parser.add_argument("--retencion", type=int, default=config.BACKUP_DB_RETENTION)
    args = parser.parse_args()
    try:
        backup_database(args.db, args.dir, args.retencion)
    except (OSError, sqlite3.Error, ValueError, FileNotFoundError) as exc:
        LOGGER.error("No se pudo crear la copia de seguridad: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
