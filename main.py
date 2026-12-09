"""Coordinator for scheduled perception, decisions, persistence, and Telegram."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any

import requests
from telegram import Bot
from telegram.error import TelegramError
from telegram.ext import Application, CallbackContext

import config
import database
import scraper
from bot import configurar_handlers
from decision import construir_aviso, detectar_novedades

LOGGER = logging.getLogger(__name__)
BASELINE_META_KEY = "primera_actualizacion_completada"


def _new_laws(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return detectar_novedades(records, database.existe_ley)


def _new_votes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        record
        for record in records
        if not database.existe_votacion(
            str(record.get("expediente", "")),
            int(record.get("sesion", 0)),
            str(record.get("titulo", "")),
        )
    ]


def _save_records(
    laws: list[dict[str, Any]],
    votes: list[dict[str, Any]],
    updated_at: str,
    set_baseline: bool,
) -> None:
    for law in laws:
        database.guardar_ley({**law, "actualizado_en": updated_at})
    for vote in votes:
        database.guardar_votacion(vote)
    database.set_meta("ultima_actualizacion", updated_at)
    if set_baseline:
        database.set_meta(BASELINE_META_KEY, "1")


async def _notify_subscribers(bot: Bot, records: list[dict[str, Any]]) -> None:
    if not records:
        return
    subscribers = await asyncio.to_thread(database.listar_suscriptores)
    updated_at = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    for chat_id in subscribers:
        for record in records:
            try:
                text = construir_aviso(record)
                if updated_at:
                    text += f"\nÚltima actualización: {updated_at}"
                await bot.send_message(chat_id=chat_id, text=text)
            except TelegramError as exc:
                LOGGER.warning("No se pudo notificar al chat_id %s: %s", chat_id, exc)


async def actualizar_datos(bot: Bot) -> bool:
    """Fetch once, persist available sources, and notify only post-baseline changes."""
    try:
        result = await asyncio.to_thread(scraper.obtener_noticias_o_leyes)
    except (requests.RequestException, ValueError, OSError):
        LOGGER.exception("No se pudieron consultar las fuentes; se mantienen los datos guardados")
        return False

    laws = result.get("leyes") or []
    votes = result.get("votaciones") or []
    if not laws and not votes:
        LOGGER.warning("No se recibieron registros; se conservan los datos almacenados")
        return False
    if not laws:
        LOGGER.warning("La fuente de iniciativas no devolvió registros; se conserva su contenido")
    if not votes:
        LOGGER.warning("La fuente de votaciones no devolvió registros; se conserva su contenido")

    try:
        baseline_complete = await asyncio.to_thread(database.get_meta, BASELINE_META_KEY)
        new_laws = await asyncio.to_thread(_new_laws, laws)
        new_votes = await asyncio.to_thread(_new_votes, votes)
    except sqlite3.Error:
        LOGGER.exception("No se pudo consultar la base de datos antes de guardar las novedades")
        return False
    notify_records: list[dict[str, Any]] = []
    complete_snapshot = bool(laws and votes)
    if baseline_complete:
        for law in new_laws:
            if not law.get("es_demo") and law.get("fecha"):
                boe_url = await asyncio.to_thread(
                    scraper.buscar_publicacion_boe,
                    str(law.get("titulo") or ""),
                    str(law["fecha"]),
                )
                if boe_url:
                    law["boe_url"] = boe_url
            notify_records.append(law)
        notify_records.extend(new_votes)
    elif complete_snapshot:
        LOGGER.info("Primera carga de datos: se establece la línea base sin enviar avisos")
    else:
        LOGGER.warning(
            "Actualización parcial: se guardan los datos disponibles sin establecer la línea base "
            "ni enviar avisos históricos"
        )

    updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        await asyncio.to_thread(
            _save_records,
            laws,
            votes,
            updated_at,
            complete_snapshot or bool(baseline_complete),
        )
    except (OSError, ValueError, sqlite3.Error):
        LOGGER.exception("No se pudieron guardar los registros recibidos")
        return False

    await _notify_subscribers(bot, notify_records)
    LOGGER.info(
        "Actualización completada: %s iniciativas, %s votaciones, %s novedades notificables",
        len(laws),
        len(votes),
        len(notify_records),
    )
    return True


async def _scheduled_update(context: CallbackContext[Any, Any, Any, Any]) -> None:
    await actualizar_datos(context.bot)


async def _post_init(application: Application) -> None:
    await asyncio.to_thread(database.init_db)
    await actualizar_datos(application.bot)


def crear_aplicacion() -> Application:
    application = (
        Application.builder()
        .token(config.get_telegram_bot_token())
        .post_init(_post_init)
        .build()
    )
    configurar_handlers(application)
    if application.job_queue is None:
        raise RuntimeError(
            "JobQueue no está disponible. Instala las dependencias con "
            "'pip install -r requirements.txt'."
        )
    application.job_queue.run_repeating(
        _scheduled_update,
        interval=float(config.UPDATE_INTERVAL_HOURS) * 60 * 60,
        first=float(config.UPDATE_INTERVAL_HOURS) * 60 * 60,
        name="actualizacion-transparencia",
        job_kwargs={"max_instances": 1, "coalesce": True},
    )
    return application


def main() -> None:
    application = crear_aplicacion()
    LOGGER.info("Iniciando el bot de transparencia parlamentaria")
    application.run_polling()


if __name__ == "__main__":
    main()
