"""SQLite persistence for parliamentary laws, votes, subscribers, and metadata."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping

from config import DB_PATH as DEFAULT_DB_PATH

DB_PATH: str | Path = DEFAULT_DB_PATH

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
        "sesion": 0,
        "fecha": None,
        "titulo": "Registro de demostración: votación con más votos Sí (no es un dato real)",
        "si": 2,
        "no": 1,
        "abstenciones": 0,
        "resultado": "Aprobada",
        "detalle_url": None,
        "zip_url": None,
        "es_demo": 1,
    },
    {
        "expediente": "demo:votacion-rechazada",
        "sesion": 0,
        "fecha": None,
        "titulo": "Registro de demostración: votación con más votos No (no es un dato real)",
        "si": 1,
        "no": 2,
        "abstenciones": 0,
        "resultado": "Rechazada",
        "detalle_url": None,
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
        with connection:
            yield connection


def init_db(db_path: str | Path | None = None) -> None:
    """Create the schema and seed three clearly marked demo records if empty."""
    with _connection(db_path) as connection:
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
                es_demo INTEGER DEFAULT 0,
                actualizado_en TEXT
            );

            CREATE TABLE IF NOT EXISTS votaciones (
                id INTEGER PRIMARY KEY,
                expediente TEXT,
                sesion INTEGER,
                fecha TEXT,
                titulo TEXT,
                si INTEGER,
                no INTEGER,
                abstenciones INTEGER,
                resultado TEXT,
                detalle_url TEXT,
                zip_url TEXT,
                es_demo INTEGER DEFAULT 0,
                UNIQUE (expediente, sesion, titulo)
            );

            CREATE TABLE IF NOT EXISTS suscriptores (
                chat_id INTEGER PRIMARY KEY,
                creado_en TEXT
            );

            CREATE TABLE IF NOT EXISTS meta (
                clave TEXT PRIMARY KEY,
                valor TEXT
            );
            """
        )
        count = connection.execute(
            "SELECT (SELECT COUNT(*) FROM leyes) + (SELECT COUNT(*) FROM votaciones)"
        ).fetchone()[0]
        if count == 0:
            _guardar_ley(connection, _DEMO_LAW)
            for vote in _DEMO_VOTES:
                _guardar_votacion(connection, vote)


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
            expediente, titulo, fecha, estado, resultado, fuente_url, boe_url, es_demo, actualizado_en
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(expediente) DO UPDATE SET
            titulo = excluded.titulo,
            fecha = excluded.fecha,
            estado = excluded.estado,
            resultado = excluded.resultado,
            fuente_url = excluded.fuente_url,
            boe_url = excluded.boe_url,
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
            int(values.get("es_demo", 0)),
            values.get("actualizado_en") or _now_iso(),
        ),
    )


def guardar_ley(ley: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
    """Insert or update a law, using its technical/source identifier as key."""
    values = _values(ley, ("expediente",), kwargs)
    with _connection() as connection:
        _guardar_ley(connection, values)


def _guardar_votacion(connection: sqlite3.Connection, values: Mapping[str, Any]) -> None:
    connection.execute(
        """
        INSERT INTO votaciones (
            expediente, sesion, fecha, titulo, si, no, abstenciones, resultado,
            detalle_url, zip_url, es_demo
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(expediente, sesion, titulo) DO UPDATE SET
            fecha = excluded.fecha,
            si = excluded.si,
            no = excluded.no,
            abstenciones = excluded.abstenciones,
            resultado = excluded.resultado,
            detalle_url = excluded.detalle_url,
            zip_url = excluded.zip_url,
            es_demo = excluded.es_demo
        """,
        (
            values.get("expediente"),
            values.get("sesion"),
            _normalize_date(values.get("fecha")),
            values.get("titulo"),
            values.get("si"),
            values.get("no"),
            values.get("abstenciones"),
            values.get("resultado"),
            values.get("detalle_url"),
            values.get("zip_url"),
            int(values.get("es_demo", 0)),
        ),
    )


def guardar_votacion(votacion: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
    """Insert or update a vote by expediente, session, and full title."""
    values = _values(votacion, ("expediente", "sesion", "titulo"), kwargs)
    with _connection() as connection:
        _guardar_votacion(connection, values)


def obtener_ultimas_leyes(limit: int = 5) -> list[dict[str, Any]]:
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit debe ser un entero mayor o igual que cero.")
    with _connection() as connection:
        rows = connection.execute(
            "SELECT * FROM leyes ORDER BY fecha DESC, id DESC LIMIT ?", (limit,)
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


def existe_ley(expediente: str) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM leyes WHERE expediente = ?", (expediente,)
        ).fetchone()
    return row is not None


def existe_votacion(expediente: str, sesion: int, titulo: str) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM votaciones WHERE expediente = ? AND sesion = ? AND titulo = ?",
            (expediente, sesion, titulo),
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
