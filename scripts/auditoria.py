"""Read-only audit of the local transparency database."""

from __future__ import annotations

import sqlite3
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
import database
import subprocess

LOGGER = logging.getLogger("auditoria")


def count(connection: sqlite3.Connection, table: str) -> int:
    return int(connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    db_path = Path(config.DB_PATH)
    if not db_path.exists():
        LOGGER.error("Base de datos no encontrada: %s", db_path)
        return

    uri = f"file:{db_path.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        law_count = count(connection, "leyes")
        demo_laws = connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE es_demo = 1"
        ).fetchone()[0]
        demo_votes = connection.execute(
            "SELECT COUNT(*) FROM votaciones WHERE es_demo = 1"
        ).fetchone()[0]

        empty_law_dates = connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE fecha IS NULL OR TRIM(fecha) = ''"
        ).fetchone()[0]
        empty_law_status = connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE estado IS NULL OR TRIM(estado) = ''"
        ).fetchone()[0]
        empty_boe = connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE boe_url IS NULL OR TRIM(boe_url) = ''"
        ).fetchone()[0]

        duplicate_laws = connection.execute(
            "SELECT COUNT(*) FROM ("
            "SELECT expediente FROM leyes GROUP BY expediente HAVING COUNT(*) > 1"
            ")"
        ).fetchone()[0]
        duplicate_votes = connection.execute(
            "SELECT COUNT(*) FROM ("
            "SELECT legislatura, sesion, numero_votacion FROM votaciones "
            "GROUP BY legislatura, sesion, numero_votacion HAVING COUNT(*) > 1"
            ")"
        ).fetchone()[0]
        boe_covered = law_count - empty_boe
        subscribers = count(connection, "suscriptores")
        pending_details = connection.execute(
            "SELECT COUNT(*) FROM votaciones WHERE detalle_estado = 'pendiente'"
        ).fetchone()[0]

    coverage = database.obtener_cobertura()
    LOGGER.info("Número de leyes: %s", law_count)
    LOGGER.info(
        "Cobertura de votaciones: fechas=%s..%s, total=%s, con detalle=%s, "
        "sin detalle=%s, con error=%s, pendientes=%s",
        coverage["primera_fecha"],
        coverage["ultima_fecha"],
        coverage["total"],
        coverage["con_detalle"],
        coverage["sin_detalle"],
        coverage["con_error"],
        pending_details,
    )
    LOGGER.info("Registros demo: leyes=%s, votaciones=%s", demo_laws, demo_votes)
    LOGGER.info(
        "Campos vacíos: leyes sin fecha=%s, sin estado=%s, sin boe_url=%s",
        empty_law_dates,
        empty_law_status,
        empty_boe,
    )
    LOGGER.info("Duplicados: leyes=%s, votaciones=%s", duplicate_laws, duplicate_votes)
    LOGGER.info("Cobertura del cruce BOE: %s/%s", boe_covered, law_count)
    LOGGER.info("Suscriptores conservados: %s", subscribers)
    verifier = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verificar_integridad.py")],
        cwd=ROOT,
        check=False,
    )
    if verifier.returncode != 0:
        raise SystemExit(verifier.returncode)


if __name__ == "__main__":
    main()
