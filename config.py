"""Application configuration and logging setup."""

import logging
import os
from pathlib import Path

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

_level = getattr(logging, LOG_LEVEL, None)
if not isinstance(_level, int):
    raise ValueError(f"LOG_LEVEL no es válido: {LOG_LEVEL!r}. Usa DEBUG, INFO, WARNING, ERROR o CRITICAL.")

logging.basicConfig(
    level=_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def get_telegram_bot_token() -> str:
    """Return the Telegram token or explain how to configure it."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Falta TELEGRAM_BOT_TOKEN. Copia .env.example a .env y configura "
            "el token creado con @BotFather."
        )
    return token
