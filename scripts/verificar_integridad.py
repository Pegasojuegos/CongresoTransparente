"""Read-only integrity verification for schema v8."""

from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def main() -> int:
    db = Path(config.DB_PATH)
    uri = f"file:{db.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        errors: list[str] = []
        version = connection.execute(
            "SELECT valor FROM meta WHERE clave='schema_version'"
        ).fetchone()
        if version is None or str(version[0]) != "8":
            fail(errors, "schema_version no es 8")
        fk = connection.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            fail(errors, f"foreign_key_check: {len(fk)} filas")
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            fail(errors, "integrity_check no devuelve ok")
        if connection.execute(
            "SELECT COUNT(*) FROM votos_diputado WHERE diputado_id IS NULL"
        ).fetchone()[0]:
            fail(errors, "Hay votos_diputado sin diputado_id")
        if connection.execute(
            "SELECT COUNT(*) FROM votos_diputado WHERE grupo_id IS NULL"
        ).fetchone()[0]:
            fail(errors, "Hay votos_diputado sin grupo_id")
        if connection.execute(
            "SELECT COUNT(*) FROM votaciones v "
            "LEFT JOIN sesiones s ON s.id=v.sesion_id "
            "WHERE s.id IS NULL"
        ).fetchone()[0]:
            fail(errors, "Hay votaciones sin sesión")
        if connection.execute(
            "SELECT COUNT(*) FROM votos_diputado "
            "WHERE sentido NOT IN ('si','no','abstencion','no_vota')"
        ).fetchone()[0]:
            fail(errors, "Hay sentidos nominales inválidos")
        for table in (
            "boe_textos",
            "resumenes_boe",
            "resumenes_avisos_error",
        ):
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if not exists:
                fail(errors, f"Falta la tabla {table}")
        if connection.execute(
            "SELECT COUNT(*) FROM resumenes_avisos_error "
            "WHERE resumen_id NOT IN (SELECT id FROM resumenes_boe)"
        ).fetchone()[0]:
            fail(errors, "Hay avisos de error sin resumen asociado")
        for row in connection.execute(
            "SELECT boe_id,hash,tamano,ruta_cache FROM boe_textos"
        ):
            cached = Path(row["ruta_cache"])
            if not cached.is_file():
                fail(errors, f"Falta el texto BOE cacheado {row['boe_id']}")
                continue
            contents = cached.read_bytes()
            if len(contents) != row["tamano"]:
                fail(errors, f"Tamaño de caché no coincide para {row['boe_id']}")
            if hashlib.sha256(contents).hexdigest() != row["hash"]:
                fail(errors, f"Hash de caché no coincide para {row['boe_id']}")
        origin_rows = connection.execute(
            "SELECT nombre FROM diputados WHERE origen='votacion' "
            "ORDER BY nombre"
        ).fetchall()
        if origin_rows:
            print("Perfiles origen=votacion:")
            for row in origin_rows:
                print(row["nombre"])
        if errors:
            for error in errors:
                print("ERROR:", error)
            return 1
        print("Integridad v8 correcta")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
