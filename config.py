"""Application configuration and logging setup."""

import logging
import os
import re
import traceback
from pathlib import Path
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv

load_dotenv()


def _positive_number(name: str, default: str, cast: type[int] | type[float]) -> int | float:
    value = os.getenv(name, default)
    try:
        parsed = cast(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} debe ser un número válido; valor recibido: {value!r}.") from exc
    if parsed <= 0:
        raise ValueError(f"{name} debe ser mayor que cero.")
    return parsed


DB_PATH = Path(os.getenv("DB_PATH", "transparencia.db"))
UPDATE_INTERVAL_HOURS = _positive_number("UPDATE_INTERVAL_HOURS", "6", int)
REQUEST_TIMEOUT = _positive_number("REQUEST_TIMEOUT", "10", float)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = Path(os.getenv("LOG_FILE", "logs/congreso.log"))
LOG_MAX_BYTES = int(_positive_number("LOG_MAX_BYTES", "5242880", int))
LOG_BACKUP_COUNT = int(_positive_number("LOG_BACKUP_COUNT", "5", int))
BACKUP_DB_DIR = Path(os.getenv("BACKUP_DB_DIR", "backups"))
BACKUP_DB_RETENTION = int(_positive_number("BACKUP_DB_RETENTION", "7", int))
BACKUP_DB_INTERVAL_HOURS = int(
    _positive_number("BACKUP_DB_INTERVAL_HOURS", "24", int)
)

ADMIN_CHAT_ID: int | None = None
_admin_chat_id = os.getenv("ADMIN_CHAT_ID", "").strip()
if _admin_chat_id:
    try:
        ADMIN_CHAT_ID = int(_admin_chat_id)
    except ValueError as exc:
        raise ValueError("ADMIN_CHAT_ID debe ser un identificador numérico de chat.") from exc


def _boolean(name: str, default: str = "0") -> bool:
    value = os.getenv(name, default).strip().lower()
    if value not in {"0", "1", "true", "false", "yes", "no", "on", "off"}:
        raise ValueError(
            f"{name} debe ser 0/1 o true/false; valor recibido: {value!r}."
        )
    return value in {"1", "true", "yes", "on"}


DEMO_MODE = _boolean("DEMO_MODE", "0")
VOTACIONES_DIAS_ATRAS = int(_positive_number("VOTACIONES_DIAS_ATRAS", "7", int))
MAX_DETALLES_POR_CICLO = int(
    _positive_number("MAX_DETALLES_POR_CICLO", "30", int)
)
DETALLE_MAX_INTENTOS_RED = int(
    _positive_number("DETALLE_MAX_INTENTOS_RED", "3", int)
)
DETALLE_REINTENTO_SIN_DETALLE_HORAS = int(
    _positive_number("DETALLE_REINTENTO_SIN_DETALLE_HORAS", "24", int)
)
DETALLE_VENTANA_SIN_DETALLE_DIAS = int(
    _positive_number("DETALLE_VENTANA_SIN_DETALLE_DIAS", "14", int)
)
BOE_DIAS_MAX_REINTENTO = int(
    _positive_number("BOE_DIAS_MAX_REINTENTO", "45", int)
)
BOE_VENTANA_DIAS_RDL = int(
    _positive_number("BOE_VENTANA_DIAS_RDL", "7", int)
)
BOE_VENTANA_DIAS_LEYES = int(
    _positive_number("BOE_VENTANA_DIAS_LEYES", "30", int)
)
MAX_BOE_SUMARIOS_POR_CICLO = int(
    _positive_number("MAX_BOE_SUMARIOS_POR_CICLO", "30", int)
)
MAX_SEGUIMIENTOS = int(_positive_number("MAX_SEGUIMIENTOS", "20", int))

_level = getattr(logging, LOG_LEVEL, None)
if not isinstance(_level, int):
    raise ValueError(f"LOG_LEVEL no es válido: {LOG_LEVEL!r}. Usa DEBUG, INFO, WARNING, ERROR o CRITICAL.")

class _RedactingFilter(logging.Filter):
    _token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if self._token:
            message = message.replace(self._token, "[telegram-token]")
        message = re.sub(r"https://api\.telegram\.org/bot[^/\s]+/", "https://api.telegram.org/bot[telegram-token]/", message)
        record.msg = message
        record.args = ()
        if record.exc_info:
            exc_text = "".join(traceback.format_exception(*record.exc_info))
            if self._token:
                exc_text = exc_text.replace(self._token, "[telegram-token]")
            exc_text = re.sub(
                r"https://api\.telegram\.org/bot[^/\s]+/",
                "https://api.telegram.org/bot[telegram-token]/",
                exc_text,
            )
            record.exc_text = exc_text
        return True


def configure_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_congreso_logging_configured", False):
        return
    root.setLevel(_level)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    redactor = _RedactingFilter()

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    rotating = RotatingFileHandler(
        LOG_FILE,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    rotating.setFormatter(formatter)
    rotating.addFilter(redactor)
    root.addHandler(rotating)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(redactor)
    root.addHandler(console)
    setattr(root, "_congreso_logging_configured", True)


configure_logging()


def get_telegram_bot_token() -> str:
    """Return the Telegram token or explain how to configure it."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Falta TELEGRAM_BOT_TOKEN. Copia .env.example a .env y configura "
            "el token creado con @BotFather."
        )
    return token
