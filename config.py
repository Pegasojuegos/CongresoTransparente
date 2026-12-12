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

ACCESO_CONGRESO = os.getenv("ACCESO_CONGRESO", "auto").strip().lower()
if ACCESO_CONGRESO not in {"auto", "requests", "navegador"}:
    raise ValueError("ACCESO_CONGRESO debe ser auto, requests o navegador.")
NAV_COMANDO = os.getenv("NAV_COMANDO", "flatpak run com.brave.Browser").strip()
NAV_CDP_PORT = int(_positive_number("NAV_CDP_PORT", "9222", int))
_nav_perfil = os.getenv("NAV_PERFIL", "").strip()
NAV_PERFIL = _nav_perfil or str(
    Path.home() / ".var/app/com.brave.Browser/config/congreso-bot-profile"
)
NAV_RETARDO_MIN = float(_positive_number("NAV_RETARDO_MIN", "5", float))
NAV_RETARDO_MAX = float(_positive_number("NAV_RETARDO_MAX", "15", float))
if NAV_RETARDO_MIN < 4:
    raise ValueError("NAV_RETARDO_MIN nunca puede ser menor que 4.")
if NAV_RETARDO_MAX < NAV_RETARDO_MIN:
    raise ValueError("NAV_RETARDO_MAX debe ser mayor o igual que NAV_RETARDO_MIN.")
NAV_LOTE_MIN = int(_positive_number("NAV_LOTE_MIN", "30", int))
NAV_LOTE_MAX = int(_positive_number("NAV_LOTE_MAX", "50", int))
NAV_PAUSA_LOTE_MIN = int(_positive_number("NAV_PAUSA_LOTE_MIN", "180", int))
NAV_PAUSA_LOTE_MAX = int(_positive_number("NAV_PAUSA_LOTE_MAX", "480", int))
NAV_MAX_DIA = int(_positive_number("NAV_MAX_DIA", "600", int))
NAV_MAX_CICLO = int(_positive_number("NAV_MAX_CICLO", "20", int))
NAV_VENTANA_INICIO = int(_positive_number("NAV_VENTANA_INICIO", "8", int))
NAV_VENTANA_FIN = int(_positive_number("NAV_VENTANA_FIN", "22", int))
NAV_IDLE_CIERRE_MIN = int(_positive_number("NAV_IDLE_CIERRE_MIN", "10", int))
SONDEO_REQUESTS_HORAS = int(_positive_number("SONDEO_REQUESTS_HORAS", "24", int))

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b").strip()
OLLAMA_NUM_CTX = int(_positive_number("OLLAMA_NUM_CTX", "2048", int))
OLLAMA_TEMPERATURE = float(os.getenv("OLLAMA_TEMPERATURE", "0.1"))
if not 0 <= OLLAMA_TEMPERATURE <= 2:
    raise ValueError("OLLAMA_TEMPERATURE debe estar entre 0 y 2.")
OLLAMA_SEED = int(os.getenv("OLLAMA_SEED", "42"))
OLLAMA_TIMEOUT = float(_positive_number("OLLAMA_TIMEOUT", "300", float))
OLLAMA_KEEP_ALIVE = os.getenv("OLLAMA_KEEP_ALIVE", "30m").strip()
OLLAMA_THINK = _boolean("OLLAMA_THINK", "0")
EXPLICACION_TERMINOS_ACUSACION = tuple(
    term.strip()
    for term in os.getenv(
        "EXPLICACION_TERMINOS_ACUSACION",
        "corrupción,trama corrupta,fraude,malversación,estafa,irregularidad",
    ).split(",")
    if term.strip()
)
EXPLICACION_ACUSACION_RESPALDO = tuple(
    term.strip()
    for term in os.getenv(
        "EXPLICACION_ACUSACION_RESPALDO",
        "múltiples tramas corruptas",
    ).split(",")
    if term.strip()
)
EXPLICACION_ACTIVO = _boolean("EXPLICACION_ACTIVO", "1")
EXPLICACION_COLA_MAX = int(
    _positive_number("EXPLICACION_COLA_MAX", "500", int)
)
EXPLICACION_LOTE_ARRANQUE = int(
    _positive_number("EXPLICACION_LOTE_ARRANQUE", "30", int)
)
EXPLICACION_MAX_POR_CHAT_HORA = int(
    _positive_number("EXPLICACION_MAX_POR_CHAT_HORA", "10", int)
)
EXPLICACION_SOLICITUDES_MAX_POR_CHAT = int(
    _positive_number("EXPLICACION_SOLICITUDES_MAX_POR_CHAT", "3", int)
)
EXPLICACION_SOLICITUD_CADUCIDAD_HORAS = int(
    _positive_number("EXPLICACION_SOLICITUD_CADUCIDAD_HORAS", "48", int)
)

# Fixed compatibility defaults for the disabled legacy BOE-summary module.
RESUMEN_ACTIVO = False
RESUMEN_CONCURRENCIA = 1
RESUMEN_COLA_MAX = 10
RESUMEN_MAX_POR_CHAT_HORA = 5
RESUMEN_MAX_LLAMADAS = 6
RESUMEN_MAX_SEGUNDOS = 300.0
RESUMEN_MAX_SEGUNDOS_PETICION = 120.0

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
