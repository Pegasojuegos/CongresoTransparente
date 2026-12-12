"""SQLite persistence for parliamentary laws, votes, subscribers, and metadata."""

import sqlite3
import logging
import re
import unicodedata
import hashlib
import json
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping
from urllib.parse import urlparse

from config import (
    DB_PATH as DEFAULT_DB_PATH,
    DEMO_MODE,
    DETALLE_MAX_INTENTOS_RED,
    DETALLE_REINTENTO_SIN_DETALLE_HORAS,
    DETALLE_VENTANA_SIN_DETALLE_DIAS,
    MAX_SEGUIMIENTOS,
)
from categorias import categoria_norma, tipo_votacion
from referencias import extraer_referencia, normalizar_busqueda

DB_PATH: str | Path = DEFAULT_DB_PATH
LOGGER = logging.getLogger(__name__)

_DEMO_LAW = {
    "expediente": "demo:ley-iniciativa",
    "titulo": "Registro de demostración: iniciativa legislativa (no es un dato real)",
    "fecha": None,
    "estado": "Demostración",
    "resultado": None,
    "fuente_url": None,
    "boe_url": None,
    "es_demo": 1,
}

_DEMO_VOTES = (
    {
        "expediente": "demo:votacion-aprobada",
        "legislatura": "XV",
        "sesion": 0,
        "numero_votacion": 1,
        "fecha": None,
        "titulo": "Registro de demostración: votación con más votos Sí (no es un dato real)",
        "si": 2,
        "no": 1,
        "abstenciones": 0,
        "resultado": "Aprobada",
        "pdf_url": None,
        "zip_url": None,
        "es_demo": 1,
    },
    {
        "expediente": "demo:votacion-rechazada",
        "legislatura": "XV",
        "sesion": 0,
        "numero_votacion": 2,
        "fecha": None,
        "titulo": "Registro de demostración: votación con más votos No (no es un dato real)",
        "si": 1,
        "no": 2,
        "abstenciones": 0,
        "resultado": "Rechazada",
        "pdf_url": None,
        "zip_url": None,
        "es_demo": 1,
    },
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalize_date(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError("La fecha debe ser texto con formato dd/mm/aaaa o AAAA-MM-DD.")
    try:
        if "/" in value:
            return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError as exc:
        raise ValueError(f"Fecha no válida: {value!r}. Usa dd/mm/aaaa o AAAA-MM-DD.") from exc


@contextmanager
def _connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = Path(db_path) if db_path is not None else Path(DB_PATH)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        with connection:
            yield connection


def _ensure_diputados_alias(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS diputados_alias (
            alias_normalizado TEXT PRIMARY KEY,
            diputado_id INTEGER NOT NULL,
            origen TEXT NOT NULL,
            verificado INTEGER NOT NULL DEFAULT 0 CHECK(verificado IN (0,1)),
            creado_en TEXT NOT NULL,
            FOREIGN KEY(diputado_id) REFERENCES diputados(id)
        )
        """
    )


def _completar_metadatos_votaciones(connection: sqlite3.Connection) -> None:
    import hashlib
    import json

    for row in connection.execute(
        "SELECT id,titulo,detalle_estado,detalle_fuente,detalle_hash "
        "FROM votaciones"
    ).fetchall():
        modalidad = (
            "llamamiento"
            if "(pública por llamamiento)" in str(row["titulo"] or "").casefold()
            else "electronica"
        )
        connection.execute(
            "UPDATE votaciones SET modalidad=? WHERE id=?",
            (modalidad, row["id"]),
        )
        if row["detalle_estado"] == "ok" and not row["detalle_hash"]:
            for cache_file in (Path("data/cache/votaciones")).glob("*.json"):
                try:
                    payload = json.loads(cache_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                info = payload.get("informacion") if isinstance(payload, dict) else None
                if not isinstance(info, dict):
                    continue
                vote = connection.execute(
                    "SELECT sesion,numero_votacion FROM votaciones WHERE id=?",
                    (row["id"],),
                ).fetchone()
                if str(info.get("sesion")) == str(vote["sesion"]) and str(
                    info.get("numeroVotacion")
                ) == str(vote["numero_votacion"]):
                    connection.execute(
                        "UPDATE votaciones SET detalle_fuente='json', "
                        "detalle_hash=?, detalle_extraido_en=? WHERE id=?",
                        (
                            hashlib.sha256(cache_file.read_bytes()).hexdigest(),
                            datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            row["id"],
                        ),
                    )
                    break


def _rellenar_votacion_norma_alta_confianza(
    connection: sqlite3.Connection,
) -> int:
    inserted = 0
    votes = connection.execute(
        "SELECT id,referencia,expediente,titulo FROM votaciones "
        "WHERE es_demo=0"
    ).fetchall()
    for vote in votes:
        candidates = []
        if vote["expediente"]:
            candidates = connection.execute(
                "SELECT id,titulo FROM leyes "
                "WHERE es_demo=0 AND expediente=?",
                (vote["expediente"],),
            ).fetchall()
        if len(candidates) != 1 and vote["referencia"]:
            candidates = connection.execute(
                "SELECT id,titulo FROM leyes "
                "WHERE es_demo=0 AND referencia=?",
                (vote["referencia"],),
            ).fetchall()
            if len(candidates) > 1:
                candidates = [
                    row for row in candidates
                    if _titulo_tiene_referencia_como_sujeto(
                        row["titulo"], vote["referencia"]
                    )
                ]
        if len(candidates) != 1:
            continue
        law = candidates[0]
        if vote["referencia"] and law["titulo"]:
            # Reference match is accepted only for an exact, unique reference.
            role = (
                "convalidacion"
                if "convalid" in str(vote["titulo"] or "").casefold()
                else "otra"
            )
        else:
            role = "otra"
        cursor = connection.execute(
            "INSERT OR IGNORE INTO votacion_norma(votacion_id,norma_id,rol) "
            "VALUES(?,?,?)",
            (vote["id"], law["id"], role),
        )
        inserted += cursor.rowcount
    return inserted


def init_db(db_path: str | Path | None = None) -> None:
    """Create or migrate the schema and optionally seed marked demo records."""
    migrar_db(db_path)


def _backup_before_migration(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        return
    with sqlite3.connect(path) as connection:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'"
        ).fetchone()
        version = 0
        if exists:
            row = connection.execute(
                "SELECT valor FROM meta WHERE clave='schema_version'"
            ).fetchone()
            if row:
                try:
                    version = int(row[0])
                except (TypeError, ValueError):
                    version = 0
    if version >= 10:
        return

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = path.with_name(f"{path.name}.{timestamp}.bak")
    if backup_path.exists():
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        backup_path = path.with_name(f"{path.name}.{timestamp}.bak")
    with closing(sqlite3.connect(path)) as source:
        checkpoint = source.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint and checkpoint[0]:
            raise RuntimeError("No se pudo completar wal_checkpoint(TRUNCATE).")
        before = _logical_database_sums(source)
        with closing(sqlite3.connect(backup_path)) as backup:
            source.backup(backup)
            integrity = backup.execute("PRAGMA integrity_check").fetchone()
            after = _logical_database_sums(backup)
        if integrity is None or integrity[0] != "ok" or before != after:
            raise RuntimeError(
                f"La copia SQLite no pasó la verificación lógica: {backup_path}"
            )


def _logical_database_sums(connection: sqlite3.Connection) -> dict[str, tuple[int, str]]:
    result: dict[str, tuple[int, str]] = {}
    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    for (table,) in tables:
        escaped = table.replace('"', '""')
        cursor = connection.execute(f'SELECT * FROM "{escaped}"')
        serialized_rows = []
        for row in cursor:
            values = [
                value.hex() if isinstance(value, bytes) else value
                for value in row
            ]
            serialized_rows.append(
                json.dumps(
                    values,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    default=str,
                )
            )
        digest = hashlib.sha256()
        for serialized in sorted(serialized_rows):
            digest.update(serialized.encode("utf-8"))
            digest.update(b"\n")
        result[table] = (len(serialized_rows), digest.hexdigest())
    return result


def _column_names(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}


def _actualizar_schema_version(connection: sqlite3.Connection, version: int) -> None:
    row = connection.execute(
        "SELECT valor FROM meta WHERE clave='schema_version'"
    ).fetchone()
    try:
        current = int(row[0]) if row else 0
    except (TypeError, ValueError):
        current = 0
    if current < version:
        connection.execute(
            "INSERT INTO meta(clave,valor) VALUES('schema_version',?) "
            "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
            (str(version),),
        )


def migrar_db(db_path: str | Path | None = None) -> None:
    """Idempotently migrate the database without losing laws, subscribers or metadata."""
    path = Path(db_path) if db_path is not None else Path(DB_PATH)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
        _backup_before_migration(path)

    with _connection(path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS leyes (
                id INTEGER PRIMARY KEY,
                expediente TEXT UNIQUE NOT NULL,
                titulo TEXT,
                fecha TEXT,
                estado TEXT,
                resultado TEXT,
                fuente_url TEXT,
                boe_url TEXT,
                boe_id TEXT,
                boe_fecha TEXT,
                boe_detectado_en TEXT,
                referencia TEXT,
                categoria TEXT,
                es_demo INTEGER DEFAULT 0,
                actualizado_en TEXT
            );
            CREATE TABLE IF NOT EXISTS suscriptores (
                chat_id INTEGER PRIMARY KEY,
                creado_en TEXT
            );
            CREATE TABLE IF NOT EXISTS seguimientos (
                chat_id INTEGER NOT NULL,
                norma_id INTEGER NOT NULL,
                creado_en TEXT NOT NULL,
                UNIQUE (chat_id, norma_id)
            );
            CREATE TABLE IF NOT EXISTS avisos_enviados (
                chat_id INTEGER NOT NULL,
                evento_clave TEXT NOT NULL,
                enviado_en TEXT NOT NULL,
                UNIQUE (chat_id, evento_clave)
            );
            CREATE TABLE IF NOT EXISTS meta (
                clave TEXT PRIMARY KEY,
                valor TEXT
            );
            """
        )
        law_columns = _column_names(connection, "leyes")
        for column, definition in (
            ("numero_ley", "TEXT"),
            ("numero_boletin", "TEXT"),
            ("fecha_boletin", "TEXT"),
            ("referencia", "TEXT"),
            ("categoria", "TEXT"),
            ("boe_id", "TEXT"),
            ("boe_fecha", "TEXT"),
            ("boe_detectado_en", "TEXT"),
        ):
            if column not in law_columns:
                connection.execute(
                    f"ALTER TABLE leyes ADD COLUMN {column} {definition}"
                )

        old_votaciones = _column_names(connection, "votaciones")
        if not old_votaciones or not {
            "legislatura",
            "sesion",
            "numero_votacion",
        }.issubset(old_votaciones):
            connection.executescript(
                """
                DROP TABLE IF EXISTS votos_diputado;
                DROP TABLE IF EXISTS votos_grupo;
                DROP TABLE IF EXISTS votaciones;
                CREATE TABLE votaciones (
                    id INTEGER PRIMARY KEY,
                    legislatura TEXT,
                    sesion INTEGER,
                    numero_votacion INTEGER,
                    fecha TEXT,
                    expediente TEXT,
                    titulo TEXT,
                    si INTEGER,
                    no INTEGER,
                    abstenciones INTEGER,
                    no_votan INTEGER,
                    presentes INTEGER,
                    resultado TEXT,
                    referencia TEXT,
                    tipo_votacion TEXT,
                    pdf_url TEXT,
                    detalle_pdf_url TEXT,
                    diario_url TEXT,
                    xml_url TEXT,
                    json_url TEXT,
                    zip_url TEXT,
                    detalle_estado TEXT NOT NULL DEFAULT 'pendiente',
                    detalle_intentos INTEGER NOT NULL DEFAULT 0,
                    detalle_error TEXT,
                    detalle_ultimo_intento TEXT,
                    es_demo INTEGER NOT NULL DEFAULT 0,
                    actualizado_en TEXT,
                    UNIQUE (legislatura, sesion, numero_votacion)
                );
                """
            )

        vote_columns = _column_names(connection, "votaciones")
        for column, definition in (
            ("detalle_pdf_url", "TEXT"),
            ("diario_url", "TEXT"),
            ("detalle_ultimo_intento", "TEXT"),
            ("referencia", "TEXT"),
            ("tipo_votacion", "TEXT"),
        ):
            if column not in vote_columns:
                connection.execute(
                    f"ALTER TABLE votaciones ADD COLUMN {column} {definition}"
                )
        legacy_columns = _column_names(connection, "votaciones")
        selected_columns = [
            column
            for column in ("pdf_url", "detalle_url", "detalle_pdf_url", "diario_url")
            if column in legacy_columns
        ]
        rows = connection.execute(
            "SELECT id, " + ", ".join(selected_columns) + " FROM votaciones"
        ).fetchall()
        for row in rows:
            candidates = (
                row["detalle_pdf_url"] if "detalle_pdf_url" in legacy_columns else None,
                row["pdf_url"] if "pdf_url" in legacy_columns else None,
                row["detalle_url"] if "detalle_url" in legacy_columns else None,
            )
            detail_pdf_url = (
                row["detalle_pdf_url"] if "detalle_pdf_url" in legacy_columns else None
            )
            diario_url = row["diario_url"] if "diario_url" in legacy_columns else None
            for candidate in candidates:
                category = _clasificar_url_votacion(candidate)
                if category == "detalle_pdf_url" and not detail_pdf_url:
                    detail_pdf_url = candidate
                elif category == "diario_url" and not diario_url:
                    diario_url = candidate
            legacy_pdf_url = (
                detail_pdf_url
                if detail_pdf_url
                else None
            )
            connection.execute(
                "UPDATE votaciones SET detalle_pdf_url=?, diario_url=?, pdf_url=? "
                "WHERE id=?",
                (detail_pdf_url, diario_url, legacy_pdf_url, row["id"]),
            )

        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS votos_grupo (
                votacion_id INTEGER NOT NULL,
                grupo TEXT NOT NULL,
                si INTEGER NOT NULL DEFAULT 0,
                no INTEGER NOT NULL DEFAULT 0,
                abstenciones INTEGER NOT NULL DEFAULT 0,
                no_votan INTEGER NOT NULL DEFAULT 0,
                total INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (votacion_id, grupo),
                FOREIGN KEY (votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS diputados (
                id INTEGER PRIMARY KEY,
                legislatura TEXT NOT NULL,
                nombre TEXT NOT NULL,
                nombre_normalizado TEXT NOT NULL,
                circunscripcion TEXT,
                formacion_electoral TEXT,
                fecha_alta TEXT,
                fecha_condicion_plena TEXT,
                fecha_alta_grupo TEXT,
                fecha_baja TEXT,
                fecha_baja_grupo TEXT,
                estado TEXT NOT NULL DEFAULT 'activo',
                grupo TEXT,
                biografia TEXT
            );
            CREATE TABLE IF NOT EXISTS votos_diputado (
                votacion_id INTEGER NOT NULL,
                diputado_nombre TEXT NOT NULL,
                grupo TEXT,
                sentido TEXT NOT NULL,
                telematico INTEGER NOT NULL DEFAULT 0,
                diputado_id INTEGER,
                PRIMARY KEY (votacion_id, diputado_nombre, sentido),
                FOREIGN KEY (votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE,
                FOREIGN KEY (diputado_id) REFERENCES diputados(id)
            );
            CREATE INDEX IF NOT EXISTS idx_votaciones_fecha ON votaciones(fecha);
            CREATE INDEX IF NOT EXISTS idx_votaciones_expediente ON votaciones(expediente);
            CREATE INDEX IF NOT EXISTS idx_leyes_referencia ON leyes(referencia);
            CREATE INDEX IF NOT EXISTS idx_votaciones_referencia ON votaciones(referencia);
            CREATE INDEX IF NOT EXISTS idx_votos_diputado_diputado ON votos_diputado(diputado_id, votacion_id);
            CREATE INDEX IF NOT EXISTS idx_seguimientos_chat ON seguimientos(chat_id);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_diputados_legislatura_nombre
                ON diputados(legislatura, nombre_normalizado);
            """
        )
        diputado_columns = _column_names(connection, "diputados")
        for column, definition in (
            ("fecha_baja", "TEXT"),
            ("fecha_baja_grupo", "TEXT"),
            ("estado", "TEXT NOT NULL DEFAULT 'activo'"),
        ):
            if column not in diputado_columns:
                connection.execute(
                    f"ALTER TABLE diputados ADD COLUMN {column} {definition}"
                )

        connection.execute("DELETE FROM leyes WHERE es_demo = 1")
        connection.execute("DELETE FROM votaciones WHERE es_demo = 1")
        for row in connection.execute(
            "SELECT id, titulo, estado FROM leyes"
        ).fetchall():
            connection.execute(
                "UPDATE leyes SET referencia = ?, categoria = ? WHERE id = ?",
                (
                    extraer_referencia(row["titulo"]),
                    categoria_norma(row["estado"]),
                    row["id"],
                ),
            )
        for row in connection.execute(
            "SELECT id, titulo FROM votaciones"
        ).fetchall():
            connection.execute(
                "UPDATE votaciones SET referencia = ?, tipo_votacion = ? WHERE id = ?",
                (
                    extraer_referencia(row["titulo"]),
                    tipo_votacion(row["titulo"]),
                    row["id"],
                ),
            )
        connection.execute(
            "INSERT INTO meta (clave, valor) VALUES ('schema_version', '6') "
            "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor"
        )
        _revalidar_detalles_guardados(connection)

        _migrar_v7(connection)
        _migrar_v8(connection)
        _migrar_v9(connection)
        _migrar_v10(connection)
        count = connection.execute(
            "SELECT (SELECT COUNT(*) FROM leyes) + "
            "(SELECT COUNT(*) FROM votaciones)"
        ).fetchone()[0]
        if DEMO_MODE and count == 0:
            _guardar_ley(connection, _DEMO_LAW)
            for vote in _DEMO_VOTES:
                _guardar_votacion(connection, vote)
        _ensure_diputados_alias(connection)
        _completar_metadatos_votaciones(connection)
        _rellenar_votacion_norma_alta_confianza(connection)


def _migrar_v7(connection: sqlite3.Connection) -> None:
    """Migrate the nominal model to schema v7 in one transaction."""
    if _column_names(connection, "votaciones") and "sesion_id" in _column_names(connection, "votaciones"):
        _actualizar_schema_version(connection, 7)
        return

    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA defer_foreign_keys=ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS sesiones (
            id INTEGER PRIMARY KEY,
            legislatura TEXT NOT NULL,
            numero INTEGER NOT NULL,
            fecha TEXT,
            zip_url TEXT,
            diario_url TEXT,
            UNIQUE (legislatura, numero)
        );
        CREATE TABLE IF NOT EXISTS grupos (
            id INTEGER PRIMARY KEY,
            legislatura TEXT NOT NULL,
            sigla TEXT NOT NULL,
            nombre_oficial TEXT,
            UNIQUE (legislatura, sigla)
        );
        CREATE TABLE IF NOT EXISTS grupos_alias (
            id INTEGER PRIMARY KEY,
            grupo_id INTEGER NOT NULL,
            alias TEXT NOT NULL,
            UNIQUE(grupo_id, alias),
            FOREIGN KEY(grupo_id) REFERENCES grupos(id)
        );
        CREATE TABLE IF NOT EXISTS votacion_norma (
            votacion_id INTEGER NOT NULL,
            norma_id INTEGER NOT NULL,
            rol TEXT NOT NULL CHECK(rol IN ('convalidacion','tramitacion_proyecto_ley','otra')),
            PRIMARY KEY(votacion_id, norma_id),
            FOREIGN KEY(votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE,
            FOREIGN KEY(norma_id) REFERENCES leyes(id) ON DELETE CASCADE
        );
        """
    )

    leg_rows = connection.execute(
        "SELECT DISTINCT legislatura, sesion, fecha, zip_url, diario_url "
        "FROM votaciones WHERE sesion IS NOT NULL"
    ).fetchall()
    for row in leg_rows:
        connection.execute(
            "INSERT OR IGNORE INTO sesiones(legislatura,numero,fecha,zip_url,diario_url) "
            "VALUES(?,?,?,?,?)",
            (row["legislatura"] or "XV", row["sesion"], row["fecha"],
             row["zip_url"], row["diario_url"]),
        )

    alias_map = {
        "GP": "Grupo Parlamentario Popular en el Congreso",
        "GS": "Grupo Parlamentario Socialista",
        "GVOX": "Grupo Parlamentario VOX",
        "SUMAR": "Grupo Parlamentario Plurinacional SUMAR",
        "GCUP": "Grupo Parlamentario de Esquerra Republicana-EH Bildu",
        "GER": "Grupo Parlamentario Republicano",
        "GEP": "Grupo Parlamentario Euskal Herria Bildu",
        "GPlu": "Grupo Parlamentario Mixto",
        "Mixto": "Grupo Parlamentario Mixto",
    }
    source_groups = connection.execute(
        "SELECT DISTINCT grupo FROM votos_grupo WHERE grupo IS NOT NULL "
        "UNION SELECT DISTINCT grupo FROM votos_diputado WHERE grupo IS NOT NULL"
    ).fetchall()
    for (text,) in ((row[0],) for row in source_groups):
        sigla = str(text).strip()
        leg = "XV"
        official = alias_map.get(sigla, sigla)
        connection.execute(
            "INSERT INTO grupos(legislatura,sigla,nombre_oficial) "
            "VALUES(?,?,?) ON CONFLICT(legislatura,sigla) "
            "DO UPDATE SET nombre_oficial=excluded.nombre_oficial",
            (leg, sigla, official),
        )
        gid = connection.execute(
            "SELECT id FROM grupos WHERE legislatura=? AND sigla=?",
            (leg, sigla),
        ).fetchone()[0]
        connection.execute(
            "INSERT OR IGNORE INTO grupos_alias(grupo_id,alias) VALUES(?,?)",
            (gid, sigla),
        )
    # Official names also appear as source text in the PDF.
    for sigla, official in alias_map.items():
        gid_row = connection.execute(
            "SELECT id FROM grupos WHERE legislatura='XV' AND sigla=?",
            (sigla,),
        ).fetchone()
        if gid_row:
            connection.execute(
                "INSERT OR IGNORE INTO grupos_alias(grupo_id,alias) VALUES(?,?)",
                (gid_row[0], official),
            )

    connection.executescript(
        """
        ALTER TABLE votos_diputado RENAME TO votos_diputado_v6;
        ALTER TABLE votos_grupo RENAME TO votos_grupo_v6;
        ALTER TABLE votaciones RENAME TO votaciones_v6;
        """
    )
    connection.executescript(
        """
        CREATE TABLE votaciones (
            id INTEGER PRIMARY KEY,
            legislatura TEXT NOT NULL,
            sesion INTEGER NOT NULL,
            numero_votacion INTEGER NOT NULL,
            sesion_id INTEGER NOT NULL,
            fecha TEXT,
            expediente TEXT,
            titulo TEXT,
            si INTEGER,
            no INTEGER,
            abstenciones INTEGER,
            no_votan INTEGER,
            presentes INTEGER,
            resultado TEXT,
            referencia TEXT,
            tipo_votacion TEXT,
            pdf_url TEXT,
            detalle_pdf_url TEXT,
            diario_url TEXT,
            xml_url TEXT,
            json_url TEXT,
            zip_url TEXT,
            detalle_estado TEXT NOT NULL DEFAULT 'pendiente',
            detalle_intentos INTEGER NOT NULL DEFAULT 0,
            detalle_error TEXT,
            detalle_ultimo_intento TEXT,
            detalle_fuente TEXT,
            detalle_hash TEXT,
            detalle_extraido_en TEXT,
            modalidad TEXT CHECK(modalidad IN ('electronica','llamamiento')),
            es_demo INTEGER NOT NULL DEFAULT 0,
            actualizado_en TEXT,
            UNIQUE (legislatura, sesion, numero_votacion),
            FOREIGN KEY(sesion_id) REFERENCES sesiones(id)
        );
        """
    )
    connection.execute("DROP TABLE IF EXISTS votacion_norma")
    connection.execute(
        """
        CREATE TABLE votacion_norma (
            votacion_id INTEGER NOT NULL,
            norma_id INTEGER NOT NULL,
            rol TEXT NOT NULL CHECK(rol IN ('convalidacion','tramitacion_proyecto_ley','otra')),
            PRIMARY KEY(votacion_id, norma_id),
            FOREIGN KEY(votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE,
            FOREIGN KEY(norma_id) REFERENCES leyes(id) ON DELETE CASCADE
        )
        """
    )
    old_vote_columns = _column_names(connection, "votaciones_v6")
    selected = [c for c in (
        "legislatura","sesion","numero_votacion","fecha","expediente","titulo","si","no",
        "abstenciones","no_votan","presentes","resultado","referencia","tipo_votacion",
        "pdf_url","detalle_pdf_url","diario_url","xml_url","json_url","zip_url",
        "detalle_estado","detalle_intentos","detalle_error","detalle_ultimo_intento",
        "es_demo","actualizado_en",
    ) if c in old_vote_columns]
    old_rows = connection.execute(
        "SELECT id, " + ", ".join(selected) + " FROM votaciones_v6"
    ).fetchall()
    for row in old_rows:
        leg = row["legislatura"] or "XV"
        ses = row["sesion"]
        session = connection.execute(
            "SELECT id FROM sesiones WHERE legislatura=? AND numero=?",
            (leg, ses),
        ).fetchone()
        sid = session[0] if session else None
        if sid is None:
            session = connection.execute(
                "INSERT INTO sesiones(legislatura,numero,fecha,zip_url,diario_url) "
                "VALUES(?,?,?,?,?)",
                (leg, ses, row["fecha"], row["zip_url"], row["diario_url"]),
            )
            sid = session.lastrowid
        connection.execute(
            """
            INSERT INTO votaciones(
              id,legislatura,sesion,numero_votacion,sesion_id,fecha,expediente,titulo,
              si,no,abstenciones,no_votan,presentes,resultado,referencia,tipo_votacion,
              pdf_url,detalle_pdf_url,diario_url,xml_url,json_url,zip_url,
              detalle_estado,detalle_intentos,detalle_error,detalle_ultimo_intento,
              es_demo,actualizado_en
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                row["id"], leg, ses, row["numero_votacion"], sid, row["fecha"],
                row["expediente"], row["titulo"], row["si"], row["no"],
                row["abstenciones"], row["no_votan"], row["presentes"], row["resultado"],
                row["referencia"], row["tipo_votacion"], row["pdf_url"],
                row["detalle_pdf_url"], row["diario_url"], row["xml_url"], row["json_url"],
                row["zip_url"], row["detalle_estado"], row["detalle_intentos"],
                row["detalle_error"], row["detalle_ultimo_intento"], row["es_demo"],
                row["actualizado_en"],
            ),
        )

    connection.executescript(
        """
        ALTER TABLE diputados RENAME TO diputados_v6;
        """
    )
    connection.executescript(
        """
        CREATE TABLE diputados (
            id INTEGER PRIMARY KEY,
            legislatura TEXT NOT NULL,
            nombre TEXT NOT NULL,
            nombre_normalizado TEXT NOT NULL,
            circunscripcion TEXT,
            formacion_electoral TEXT,
            fecha_alta TEXT,
            fecha_condicion_plena TEXT,
            fecha_alta_grupo TEXT,
            fecha_baja TEXT,
            fecha_baja_grupo TEXT,
            estado TEXT,
            grupo TEXT,
            biografia TEXT,
            origen TEXT NOT NULL CHECK(origen IN ('opendata','votacion')) DEFAULT 'opendata',
            revision TEXT CHECK(revision IS NULL OR revision='por_revisar'),
            UNIQUE(legislatura,nombre_normalizado)
        );
        """
    )
    # Copy profiles.
    old_dep_columns = _column_names(connection, "diputados_v6")
    dep_fields = [c for c in (
        "id","legislatura","nombre","nombre_normalizado","circunscripcion",
        "formacion_electoral","fecha_alta","fecha_condicion_plena","fecha_alta_grupo",
        "fecha_baja","fecha_baja_grupo","estado","grupo","biografia",
    ) if c in old_dep_columns]
    dep_rows = connection.execute(
        "SELECT " + ", ".join(dep_fields) + " FROM diputados_v6"
    ).fetchall()
    for row in dep_rows:
        values = dict(row)
        connection.execute(
            """
            INSERT INTO diputados(
              id,legislatura,nombre,nombre_normalizado,circunscripcion,formacion_electoral,
              fecha_alta,fecha_condicion_plena,fecha_alta_grupo,fecha_baja,fecha_baja_grupo,
              estado,grupo,biografia,origen,revision
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'opendata', NULL)
            """,
            (
                values["id"], values.get("legislatura") or "XV", values["nombre"],
                values["nombre_normalizado"], values.get("circunscripcion"),
                values.get("formacion_electoral"), values.get("fecha_alta"),
                values.get("fecha_condicion_plena"), values.get("fecha_alta_grupo"),
                values.get("fecha_baja"), values.get("fecha_baja_grupo"),
                values.get("estado"), values.get("grupo"), values.get("biografia"),
            ),
        )
    connection.executescript(
        """
        CREATE TABLE votos_grupo (
            votacion_id INTEGER NOT NULL,
            grupo_id INTEGER NOT NULL,
            si INTEGER NOT NULL DEFAULT 0,
            no INTEGER NOT NULL DEFAULT 0,
            abstenciones INTEGER NOT NULL DEFAULT 0,
            no_votan INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(votacion_id,grupo_id),
            FOREIGN KEY(votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE,
            FOREIGN KEY(grupo_id) REFERENCES grupos(id)
        );
        CREATE TABLE votos_diputado (
            votacion_id INTEGER NOT NULL,
            diputado_id INTEGER NOT NULL,
            grupo_id INTEGER,
            grupo_origen TEXT NOT NULL CHECK(grupo_origen IN ('fuente','padron')),
            sentido TEXT NOT NULL CHECK(sentido IN ('si','no','abstencion','no_vota')),
            telematico INTEGER NOT NULL DEFAULT 0,
            telematico_origen TEXT CHECK(telematico_origen IN ('pdf','asiento_-1')),
            asiento_fuente TEXT,
            diputado_nombre TEXT,
            PRIMARY KEY(votacion_id,diputado_id),
            FOREIGN KEY(votacion_id) REFERENCES votaciones(id) ON DELETE CASCADE,
            FOREIGN KEY(diputado_id) REFERENCES diputados(id),
            FOREIGN KEY(grupo_id) REFERENCES grupos(id)
        );
        CREATE INDEX IF NOT EXISTS idx_votos_diputado_diputado ON votos_diputado(diputado_id,votacion_id);
        CREATE INDEX IF NOT EXISTS idx_votos_diputado_votacion_grupo_sentido ON votos_diputado(votacion_id,grupo_id,sentido);
        CREATE INDEX IF NOT EXISTS idx_votaciones_fecha ON votaciones(fecha);
        CREATE INDEX IF NOT EXISTS idx_votaciones_sesion ON votaciones(sesion_id);
        CREATE INDEX IF NOT EXISTS idx_votacion_norma_norma ON votacion_norma(norma_id);
        CREATE INDEX IF NOT EXISTS idx_votacion_norma_votacion ON votacion_norma(votacion_id);
        CREATE INDEX IF NOT EXISTS idx_diputados_legislatura_nombre ON diputados(legislatura,nombre_normalizado);
        """
    )
    # Copy group totals and reconcile nominal deputy rows before removing v6 tables.
    for row in connection.execute(
        "SELECT votacion_id, grupo, si, no, abstenciones, no_votan, total "
        "FROM votos_grupo_v6"
    ).fetchall():
        gid_row = connection.execute(
            "SELECT id FROM grupos WHERE legislatura='XV' AND sigla=?",
            (row["grupo"],),
        ).fetchone()
        if gid_row is None:
            gid = connection.execute(
                "INSERT INTO grupos(legislatura,sigla,nombre_oficial) "
                "VALUES('XV',?,?)",
                (row["grupo"], row["grupo"]),
            ).lastrowid
        else:
            gid = gid_row[0]
        connection.execute(
            """
            INSERT INTO votos_grupo(
              votacion_id,grupo_id,si,no,abstenciones,no_votan,total
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (row["votacion_id"], gid, row["si"], row["no"],
             row["abstenciones"], row["no_votan"], row["total"]),
        )

    for row in connection.execute(
        "SELECT votacion_id,diputado_nombre,grupo,sentido,telematico,diputado_id "
        "FROM votos_diputado_v6"
    ).fetchall():
        name = str(row["diputado_nombre"] or "").strip()
        normalized = _normalizar_nombre_diputado(name)
        candidates = connection.execute(
            "SELECT id FROM diputados WHERE legislatura='XV' AND nombre_normalizado=?",
            (normalized,),
        ).fetchall()
        if len(candidates) == 1:
            diputado_id = candidates[0][0]
        else:
            revision = "por_revisar" if name.casefold().startswith("cuesta rodriguez") else None
            existing = connection.execute(
                "SELECT id FROM diputados WHERE legislatura='XV' AND nombre_normalizado=?",
                (normalized,),
            ).fetchone()
            if existing:
                diputado_id = existing[0]
            else:
                diputado_id = connection.execute(
                    """
                    INSERT INTO diputados(
                      legislatura,nombre,nombre_normalizado,estado,origen,revision
                    ) VALUES('XV',?,?,NULL,'votacion',?)
                    """,
                    (name, normalized, revision),
                ).lastrowid
        gid_row = connection.execute(
            "SELECT id FROM grupos WHERE legislatura='XV' AND sigla=?",
            (row["grupo"],),
        ).fetchone()
        gid = gid_row[0] if gid_row else None
        sentido = str(row["sentido"]).strip().casefold()
        if sentido in ("sí", "si"):
            sentido = "si"
        elif sentido in ("no",):
            sentido = "no"
        elif sentido in ("abstención", "abstencion"):
            sentido = "abstencion"
        else:
            sentido = "no_vota"
        connection.execute(
            """
            INSERT OR IGNORE INTO votos_diputado(
              votacion_id,diputado_id,grupo_id,grupo_origen,sentido,
              telematico,telematico_origen,asiento_fuente,diputado_nombre
            ) VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (row["votacion_id"], diputado_id, gid,
             "fuente" if gid is not None else "fuente", sentido,
             int(row["telematico"] or 0), None, None, name),
        )

    connection.execute("DROP TABLE votos_diputado_v6")
    connection.execute("DROP TABLE votos_grupo_v6")
    connection.execute("DROP TABLE votaciones_v6")
    connection.execute("DROP TABLE diputados_v6")
    connection.execute(
        "UPDATE diputados SET revision='por_revisar' "
        "WHERE nombre_normalizado='cuesta rodriguez maria del socorro'"
    )
    _actualizar_schema_version(connection, 7)


def _migrar_v8(connection: sqlite3.Connection) -> None:
    """Add BOE text, generated-summary, and anonymous error-report storage."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS boe_textos (
            boe_id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            hash TEXT NOT NULL,
            descargado_en TEXT NOT NULL,
            tamano INTEGER NOT NULL CHECK(tamano >= 0),
            ruta_cache TEXT NOT NULL,
            tiene_preambulo INTEGER NOT NULL CHECK(tiene_preambulo IN (0,1)),
            n_articulos INTEGER NOT NULL CHECK(n_articulos >= 0)
        );
        CREATE TABLE IF NOT EXISTS resumenes_boe (
            id INTEGER PRIMARY KEY,
            norma_id INTEGER NOT NULL,
            boe_id TEXT NOT NULL,
            texto_hash TEXT NOT NULL,
            modelo TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            base TEXT NOT NULL CHECK(base IN ('completo','preambulo_indice','por_bloques')),
            contenido_json TEXT NOT NULL,
            estado TEXT NOT NULL CHECK(estado IN ('ok','rechazado','error')),
            motivo_rechazo TEXT,
            generado_en TEXT NOT NULL,
            duracion_s REAL NOT NULL CHECK(duracion_s >= 0),
            num_ctx INTEGER NOT NULL CHECK(num_ctx > 0),
            prompt_eval_count INTEGER NOT NULL DEFAULT 0 CHECK(prompt_eval_count >= 0),
            prompt_eval_duration_s REAL NOT NULL DEFAULT 0 CHECK(prompt_eval_duration_s >= 0),
            prompt_eval_tps REAL NOT NULL DEFAULT 0 CHECK(prompt_eval_tps >= 0),
            eval_count INTEGER NOT NULL DEFAULT 0 CHECK(eval_count >= 0),
            eval_duration_s REAL NOT NULL DEFAULT 0 CHECK(eval_duration_s >= 0),
            eval_tps REAL NOT NULL DEFAULT 0 CHECK(eval_tps >= 0),
            comprobaciones_json TEXT NOT NULL DEFAULT '[]',
            UNIQUE(norma_id, texto_hash, modelo, prompt_version),
            FOREIGN KEY(norma_id) REFERENCES leyes(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_resumenes_boe_norma
            ON resumenes_boe(norma_id, generado_en DESC);
        CREATE TABLE IF NOT EXISTS resumenes_avisos_error (
            id INTEGER PRIMARY KEY,
            resumen_id INTEGER NOT NULL,
            creado_en TEXT NOT NULL,
            FOREIGN KEY(resumen_id) REFERENCES resumenes_boe(id) ON DELETE CASCADE
        );
        """
    )
    _actualizar_schema_version(connection, 8)


def _migrar_v9(connection: sqlite3.Connection) -> None:
    """Persist initiative titles and cache title-only model explanations."""
    if "titulo_iniciativa" not in _column_names(connection, "votaciones"):
        connection.execute("ALTER TABLE votaciones ADD COLUMN titulo_iniciativa TEXT")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS explicaciones_titulo (
            id INTEGER PRIMARY KEY,
            texto_hash TEXT NOT NULL,
            titulo_normalizado TEXT NOT NULL,
            contexto TEXT NOT NULL,
            modelo TEXT NOT NULL,
            prompt_version TEXT NOT NULL,
            glosario_version TEXT NOT NULL,
            contenido TEXT NOT NULL DEFAULT '',
            estado TEXT NOT NULL CHECK(estado IN ('ok','rechazado','error')),
            motivo_rechazo TEXT,
            comprobaciones_fallidas TEXT NOT NULL DEFAULT '[]',
            generado_en TEXT NOT NULL,
            duracion_s REAL NOT NULL CHECK(duracion_s >= 0),
            UNIQUE(texto_hash, modelo, prompt_version, glosario_version)
        );
        CREATE INDEX IF NOT EXISTS idx_explicaciones_titulo_estado
            ON explicaciones_titulo(estado, generado_en DESC);
        CREATE TABLE IF NOT EXISTS explicaciones_avisos_error (
            id INTEGER PRIMARY KEY,
            explicacion_id INTEGER NOT NULL,
            creado_en TEXT NOT NULL,
            FOREIGN KEY(explicacion_id) REFERENCES explicaciones_titulo(id)
                ON DELETE CASCADE
        );
        """
    )
    _backfill_titulos_iniciativa(connection)
    _actualizar_schema_version(connection, 9)


def _migrar_v10(connection: sqlite3.Connection) -> None:
    """Persist temporary per-chat requests for title explanations."""
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS explicaciones_solicitudes (
            id INTEGER PRIMARY KEY,
            chat_id INTEGER NOT NULL,
            texto_hash TEXT NOT NULL,
            origen TEXT NOT NULL,
            creado_en TEXT NOT NULL,
            estado TEXT NOT NULL DEFAULT 'pendiente'
                CHECK(estado IN ('pendiente','procesando')),
            UNIQUE(chat_id, texto_hash)
        );
        CREATE INDEX IF NOT EXISTS idx_explicaciones_solicitudes_pendientes
            ON explicaciones_solicitudes(estado, creado_en);
        CREATE INDEX IF NOT EXISTS idx_explicaciones_solicitudes_hash
            ON explicaciones_solicitudes(texto_hash, creado_en);
        """
    )
    connection.execute(
        "UPDATE explicaciones_solicitudes SET estado='pendiente' "
        "WHERE estado='procesando'"
    )
    _actualizar_schema_version(connection, 10)


def _backfill_titulos_iniciativa(connection: sqlite3.Connection) -> None:
    import json

    cache_dir = Path(__file__).resolve().parent / "data" / "cache" / "votaciones"
    if cache_dir.is_dir():
        for cache_file in sorted(cache_dir.glob("*.json")):
            try:
                payload = json.loads(cache_file.read_text(encoding="utf-8"))
                info = payload.get("informacion", {})
                if not isinstance(info, dict):
                    continue
                title = info.get("textoExpediente")
                if not isinstance(title, str) or not title.strip():
                    continue
                session = info.get("sesion")
                number = info.get("numeroVotacion")
                if session is None or number is None:
                    continue
                connection.execute(
                    "UPDATE votaciones SET titulo_iniciativa=? "
                    "WHERE sesion=? AND numero_votacion=? "
                    "AND (titulo_iniciativa IS NULL OR titulo_iniciativa='')",
                    (re.sub(r"\s+", " ", title).strip(), int(session), int(number)),
                )
            except (
                OSError,
                json.JSONDecodeError,
                AttributeError,
                TypeError,
                ValueError,
            ) as exc:
                LOGGER.warning(
                    "No se pudo usar la caché local %s para el título de iniciativa: %s",
                    cache_file.name,
                    exc,
                )
                continue

    heading_re = re.compile(
        r"^(?:punto\s+(?:[ivxlcdm]+|\d+|(?:u|ú)nico)\.?|"
        r"votaci[oó]n\s+separada\s+por\s+puntos\.?)$",
        re.IGNORECASE,
    )
    for row in connection.execute(
        "SELECT id,titulo FROM votaciones "
        "WHERE titulo_iniciativa IS NULL OR titulo_iniciativa=''"
    ).fetchall():
        parts = [part.strip() for part in str(row["titulo"] or "").split(" · ")]
        candidates = []
        for index, part in enumerate(parts):
            if heading_re.fullmatch(part) or re.match(
                r"^[IVXLCDM]+\.\s+", part, re.IGNORECASE
            ):
                continue
            if re.match(r"^punto\s+(?:u|ú)nico\.?\s*", part, re.IGNORECASE) and any(
                not heading_re.fullmatch(later) for later in parts[index + 1:]
            ):
                continue
            candidates.append(part)
        if len(candidates) < len(parts) and candidates:
            initiative = candidates[-1]
            initiative = re.sub(
                r"\s*\(Pública por llamamiento\)\s*$",
                "",
                initiative,
                flags=re.IGNORECASE,
            ).strip()
            if not re.fullmatch(r"punto\s+\d+\.?", initiative, re.IGNORECASE):
                connection.execute(
                    "UPDATE votaciones SET titulo_iniciativa=? WHERE id=?",
                    (initiative, row["id"]),
                )


def _values(record: Mapping[str, Any] | None, fields: tuple[str, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
    if record is None:
        values = dict(kwargs)
    else:
        if kwargs:
            raise TypeError("Pasa un diccionario o campos nombrados, no ambos.")
        values = dict(record)
    missing = [field for field in fields if field not in values]
    if missing:
        raise ValueError(f"Faltan campos obligatorios para guardar el registro: {', '.join(missing)}.")
    return values


def _guardar_ley(connection: sqlite3.Connection, values: Mapping[str, Any]) -> None:
    connection.execute(
        """
        INSERT INTO leyes (
            expediente, titulo, fecha, estado, resultado, fuente_url, boe_url,
            boe_id, boe_fecha, boe_detectado_en,
            numero_ley, numero_boletin, fecha_boletin, referencia, categoria,
            es_demo, actualizado_en
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(expediente) DO UPDATE SET
            titulo = excluded.titulo,
            fecha = excluded.fecha,
            estado = excluded.estado,
            resultado = excluded.resultado,
            fuente_url = excluded.fuente_url,
            boe_url = CASE
                WHEN leyes.boe_url IS NULL OR TRIM(leyes.boe_url) = ''
                THEN excluded.boe_url ELSE leyes.boe_url END,
            boe_id = CASE
                WHEN leyes.boe_url IS NULL OR TRIM(leyes.boe_url) = ''
                THEN excluded.boe_id ELSE leyes.boe_id END,
            boe_fecha = CASE
                WHEN leyes.boe_url IS NULL OR TRIM(leyes.boe_url) = ''
                THEN excluded.boe_fecha ELSE leyes.boe_fecha END,
            boe_detectado_en = CASE
                WHEN leyes.boe_url IS NULL OR TRIM(leyes.boe_url) = ''
                THEN excluded.boe_detectado_en ELSE leyes.boe_detectado_en END,
            numero_ley = excluded.numero_ley,
            numero_boletin = excluded.numero_boletin,
            fecha_boletin = excluded.fecha_boletin,
            referencia = excluded.referencia,
            categoria = excluded.categoria,
            es_demo = excluded.es_demo,
            actualizado_en = excluded.actualizado_en
        """,
        (
            values["expediente"],
            values.get("titulo"),
            _normalize_date(values.get("fecha")),
            values.get("estado"),
            values.get("resultado"),
            values.get("fuente_url"),
            values.get("boe_url"),
            values.get("boe_id"),
            _normalize_date(values.get("boe_fecha")),
            values.get("boe_detectado_en"),
            values.get("numero_ley"),
            values.get("numero_boletin"),
            _normalize_date(values.get("fecha_boletin")),
            extraer_referencia(values.get("titulo")),
            categoria_norma(values.get("estado")),
            int(values.get("es_demo", 0)),
            values.get("actualizado_en") or _now_iso(),
        ),
    )


def guardar_ley(ley: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
    """Insert or update a law, using its technical/source identifier as key."""
    values = _values(ley, ("expediente",), kwargs)
    with _connection() as connection:
        _guardar_ley(connection, values)


def guardar_enlace_boe(expediente: str, publication: Mapping[str, Any]) -> bool:
    """Save an unambiguous BOE match without replacing an existing link."""
    boe_url = publication.get("boe_url")
    boe_id = publication.get("boe_id")
    boe_fecha = _normalize_date(publication.get("boe_fecha"))
    detected_at = publication.get("boe_detectado_en")
    parsed_url = urlparse(boe_url) if isinstance(boe_url, str) else None
    if (
        not isinstance(expediente, str)
        or not expediente
        or not isinstance(boe_url, str)
        or parsed_url is None
        or parsed_url.scheme != "https"
        or (parsed_url.hostname or "").casefold() not in {"boe.es", "www.boe.es"}
        or not isinstance(boe_id, str)
        or re.fullmatch(r"BOE-A-\d{4}-\d+", boe_id) is None
        or boe_fecha is None
        or not isinstance(detected_at, str)
    ):
        raise ValueError("Los datos de publicación BOE no son válidos.")
    try:
        timestamp = datetime.fromisoformat(detected_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("boe_detectado_en debe ser una fecha ISO con zona horaria UTC.") from exc
    if timestamp.tzinfo is None or timestamp.utcoffset() != timezone.utc.utcoffset(timestamp):
        raise ValueError("boe_detectado_en debe estar expresado en UTC.")

    with _connection() as connection:
        cursor = connection.execute(
            """
            UPDATE leyes
            SET boe_url = ?, boe_id = ?, boe_fecha = ?, boe_detectado_en = ?
            WHERE expediente = ?
              AND (boe_url IS NULL OR TRIM(boe_url) = '')
            """,
            (boe_url, boe_id, boe_fecha, detected_at, expediente),
        )
    return cursor.rowcount == 1


def _guardar_votacion(connection: sqlite3.Connection, values: Mapping[str, Any]) -> None:
    sources: dict[str, str | None] = {
        "detalle_pdf_url": None,
        "diario_url": None,
        "xml_url": None,
        "json_url": None,
        "zip_url": None,
    }
    candidates = (
        values.get("detalle_pdf_url"),
        values.get("diario_url"),
        values.get("xml_url"),
        values.get("json_url"),
        values.get("zip_url"),
        values.get("pdf_url"),
        values.get("detalle_url"),
    )
    for candidate in candidates:
        category = _clasificar_url_votacion(candidate)
        if category in sources and sources[category] is None:
            sources[category] = candidate
    detail_pdf_url = sources["detalle_pdf_url"]
    diario_url = sources["diario_url"]
    legislatura = str(values.get("legislatura") or "XV")
    sesion = int(values.get("sesion") or 0)
    sid_row = connection.execute(
        "SELECT id FROM sesiones WHERE legislatura=? AND numero=?",
        (legislatura, sesion),
    ).fetchone()
    if sid_row:
        sesion_id = sid_row["id"]
    else:
        sesion_id = connection.execute(
            "INSERT INTO sesiones(legislatura,numero,fecha,zip_url,diario_url) "
            "VALUES(?,?,?,?,?)",
            (legislatura, sesion, _normalize_date(values.get("fecha")),
             sources["zip_url"], diario_url),
        ).lastrowid
    connection.execute(
        """
        INSERT INTO votaciones (
            legislatura, sesion, numero_votacion, sesion_id, fecha, expediente, titulo,
            titulo_iniciativa,
            si, no, abstenciones, no_votan, presentes, resultado,
            referencia, tipo_votacion,
            pdf_url, detalle_pdf_url, diario_url, xml_url, json_url, zip_url,
            detalle_estado, detalle_intentos, detalle_error,
            detalle_ultimo_intento, es_demo, actualizado_en
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(legislatura, sesion, numero_votacion) DO UPDATE SET
            sesion_id = excluded.sesion_id,
            fecha = excluded.fecha,
            expediente = excluded.expediente,
            titulo = excluded.titulo,
            titulo_iniciativa = COALESCE(
                excluded.titulo_iniciativa, votaciones.titulo_iniciativa
            ),
            si = excluded.si,
            no = excluded.no,
            abstenciones = excluded.abstenciones,
            no_votan = COALESCE(excluded.no_votan, votaciones.no_votan),
            presentes = COALESCE(excluded.presentes, votaciones.presentes),
            resultado = excluded.resultado,
            referencia = excluded.referencia,
            tipo_votacion = excluded.tipo_votacion,
            pdf_url = COALESCE(excluded.pdf_url, votaciones.pdf_url),
            detalle_pdf_url = COALESCE(excluded.detalle_pdf_url, votaciones.detalle_pdf_url),
            diario_url = COALESCE(excluded.diario_url, votaciones.diario_url),
            xml_url = COALESCE(excluded.xml_url, votaciones.xml_url),
            json_url = COALESCE(excluded.json_url, votaciones.json_url),
            zip_url = COALESCE(excluded.zip_url, votaciones.zip_url),
            detalle_estado = CASE
                WHEN votaciones.detalle_estado = 'ok' THEN 'ok'
                ELSE votaciones.detalle_estado
            END,
            detalle_intentos = MAX(votaciones.detalle_intentos, excluded.detalle_intentos),
            detalle_error = CASE
                WHEN votaciones.detalle_estado = 'ok' THEN NULL
                ELSE votaciones.detalle_error
            END,
            es_demo = excluded.es_demo,
            actualizado_en = excluded.actualizado_en
        """,
        (
            values.get("legislatura"),
            values.get("sesion"),
            values.get("numero_votacion"),
            sesion_id,
            _normalize_date(values.get("fecha")),
            values.get("expediente"),
            values.get("titulo"),
            values.get("titulo_iniciativa"),
            values.get("si"),
            values.get("no"),
            values.get("abstenciones"),
            values.get("no_votan"),
            values.get("presentes"),
            values.get("resultado"),
            extraer_referencia(values.get("titulo")),
            tipo_votacion(values.get("titulo")),
            detail_pdf_url,
            detail_pdf_url,
            diario_url,
            sources["xml_url"],
            sources["json_url"],
            sources["zip_url"],
            values.get("detalle_estado") or "pendiente",
            int(values.get("detalle_intentos", 0)),
            values.get("detalle_error"),
            values.get("detalle_ultimo_intento"),
            int(values.get("es_demo", 0)),
            values.get("actualizado_en") or _now_iso(),
        ),
    )


def _clasificar_url_votacion(url: Any) -> str | None:
    if not isinstance(url, str):
        return None
    path = urlparse(url).path.lower()
    if "/public_oficiales/" in path:
        return "diario_url"
    if "/webpublica/opendata/votaciones/" not in path:
        return None
    suffix = Path(path).suffix
    return {
        ".pdf": "detalle_pdf_url",
        ".xml": "xml_url",
        ".json": "json_url",
        ".zip": "zip_url",
    }.get(suffix)


def guardar_votacion(votacion: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
    """Insert or update a vote by legislatura, session and vote number."""
    if votacion is None:
        values = dict(kwargs)
    else:
        if kwargs:
            raise TypeError("Pasa un diccionario o campos nombrados, no ambos.")
        values = dict(votacion)
    if not values.get("legislatura"):
        values["legislatura"] = "XV"
    if values.get("numero_votacion") is None:
        zip_url = str(values.get("zip_url") or "")
        match = re.search(r"/Votacion(\d+)/", zip_url, re.IGNORECASE)
        if match:
            values["numero_votacion"] = int(match.group(1))
        else:
            values["numero_votacion"] = 1
    if values.get("sesion") is None:
        values["sesion"] = 0
    with _connection() as connection:
        _guardar_votacion(connection, values)


def obtener_votacion(
    legislatura: str,
    sesion: int,
    numero_votacion: int,
) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM votaciones "
            "WHERE legislatura = ? AND sesion = ? AND numero_votacion = ?",
            (legislatura, sesion, numero_votacion),
        ).fetchone()
    return None if row is None else dict(row)


def actualizar_estado_detalle(
    votacion_id: int,
    estado: str,
    error: str | None = None,
) -> None:
    if estado not in {
        "pendiente",
        "ok",
        "sin_detalle",
        "error_validacion",
        "error_red",
    }:
        raise ValueError(f"Estado de detalle no válido: {estado}")
    with _connection() as connection:
        connection.execute(
            "UPDATE votaciones "
            "SET detalle_estado = ?, detalle_intentos = detalle_intentos + 1, "
            "detalle_error = ?, detalle_ultimo_intento = ?, actualizado_en = ? "
            "WHERE id = ?",
            (estado, error, _now_iso(), _now_iso(), votacion_id),
        )


def eliminar_detalle_votacion(votacion_id: int) -> None:
    """Remove nominal rows unless a complete, validated detail is available."""
    with _connection() as connection:
        connection.execute("DELETE FROM votos_grupo WHERE votacion_id = ?", (votacion_id,))
        connection.execute("DELETE FROM votos_diputado WHERE votacion_id = ?", (votacion_id,))


def _normalizar_nombre_diputado(nombre: str) -> str:
    normalized = unicodedata.normalize("NFKD", nombre.casefold())
    without_accents = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def resolver_diputado(
    nombre_fuente: str,
    grupo: str | None,
    legislatura: str,
    connection: sqlite3.Connection | None = None,
) -> int:
    """Resolve one deputy by exact normalized name, never by fuzzy similarity."""
    normalized = _normalizar_nombre_diputado(nombre_fuente)
    if not normalized:
        raise ValueError("El nombre fuente no puede estar vacío.")
    if connection is not None:
        alias = connection.execute(
            "SELECT diputado_id FROM diputados_alias "
            "WHERE alias_normalizado=?",
            (normalized,),
        ).fetchone()
        if alias:
            return int(alias["diputado_id"])
        candidates = connection.execute(
            "SELECT id, grupo FROM diputados "
            "WHERE legislatura=? AND nombre_normalizado=?",
            (legislatura, normalized),
        ).fetchall()
        if len(candidates) == 1:
            return int(candidates[0]["id"])
        if len(candidates) > 1 and grupo:
            matches = [row for row in candidates if (row["grupo"] or "").casefold() == grupo.casefold()]
            if len(matches) == 1:
                return int(matches[0]["id"])
        existing = connection.execute(
            "SELECT id FROM diputados WHERE legislatura=? AND nombre_normalizado=?",
            (legislatura, normalized),
        ).fetchone()
        if existing:
            return int(existing["id"])
        review = "por_revisar" if "cuesta rodriguez" in normalized else None
        cursor = connection.execute(
            """
            INSERT INTO diputados(
              legislatura,nombre,nombre_normalizado,estado,grupo,origen,revision
            ) VALUES(?,?,?,?,?, 'votacion', ?)
            """,
            (legislatura, nombre_fuente.strip(), normalized, None, grupo, review),
        )
        return int(cursor.lastrowid)
    with _connection() as connection:
        return resolver_diputado(nombre_fuente, grupo, legislatura, connection)


def _sentido_nominal(sentido: Any) -> str:
    value = str(sentido or "").strip().casefold()
    if value in ("si", "sí"):
        return "si"
    if value == "no":
        return "no"
    if value in ("abstencion", "abstención"):
        return "abstencion"
    if value in ("no_vota", "no vota", "no votan"):
        return "no_vota"
    raise ValueError(f"Sentido nominal no válido: {sentido!r}")


def guardar_detalle_votacion(
    votacion_id: int,
    detalle: Mapping[str, Any],
) -> None:
    """Replace group and deputy detail atomically for one vote."""
    grupos = detalle.get("grupos")
    diputados = detalle.get("diputados")
    if not isinstance(grupos, list) or not isinstance(diputados, list):
        raise ValueError("Detalle incompleto")
    totales = detalle.get("totales") or {}
    with _connection() as connection:
        vote = connection.execute(
            "SELECT si, no, abstenciones, no_votan, sesion, numero_votacion, fecha "
            "FROM votaciones WHERE id = ?",
            (votacion_id,),
        ).fetchone()
        if vote is None:
            raise ValueError(f"No existe la votación interna {votacion_id}")
        initiative_title = detalle.get("titulo_iniciativa")
        if isinstance(initiative_title, str) and initiative_title.strip():
            connection.execute(
                "UPDATE votaciones SET titulo_iniciativa=? WHERE id=?",
                (re.sub(r"\s+", " ", initiative_title).strip(), votacion_id),
            )
        reason = _detalle_guardado_inconsistencia(detalle, dict(vote))
        if reason:
            raise ValueError(reason)
        connection.execute("DELETE FROM votos_grupo WHERE votacion_id = ?", (votacion_id,))
        connection.execute("DELETE FROM votos_diputado WHERE votacion_id = ?", (votacion_id,))
        for grupo in grupos:
            source_sigla = str(grupo["grupo"]).strip()
            gid_row = connection.execute(
                "SELECT id FROM grupos WHERE legislatura=? AND sigla=?",
                ("XV", source_sigla),
            ).fetchone()
            if gid_row:
                grupo_id = gid_row["id"]
            else:
                cursor = connection.execute(
                    "INSERT INTO grupos(legislatura,sigla,nombre_oficial) "
                    "VALUES(?,?,?)",
                    ("XV", source_sigla, source_sigla),
                )
                grupo_id = cursor.lastrowid
            connection.execute(
                """
                INSERT INTO votos_grupo (
                    votacion_id, grupo_id, si, no, abstenciones, no_votan, total
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    votacion_id,
                    grupo_id,
                    int(grupo.get("si", 0)),
                    int(grupo.get("no", 0)),
                    int(grupo.get("abstenciones", 0)),
                    int(grupo.get("no_votan", 0)),
                    int(grupo.get("total", 0)),
                ),
            )
        for row in diputados:
            source_name = str(row["diputado_nombre"]).strip()
            source_group = str(row.get("grupo") or "").strip()
            diputado_id = resolver_diputado(source_name, source_group, "XV", connection)
            gid_row = connection.execute(
                "SELECT id FROM grupos WHERE legislatura='XV' AND sigla=?",
                (source_group,),
            ).fetchone()
            grupo_id = gid_row["id"] if gid_row else None
            if grupo_id is not None:
                deputy_group = connection.execute(
                    "SELECT grupo FROM diputados WHERE id=?",
                    (diputado_id,),
                ).fetchone()
                if deputy_group and deputy_group["grupo"]:
                    connection.execute(
                        "UPDATE grupos SET nombre_oficial=? "
                        "WHERE id=?",
                        (deputy_group["grupo"], grupo_id),
                    )
            telematico = int(row.get("telematico", False))
            asiento = row.get("asiento")
            if telematico != 1 and str(asiento) == "-1":
                telematico = 1
            telematico_origen = (
                "pdf" if row.get("telematico") else
                ("asiento_-1" if str(asiento) == "-1" else None)
            )
            connection.execute(
                """
                INSERT INTO votos_diputado (
                    votacion_id, diputado_id, grupo_id, grupo_origen, sentido,
                    telematico, telematico_origen, asiento_fuente, diputado_nombre
                ) VALUES (?, ?, ?, 'fuente', ?, ?, ?, ?, ?)
                """,
                (
                    votacion_id,
                    diputado_id,
                    grupo_id,
                    _sentido_nominal(row["sentido"]),
                    telematico,
                    telematico_origen,
                    None if asiento is None else str(asiento),
                    source_name,
                ),
            )
        connection.execute(
            "UPDATE votaciones SET si = ?, no = ?, abstenciones = ?, "
            "no_votan = ?, presentes = ?, detalle_estado = 'ok', "
            "detalle_intentos = detalle_intentos + 1, detalle_error = NULL, "
            "detalle_ultimo_intento = ?, actualizado_en = ? WHERE id = ?",
            (
                int(totales.get("si", 0)),
                int(totales.get("no", 0)),
                int(totales.get("abstenciones", 0)),
                int(totales.get("no_votan", 0)),
                int(totales.get("presentes", 0)),
                _now_iso(),
                _now_iso(),
                votacion_id,
            ),
        )


def _detalle_guardado_inconsistencia(
    detalle: Mapping[str, Any],
    vote: Mapping[str, Any],
) -> str | None:
    groups = detalle.get("grupos")
    deputies = detalle.get("diputados")
    totals = detalle.get("totales")
    if not isinstance(groups, list) or not groups or not isinstance(deputies, list) or not deputies:
        return "El detalle nominal no contiene grupos y filas de diputados."
    if not isinstance(totals, Mapping):
        return "El detalle nominal no contiene totales."

    senses = {
        "si": "si",
        "no": "no",
        "abstencion": "abstenciones",
        "no_vota": "no_votan",
    }
    group_counts: dict[str, dict[str, int]] = {}
    for group in groups:
        if not isinstance(group, Mapping) or not group.get("grupo"):
            return "Grupo inválido en detalle nominal."
        group_name = str(group["grupo"])
        if group_name in group_counts:
            return f"Grupo duplicado en detalle nominal: {group_name}."
        counts = {
            "si": int(group.get("si", 0)),
            "no": int(group.get("no", 0)),
            "abstenciones": int(group.get("abstenciones", 0)),
            "no_votan": int(group.get("no_votan", 0)),
        }
        if int(group.get("total", sum(counts.values()))) != sum(counts.values()):
            return f"Total de grupo incompatible: {group_name}."
        group_counts[group_name] = counts

    deputy_counts: dict[str, dict[str, int]] = {}
    seen_deputies: set[tuple[str, str]] = set()
    for deputy in deputies:
        if not isinstance(deputy, Mapping):
            return "Fila nominal inválida."
        name = str(deputy.get("diputado_nombre") or "").strip()
        group_name = str(deputy.get("grupo") or "").strip()
        sense = str(deputy.get("sentido") or "")
        if not name or not group_name or sense not in senses:
            return "Fila nominal sin nombre, grupo o sentido válido."
        normalized = _normalizar_nombre_diputado(name)
        identity = (normalized, group_name)
        if identity in seen_deputies:
            return f"Diputado duplicado en detalle nominal: {name}."
        seen_deputies.add(identity)
        group_counts_for_deputy = deputy_counts.setdefault(
            group_name,
            {key: 0 for key in ("si", "no", "abstenciones", "no_votan")},
        )
        group_counts_for_deputy[senses[sense]] += 1

    if set(group_counts) != set(deputy_counts):
        return "Los grupos del resumen no coinciden con los grupos de las filas nominales."
    for group_name, counts in group_counts.items():
        if counts != deputy_counts[group_name]:
            return f"Los sentidos nominales no coinciden con el resumen del grupo {group_name}."

    if detalle.get("sesion") is not None and int(detalle["sesion"]) != int(vote["sesion"]):
        return "La sesión del detalle no coincide con la votación."
    if detalle.get("numero_votacion") is not None and int(detalle["numero_votacion"]) != int(vote["numero_votacion"]):
        return "El número de votación del detalle no coincide con la votación."
    if detalle.get("fecha") and detalle["fecha"] != vote.get("fecha"):
        return "La fecha del detalle no coincide con la votación."

    for sense_field in ("si", "no", "abstenciones", "no_votan"):
        document_count = int(totals.get(sense_field, -1))
        group_count = sum(counts[sense_field] for counts in group_counts.values())
        deputy_count = sum(counts[sense_field] for counts in deputy_counts.values())
        expected = vote.get(sense_field)
        if (
            document_count < 0
            or document_count != group_count
            or document_count != deputy_count
            or (expected is not None and document_count != int(expected))
        ):
            return (
                f"Totales incompatibles para {sense_field}: documento={document_count}, "
                f"grupos={group_count}, diputados={deputy_count}, HTML={expected}."
            )
    document_presentes = int(totals.get("presentes", -1))
    expected_presentes = sum(
        int(totals.get(field, -1)) for field in ("si", "no", "abstenciones")
    )
    vote_presentes = vote.get("presentes")
    if (
        document_presentes < 0
        or document_presentes != expected_presentes
        or (
            vote_presentes is not None
            and document_presentes != int(vote_presentes)
        )
    ):
        return (
            f"Total de presentes incompatible: documento={document_presentes}, "
            f"sentidos={expected_presentes}, HTML={vote_presentes}."
        )
    return None


def _revalidar_detalles_guardados(connection: sqlite3.Connection) -> None:
    if "sesion_id" in _column_names(connection, "votaciones"):
        return
    rows = connection.execute(
        "SELECT * FROM votaciones WHERE detalle_estado = 'ok'"
    ).fetchall()
    for row in rows:
        vote_id = int(row["id"])
        groups = [
            dict(item)
            for item in connection.execute(
                "SELECT * FROM votos_grupo WHERE votacion_id = ?", (vote_id,)
            )
        ]
        deputies = [
            dict(item)
            for item in connection.execute(
                "SELECT diputado_nombre, grupo, sentido, telematico "
                "FROM votos_diputado WHERE votacion_id = ?",
                (vote_id,),
            )
        ]
        detail = {
            "totales": {
                "si": row["si"],
                "no": row["no"],
                "abstenciones": row["abstenciones"],
                "no_votan": row["no_votan"],
                "presentes": row["presentes"],
            },
            "grupos": groups,
            "diputados": deputies,
        }
        reason = _detalle_guardado_inconsistencia(detail, dict(row))
        if reason:
            connection.execute(
                "DELETE FROM votos_grupo WHERE votacion_id = ?", (vote_id,)
            )
            connection.execute(
                "DELETE FROM votos_diputado WHERE votacion_id = ?", (vote_id,)
            )
            connection.execute(
                "UPDATE votaciones SET detalle_estado='error_validacion', "
                "detalle_error=?, detalle_ultimo_intento=? WHERE id=?",
                (reason, _now_iso(), vote_id),
            )


def obtener_grupos_votacion(
    votacion_id: int,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT g.*, gr.sigla AS grupo, gr.nombre_oficial "
            "FROM votos_grupo g "
            "JOIN grupos gr ON gr.id=g.grupo_id "
            "JOIN votaciones v ON v.id=g.votacion_id "
            "WHERE g.votacion_id=? "
            "AND v.detalle_estado = 'ok' "
            "ORDER BY g.total DESC, gr.sigla ASC LIMIT ? OFFSET ?",
            (votacion_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_diputados_votacion(
    votacion_id: int,
    grupo: str,
    sentido: str | None = None,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        if sentido:
            rows = connection.execute(
                "SELECT d.*, vd.diputado_nombre AS diputado_nombre, vd.sentido, vd.telematico "
                "FROM votos_diputado vd "
                "JOIN diputados d ON d.id=vd.diputado_id "
                "JOIN grupos gr ON gr.id=vd.grupo_id "
                "JOIN votaciones v ON v.id=vd.votacion_id "
                "WHERE vd.votacion_id=? AND v.detalle_estado='ok' "
                "AND gr.sigla=? AND vd.sentido=? "
                "ORDER BY d.nombre",
                (votacion_id, grupo, _sentido_nominal(sentido)),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT d.*, vd.diputado_nombre AS diputado_nombre, vd.sentido, vd.telematico "
                "FROM votos_diputado vd "
                "JOIN diputados d ON d.id=vd.diputado_id "
                "JOIN grupos gr ON gr.id=vd.grupo_id "
                "JOIN votaciones v ON v.id=vd.votacion_id "
                "WHERE vd.votacion_id=? AND v.detalle_estado='ok' "
                "AND gr.sigla=? "
                "ORDER BY vd.sentido,d.nombre",
                (votacion_id, grupo),
            ).fetchall()
    return [dict(row) for row in rows]


def diputados_de_grupo_en_votacion(
    votacion_id: int,
    grupo_id: int,
    sentido: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    clauses = ["vd.votacion_id=?", "vd.grupo_id=?", "v.detalle_estado='ok'"]
    params: list[Any] = [votacion_id, grupo_id]
    if sentido:
        clauses.append("vd.sentido=?")
        params.append(_sentido_nominal(sentido))
    params.extend([limit, offset])
    with _connection() as connection:
        rows = connection.execute(
            "SELECT d.*, vd.sentido, vd.telematico "
            "FROM votos_diputado vd "
            "JOIN diputados d ON d.id=vd.diputado_id "
            "JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE " + " AND ".join(clauses) +
            " ORDER BY d.nombre LIMIT ? OFFSET ?",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_grupo_por_prefijo(votacion_id: int, prefijo: str) -> str | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT gr.sigla FROM votos_grupo g "
            "JOIN grupos gr ON gr.id=g.grupo_id "
            "JOIN votaciones v "
            "ON v.id = g.votacion_id WHERE g.votacion_id = ? "
            "AND v.detalle_estado = 'ok' AND gr.sigla LIKE ? LIMIT 1",
            (votacion_id, f"{prefijo}%"),
        ).fetchone()
    return None if row is None else str(row["grupo"])


def cargar_diputados(records: list[Mapping[str, Any]]) -> int:
    """Upsert the active XV deputies dataset."""
    with _connection() as connection:
        for row in records:
            connection.execute(
                """
                INSERT INTO diputados (
                    legislatura, nombre, nombre_normalizado, circunscripcion,
                    formacion_electoral, fecha_alta, fecha_condicion_plena,
                    fecha_alta_grupo, fecha_baja, fecha_baja_grupo,
                    estado, grupo, biografia
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(legislatura, nombre_normalizado) DO UPDATE SET
                    circunscripcion = excluded.circunscripcion,
                    formacion_electoral = excluded.formacion_electoral,
                    fecha_alta = excluded.fecha_alta,
                    fecha_condicion_plena = excluded.fecha_condicion_plena,
                    fecha_alta_grupo = excluded.fecha_alta_grupo,
                    fecha_baja = excluded.fecha_baja,
                    fecha_baja_grupo = excluded.fecha_baja_grupo,
                    estado = excluded.estado,
                    grupo = excluded.grupo,
                    biografia = excluded.biografia
                """,
                (
                    "XV",
                    row["nombre"],
                    row["nombre_normalizado"],
                    row.get("circunscripcion"),
                    row.get("formacion_electoral"),
                    row.get("fecha_alta"),
                    row.get("fecha_condicion_plena"),
                    row.get("fecha_alta_grupo"),
                    row.get("fecha_baja"),
                    row.get("fecha_baja_grupo"),
                    row.get("estado", "activo"),
                    row.get("grupo"),
                    row.get("biografia"),
                ),
            )
    return len(records)


def obtener_ultimas_leyes(limit: int = 5) -> list[dict[str, Any]]:
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM leyes WHERE es_demo = 0 "
            "ORDER BY fecha DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_normas_categoria(categoria: str = "all", limit: int = 5) -> list[dict[str, Any]]:
    """Return real laws filtered by the public navigation category."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    clauses = ["es_demo = 0"]
    if categoria == "dec":
        clauses.append("categoria = 'Decreto-ley'")
    elif categoria == "ley":
        clauses.append("categoria IN ('Ley', 'Ley orgánica')")
    elif categoria not in {"all", "lo"}:
        raise ValueError("Categoría de normas no válida.")
    elif categoria == "lo":
        clauses.append("categoria = 'Ley orgánica'")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM leyes WHERE "
            + " AND ".join(clauses)
            + " ORDER BY fecha DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_norma_por_id(norma_id: int) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM leyes WHERE id = ? AND es_demo = 0",
            (norma_id,),
        ).fetchone()
    return None if row is None else dict(row)


def obtener_norma_por_expediente(expediente: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM leyes WHERE expediente = ? AND es_demo = 0",
            (expediente,),
        ).fetchone()
    return None if row is None else dict(row)


def listar_normas_sin_boe(
    *,
    desde: str | None = None,
    fecha_minima: str | None = None,
) -> list[dict[str, Any]]:
    """Return real, dated legal records without a BOE link."""
    clauses = [
        "es_demo = 0",
        "(boe_url IS NULL OR TRIM(boe_url) = '')",
    ]
    clauses.extend(
        [
            "fecha IS NOT NULL",
            "referencia IS NOT NULL",
            "categoria IN ('Decreto-ley', 'Ley', 'Ley orgánica')",
        ]
    )
    parameters: list[str] = []
    if desde is not None:
        normalized_since = _normalize_date(desde)
        if normalized_since is None:
            raise ValueError("desde debe ser una fecha válida.")
        clauses.append("fecha >= ?")
        parameters.append(normalized_since)
    if fecha_minima is not None:
        normalized_minimum = _normalize_date(fecha_minima)
        if normalized_minimum is None:
            raise ValueError("fecha_minima debe ser una fecha válida.")
        clauses.append("fecha >= ?")
        parameters.append(normalized_minimum)
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM leyes WHERE "
            + " AND ".join(clauses)
            + " ORDER BY fecha DESC, id DESC",
            parameters,
        ).fetchall()
    return [dict(row) for row in rows]


def cobertura_boe_por_categoria() -> list[dict[str, Any]]:
    """Count all real law records and their saved BOE links by category."""
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT categoria, COUNT(*) AS total,
                   SUM(CASE WHEN boe_url IS NOT NULL AND TRIM(boe_url) != ''
                            THEN 1 ELSE 0 END) AS con_boe
            FROM leyes
            WHERE es_demo = 0
            GROUP BY categoria
            ORDER BY categoria
            """
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_ultimas_votaciones(limit: int = 5) -> list[dict[str, Any]]:
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM votaciones ORDER BY fecha DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_votacion_por_id(votacion_id: int) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM votaciones WHERE id = ?", (votacion_id,)
        ).fetchone()
    return None if row is None else dict(row)


def obtener_votacion_oficial(
    sesion: int,
    numero_votacion: int,
    legislatura: str = "XV",
) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM votaciones WHERE legislatura = ? AND sesion = ? "
            "AND numero_votacion = ? AND es_demo = 0",
            (legislatura, sesion, numero_votacion),
        ).fetchone()
    return None if row is None else dict(row)


def votaciones_de_norma(norma_id: int, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
    """Return paginated non-demo votes explicitly linked to a norm."""
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT DISTINCT v.*
            FROM leyes l
            JOIN votaciones v ON
              v.detalle_estado='ok'
              AND (
                EXISTS (
                  SELECT 1 FROM votacion_norma vn
                  WHERE vn.norma_id=l.id AND vn.votacion_id=v.id
                )
                OR (l.referencia IS NOT NULL AND v.referencia=l.referencia)
                OR (l.expediente IS NOT NULL AND v.expediente=l.expediente)
              )
            WHERE l.id=? AND l.es_demo=0 AND v.es_demo=0
            ORDER BY v.fecha DESC,v.id DESC LIMIT ? OFFSET ?
            """,
            (norma_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def _titulo_tiene_referencia_como_sujeto(titulo: str | None, referencia: str | None) -> bool:
    if not isinstance(titulo, str) or not referencia:
        return False
    subject = re.match(
        r"^\s*(?:real\s+decreto[\s\u2010-\u2015\u2212-]+ley"
        r"|real\s+decreto\s+legislativo|ley\s+org[aá]nica|ley)\s+\d+\s*/",
        titulo,
        re.IGNORECASE,
    )
    return bool(subject and extraer_referencia(titulo) == referencia)


def norma_de_votacion(votacion_id: int) -> dict[str, Any] | None:
    """Return the best-matching law, preferring titles whose subject is the law."""
    with _connection() as connection:
        vote = connection.execute(
            "SELECT referencia, expediente FROM votaciones "
            "WHERE id = ? AND es_demo = 0",
            (votacion_id,),
        ).fetchone()
        if vote is None:
            return None
        rows = connection.execute(
            """
            SELECT DISTINCT l.*
            FROM leyes l
            WHERE l.es_demo = 0
              AND ((? IS NOT NULL AND l.referencia = ?)
                   OR (? IS NOT NULL AND l.expediente = ?))
            """,
            (
                vote["referencia"],
                vote["referencia"],
                vote["expediente"],
                vote["expediente"],
            ),
        ).fetchall()
    candidates = [dict(row) for row in rows]
    if not candidates:
        return None
    candidates.sort(
        key=lambda law: (
            not _titulo_tiene_referencia_como_sujeto(
                law.get("titulo"), law.get("referencia")
            ),
            law.get("expediente") != vote["expediente"],
            law.get("id", 0),
        )
    )
    return candidates[0]


def buscar_normas(texto: str, limit: int = 50) -> list[dict[str, Any]]:
    """Search laws by normalized reference, title, or source identifier."""
    if not isinstance(texto, str) or not texto.strip():
        return []
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    candidates = normalizar_busqueda(texto)
    with _connection() as connection:
        if candidates:
            marks = ", ".join("?" for _ in candidates)
            rows = connection.execute(
                f"SELECT * FROM leyes WHERE es_demo = 0 AND referencia IN ({marks}) "
                "ORDER BY fecha DESC, id DESC LIMIT ?",
                (*candidates, limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM leyes WHERE es_demo = 0 ORDER BY fecha DESC, id DESC"
            ).fetchall()
            normalized = _normalizar_texto_busqueda(texto)
            if not normalized:
                return []
            matches = [
                row for row in rows
                if any(
                    normalized in _normalizar_texto_busqueda(row[field])
                    for field in ("titulo", "expediente", "referencia")
                    if row[field]
                )
            ]
            return [dict(row) for row in matches[:limit]]
    return [dict(row) for row in rows]


def buscar_votaciones(texto: str, limit: int = 50) -> list[dict[str, Any]]:
    """Search votes by normalized reference, title, or parliamentary expediente."""
    if not isinstance(texto, str) or not texto.strip():
        return []
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    candidates = normalizar_busqueda(texto)
    public_key = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", texto)
    if public_key and any(
        len(value) > 19 or int(value) > 2**63 - 1
        for value in public_key.groups()
    ):
        public_key = None
    with _connection() as connection:
        if candidates:
            marks = ", ".join("?" for _ in candidates)
            rows = connection.execute(
                f"SELECT * FROM votaciones WHERE es_demo = 0 "
                f"AND referencia IN ({marks}) "
                "ORDER BY fecha DESC, id DESC LIMIT ?",
                (*candidates, limit),
            ).fetchall()
        elif public_key:
            rows = connection.execute(
                "SELECT * FROM votaciones WHERE es_demo = 0 AND sesion = ? "
                "AND numero_votacion = ? ORDER BY fecha DESC, id DESC LIMIT ?",
                (int(public_key.group(1)), int(public_key.group(2)), limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM votaciones WHERE es_demo = 0 ORDER BY fecha DESC, id DESC"
            ).fetchall()
            normalized = _normalizar_texto_busqueda(texto)
            if not normalized:
                return []
            matches = [
                row for row in rows
                if any(
                    normalized in _normalizar_texto_busqueda(row[field])
                    for field in ("titulo", "expediente", "referencia")
                    if row[field]
                )
            ]
            return [dict(row) for row in matches[:limit]]
    return [dict(row) for row in rows]


def _normalizar_texto_busqueda(texto: Any) -> str:
    if not isinstance(texto, str):
        return ""
    folded = "".join(
        character
        for character in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(character)
    ).casefold()
    return re.sub(r"\s+", " ", folded).strip()


def obtener_diputado_por_id(diputado_id: int) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM diputados WHERE id = ?", (diputado_id,)
        ).fetchone()
    return None if row is None else dict(row)


def buscar_diputados(
    texto: str,
    limit: int = 20,
    legislatura: str = "XV",
    offset: int = 0,
) -> list[dict[str, Any]]:
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    normalized = _normalizar_texto_busqueda(texto)
    if not normalized:
        return []
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM diputados WHERE legislatura=? ORDER BY nombre",
            (legislatura,),
        ).fetchall()
    terms = normalized.split()
    matches = [
        row for row in rows
        if all(
            term in _normalizar_texto_busqueda(
                row["nombre"] or row["nombre_normalizado"]
            )
            for term in terms
        )
    ]
    return [dict(row) for row in matches[:limit]]


def obtener_votos_diputado(diputado_id: int, limit: int = 10) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT v.*, vd.sentido, vd.telematico
            FROM votos_diputado vd
            JOIN votaciones v ON v.id = vd.votacion_id
            WHERE vd.diputado_id = ? AND v.detalle_estado = 'ok' AND v.es_demo = 0
            ORDER BY v.fecha DESC, v.id DESC
            LIMIT ?
            """,
            (diputado_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def votos_de_diputado(
    diputado_id: int,
    sentido: str | None = None,
    norma_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    clauses = ["vd.diputado_id=?", "v.detalle_estado='ok'", "v.es_demo=0"]
    params: list[Any] = [diputado_id]
    if sentido:
        clauses.append("vd.sentido=?")
        params.append(_sentido_nominal(sentido))
    if norma_id is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM votacion_norma vn "
            "WHERE vn.votacion_id=v.id AND vn.norma_id=? )"
        )
        params.append(norma_id)
    params.extend([limit, offset])
    with _connection() as connection:
        rows = connection.execute(
            "SELECT v.*, vd.sentido, vd.telematico "
            "FROM votos_diputado vd JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE " + " AND ".join(clauses) +
            " ORDER BY v.fecha DESC,v.id DESC LIMIT ? OFFSET ?",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def contar_votos_de_diputado(
    diputado_id: int,
    sentido: str | None = None,
    norma_id: int | None = None,
) -> int:
    clauses = ["vd.diputado_id=?", "v.detalle_estado='ok'", "v.es_demo=0"]
    params: list[Any] = [diputado_id]
    if sentido:
        clauses.append("vd.sentido=?")
        params.append(_sentido_nominal(sentido))
    if norma_id is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM votacion_norma vn "
            "WHERE vn.votacion_id=v.id AND vn.norma_id=? )"
        )
        params.append(norma_id)
    with _connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS n FROM votos_diputado vd "
            "JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE " + " AND ".join(clauses),
            params,
        ).fetchone()
    return int(row["n"])


def resumen_votos_diputado(diputado_id: int) -> dict[str, int]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT vd.sentido, COUNT(*) n FROM votos_diputado vd "
            "JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE vd.diputado_id=? AND v.detalle_estado='ok' "
            "GROUP BY vd.sentido",
            (diputado_id,),
        ).fetchall()
    return {row["sentido"]: int(row["n"]) for row in rows}


def voto_de_diputado_en_votacion(diputado_id: int, votacion_id: int) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT vd.*, d.nombre AS diputado_nombre "
            "FROM votos_diputado vd JOIN diputados d ON d.id=vd.diputado_id "
            "JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE vd.diputado_id=? AND vd.votacion_id=? "
            "AND v.detalle_estado='ok'",
            (diputado_id, votacion_id),
        ).fetchone()
    return None if row is None else dict(row)


def contar_diputados_de_grupo_en_votacion(votacion_id: int, grupo_id: int, sentido: str | None = None) -> int:
    clauses = ["vd.votacion_id=?", "vd.grupo_id=?", "v.detalle_estado='ok'"]
    params: list[Any] = [votacion_id, grupo_id]
    if sentido:
        clauses.append("vd.sentido=?")
        params.append(_sentido_nominal(sentido))
    with _connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) n FROM votos_diputado vd "
            "JOIN votaciones v ON v.id=vd.votacion_id "
            "WHERE " + " AND ".join(clauses),
            params,
        ).fetchone()
    return int(row["n"])


def normas_de_votacion(
    votacion_id: int,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT l.*, vn.rol FROM votacion_norma vn "
            "JOIN leyes l ON l.id=vn.norma_id "
            "WHERE vn.votacion_id=? ORDER BY l.referencia,l.id LIMIT ? OFFSET ?",
            (votacion_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def otras_votaciones_de_norma(norma_id: int, votacion_id: int, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT v.* FROM votacion_norma vn JOIN votaciones v ON v.id=vn.votacion_id "
            "WHERE vn.norma_id=? AND v.id<>? AND v.detalle_estado='ok' "
            "ORDER BY v.fecha DESC,v.id DESC LIMIT ? OFFSET ?",
            (norma_id, votacion_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def votaciones_de_sesion(
    legislatura: str,
    numero_sesion: int,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT v.* FROM votaciones v "
            "WHERE v.legislatura=? AND v.sesion=? "
            "AND v.es_demo=0 ORDER BY v.numero_votacion LIMIT ? OFFSET ?",
            (legislatura, numero_sesion, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def votacion_anterior_siguiente(votacion_id: int) -> dict[str, Any]:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM votaciones WHERE id=? AND es_demo=0",
            (votacion_id,),
        ).fetchone()
        if not row:
            return {"anterior": None, "siguiente": None}
        anterior = connection.execute(
            "SELECT * FROM votaciones WHERE legislatura=? AND fecha<=? "
            "AND (fecha<? OR (fecha=? AND id<?)) AND detalle_estado='ok' "
            "ORDER BY fecha DESC,id DESC LIMIT 1",
            (row["legislatura"], row["fecha"], row["fecha"], row["fecha"], votacion_id),
        ).fetchone()
        siguiente = connection.execute(
            "SELECT * FROM votaciones WHERE legislatura=? AND fecha>=? "
            "AND (fecha>? OR (fecha=? AND id>?)) AND detalle_estado='ok' "
            "ORDER BY fecha ASC,id ASC LIMIT 1",
            (row["legislatura"], row["fecha"], row["fecha"], row["fecha"], votacion_id),
        ).fetchone()
    return {
        "anterior": None if anterior is None else dict(anterior),
        "siguiente": None if siguiente is None else dict(siguiente),
    }


def obtener_cobertura_nominal() -> dict[str, int | str | None]:
    """Return date and count for saved votes with validated nominal detail."""
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT MIN(fecha) AS primera_fecha, COUNT(*) AS total
            FROM votaciones
            WHERE es_demo = 0 AND detalle_estado = 'ok'
            """
        ).fetchone()
    return {
        "primera_fecha": row["primera_fecha"],
        "total": int(row["total"] or 0),
    }


def obtener_votaciones_por_expediente(expediente: str) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM votaciones WHERE expediente = ? "
            "ORDER BY fecha DESC, numero_votacion DESC",
            (expediente,),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_votaciones_por_fecha(fecha: str, limit: int = 30) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM votaciones WHERE fecha = ? AND es_demo = 0 "
            "ORDER BY sesion DESC, numero_votacion ASC LIMIT ?",
            (fecha, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_calendario(mes: str) -> list[dict[str, Any]]:
    if not isinstance(mes, str) or not re.fullmatch(r"\d{6}", mes):
        raise ValueError("mes debe tener formato AAAAMM.")
    if not 1 <= int(mes[4:]) <= 12:
        raise ValueError("mes debe tener formato AAAAMM.")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT fecha, COUNT(*) AS cantidad FROM votaciones "
            "WHERE substr(fecha, 1, 7) = ? AND es_demo = 0 "
            "GROUP BY fecha ORDER BY fecha",
            (f"{mes[:4]}-{mes[4:]}",),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_meses_calendario() -> list[dict[str, Any]]:
    """Return only real months with saved votes, newest first."""
    with _connection() as connection:
        rows = connection.execute(
            "SELECT substr(fecha, 1, 7) AS mes, COUNT(*) AS cantidad "
            "FROM votaciones WHERE es_demo = 0 AND fecha IS NOT NULL "
            "GROUP BY substr(fecha, 1, 7) ORDER BY mes DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def contar_leyes_con_votaciones() -> tuple[int, int]:
    with _connection() as connection:
        total = connection.execute("SELECT COUNT(*) FROM leyes").fetchone()[0]
        linked = connection.execute(
            "SELECT COUNT(DISTINCT l.expediente) FROM leyes l "
            "JOIN votaciones v ON v.expediente = l.expediente"
        ).fetchone()[0]
    return int(linked), int(total)


def listar_detalles_pendientes(limit: int = 30) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    retry_before = (
        now - timedelta(hours=DETALLE_REINTENTO_SIN_DETALLE_HORAS)
    ).isoformat(timespec="seconds")
    recent_date = (
        now.date() - timedelta(days=DETALLE_VENTANA_SIN_DETALLE_DIAS)
    ).isoformat()
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM votaciones "
            "WHERE detalle_estado = 'pendiente' "
            "OR (detalle_estado = 'error_red' AND detalle_intentos < ?) "
            "OR (detalle_estado = 'sin_detalle' AND fecha >= ? "
            "AND (detalle_ultimo_intento IS NULL OR detalle_ultimo_intento <= ?)) "
            "ORDER BY detalle_intentos ASC, fecha DESC "
            "LIMIT ?",
            (
                DETALLE_MAX_INTENTOS_RED,
                recent_date,
                retry_before,
                limit,
            ),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_cobertura() -> dict[str, int | str | None]:
    """Return date range and nominal-detail state counts for all saved votes."""
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT MIN(fecha) AS primera_fecha,
                   MAX(fecha) AS ultima_fecha,
                   COUNT(*) AS total,
                   SUM(CASE WHEN detalle_estado = 'ok' THEN 1 ELSE 0 END) AS con_detalle,
                   SUM(CASE WHEN detalle_estado = 'sin_detalle' THEN 1 ELSE 0 END) AS sin_detalle,
                   SUM(CASE WHEN detalle_estado IN ('error_validacion', 'error_red')
                            THEN 1 ELSE 0 END) AS con_error
            FROM votaciones
            """
        ).fetchone()
    return {
        "primera_fecha": row["primera_fecha"],
        "ultima_fecha": row["ultima_fecha"],
        "total": int(row["total"] or 0),
        "con_detalle": int(row["con_detalle"] or 0),
        "sin_detalle": int(row["sin_detalle"] or 0),
        "con_error": int(row["con_error"] or 0),
    }


def existe_ley(expediente: str) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM leyes WHERE expediente = ?", (expediente,)
        ).fetchone()
    return row is not None


def existe_votacion(
    legislatura: str,
    sesion: int,
    numero_votacion: int | str,
    titulo: str | None = None,
) -> bool:
    with _connection() as connection:
        if isinstance(numero_votacion, int):
            row = connection.execute(
                "SELECT 1 FROM votaciones "
                "WHERE legislatura = ? AND sesion = ? AND numero_votacion = ?",
                (legislatura, sesion, numero_votacion),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT 1 FROM votaciones "
                "WHERE expediente = ? AND sesion = ? AND titulo = ?",
                (legislatura, sesion, numero_votacion),
            ).fetchone()
    return row is not None


def anadir_suscriptor(chat_id: int) -> None:
    with _connection() as connection:
        connection.execute(
            "INSERT INTO suscriptores (chat_id, creado_en) VALUES (?, ?) "
            "ON CONFLICT(chat_id) DO NOTHING",
            (chat_id, _now_iso()),
        )


def quitar_suscriptor(chat_id: int) -> bool:
    with _connection() as connection:
        cursor = connection.execute("DELETE FROM suscriptores WHERE chat_id = ?", (chat_id,))
        return cursor.rowcount > 0


def listar_suscriptores() -> list[int]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT chat_id FROM suscriptores ORDER BY creado_en, chat_id"
        ).fetchall()
    return [int(row["chat_id"]) for row in rows]


def suscripcion_activa(chat_id: int) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM suscriptores WHERE chat_id = ?", (chat_id,)
        ).fetchone()
    return row is not None


def alternar_suscripcion_global(chat_id: int) -> bool:
    """Toggle global vote notifications and return the new state."""
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM suscriptores WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if row:
            connection.execute("DELETE FROM suscriptores WHERE chat_id = ?", (chat_id,))
            return False
        connection.execute(
            "INSERT INTO suscriptores (chat_id, creado_en) VALUES (?, ?)",
            (chat_id, _now_iso()),
        )
        return True


def agregar_seguimiento(
    chat_id: int,
    norma_id: int,
    max_seguimientos: int = MAX_SEGUIMIENTOS,
) -> str:
    """Add a real law follow, returning added, existing, limit, or not_found."""
    if not isinstance(max_seguimientos, int) or max_seguimientos < 1:
        raise ValueError("max_seguimientos debe ser un entero positivo.")
    with _connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        law = connection.execute(
            "SELECT 1 FROM leyes WHERE id = ? AND es_demo = 0", (norma_id,)
        ).fetchone()
        if law is None:
            return "not_found"
        existing = connection.execute(
            "SELECT 1 FROM seguimientos WHERE chat_id = ? AND norma_id = ?",
            (chat_id, norma_id),
        ).fetchone()
        if existing:
            return "existing"
        count = connection.execute(
            "SELECT COUNT(*) FROM seguimientos WHERE chat_id = ?", (chat_id,)
        ).fetchone()[0]
        if count >= max_seguimientos:
            return "limit"
        connection.execute(
            "INSERT INTO seguimientos (chat_id, norma_id, creado_en) VALUES (?, ?, ?)",
            (chat_id, norma_id, _now_iso()),
        )
        return "added"


def quitar_seguimiento(chat_id: int, norma_id: int) -> bool:
    with _connection() as connection:
        cursor = connection.execute(
            "DELETE FROM seguimientos WHERE chat_id = ? AND norma_id = ?",
            (chat_id, norma_id),
        )
        return cursor.rowcount > 0


def seguimiento_activo(chat_id: int, norma_id: int) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM seguimientos WHERE chat_id = ? AND norma_id = ?",
            (chat_id, norma_id),
        ).fetchone()
    return row is not None


def listar_seguimientos(
    chat_id: int,
    limit: int = 5,
    offset: int = 0,
) -> list[dict[str, Any]]:
    if (
        not isinstance(limit, int) or isinstance(limit, bool) or limit < 0
        or not isinstance(offset, int) or isinstance(offset, bool) or offset < 0
    ):
        raise ValueError("limit y offset deben ser enteros mayores o iguales que cero.")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT l.*, s.creado_en AS seguimiento_creado_en "
            "FROM seguimientos s JOIN leyes l ON l.id = s.norma_id "
            "WHERE s.chat_id = ? AND l.es_demo = 0 "
            "ORDER BY s.creado_en, l.id LIMIT ? OFFSET ?",
            (chat_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def contar_seguimientos(chat_id: int) -> int:
    with _connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) FROM seguimientos WHERE chat_id = ?", (chat_id,)
        ).fetchone()
    return int(row[0])


def contar_suscriptores() -> int:
    with _connection() as connection:
        row = connection.execute("SELECT COUNT(*) FROM suscriptores").fetchone()
    return int(row[0])


def contar_seguimientos_totales() -> int:
    with _connection() as connection:
        row = connection.execute("SELECT COUNT(*) FROM seguimientos").fetchone()
    return int(row[0])


def contar_detalles_por_estado() -> dict[str, int]:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT
                SUM(CASE WHEN detalle_estado = 'pendiente' THEN 1 ELSE 0 END) AS pendientes,
                SUM(CASE WHEN detalle_estado IN ('error_red', 'error_validacion')
                         THEN 1 ELSE 0 END) AS errores
            FROM votaciones
            """
        ).fetchone()
    return {
        "pendientes": int(row["pendientes"] or 0),
        "errores": int(row["errores"] or 0),
    }


def chats_seguidores_de_norma(norma_id: int) -> list[int]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT chat_id FROM seguimientos WHERE norma_id = ? ORDER BY chat_id",
            (norma_id,),
        ).fetchall()
    return [int(row["chat_id"]) for row in rows]


def chats_seguidores_de_votacion(votacion_id: int) -> list[int]:
    with _connection() as connection:
        vote = connection.execute(
            "SELECT referencia, expediente FROM votaciones "
            "WHERE id = ? AND es_demo = 0",
            (votacion_id,),
        ).fetchone()
        if vote is None or not vote["referencia"]:
            return []
        rows = connection.execute(
            "SELECT DISTINCT s.chat_id FROM seguimientos s "
            "JOIN leyes l ON l.id = s.norma_id "
            "WHERE l.es_demo = 0 AND "
            "((l.referencia IS NOT NULL AND l.referencia = ?) "
            "OR (l.expediente IS NOT NULL AND l.expediente = ?)) "
            "ORDER BY s.chat_id",
            (vote["referencia"], vote["expediente"]),
        ).fetchall()
    return [int(row["chat_id"]) for row in rows]


def norma_seguida_de_votacion(chat_id: int, votacion_id: int) -> int | None:
    with _connection() as connection:
        vote = connection.execute(
            "SELECT referencia, expediente FROM votaciones "
            "WHERE id = ? AND es_demo = 0",
            (votacion_id,),
        ).fetchone()
        if vote is None or not vote["referencia"]:
            return None
        row = connection.execute(
            "SELECT s.norma_id FROM seguimientos s "
            "JOIN leyes l ON l.id = s.norma_id "
            "WHERE s.chat_id = ? AND l.es_demo = 0 AND "
            "((l.referencia IS NOT NULL AND l.referencia = ?) "
            "OR (l.expediente IS NOT NULL AND l.expediente = ?)) "
            "ORDER BY (l.referencia = ?) DESC, s.creado_en, s.norma_id LIMIT 1",
            (
                chat_id,
                vote["referencia"],
                vote["expediente"],
                vote["referencia"],
            ),
        ).fetchone()
    return None if row is None else int(row["norma_id"])


def borrar_datos_usuario(chat_id: int) -> None:
    """Remove per-chat subscriptions, follows, notification history and requests."""
    with _connection() as connection:
        connection.execute("DELETE FROM suscriptores WHERE chat_id = ?", (chat_id,))
        connection.execute("DELETE FROM seguimientos WHERE chat_id = ?", (chat_id,))
        connection.execute("DELETE FROM avisos_enviados WHERE chat_id = ?", (chat_id,))
        if "explicaciones_solicitudes" in {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }:
            connection.execute(
                "DELETE FROM explicaciones_solicitudes WHERE chat_id = ?",
                (chat_id,),
            )


def crear_solicitud_explicacion(
    chat_id: int,
    texto_hash: str,
    origen: str,
) -> tuple[int, bool]:
    if (
        not isinstance(chat_id, int)
        or isinstance(chat_id, bool)
        or chat_id == 0
        or not -(2**63) <= chat_id <= 2**63 - 1
        or not re.fullmatch(r"[0-9a-f]{64}", texto_hash)
    ):
        raise ValueError("Identidad de solicitud no válida.")
    if re.fullmatch(r"[lv]:[1-9]\d*", origen) is None:
        raise ValueError("Origen de solicitud no válido.")
    with _connection() as connection:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO explicaciones_solicitudes(
                chat_id,texto_hash,origen,creado_en,estado
            ) VALUES(?,?,?,?, 'pendiente')
            """,
            (chat_id, texto_hash, origen, _now_iso()),
        )
        row = connection.execute(
            "SELECT id FROM explicaciones_solicitudes "
            "WHERE chat_id=? AND texto_hash=?",
            (chat_id, texto_hash),
        ).fetchone()
    if row is None:
        raise RuntimeError("No se pudo guardar la solicitud de explicación.")
    return int(row["id"]), cursor.rowcount > 0


def listar_solicitudes_explicacion(
    texto_hash: str | None = None,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        if texto_hash is None:
            rows = connection.execute(
                "SELECT * FROM explicaciones_solicitudes "
                "ORDER BY creado_en,id"
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM explicaciones_solicitudes "
                "WHERE texto_hash=? ORDER BY creado_en,id",
                (texto_hash,),
            ).fetchall()
    return [dict(row) for row in rows]


def listar_solicitudes_pendientes_explicacion() -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM explicaciones_solicitudes "
            "WHERE estado='pendiente' ORDER BY creado_en,id"
        ).fetchall()
    return [dict(row) for row in rows]


def actualizar_estado_solicitud_explicacion(
    solicitud_id: int,
    estado: str,
) -> None:
    if estado not in {"pendiente", "procesando"}:
        raise ValueError("Estado de solicitud no válido.")
    with _connection() as connection:
        cursor = connection.execute(
            "UPDATE explicaciones_solicitudes SET estado=? WHERE id=?",
            (estado, solicitud_id),
        )
        if cursor.rowcount == 0:
            raise ValueError(f"No existe la solicitud {solicitud_id}.")


def borrar_solicitud_explicacion(solicitud_id: int) -> None:
    with _connection() as connection:
        connection.execute(
            "DELETE FROM explicaciones_solicitudes WHERE id=?",
            (solicitud_id,),
        )


def actualizar_solicitudes_hash_explicacion(
    texto_hash: str,
    estado: str,
) -> None:
    if estado not in {"pendiente", "procesando"}:
        raise ValueError("Estado de solicitud no válido.")
    with _connection() as connection:
        connection.execute(
            "UPDATE explicaciones_solicitudes SET estado=? WHERE texto_hash=?",
            (estado, texto_hash),
        )


def restablecer_solicitudes_explicacion() -> None:
    with _connection() as connection:
        connection.execute(
            "UPDATE explicaciones_solicitudes SET estado='pendiente' "
            "WHERE estado='procesando'"
        )


def borrar_solicitudes_explicacion_hash(texto_hash: str) -> int:
    with _connection() as connection:
        cursor = connection.execute(
            "DELETE FROM explicaciones_solicitudes WHERE texto_hash=?",
            (texto_hash,),
        )
        return cursor.rowcount


def caducar_solicitudes_explicacion(
    caducadas_antes: str,
) -> list[dict[str, Any]]:
    expired = listar_solicitudes_explicacion_caducadas(caducadas_antes)
    if expired:
        with _connection() as connection:
            connection.executemany(
                "DELETE FROM explicaciones_solicitudes WHERE id=?",
                ((int(row["id"]),) for row in expired),
            )
    return expired


def listar_solicitudes_explicacion_caducadas(
    caducadas_antes: str,
) -> list[dict[str, Any]]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM explicaciones_solicitudes "
            "WHERE creado_en < ? ORDER BY creado_en,id",
            (caducadas_antes,),
        ).fetchall()
    return [dict(row) for row in rows]


def resumen_solicitudes_explicacion() -> dict[str, int]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT estado,COUNT(*) AS n FROM explicaciones_solicitudes "
            "GROUP BY estado"
        ).fetchall()
    result = {"pendiente": 0, "procesando": 0}
    result.update({str(row["estado"]): int(row["n"]) for row in rows})
    return result


def solicitud_explicacion_de_chat(
    chat_id: int,
    texto_hash: str,
) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM explicaciones_solicitudes "
            "WHERE chat_id=? AND texto_hash=?",
            (chat_id, texto_hash),
        ).fetchone()
    return dict(row) if row else None


def contar_solicitudes_pendientes_chat(chat_id: int) -> int:
    with _connection() as connection:
        return int(
            connection.execute(
                "SELECT COUNT(*) FROM explicaciones_solicitudes "
                "WHERE chat_id=?",
                (chat_id,),
            ).fetchone()[0]
        )


def estadisticas_explicaciones_titulo(
    modelo: str,
    prompt_version: str,
    glosario_version: str,
) -> dict[str, Any]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT estado,duracion_s FROM explicaciones_titulo "
            "WHERE modelo=? AND prompt_version=? AND glosario_version=?",
            (modelo, prompt_version, glosario_version),
        ).fetchall()
        errors = int(
            connection.execute(
                "SELECT COUNT(*) FROM explicaciones_avisos_error "
                "WHERE explicacion_id IN (SELECT id FROM explicaciones_titulo "
                "WHERE modelo=? AND prompt_version=? AND glosario_version=?)",
                (modelo, prompt_version, glosario_version),
            ).fetchone()[0]
        )
    totals = {"ok": 0, "rechazado": 0, "error": 0}
    durations = []
    for row in rows:
        status = str(row["estado"])
        if status in totals:
            totals[status] += 1
        if row["duracion_s"] is not None:
            durations.append(float(row["duracion_s"]))
    durations.sort()
    middle = len(durations) // 2
    median = (
        durations[middle]
        if len(durations) % 2
        else (durations[middle - 1] + durations[middle]) / 2
    ) if durations else None
    return {
        **totals,
        "latencia_mediana_s": median,
        "informes_error": errors,
    }


def reservar_aviso(chat_id: int, evento_clave: str) -> bool:
    """Atomically claim an event for a chat so global/follow delivery cannot duplicate."""
    with _connection() as connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO avisos_enviados "
            "(chat_id, evento_clave, enviado_en) VALUES (?, ?, ?)",
            (chat_id, evento_clave, _now_iso()),
        )
        return cursor.rowcount > 0


def cancelar_aviso_reservado(chat_id: int, evento_clave: str) -> None:
    with _connection() as connection:
        connection.execute(
            "DELETE FROM avisos_enviados WHERE chat_id = ? AND evento_clave = ?",
            (chat_id, evento_clave),
        )


def get_meta(clave: str) -> str | None:
    with _connection() as connection:
        row = connection.execute("SELECT valor FROM meta WHERE clave = ?", (clave,)).fetchone()
    return None if row is None else str(row["valor"])


def set_meta(clave: str, valor: Any) -> None:
    with _connection() as connection:
        connection.execute(
            "INSERT INTO meta (clave, valor) VALUES (?, ?) "
            "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (clave, str(valor)),
        )


def guardar_texto_boe(record: Mapping[str, Any]) -> None:
    required = (
        "boe_id",
        "url",
        "hash",
        "descargado_en",
        "tamano",
        "ruta_cache",
        "tiene_preambulo",
        "n_articulos",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise ValueError(f"Faltan campos de boe_textos: {', '.join(missing)}.")
    if re.fullmatch(r"BOE-A-\d{4}-\d+", str(record["boe_id"])) is None:
        raise ValueError("boe_id no tiene el formato oficial BOE-A-AAAA-NNNNN.")
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO boe_textos(
                boe_id,url,hash,descargado_en,tamano,ruta_cache,
                tiene_preambulo,n_articulos
            ) VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(boe_id) DO UPDATE SET
                url=excluded.url,
                hash=excluded.hash,
                descargado_en=excluded.descargado_en,
                tamano=excluded.tamano,
                ruta_cache=excluded.ruta_cache,
                tiene_preambulo=excluded.tiene_preambulo,
                n_articulos=excluded.n_articulos
            """,
            (
                record["boe_id"],
                record["url"],
                record["hash"],
                record["descargado_en"],
                int(record["tamano"]),
                record["ruta_cache"],
                int(bool(record["tiene_preambulo"])),
                int(record["n_articulos"]),
            ),
        )


def obtener_texto_boe(boe_id: str) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT * FROM boe_textos WHERE boe_id=?", (boe_id,)
        ).fetchone()
    return None if row is None else dict(row)


def obtener_resumen_boe(
    norma_id: int,
    texto_hash: str,
    modelo: str,
    prompt_version: str,
) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT * FROM resumenes_boe
            WHERE norma_id=? AND texto_hash=? AND modelo=? AND prompt_version=?
            """,
            (norma_id, texto_hash, modelo, prompt_version),
        ).fetchone()
    return None if row is None else dict(row)


def guardar_resumen_boe(record: Mapping[str, Any]) -> int:
    required = (
        "norma_id",
        "boe_id",
        "texto_hash",
        "modelo",
        "prompt_version",
        "base",
        "contenido_json",
        "estado",
        "generado_en",
        "duracion_s",
        "num_ctx",
    )
    missing = [key for key in required if key not in record]
    if missing:
        raise ValueError(f"Faltan campos de resumenes_boe: {', '.join(missing)}.")
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO resumenes_boe(
                norma_id,boe_id,texto_hash,modelo,prompt_version,base,
                contenido_json,estado,motivo_rechazo,generado_en,duracion_s,
                num_ctx,prompt_eval_count,prompt_eval_duration_s,prompt_eval_tps,
                eval_count,eval_duration_s,eval_tps,comprobaciones_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(norma_id,texto_hash,modelo,prompt_version) DO UPDATE SET
                boe_id=excluded.boe_id,
                base=excluded.base,
                contenido_json=excluded.contenido_json,
                estado=excluded.estado,
                motivo_rechazo=excluded.motivo_rechazo,
                generado_en=excluded.generado_en,
                duracion_s=excluded.duracion_s,
                num_ctx=excluded.num_ctx,
                prompt_eval_count=excluded.prompt_eval_count,
                prompt_eval_duration_s=excluded.prompt_eval_duration_s,
                prompt_eval_tps=excluded.prompt_eval_tps,
                eval_count=excluded.eval_count,
                eval_duration_s=excluded.eval_duration_s,
                eval_tps=excluded.eval_tps,
                comprobaciones_json=excluded.comprobaciones_json
            """,
            (
                int(record["norma_id"]),
                record["boe_id"],
                record["texto_hash"],
                record["modelo"],
                record["prompt_version"],
                record["base"],
                record["contenido_json"],
                record["estado"],
                record.get("motivo_rechazo"),
                record["generado_en"],
                float(record["duracion_s"]),
                int(record["num_ctx"]),
                int(record.get("prompt_eval_count", 0)),
                float(record.get("prompt_eval_duration_s", 0)),
                float(record.get("prompt_eval_tps", 0)),
                int(record.get("eval_count", 0)),
                float(record.get("eval_duration_s", 0)),
                float(record.get("eval_tps", 0)),
                record.get("comprobaciones_json", "[]"),
            ),
        )
        row = connection.execute(
            """
            SELECT id FROM resumenes_boe
            WHERE norma_id=? AND texto_hash=? AND modelo=? AND prompt_version=?
            """,
            (
                int(record["norma_id"]),
                record["texto_hash"],
                record["modelo"],
                record["prompt_version"],
            ),
        ).fetchone()
    return int(row["id"])


def registrar_aviso_error_resumen(resumen_id: int) -> int:
    with _connection() as connection:
        connection.execute(
            "INSERT INTO resumenes_avisos_error(resumen_id,creado_en) VALUES(?,?)",
            (int(resumen_id), _now_iso()),
        )
        return int(
            connection.execute(
                "SELECT COUNT(*) FROM resumenes_avisos_error WHERE resumen_id=?",
                (int(resumen_id),),
            ).fetchone()[0]
        )


def estadisticas_resumenes_boe() -> dict[str, Any]:
    with _connection() as connection:
        rows = connection.execute(
            "SELECT estado,COUNT(*) AS cantidad,AVG(duracion_s) AS media "
            "FROM resumenes_boe GROUP BY estado"
        ).fetchall()
        avisos = connection.execute(
            "SELECT COUNT(*) FROM resumenes_avisos_error"
        ).fetchone()[0]
    result: dict[str, Any] = {
        "guardados": 0,
        "ok": 0,
        "rechazados": 0,
        "errores": 0,
        "duracion_media_s": None,
        "avisos_error": int(avisos),
    }
    weighted_duration = 0.0
    for row in rows:
        state = str(row["estado"])
        count = int(row["cantidad"])
        result["guardados"] += count
        key = {"ok": "ok", "rechazado": "rechazados", "error": "errores"}[state]
        result[key] = count
        if row["media"] is not None:
            weighted_duration += float(row["media"]) * count
    if result["guardados"]:
        result["duracion_media_s"] = weighted_duration / result["guardados"]
    return result


def perfil_rendimiento_resumen(modelo: str) -> dict[str, float | None]:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT SUM(prompt_eval_count) / NULLIF(SUM(prompt_eval_duration_s),0)
                       AS prompt_tps,
                   SUM(eval_count) / NULLIF(SUM(eval_duration_s),0)
                       AS generation_tps
            FROM resumenes_boe
            WHERE modelo=? AND estado='ok'
              AND prompt_eval_tps>0 AND eval_tps>0
            """,
            (modelo,),
        ).fetchone()
    return {
        "prompt_tps": (
            float(row["prompt_tps"]) if row and row["prompt_tps"] else None
        ),
        "generation_tps": (
            float(row["generation_tps"]) if row and row["generation_tps"] else None
        ),
    }


def obtener_normas_con_boe(
    limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    if limit < 1 or offset < 0:
        raise ValueError("limit debe ser positivo y offset no negativo.")
    with _connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM leyes
            WHERE es_demo=0 AND boe_id IS NOT NULL AND TRIM(boe_id)!=''
              AND boe_url IS NOT NULL AND TRIM(boe_url)!=''
            ORDER BY boe_fecha DESC, id
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def obtener_explicacion_titulo(
    texto_hash: str,
    modelo: str,
    prompt_version: str,
    glosario_version: str,
) -> dict[str, Any] | None:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT * FROM explicaciones_titulo
            WHERE texto_hash=? AND modelo=? AND prompt_version=?
              AND glosario_version=?
            """,
            (texto_hash, modelo, prompt_version, glosario_version),
        ).fetchone()
        return dict(row) if row else None


def guardar_explicacion_titulo(record: Mapping[str, Any]) -> None:
    required = (
        "texto_hash",
        "titulo_normalizado",
        "contexto",
        "modelo",
        "prompt_version",
        "glosario_version",
        "contenido",
        "estado",
        "motivo_rechazo",
        "comprobaciones_fallidas",
        "generado_en",
        "duracion_s",
    )
    missing = [field for field in required if field not in record]
    if missing:
        raise ValueError(f"Faltan campos de explicación: {', '.join(missing)}.")
    if record["estado"] not in {"ok", "rechazado", "error"}:
        raise ValueError("Estado de explicación no válido.")
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO explicaciones_titulo(
                texto_hash,titulo_normalizado,contexto,modelo,prompt_version,
                glosario_version,contenido,estado,motivo_rechazo,
                comprobaciones_fallidas,generado_en,duracion_s
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(texto_hash,modelo,prompt_version,glosario_version)
            DO UPDATE SET
                titulo_normalizado=excluded.titulo_normalizado,
                contexto=excluded.contexto,
                contenido=excluded.contenido,
                estado=excluded.estado,
                motivo_rechazo=excluded.motivo_rechazo,
                comprobaciones_fallidas=excluded.comprobaciones_fallidas,
                generado_en=excluded.generado_en,
                duracion_s=excluded.duracion_s
            """,
            tuple(record[field] for field in required),
        )


def registrar_error_explicacion(explicacion_id: int) -> None:
    with _connection() as connection:
        exists = connection.execute(
            "SELECT 1 FROM explicaciones_titulo WHERE id=?",
            (explicacion_id,),
        ).fetchone()
        if exists is None:
            raise ValueError(f"No existe la explicación {explicacion_id}.")
        connection.execute(
            "INSERT INTO explicaciones_avisos_error(explicacion_id,creado_en) "
            "VALUES(?,?)",
            (explicacion_id, _now_iso()),
        )


def contar_errores_explicaciones() -> int:
    with _connection() as connection:
        return int(
            connection.execute(
                "SELECT COUNT(*) FROM explicaciones_avisos_error"
            ).fetchone()[0]
        )
