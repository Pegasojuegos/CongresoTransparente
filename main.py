"""Coordinator for scheduled perception, decisions, persistence, and Telegram."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from urllib.error import URLError
from urllib.request import urlopen
from datetime import datetime, timezone, date, timedelta
from typing import Any

import requests
from telegram import Bot
from telegram.error import Forbidden, TelegramError
from telegram.ext import Application, CallbackContext

import config
import database
import scraper
import teclados
from explicacion_service import ExplicacionWorker, item_para_votacion
from bot import configurar_handlers
from explicacion_prompts import PROMPT_VERSION
from explicacion_titulos import cargar_glosario
from scripts.backup_db import backup_database
from decision import (
    construir_aviso,
    construir_aviso_boe,
    construir_aviso_votacion,
    crear_evento_boe,
    crear_evento_votacion,
    detectar_novedades,
    votacion_en_ventana_reciente,
)

LOGGER = logging.getLogger(__name__)
BASELINE_META_KEY = "primera_actualizacion_completada"
CONGRESO_LAST_SUCCESS = "congreso_ultimo_exito"
CONGRESO_LAST_FAILURE = "congreso_ultimo_fallo"
CONGRESO_CONSECUTIVE_403 = "congreso_403_consecutivos"
CONGRESO_NEXT_RETRY = "congreso_proximo_reintento"
CONGRESO_BLOCK_REFERENCE = "congreso_bloqueo_referencia"


def _votacion_tiene_explicacion_guardada(vote: dict[str, Any]) -> bool:
    item = item_para_votacion(vote)
    if item.respaldo_directo:
        return False
    glossary_version, _ = cargar_glosario()
    record = database.obtener_explicacion_titulo(
        item.hash,
        config.OLLAMA_MODEL,
        PROMPT_VERSION,
        glossary_version,
    )
    return bool(record and record.get("estado") == "ok")


def _ollama_is_active() -> bool:
    try:
        with urlopen(f"{config.OLLAMA_URL}/api/tags", timeout=1.5) as response:
            return response.status == 200
    except (OSError, URLError, TimeoutError):
        return False


async def _notificar_solicitud_explicacion(
    bot: Bot,
    request: dict[str, Any],
    outcome: str,
) -> bool:
    chat_id = int(request["chat_id"])
    if outcome == "ok":
        text = "La explicación automática solicitada ya está disponible."
        markup = teclados.aviso_explicacion(str(request.get("origen") or ""))
    elif outcome == "rechazado":
        text = (
            "No se ha podido generar una explicación automática; "
            "se mantiene la descripción básica."
        )
        markup = None
    elif outcome == "error":
        text = (
            "No se ha podido generar una explicación automática; "
            "se mantiene la descripción básica."
        )
        markup = None
    elif outcome == "caducada":
        text = (
            "La solicitud ha caducado y no se ha generado una explicación "
            "automática; se mantiene la descripción básica."
        )
        markup = None
    else:
        raise ValueError(f"Resultado de solicitud desconocido: {outcome!r}.")
    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=markup,
            disable_web_page_preview=True,
        )
    except Forbidden as exc:
        LOGGER.info(
            "El chat_id %s bloqueó el bot; se borran solicitudes temporales: %s",
            chat_id,
            exc,
        )
        try:
            await asyncio.to_thread(database.borrar_datos_usuario, chat_id)
        except sqlite3.Error:
            LOGGER.exception(
                "No se pudieron borrar datos del chat_id %s tras Forbidden",
                chat_id,
            )
        return True
    except (TelegramError, OSError, ValueError):
        LOGGER.exception(
            "No se pudo notificar el resultado de una solicitud al chat_id %s",
            chat_id,
        )
        return False
    return True


def _backoff_seconds(consecutive_403: int) -> int:
    if consecutive_403 <= 1:
        return 3600
    if consecutive_403 == 2:
        return 10800
    if consecutive_403 == 3:
        return 21600
    return 86400


def registrar_bloqueo_congreso(codigo: int, referencia: str | None) -> bool:
    """Persist a Congreso 403/429 and log once for each blocked cycle."""
    now = datetime.now(timezone.utc)
    previous = int(database.get_meta(CONGRESO_CONSECUTIVE_403) or "0")
    consecutive = previous + 1 if codigo == 403 else previous
    seconds = _backoff_seconds(max(consecutive, 1))
    next_retry = now + timedelta(seconds=seconds)
    database.set_meta(CONGRESO_LAST_FAILURE, now.isoformat(timespec="seconds"))
    database.set_meta(CONGRESO_CONSECUTIVE_403, str(consecutive))
    database.set_meta(CONGRESO_NEXT_RETRY, next_retry.isoformat(timespec="seconds"))
    if referencia:
        database.set_meta(CONGRESO_BLOCK_REFERENCE, referencia)
    LOGGER.warning(
        "Bloqueo del Congreso HTTP %s; próximo reintento en %s segundos",
        codigo,
        seconds,
    )
    return True


def registrar_exito_congreso() -> None:
    now = datetime.now(timezone.utc)
    next_retry = now + timedelta(hours=1)
    database.set_meta(CONGRESO_LAST_SUCCESS, now.isoformat(timespec="seconds"))
    database.set_meta(CONGRESO_CONSECUTIVE_403, "0")
    database.set_meta(CONGRESO_NEXT_RETRY, next_retry.isoformat(timespec="seconds"))
    database.set_meta(CONGRESO_BLOCK_REFERENCE, "")


def _new_laws(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return detectar_novedades(records, database.existe_ley)


def _new_votes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        record
        for record in records
        if not database.existe_votacion(
            str(record.get("legislatura", "XV")),
            int(record.get("sesion", 0)),
            int(record.get("numero_votacion", 0)),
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


async def _notify_events(
    bot: Bot,
    events: list[dict[str, Any]],
    pause: Any = asyncio.sleep,
) -> None:
    """Deliver deduplicated notifications through an injectable Telegram client."""
    for event in events:
        event_type = event.get("tipo")
        norm = event.get("norma")
        norm = norm if isinstance(norm, dict) else None
        vote = event.get("votacion")
        vote = vote if isinstance(vote, dict) else None
        try:
            if event_type == "nueva_votacion" and vote:
                subscribers = await asyncio.to_thread(database.listar_suscriptores)
                reference = vote.get("referencia")
                followers = (
                    await asyncio.to_thread(
                        database.chats_seguidores_de_votacion,
                        int(vote["id"]),
                    )
                    if reference
                    else []
                )
                recipients = sorted(set(subscribers) | set(followers))
            elif event_type == "publicada_en_boe" and norm:
                followers = await asyncio.to_thread(
                    database.chats_seguidores_de_norma,
                    int(norm["id"]),
                )
                recipients = sorted(set(followers))
            elif event_type == "nueva_norma":
                recipients = await asyncio.to_thread(database.listar_suscriptores)
            else:
                LOGGER.error("Tipo o contenido de aviso desconocido: %r", event_type)
                continue
        except (sqlite3.Error, KeyError, TypeError, ValueError):
            LOGGER.exception("No se pudieron determinar destinatarios para %s", event_type)
            continue

        for chat_id in recipients:
            event_key = str(event.get("evento_clave") or "")
            try:
                claimed = await asyncio.to_thread(
                    database.reservar_aviso,
                    chat_id,
                    event_key,
                )
            except sqlite3.Error:
                LOGGER.exception(
                    "No se pudo registrar el aviso %s para el chat_id %s",
                    event_key,
                    chat_id,
                )
                continue
            if not claimed:
                continue

            if event_type == "nueva_votacion" and vote:
                followed = chat_id in followers
                try:
                    followed_norm_id = (
                        await asyncio.to_thread(
                            database.norma_seguida_de_votacion,
                            chat_id,
                            int(vote["id"]),
                        )
                        if followed and vote.get("referencia")
                        else None
                    )
                except (sqlite3.Error, KeyError, TypeError, ValueError):
                    LOGGER.exception(
                        "No se pudo resolver el seguimiento del chat_id %s",
                        chat_id,
                    )
                    await _release_failed_claim(chat_id, event_key)
                    continue
                try:
                    explanation_available = await asyncio.to_thread(
                        _votacion_tiene_explicacion_guardada,
                        vote,
                    )
                    await bot.send_message(
                        chat_id=chat_id,
                        text=construir_aviso_votacion(event, bool(followed_norm_id)),
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=teclados.aviso_votacion(
                            int(vote["id"]),
                            followed_norm_id or (int(norm["id"]) if norm else None),
                            bool(followed_norm_id),
                            mostrar_explicacion=explanation_available,
                        ),
                    )
                except Forbidden as exc:
                    LOGGER.info("El chat_id %s bloqueó el bot; se borran sus datos", chat_id)
                    await _purge_blocked_chat(chat_id, event_key, exc)
                except (TelegramError, OSError, ValueError) as exc:
                    LOGGER.warning(
                        "No se pudo enviar el aviso %s al chat_id %s: %s",
                        event_key,
                        chat_id,
                        exc,
                    )
                    await _release_failed_claim(chat_id, event_key)
            elif event_type == "publicada_en_boe" and norm:
                try:
                    await bot.send_message(
                        chat_id=chat_id,
                        text=construir_aviso_boe(event),
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                        reply_markup=teclados.aviso_boe(norm),
                    )
                except Forbidden as exc:
                    LOGGER.info("El chat_id %s bloqueó el bot; se borran sus datos", chat_id)
                    await _purge_blocked_chat(chat_id, event_key, exc)
                except (TelegramError, OSError, ValueError) as exc:
                    LOGGER.warning(
                        "No se pudo enviar el aviso %s al chat_id %s: %s",
                        event_key,
                        chat_id,
                        exc,
                    )
                    await _release_failed_claim(chat_id, event_key)
            else:
                try:
                    text = construir_aviso(event.get("norma") or {})
                    if len(text) > 4096:
                        text = text[:4095].rstrip() + "…"
                    await bot.send_message(
                        chat_id=chat_id,
                        text=text,
                    )
                except Forbidden as exc:
                    LOGGER.info("El chat_id %s bloqueó el bot; se borran sus datos", chat_id)
                    await _purge_blocked_chat(chat_id, event_key, exc)
                except (TelegramError, OSError, ValueError) as exc:
                    LOGGER.warning(
                        "No se pudo enviar el aviso %s al chat_id %s: %s",
                        event_key,
                        chat_id,
                        exc,
                    )
                    await _release_failed_claim(chat_id, event_key)
            await pause(0.04)
async def _release_failed_claim(chat_id: int, event_key: str) -> None:
    try:
        await asyncio.to_thread(
            database.cancelar_aviso_reservado,
            chat_id,
            event_key,
        )
    except sqlite3.Error:
        LOGGER.exception(
            "No se pudo liberar el aviso %s del chat_id %s",
            event_key,
            chat_id,
        )


async def _purge_blocked_chat(
    chat_id: int,
    event_key: str,
    error: Forbidden,
) -> None:
    try:
        await asyncio.to_thread(database.borrar_datos_usuario, chat_id)
    except sqlite3.Error:
        LOGGER.exception(
            "No se pudieron borrar los datos del chat_id %s tras Forbidden: %s",
            chat_id,
            error,
        )
        await _release_failed_claim(chat_id, event_key)


async def _notify_subscribers(bot: Bot, records: list[dict[str, Any]]) -> None:
    """Keep global notifications for new records while using event deduplication."""
    events: list[dict[str, Any]] = []
    for record in records:
        if "si" in record and "no" in record:
            if not votacion_en_ventana_reciente(
                record,
                int(config.VOTACIONES_DIAS_ATRAS),
            ):
                continue
            saved = record
            if not isinstance(saved.get("id"), int):
                try:
                    saved = await asyncio.to_thread(
                        database.obtener_votacion,
                        str(record.get("legislatura") or "XV"),
                        int(record["sesion"]),
                        int(record.get("numero_votacion", 1)),
                    )
                except (sqlite3.Error, KeyError, TypeError, ValueError):
                    saved = None
            if not saved:
                LOGGER.warning(
                    "No se pudo resolver el identificador de una votación nueva"
                )
                continue
            norm = (
                await asyncio.to_thread(
                    database.norma_de_votacion,
                    int(saved["id"]),
                )
                if saved.get("referencia")
                else None
            )
            if event := crear_evento_votacion(saved, norm):
                events.append(event)
        else:
            key = record.get("expediente")
            if not isinstance(key, str) or not key:
                continue
            events.append(
                {
                    "tipo": "nueva_norma",
                    "evento_clave": f"norma:{key}",
                    "norma": dict(record),
                }
            )
    await _notify_events(bot, events)


def _process_recent_votes() -> list[dict[str, Any]]:
    """Fetch recent dates and process a bounded number of pending details."""
    records_found: list[dict[str, Any]] = []
    today = date.today()
    for offset in range(int(config.VOTACIONES_DIAS_ATRAS)):
        day = today - timedelta(days=offset)
        records = scraper.obtener_votaciones_fecha(day.isoformat(), "XV")
        for record in records:
            if not database.existe_votacion(
                "XV",
                int(record["sesion"]),
                int(record["numero_votacion"]),
            ):
                database.guardar_votacion(record)
                saved = database.obtener_votacion(
                    "XV",
                    int(record["sesion"]),
                    int(record["numero_votacion"]),
                )
                if saved:
                    records_found.append(saved)

    pending = database.listar_detalles_pendientes(
        int(config.MAX_DETALLES_POR_CICLO)
    )
    for vote in pending:
        detalle, estado = scraper.obtener_detalle_votacion(
            vote.get("detalle_pdf_url") or vote.get("pdf_url"),
            vote.get("json_url"),
            vote.get("xml_url"),
        )
        if detalle:
            reason = scraper.validar_detalle_con_html(
                detalle,
                {
                    "si": vote["si"],
                    "no": vote["no"],
                    "abstenciones": vote["abstenciones"],
                    "no_votan": vote.get("no_votan"),
                    "presentes": vote.get("presentes"),
                    "sesion": vote["sesion"],
                    "numero_votacion": vote["numero_votacion"],
                    "fecha": vote["fecha"],
                },
            )
            if reason:
                database.eliminar_detalle_votacion(int(vote["id"]))
                database.actualizar_estado_detalle(
                    int(vote["id"]),
                    "error_validacion",
                    reason,
                )
                LOGGER.error(
                    "Detalle rechazado para votación %s: %s",
                    vote["id"],
                    reason,
                )
            else:
                try:
                    database.guardar_detalle_votacion(int(vote["id"]), detalle)
                except ValueError as exc:
                    database.eliminar_detalle_votacion(int(vote["id"]))
                    database.actualizar_estado_detalle(
                        int(vote["id"]),
                        "error_validacion",
                        str(exc),
                    )
                    LOGGER.error(
                        "Detalle rechazado al persistir votación %s: %s",
                        vote["id"],
                        exc,
                    )
        else:
            database.actualizar_estado_detalle(
                int(vote["id"]),
                estado,
                f"No se pudo obtener el detalle: {estado}",
            )
    return records_found


def _process_pending_boe_links() -> dict[str, Any]:
    """Try recent unlinked laws while bounding uncached summary requests."""
    minimum_date = (
        date.today() - timedelta(days=int(config.BOE_DIAS_MAX_REINTENTO))
    ).isoformat()
    pending = database.listar_normas_sin_boe(fecha_minima=minimum_date)
    max_summaries = int(config.MAX_BOE_SUMARIOS_POR_CICLO)
    requests_used = 0
    linked = 0
    checked = 0
    published: list[dict[str, Any]] = []
    for law in pending:
        remaining = max_summaries - requests_used
        match, requests = scraper.buscar_datos_publicacion_boe(
            str(law.get("titulo") or ""),
            str(law["fecha"]),
            max_peticiones=remaining,
        )
        requests_used += requests
        checked += 1
        if match and database.guardar_enlace_boe(str(law["expediente"]), match):
            linked += 1
            saved = database.obtener_norma_por_id(int(law["id"]))
            if saved:
                published.append(saved)
            LOGGER.info(
                "Enlace BOE guardado: %s (%s)",
                law.get("referencia"),
                match["boe_id"],
            )
        if requests_used >= max_summaries:
            break
    return {
        "pendientes": len(pending),
        "revisadas": checked,
        "peticiones_sumario": requests_used,
        "enlazadas": linked,
        "normas_publicadas": published,
    }


async def _update_boe_links() -> list[dict[str, Any]]:
    try:
        boe_stats = await asyncio.to_thread(_process_pending_boe_links)
        LOGGER.info(
            "Cruce BOE completado: %s pendientes, %s revisadas, %s sumarios consultados, "
            "%s enlaces nuevos",
            boe_stats["pendientes"],
            boe_stats["revisadas"],
            boe_stats["peticiones_sumario"],
            boe_stats["enlazadas"],
        )
        return list(boe_stats.get("normas_publicadas", []))
    except (OSError, sqlite3.Error, ValueError):
        LOGGER.exception("No se pudieron procesar los enlaces BOE; se conservan los datos")
        return []


async def _notify_boe_publications(
    bot: Bot,
    laws: list[dict[str, Any]],
) -> None:
    events = [
        event
        for law in laws
        if (event := crear_evento_boe(law)) is not None
    ]
    await _notify_events(bot, events)


async def actualizar_datos(
    bot: Bot,
    explanation_worker: ExplicacionWorker | None = None,
) -> bool:
    """Fetch once, persist available sources, and notify only post-baseline changes."""
    next_retry = await asyncio.to_thread(database.get_meta, CONGRESO_NEXT_RETRY)
    if next_retry:
        try:
            retry_at = datetime.fromisoformat(next_retry.replace("Z", "+00:00"))
            if retry_at.tzinfo is not None:
                retry_at = retry_at.astimezone(timezone.utc)
            if datetime.now(timezone.utc) < retry_at:
                return False
        except ValueError:
            LOGGER.warning("Timestamp de próximo reintento no válido; se omite el ciclo")
            return False
    try:
        result = await asyncio.to_thread(scraper.obtener_noticias_o_leyes)
    except (requests.RequestException, ValueError, OSError):
        LOGGER.exception("No se pudieron consultar las fuentes; se mantienen los datos guardados")
        return False

    acceso = result.get("acceso") or {}
    if acceso.get("bloqueado"):
        await asyncio.to_thread(
            registrar_bloqueo_congreso,
            int(acceso.get("codigo") or 403),
            acceso.get("referencia"),
        )
        return False

    laws = result.get("leyes") or []
    votes = result.get("votaciones") or []
    if not laws and not votes:
        LOGGER.warning("No se recibieron registros; se conservan los datos almacenados")
        published = await _update_boe_links()
        if await asyncio.to_thread(database.get_meta, BASELINE_META_KEY):
            await _notify_boe_publications(bot, published)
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
        notify_records.extend(new_laws)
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
    if explanation_worker is not None and config.EXPLICACION_ACTIVO:
        try:
            await explanation_worker.enqueue_after_update()
        except (OSError, sqlite3.Error, ValueError):
            LOGGER.exception("No se pudieron encolar explicaciones de títulos nuevos")

    await asyncio.to_thread(registrar_exito_congreso)

    published = await _update_boe_links()
    for law in new_laws:
        if law.get("boe_detectado_en") and law.get("expediente"):
            saved = await asyncio.to_thread(
                database.obtener_norma_por_expediente,
                str(law["expediente"]),
            )
            if saved:
                published.append(saved)
    if baseline_complete:
        await _notify_boe_publications(bot, published)

    await _notify_subscribers(bot, notify_records)
    try:
        diputados = await asyncio.to_thread(scraper.obtener_diputados_oficiales)
        if diputados:
            await asyncio.to_thread(database.cargar_diputados, diputados)
            LOGGER.info("Datos oficiales de diputados actualizados: %s", len(diputados))
        recent_votes = await asyncio.to_thread(_process_recent_votes)
        if baseline_complete:
            await _notify_subscribers(bot, recent_votes)
    except (requests.RequestException, OSError, sqlite3.Error, ValueError):
        LOGGER.exception("No se pudo completar el histórico reciente")
    LOGGER.info(
        "Actualización completada: %s iniciativas, %s votaciones, %s novedades notificables",
        len(laws),
        len(votes),
        len(notify_records),
    )
    return True


async def _scheduled_update(context: CallbackContext[Any, Any, Any, Any]) -> None:
    await actualizar_datos(
        context.bot,
        context.application.bot_data.get("explanation_worker"),
    )


async def _post_init(application: Application) -> None:
    await asyncio.to_thread(database.init_db)
    if config.EXPLICACION_ACTIVO:
        worker = ExplicacionWorker(
            request_notifier=lambda request, outcome: _notificar_solicitud_explicacion(
                application.bot,
                request,
                outcome,
            )
        )
        application.bot_data["explanation_worker"] = worker
        worker.start()
    LOGGER.info("Base de datos lista; actualización inicial diferida al intervalo configurado")


async def _scheduled_backup(context: CallbackContext[Any, Any, Any, Any]) -> None:
    try:
        await asyncio.to_thread(
            backup_database,
            config.DB_PATH,
            config.BACKUP_DB_DIR,
            config.BACKUP_DB_RETENTION,
        )
    except (OSError, sqlite3.Error, ValueError, FileNotFoundError):
        LOGGER.exception("No se pudo crear la copia automática de la base de datos")


async def _post_shutdown(application: Application) -> None:
    worker = application.bot_data.get("explanation_worker")
    if worker is not None:
        await worker.stop()
    LOGGER.info("Bot detenido correctamente")


def crear_aplicacion() -> Application:
    application = (
        Application.builder()
        .token(config.get_telegram_bot_token())
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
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
    application.job_queue.run_repeating(
        _scheduled_backup,
        interval=float(config.BACKUP_DB_INTERVAL_HOURS) * 60 * 60,
        first=float(config.BACKUP_DB_INTERVAL_HOURS) * 60 * 60,
        name="backup-transparencia",
        job_kwargs={"max_instances": 1, "coalesce": True},
    )
    return application


def main() -> None:
    application = crear_aplicacion()
    LOGGER.info("Iniciando el bot de transparencia parlamentaria")
    application.run_polling()


if __name__ == "__main__":
    main()
