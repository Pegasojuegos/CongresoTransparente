"""Telegram action layer for the transparency softbot."""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import time
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlparse
from urllib.error import URLError
from urllib.request import urlopen

from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CallbackContext,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)
import callbacks
import config
import database
import acceso_congreso
import presentacion
import teclados
import explicacion_service
import explicacion_titulos
from explicacion_prompts import PROMPT_VERSION
from referencias import normalizar_busqueda

LOGGER = logging.getLogger(__name__)
TELEGRAM_MESSAGE_LIMIT = 4096
_EXPLANATION_SCREEN_TOKENS: dict[int, int] = {}


USAGE_VOTACION = (
    "<b>Cómo usar /votacion</b>\n\n"
    "Formato: <code>/votacion &lt;sesión&gt;/&lt;número&gt;</code>\n"
    "Ejemplo: <code>/votacion 203/2</code>."
)

USAGE_LEY = (
    "<b>Cómo usar /ley</b>\n\n"
    "Formato: <code>/ley &lt;referencia&gt;</code>\n"
    "Ejemplo: <code>/ley 42/2026</code> o "
    "<code>/ley RDL 42/2026</code>."
)

USAGE_DIPUTADO = (
    "<b>Cómo usar /diputado</b>\n\n"
    "Formato: <code>/diputado &lt;nombre o apellidos&gt;</code>\n"
    "Parámetros: texto libre con nombre, apellidos o ambos.\n"
    "Ejemplos: <code>/diputado Abascal</code>, "
    "<code>/diputado Santiago Abascal Conde</code>."
)

USAGE_HISTORIAL = (
    "<b>Cómo usar /historial</b>\n\n"
    "Formato: <code>/historial &lt;AAAA-MM-DD&gt;</code>\n"
    "Ejemplo: <code>/historial 2025-09-10</code>\n"
    "Busca las votaciones guardadas de esa fecha real."
)

USAGE_SEGUIR = (
    "<b>Cómo usar /seguir</b>\n\n"
    "Formato: <code>/seguir &lt;referencia&gt;</code>\n"
    "Ejemplo: <code>/seguir RDL 26/2026</code>."
)


def _chunks_from_html_block(block: str, limit: int) -> list[str]:
    """Split an HTML fragment without breaking tags or escaped entities."""
    token_pattern = re.compile(
        r"<(/?)([A-Za-z][A-Za-z0-9]*)(?:\s+[^<>]*?)?\s*/?>"
        r"|&(?:#[0-9]+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]+);|."
    )
    void_tags = {"br", "hr", "img"}
    tokens = token_pattern.finditer(block)
    chunks: list[str] = []
    open_tags: list[tuple[str, str]] = []
    current = ""

    def closing_tags() -> str:
        return "".join(f"</{name}>" for name, _ in reversed(open_tags))

    def begin_chunk() -> str:
        return "".join(start for _, start in open_tags)

    def has_content(value: str) -> bool:
        return bool(re.sub(r"<[^>]*>", "", value))

    for match in tokens:
        token = match.group(0)
        tag_match = re.fullmatch(
            r"<(/?)([A-Za-z][A-Za-z0-9]*)(?:\s+[^<>]*?)?\s*/?>", token
        )
        if tag_match:
            is_closing, name = tag_match.group(1), tag_match.group(2).lower()
            if is_closing:
                remaining_tags = [
                    (tag, start) for tag, start in open_tags if tag != name
                ]
                remaining_closings = "".join(
                    f"</{tag}>" for tag, _ in reversed(remaining_tags)
                )
                token_cost = len(current + token + remaining_closings)
                if token_cost > limit and current:
                    if has_content(current):
                        chunks.append(current + closing_tags())
                    current = begin_chunk()
                current += token
                open_tags = [(tag, start) for tag, start in open_tags if tag != name]
            else:
                token_cost = len(current + token + closing_tags())
                if token_cost > limit and current:
                    if has_content(current):
                        chunks.append(current + closing_tags())
                    current = begin_chunk()
                current += token
                if name not in void_tags and not token.endswith("/>"):
                    open_tags.append((name, token))
        else:
            token_cost = len(current + token + closing_tags())
            if token_cost > limit and current:
                if has_content(current):
                    chunks.append(current + closing_tags())
                current = begin_chunk()
            current += token
            if len(current + closing_tags()) > limit:
                raise ValueError("Un bloque HTML contiene una etiqueta o entidad mayor que el límite.")

    if current and has_content(current):
        chunks.append(current + closing_tags())
    return chunks


def dividir_mensaje(texto: str, limite: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    """Split HTML at complete paragraph blocks, preserving valid markup."""
    if limite <= 0:
        raise ValueError("El límite del mensaje debe ser mayor que cero.")
    blocks = texto.split("\n\n")
    messages: list[str] = []
    current = ""
    for block in blocks:
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) <= limite:
            current = candidate
            continue
        if current:
            messages.append(current)
            current = ""
        if len(block) > limite:
            parts = _chunks_from_html_block(block, limite)
            messages.extend(parts[:-1])
            current = parts[-1] if parts else ""
        else:
            current = block
    if current:
        messages.append(current)
    return messages


async def enviar_largo(
    update: Update,
    texto: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Send long HTML through Telegram in complete, size-limited message chunks."""
    message = update.effective_message
    if message is None:
        return
    chat_id = _chat_id(update)
    if chat_id is not None:
        _bump_explanation_screen_token(chat_id)
    chunks = dividir_mensaje(texto)
    markup = reply_markup or teclados.inicio_error()
    for index, chunk in enumerate(chunks):
        await message.reply_text(
            chunk,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            reply_markup=markup if index == len(chunks) - 1 else None,
        )


def _safe_link(url: Any, label: str) -> str:
    if not isinstance(url, str):
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'


def _date(value: Any) -> str:
    return html.escape(presentacion.formatear_fecha(value) or "No disponible")


def _law_block(ley: dict[str, Any]) -> str:
    text = presentacion.ficha_norma(ley)
    links = [
        link
        for link in (
            _safe_link(ley.get("fuente_url"), "Documento del Congreso (PDF)"),
            _safe_link(ley.get("boe_url"), "Publicación en el BOE"),
        )
        if link
    ]
    if links:
        text = text.replace(
            "\n\n<i>Datos del Congreso</i>",
            "\n" + " · ".join(links) + "\n\n<i>Datos del Congreso</i>",
        )
    return text


def _vote_block(vote: dict[str, Any]) -> str:
    text = presentacion.ficha_votacion(vote)
    links = _vote_source_links(vote)
    if links:
        text = text.replace(
            "\n\n<i>Datos del Congreso</i>",
            "\n" + " · ".join(links) + "\n\n<i>Datos del Congreso</i>",
        )
    return text


async def _reply_screen(
    update: Update,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    chat_id = _chat_id(update)
    if chat_id is not None:
        _bump_explanation_screen_token(chat_id)
    message = update.effective_message
    if message is not None:
        await message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            reply_markup=reply_markup,
        )


def _bump_explanation_screen_token(chat_id: int) -> int:
    token = _EXPLANATION_SCREEN_TOKENS.get(chat_id, 0) + 1
    _EXPLANATION_SCREEN_TOKENS[chat_id] = token
    return token


async def _invalidate_explanation_screen(
    update: Update,
    context: CallbackContext[Any, Any, Any, Any],
) -> None:
    chat_id = _chat_id(update)
    if chat_id is not None:
        _bump_explanation_screen_token(chat_id)


def _chat_id(update: Update) -> int | None:
    chat = getattr(update, "effective_chat", None)
    query = getattr(update, "callback_query", None)
    if chat is None and query is not None:
        message = query.message
        chat = getattr(message, "chat", None)
    return int(chat.id) if chat is not None else None


async def _alert_screen(
    chat_id: int,
    pagina: int = 0,
    mostrar_lista: bool = False,
) -> tuple[str, InlineKeyboardMarkup]:
    active, total, updated = await asyncio.gather(
        asyncio.to_thread(database.suscripcion_activa, chat_id),
        asyncio.to_thread(database.contar_seguimientos, chat_id),
        asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
    )
    seguimientos = (
        await asyncio.to_thread(
            database.listar_seguimientos,
            chat_id,
            5,
            pagina * 5,
        )
        if mostrar_lista
        else []
    )
    return (
        presentacion.pantalla_avisos(
            active,
            seguimientos,
            pagina,
            total,
            updated,
            mostrar_lista,
        ),
        teclados.avisos(active, seguimientos, pagina, total, mostrar_lista),
    )


async def _edit_screen(
    query: Any,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            reply_markup=reply_markup,
        )
    except BadRequest as exc:
        if "message is not modified" not in str(exc).casefold():
            raise
        LOGGER.debug("La pantalla ya mostraba el mismo contenido")


async def _show_error_callback(query: Any, message: str) -> None:
    await _edit_screen(
        query,
        presentacion.error_amable(message),
        teclados.inicio_error(),
    )


def _fallback_explanation(
    title: str,
    context_text: str,
    glossary: Any,
    *,
    vote: bool = False,
    point: int | None = None,
) -> explicacion_titulos.ResultadoExplicacion:
    definitions = explicacion_titulos.definiciones_aplicables(title, glossary)
    return explicacion_titulos.ResultadoExplicacion(
        contenido=explicacion_titulos.generar_respaldo(
            title, context_text, definitions, votacion=vote, numero_punto=point
        ),
        estado="respaldo",
        modelo=None,
        definiciones=definitions,
    )


async def _explanation_for_screen(
    context: CallbackContext[Any, Any, Any, Any],
    item: explicacion_service.ExplicacionItem,
    *,
    is_vote: bool,
) -> tuple[explicacion_titulos.ResultadoExplicacion, str | None]:
    worker = context.application.bot_data.get("explanation_worker")
    client = worker.client if worker is not None else explicacion_titulos.OllamaTituloClient()
    glossary_version, glossary = (
        (worker.glossary_version, worker.glossary)
        if worker is not None
        else explicacion_titulos.cargar_glosario()
    )
    if item.respaldo_directo:
        result = explicacion_titulos.generar_explicacion_votacion(
            {
                "titulo": item.titulo,
                "tipo_votacion": item.contexto,
            },
            model_client=client,
            glosario_version=glossary_version,
            glosario=glossary,
        )
        return result, None
    if not config.EXPLICACION_ACTIVO:
        return (
            _fallback_explanation(
                item.titulo,
                item.contexto,
                glossary,
                vote=is_vote,
                point=item.numero_punto,
            ),
            None,
        )
    existing = await asyncio.to_thread(
        database.obtener_explicacion_titulo,
        item.hash,
        client.model,
        PROMPT_VERSION,
        glossary_version,
    )
    if existing and existing.get("estado") in {"ok", "rechazado"}:
        if existing["estado"] == "ok":
            result = explicacion_titulos.ResultadoExplicacion(
                contenido=str(existing["contenido"]),
                estado="ok",
                modelo=client.model,
                definiciones=explicacion_titulos.definiciones_aplicables(
                    item.titulo, glossary
                ),
                duracion_s=float(existing.get("duracion_s") or 0),
                cacheada=True,
            )
        else:
            result = _fallback_explanation(
                item.titulo,
                item.contexto,
                glossary,
                vote=is_vote,
                point=item.numero_punto,
            )
            result = explicacion_titulos.ResultadoExplicacion(
                contenido=result.contenido,
                estado="rechazado",
                modelo=None,
                definiciones=result.definiciones,
                motivo=str(existing.get("motivo_rechazo") or ""),
            )
        return result, existing.get("generado_en")

    if existing and existing.get("estado") == "error":
        transient = explicacion_service._is_transient_generation_error(
            explicacion_titulos.ResultadoExplicacion(
                contenido="",
                estado="error",
                modelo=None,
                definiciones=(),
                motivo=str(existing.get("motivo_rechazo") or ""),
            )
        )
        if transient and worker is not None:
            await worker.enqueue(item, newest=True)
        fallback = _fallback_explanation(
            item.titulo,
            item.contexto,
            glossary,
            vote=is_vote,
            point=item.numero_punto,
        )
        return (
            explicacion_titulos.ResultadoExplicacion(
                contenido=fallback.contenido,
                estado="error",
                modelo=None,
                definiciones=fallback.definiciones,
                motivo=str(existing.get("motivo_rechazo") or ""),
            ),
            existing.get("generado_en"),
        )

    if worker is not None and not item.respaldo_directo:
        await worker.enqueue(item, newest=True)
    return (
        _fallback_explanation(
            item.titulo,
            item.contexto,
            glossary,
            vote=is_vote,
            point=item.numero_punto,
        ),
        None,
    )


def _item_for_law(law: dict[str, Any]) -> explicacion_service.ExplicacionItem:
    return explicacion_service.ExplicacionItem(
        "En palabras sencillas",
        int(law["id"]),
        explicacion_titulos.normalizar_titulo(str(law.get("titulo") or "")),
        explicacion_titulos.contexto_norma(law),
        str(law.get("fecha") or ""),
    )


def _item_for_vote(vote: dict[str, Any]) -> explicacion_service.ExplicacionItem:
    return explicacion_service.item_para_votacion(vote)


async def _request_button_state(
    item: explicacion_service.ExplicacionItem,
    chat_id: int | None,
    client: explicacion_titulos.OllamaTituloClient,
    glossary_version: str,
) -> tuple[bool, bool]:
    if (
        not config.EXPLICACION_ACTIVO
        or item.respaldo_directo
        or explicacion_titulos.titulo_exige_respaldo(item.titulo)
        or chat_id is None
    ):
        return False, False
    record = await asyncio.to_thread(
        database.obtener_explicacion_titulo,
        item.hash,
        client.model,
        PROMPT_VERSION,
        glossary_version,
    )
    if record and record.get("estado") in {"ok", "rechazado"}:
        return False, False
    if record and record.get("estado") == "error":
        transient = explicacion_service._is_transient_generation_error(
            explicacion_titulos.ResultadoExplicacion(
                contenido="",
                estado="error",
                modelo=None,
                definiciones=(),
                motivo=str(record.get("motivo_rechazo") or ""),
            )
        )
        if not transient:
            return False, False
    requested = await asyncio.to_thread(
        database.solicitud_explicacion_de_chat,
        chat_id,
        item.hash,
    )
    return True, requested is not None


async def _request_explanation_callback(
    update: Update,
    context: CallbackContext[Any, Any, Any, Any],
    query: Any,
    kind: str,
    entity_id: int,
) -> None:
    if not config.EXPLICACION_ACTIVO:
        await query.answer("Las explicaciones automáticas están desactivadas.")
        return
    chat_id = _chat_id(update)
    if chat_id is None:
        await query.answer("No se pudo identificar este chat.")
        return
    if kind == "l":
        record = await asyncio.to_thread(database.obtener_norma_por_id, entity_id)
        item = _item_for_law(record) if record else None
    else:
        record = await asyncio.to_thread(database.obtener_votacion_por_id, entity_id)
        item = _item_for_vote(record) if record else None
    if record is None or item is None:
        await query.answer("No se encontró el elemento solicitado.")
        return
    if (
        item.respaldo_directo
        or explicacion_titulos.titulo_exige_respaldo(item.titulo)
    ):
        await query.answer("Este título usa directamente la descripción básica.")
        return

    client = explicacion_titulos.OllamaTituloClient()
    glossary_version, _ = explicacion_titulos.cargar_glosario()
    cached = await asyncio.to_thread(
        database.obtener_explicacion_titulo,
        item.hash,
        client.model,
        PROMPT_VERSION,
        glossary_version,
    )
    if cached and cached.get("estado") in {"ok", "rechazado"}:
        answer = (
            "La explicación ya está disponible."
            if cached.get("estado") == "ok"
            else "Se mantiene la descripción básica para este título."
        )
        await query.answer(answer)
        return
    if cached and cached.get("estado") == "error":
        transient = explicacion_service._is_transient_generation_error(
            explicacion_titulos.ResultadoExplicacion(
                contenido="",
                estado="error",
                modelo=None,
                definiciones=(),
                motivo=str(cached.get("motivo_rechazo") or ""),
            )
        )
        if not transient:
            await query.answer(
                "Se mantiene la descripción básica para este título."
            )
            return

    existing = await asyncio.to_thread(
        database.solicitud_explicacion_de_chat,
        chat_id,
        item.hash,
    )
    if existing is None:
        pending_count = await asyncio.to_thread(
            database.contar_solicitudes_pendientes_chat,
            chat_id,
        )
        if pending_count >= config.EXPLICACION_SOLICITUDES_MAX_POR_CHAT:
            await query.answer(
                "Has alcanzado el máximo de solicitudes pendientes."
            )
            return
        history = context.application.bot_data.setdefault(
            "explanation_request_history", {}
        )
        now = time.time()
        recent = [
            timestamp
            for timestamp in history.get(chat_id, [])
            if now - timestamp < 3600
        ]
        if len(recent) >= config.EXPLICACION_MAX_POR_CHAT_HORA:
            history[chat_id] = recent
            await query.answer(
                "Has alcanzado el límite de solicitudes por hora."
            )
            return
        history[chat_id] = recent
        origin = f"{kind}:{entity_id}"
        request_id, created = await asyncio.to_thread(
            database.crear_solicitud_explicacion,
            chat_id,
            item.hash,
            origin,
        )
        if created:
            history[chat_id].append(now)
        else:
            existing = await asyncio.to_thread(
                database.solicitud_explicacion_de_chat,
                chat_id,
                item.hash,
            )
    else:
        request_id = int(existing["id"])

    worker = context.application.bot_data.get("explanation_worker")
    if worker is None:
        LOGGER.error(
            "No hay worker activo para la solicitud persistida %s",
            request_id,
        )
        await query.answer(
            "La solicitud quedó guardada y se procesará cuando el servicio esté disponible."
        )
        return
    await worker.enqueue(item, newest=True, requested=True)
    await query.answer("Te avisaré aquí cuando esté lista.")
    token = _bump_explanation_screen_token(chat_id)
    origin_action, origin_args = (
        ("law_item", (entity_id,))
        if kind == "l"
        else _report_origin(context, "v", entity_id)
    )
    await _finish_explanation_screen(
        context,
        query,
        item,
        is_vote=kind == "v",
        record=record,
        token=token,
        updated=await asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
        back_action=origin_action,
        back_args=tuple(origin_args),
        screen_chat_id=chat_id,
    )


async def _finish_explanation_screen(
    context: CallbackContext[Any, Any, Any, Any],
    query: Any,
    item: explicacion_service.ExplicacionItem,
    *,
    is_vote: bool,
    record: dict[str, Any],
    token: int,
    updated: Any,
    back_action: str = "law_item",
    back_args: tuple[Any, ...] = (),
    screen_chat_id: int | None = None,
) -> None:
    result, generated_at = await _explanation_for_screen(
        context, item, is_vote=is_vote
    )
    if (
        screen_chat_id is not None
        and _EXPLANATION_SCREEN_TOKENS.get(screen_chat_id) != token
    ):
        return
    worker = context.application.bot_data.get("explanation_worker")
    client = (
        worker.client
        if worker is not None
        else explicacion_titulos.OllamaTituloClient()
    )
    glossary_version = (
        worker.glossary_version
        if worker is not None
        else explicacion_titulos.cargar_glosario()[0]
    )
    requestable, requested = await _request_button_state(
        item,
        screen_chat_id,
        client,
        glossary_version,
    )
    if is_vote:
        keyboard = teclados.explicacion_votacion(
            record,
            back_action,
            *back_args,
            solicitar=requestable,
            solicitada=requested,
        )
        rendered = presentacion.pantalla_explicacion_titulo(
            "Explicación",
            presentacion._vote_label(record),
            result,
            tipo_votacion=record.get("tipo_votacion") or "Votación",
            punto=item.numero_punto,
            generado_en=generated_at,
        )
    else:
        keyboard = teclados.explicacion_norma(
            record,
            solicitar=requestable,
            solicitada=requested,
        )
        rendered = presentacion.pantalla_explicacion_titulo(
            "En palabras sencillas",
            presentacion._reference(record),
            result,
            tipo_norma=record.get("categoria") or record.get("estado") or "Norma",
            generado_en=generated_at,
        )
    await _edit_screen(query, rendered, keyboard)


def _report_origin(
    context: CallbackContext[Any, Any, Any, Any],
    kind: str,
    entity_id: int,
) -> tuple[str, tuple[Any, ...]]:
    user_data = getattr(context, "user_data", None)
    origins = user_data.get("explanation_origins", {}) if user_data else {}
    return origins.get((kind, entity_id), ("law_item" if kind == "l" else "vote_item", (entity_id,)))


def _store_explanation_origin(
    context: CallbackContext[Any, Any, Any, Any],
    kind: str,
    entity_id: int,
    action: str,
    *args: Any,
) -> None:
    user_data = getattr(context, "user_data", None)
    if user_data is not None:
        origins = user_data.setdefault("explanation_origins", {})
        origins[(kind, entity_id)] = (action, args)


async def start(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    _clear_search_pending(context)
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.pantalla_inicio(updated),
        teclados.inicio(),
    )


async def leyes(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(update, presentacion.menu_normas(updated), teclados.menu_normas())


async def votaciones(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.menu_votaciones(updated),
        teclados.menu_votaciones(),
    )


async def buscar(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    if context.args:
        await _ejecutar_busqueda(update, context, " ".join(context.args), "all")
    else:
        await _pedir_busqueda(update, context, "all")


async def avisos(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    chat_id = _chat_id(update)
    if chat_id is None:
        return
    text, keyboard = await _alert_screen(chat_id)
    await _reply_screen(update, text, keyboard)


async def glosario(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.pantalla_glosario(updated),
        teclados.navegacion(),
    )


async def ayuda(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.pantalla_ayuda(updated),
        teclados.detalle("home", "help_detail"),
    )


async def ultimas_leyes(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    laws = await asyncio.to_thread(database.obtener_ultimas_leyes, 6)
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.lista_normas(laws, actualizado=updated),
        teclados.lista_normas(laws),
    )


async def ultimas_votaciones(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    votes = await asyncio.to_thread(database.obtener_ultimas_votaciones, 6)
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    coverage = await asyncio.to_thread(database.obtener_cobertura)
    await _reply_screen(
        update,
        presentacion.lista_votaciones(votes, actualizado=updated, cobertura=coverage),
        teclados.lista_votaciones(votes),
    )


def _vote_detail_text(vote: dict[str, Any]) -> str:
    return presentacion.ficha_votacion(vote)


def _vote_source_links(vote: dict[str, Any]) -> list[str]:
    sources = (
        (
            vote.get("detalle_pdf_url") or vote.get("pdf_url"),
            "Detalle de la votación (PDF)",
        ),
        (vote.get("xml_url"), "Datos XML"),
        (vote.get("json_url"), "Datos JSON"),
        (vote.get("diario_url"), "Diario de Sesiones"),
        (vote.get("zip_url"), "Datos de la sesión (ZIP)"),
    )
    links: list[str] = []
    seen_urls: set[str] = set()
    for url, label in sources:
        if not isinstance(url, str) or url in seen_urls:
            continue
        if (
            label == "Detalle de la votación (PDF)"
            and "/public_oficiales/" in urlparse(url).path.lower()
        ):
            label = "Diario de Sesiones"
        if link := _safe_link(url, label):
            links.append(link)
            seen_urls.add(url)
    return links


async def votacion(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    if len(context.args) != 1:
        await enviar_largo(update, USAGE_VOTACION)
        return
    requested = context.args[0].strip()
    public_key = re.fullmatch(r"(\d+)/(\d+)", requested)
    if public_key:
        await _ejecutar_busqueda(update, context, requested, "votes")
        return
    elif requested.isdecimal():
        # Preserve numeric-ID compatibility without exposing it in presentation.
        vote = await asyncio.to_thread(
            database.obtener_votacion_por_id,
            int(requested),
        )
    else:
        await _ejecutar_busqueda(update, context, requested, "votes")
        return
    if vote is None:
        await enviar_largo(update, presentacion.error_amable(
            "No se encontró esa votación. Comprueba la sesión y el número, por ejemplo 203/2."
        ))
        return
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    coverage = await asyncio.to_thread(database.obtener_cobertura)
    await _reply_screen(
        update,
        presentacion.ficha_votacion(vote, actualizado=updated, cobertura=coverage),
        teclados.ficha_votacion(vote),
    )


async def ley(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    if not context.args:
        await enviar_largo(update, USAGE_LEY)
        return
    await _ejecutar_busqueda(update, context, " ".join(context.args), "laws")


async def historial(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    if not context.args:
        await enviar_largo(update, USAGE_HISTORIAL)
        return
    if len(context.args) != 1:
        await enviar_largo(update, USAGE_HISTORIAL)
        return
    fecha = context.args[0].strip()
    try:
        parsed_date = (
            date.fromisoformat(fecha)
            if "-" in fecha
            else datetime.strptime(fecha, "%d/%m/%Y").date()
        )
    except ValueError:
        await enviar_largo(update, presentacion.error_amable(
            "La fecha debe tener formato dd/mm/aaaa o aaaa-mm-dd.",
            "/historial 10/09/2025",
        ))
        return
    normalized_date = parsed_date.isoformat()
    votes = await asyncio.to_thread(
        database.obtener_votaciones_por_fecha, normalized_date, 30
    )
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    if not votes:
        await _reply_screen(
            update,
            presentacion.estado_vacio(
                "Todavía no hay votaciones para ese día",
                "Sin votaciones",
                updated,
            ),
            teclados.lista_votaciones(
                [],
                volver="date_months",
                volver_args=(0,),
                volver_label="📅 Elegir otra fecha",
            ),
        )
        return
    coverage = await asyncio.to_thread(database.obtener_cobertura)
    await _reply_screen(
        update,
        presentacion.lista_votaciones(
            votes, actualizado=updated, cobertura=coverage
        ),
        teclados.lista_votaciones(
            votes,
            fecha=normalized_date,
            volver="date_months",
            volver_args=(0,),
        ),
    )


async def diputado(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    text = " ".join(context.args).strip()
    if not text:
        await _pedir_busqueda(update, context, "deputies")
        return
    await _ejecutar_busqueda(update, context, text, "deputies")


def _search_user_data(context: Any) -> dict[str, Any] | None:
    data = getattr(context, "user_data", None)
    return data if isinstance(data, dict) else None


def _clear_search_pending(context: Any) -> None:
    data = _search_user_data(context)
    if data is not None:
        data.pop("search_scope", None)


async def _pedir_busqueda(
    update: Update,
    context: CallbackContext[Any, Any, Any, Any],
    scope: str,
) -> None:
    data = _search_user_data(context)
    if data is not None:
        data["search_scope"] = scope
    prompt = (
        "Escribe el nombre de un diputado."
        if scope == "deputies"
        else "Escribe una norma, un tema o el nombre de un diputado."
    )
    await _reply_screen(
        update,
        presentacion.pantalla_mensaje("Buscar", prompt),
        teclados.navegacion(),
    )


async def buscar_texto(
    update: Update,
    context: CallbackContext[Any, Any, Any, Any],
) -> None:
    data = _search_user_data(context)
    scope = data.pop("search_scope", None) if data is not None else None
    if scope is None:
        return
    message = update.effective_message
    text = message.text.strip() if message and message.text else ""
    if not text:
        await _pedir_busqueda(update, context, scope)
        return
    await _ejecutar_busqueda(update, context, text, scope)


async def _ejecutar_busqueda(
    update: Update,
    context: CallbackContext[Any, Any, Any, Any],
    texto: str,
    scope: str,
) -> None:
    query = texto.strip()
    if not query:
        await _pedir_busqueda(update, context, scope)
        return
    reference_candidates = normalizar_busqueda(query)
    include_laws = scope in {"all", "laws"}
    include_votes = scope in {"all", "laws", "votes"}
    include_deputies = scope in {"all", "deputies"} and not reference_candidates

    law_search = (
        asyncio.to_thread(database.buscar_normas, query, 6)
        if include_laws
        else asyncio.sleep(0, result=[])
    )
    vote_search = (
        asyncio.to_thread(database.buscar_votaciones, query, 6)
        if include_votes
        else asyncio.sleep(0, result=[])
    )
    deputy_search = (
        asyncio.to_thread(database.buscar_diputados, query, 6)
        if include_deputies
        else asyncio.sleep(0, result=[])
    )
    law_matches, vote_matches, deputy_matches = await asyncio.gather(
        law_search, vote_search, deputy_search
    )
    law_matches = list(law_matches)
    vote_matches = list(vote_matches)
    deputy_matches = list(deputy_matches)
    matches = [
        *(("law", item) for item in law_matches),
        *(("vote", item) for item in vote_matches),
        *(("deputy", item) for item in deputy_matches),
    ]
    if not matches:
        updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
        await _reply_screen(
            update,
            presentacion.sin_resultados_busqueda(query, updated),
            teclados.navegacion(),
        )
        return
    if len(matches) == 1:
        kind, record = matches[0]
        if kind == "law":
            votes = await asyncio.to_thread(database.votaciones_de_norma, int(record["id"]))
            updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
            chat_id = _chat_id(update)
            siguiendo = (
                await asyncio.to_thread(
                    database.seguimiento_activo,
                    chat_id,
                    int(record["id"]),
                )
                if chat_id is not None
                else False
            )
            await _reply_screen(
                update,
                presentacion.ficha_norma(record, votes, actualizado=updated),
                teclados.ficha_norma(record, siguiendo),
            )
        elif kind == "vote":
            updated, coverage = await asyncio.gather(
                asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
                asyncio.to_thread(database.obtener_cobertura),
            )
            await _reply_screen(
                update,
                presentacion.ficha_votacion(record, updated, coverage),
                teclados.ficha_votacion(record),
            )
        else:
            await _show_deputy(update, record)
        return
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.lista_resultados_busqueda(
            query, law_matches, vote_matches, deputy_matches, updated
        ),
        teclados.resultados_busqueda(law_matches, vote_matches, deputy_matches),
    )


async def _show_deputy(
    update: Update,
    deputy: dict[str, Any],
    pagina: int = 0,
) -> None:
    votes, updated, coverage = await asyncio.gather(
        asyncio.to_thread(database.obtener_votos_diputado, int(deputy["id"]), 10),
        asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
        asyncio.to_thread(database.obtener_cobertura_nominal),
    )
    await _reply_screen(
        update,
        presentacion.ficha_diputado(deputy, votes, updated, pagina, coverage),
        teclados.ficha_diputado(int(deputy["id"]), len(votes), pagina),
    )


async def callback_handler(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    query = update.callback_query
    if query is None:
        return
    data = str(query.data or "")
    parsed = callbacks.decodificar_callback(data)
    delayed_answer = bool(
        parsed
        and parsed.action
        in {"law_request", "vote_request", "explanation_wait"}
    )
    if not delayed_answer:
        try:
            await query.answer()
        except TelegramError:
            LOGGER.warning("No se pudo confirmar el callback de Telegram")
    if parsed is None:
        legacy = re.fullmatch(r"vg:(\d+)", data)
        if legacy and len(legacy.group(1)) <= 19 and int(legacy.group(1)) <= 2**63 - 1:
            parsed = callbacks.CallbackData("vote_groups", (legacy.group(1),))
        else:
            legacy = re.fullmatch(r"dp:(\d+)", data)
            if legacy and len(legacy.group(1)) <= 19 and int(legacy.group(1)) <= 2**63 - 1:
                parsed = callbacks.CallbackData("deputy_item", (legacy.group(1),))
            else:
                legacy = re.fullmatch(r"dg:(\d+):(.+)", data)
                if legacy and len(legacy.group(1)) <= 19 and int(legacy.group(1)) <= 2**63 - 1:
                    old_vote_id, prefix = int(legacy.group(1)), legacy.group(2)
                    group_name = await asyncio.to_thread(
                        database.obtener_grupo_por_prefijo, old_vote_id, prefix
                    )
                    old_groups = await asyncio.to_thread(
                        database.obtener_grupos_votacion, old_vote_id
                    )
                    group_index = next(
                        (
                            index for index, group in enumerate(old_groups)
                            if group.get("grupo") == group_name
                        ),
                        None,
                    )
                    if group_index is not None:
                        parsed = callbacks.CallbackData(
                            "vote_group", (str(old_vote_id), str(group_index))
                        )
    if parsed is None:
        await _show_error_callback(
            query,
            "Este botón ya no está disponible. Vuelve al inicio para abrir el menú.",
        )
        return

    action, args = parsed.action, parsed.args
    if action == "explanation_wait":
        await query.answer("Te avisaré aquí cuando esté lista.")
        return
    if action == "law_request":
        await _request_explanation_callback(
            update,
            context,
            query,
            "l",
            int(args[0]),
        )
        return
    if action == "vote_request":
        await _request_explanation_callback(
            update,
            context,
            query,
            "v",
            int(args[0]),
        )
        return
    chat_data = getattr(context, "chat_data", None)
    chat_id = _chat_id(update)
    if chat_id is not None and action not in {
        "law_explanation",
        "vote_explanation",
    }:
        _bump_explanation_screen_token(chat_id)
    if chat_data is not None and chat_id is not None:
        chat_data["chat_id"] = chat_id
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    if action in {"follow_add", "follow_remove"}:
        chat_id = _chat_id(update)
        if chat_id is None:
            await _show_error_callback(query, "No se pudo identificar este chat.")
            return
        law_id = int(args[0])
        if action == "follow_add":
            result = await asyncio.to_thread(
                database.agregar_seguimiento,
                chat_id,
                law_id,
                config.MAX_SEGUIMIENTOS,
            )
        else:
            removed = await asyncio.to_thread(
                database.quitar_seguimiento,
                chat_id,
                law_id,
            )
            result = "removed" if removed else "not_following"
        law = await asyncio.to_thread(database.obtener_norma_por_id, law_id)
        if law is None:
            await _show_error_callback(query, "No se encontró esa norma.")
            return
        if result == "limit":
            await _edit_screen(
                query,
                presentacion.pantalla_mensaje(
                    "Límite de seguimientos",
                    f"Puedes seguir hasta {config.MAX_SEGUIMIENTOS} normas. "
                    "Deja de seguir una para añadir otra.",
                    updated,
                ),
                teclados.navegacion("alerts"),
            )
            return
        if "Mis seguimientos" in str(getattr(query.message, "text", "")):
            text, keyboard = await _alert_screen(
                chat_id,
                mostrar_lista=True,
            )
            await _edit_screen(query, text, keyboard)
            return
        votes = await asyncio.to_thread(database.votaciones_de_norma, law_id)
        await _edit_screen(
            query,
            presentacion.ficha_norma(law, votes, updated),
            teclados.ficha_norma(
                law,
                result in {"added", "existing"},
            ),
        )
        return
    if action == "home":
        _clear_search_pending(context)
        await _edit_screen(
            query,
            presentacion.pantalla_inicio(updated),
            teclados.inicio(),
        )
    elif action == "search":
        data_context = _search_user_data(context)
        if data_context is not None:
            data_context["search_scope"] = "all"
        await _edit_screen(
            query,
            presentacion.pantalla_mensaje(
                "Buscar", "Escribe una norma, un tema o el nombre de un diputado."
            ),
            teclados.navegacion(),
        )
    elif action == "deputy_search":
        data_context = _search_user_data(context)
        if data_context is not None:
            data_context["search_scope"] = "deputies"
        await _edit_screen(
            query,
            presentacion.pantalla_mensaje(
                "Diputados", "Escribe el nombre de un diputado."
            ),
            teclados.navegacion(),
        )
    elif action == "alerts":
        chat_id = _chat_id(update)
        if chat_id is None:
            await _show_error_callback(query, "No se pudo identificar este chat.")
            return
        text, keyboard = await _alert_screen(chat_id)
        await _edit_screen(query, text, keyboard)
    elif action == "follow_toggle":
        chat_id = _chat_id(update)
        if chat_id is None:
            await _show_error_callback(query, "No se pudo identificar este chat.")
            return
        await asyncio.to_thread(database.alternar_suscripcion_global, chat_id)
        text, keyboard = await _alert_screen(chat_id, mostrar_lista=True)
        await _edit_screen(query, text, keyboard)
    elif action == "follow_list":
        chat_id = _chat_id(update)
        if chat_id is None:
            await _show_error_callback(query, "No se pudo identificar este chat.")
            return
        page = int(args[0])
        total = await asyncio.to_thread(database.contar_seguimientos, chat_id)
        if total and page * 5 >= total:
            page = (total - 1) // 5
        text, keyboard = await _alert_screen(chat_id, page, mostrar_lista=True)
        await _edit_screen(query, text, keyboard)
    elif action == "follow_clear":
        await _edit_screen(
            query,
            presentacion.confirmacion_borrar_datos(updated),
            teclados.confirmar_borrar_datos(),
        )
    elif action == "follow_clear_confirm":
        chat_id = _chat_id(update)
        if chat_id is None:
            await _show_error_callback(query, "No se pudo identificar este chat.")
            return
        await asyncio.to_thread(database.borrar_datos_usuario, chat_id)
        await _edit_screen(
            query,
            presentacion.pantalla_mensaje(
                "Datos eliminados",
                "Se eliminaron tu suscripción, tus seguimientos y el registro de avisos.",
                updated,
            ),
            teclados.navegacion(),
        )
    elif action == "glossary":
        await _edit_screen(
            query,
            presentacion.pantalla_glosario(updated),
            teclados.navegacion(),
        )
    elif action == "law_menu":
        await _edit_screen(query, presentacion.menu_normas(updated), teclados.menu_normas())
    elif action == "law_list":
        category = args[0]
        page = int(args[1])
        laws = await asyncio.to_thread(
            database.obtener_normas_categoria,
            category,
            (page + 1) * 5 + 1,
        )
        await _edit_screen(
            query,
            presentacion.lista_normas(laws, page, updated, category),
            teclados.lista_normas(laws, page, category),
        )
    elif action == "law_item":
        law = await asyncio.to_thread(database.obtener_norma_por_id, int(args[0]))
        if law is None:
            await _show_error_callback(query, "No se encontró esa norma.")
            return
        _store_explanation_origin(context, "l", int(law["id"]), "law_item", int(law["id"]))
        votes = await asyncio.to_thread(database.votaciones_de_norma, int(law["id"]))
        chat_id = _chat_id(update)
        siguiendo = (
            await asyncio.to_thread(
                database.seguimiento_activo,
                chat_id,
                int(law["id"]),
            )
            if chat_id is not None
            else False
        )
        await _edit_screen(
            query,
            presentacion.ficha_norma(law, votes, updated),
            teclados.ficha_norma(law, siguiendo),
        )
    elif action == "law_full_title":
        law = await asyncio.to_thread(database.obtener_norma_por_id, int(args[0]))
        if law is None:
            await _show_error_callback(query, "No se encontró esa norma.")
            return
        await _edit_screen(
            query,
            presentacion.titulo_completo(law.get("titulo"), updated),
            teclados.navegacion("law_item", law["id"]),
        )
    elif action == "law_explanation":
        law_id = int(args[0])
        law = await asyncio.to_thread(database.obtener_norma_por_id, law_id)
        if law is None:
            await _show_error_callback(query, "No se encontró esa norma.")
            return
        _store_explanation_origin(context, "l", law_id, "law_item", law_id)
        item = _item_for_law(law)
        token = _bump_explanation_screen_token(chat_id) if chat_id is not None else 0
        await _finish_explanation_screen(
            context,
            query,
            item,
            is_vote=False,
            record=law,
            token=token,
            updated=updated,
            screen_chat_id=chat_id,
        )
    elif action == "explanation_report":
        kind, entity_id = args[0], int(args[1])
        if kind == "l":
            record = await asyncio.to_thread(database.obtener_norma_por_id, entity_id)
            item = _item_for_law(record) if record else None
        else:
            record = await asyncio.to_thread(database.obtener_votacion_por_id, entity_id)
            item = _item_for_vote(record) if record else None
        if item is None:
            await _show_error_callback(query, "No se encontró esa explicación.")
            return
        client = explicacion_titulos.OllamaTituloClient()
        glossary_version, _ = explicacion_titulos.cargar_glosario()
        explanation = await asyncio.to_thread(
            database.obtener_explicacion_titulo,
            item.hash,
            client.model,
            PROMPT_VERSION,
            glossary_version,
        )
        if explanation is None:
            await asyncio.to_thread(
                database.guardar_explicacion_titulo,
                {
                    "texto_hash": item.hash,
                    "titulo_normalizado": item.titulo,
                    "contexto": item.contexto,
                    "modelo": client.model,
                    "prompt_version": PROMPT_VERSION,
                    "glosario_version": glossary_version,
                    "contenido": "",
                    "estado": "error",
                    "motivo_rechazo": "Informe sobre el respaldo sin explicación generada",
                    "comprobaciones_fallidas": json.dumps(
                        ["informe_sobre_respaldo"], ensure_ascii=False
                    ),
                    "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "duracion_s": 0.0,
                },
            )
            explanation = await asyncio.to_thread(
                database.obtener_explicacion_titulo,
                item.hash,
                client.model,
                PROMPT_VERSION,
                glossary_version,
            )
        if explanation is None:
            raise RuntimeError("No se pudo persistir el informe de error anónimo.")
        await asyncio.to_thread(
            database.registrar_error_explicacion, int(explanation["id"])
        )
        back_action, back_args = _report_origin(context, kind, entity_id)
        await _edit_screen(
            query,
            presentacion.pantalla_mensaje(
                "Gracias por informar",
                "El aviso se ha registrado de forma anónima.",
                updated,
            ),
            teclados.navegacion(back_action, *back_args),
        )
    elif action == "law_votes":
        law_id = int(args[0])
        law = await asyncio.to_thread(database.obtener_norma_por_id, law_id)
        if law is None:
            await _show_error_callback(query, "No se encontró esa norma.")
            return
        votes = await asyncio.to_thread(database.votaciones_de_norma, law_id)
        if not votes:
            await _edit_screen(
                query,
                presentacion.pantalla_mensaje(
                    "Sin votaciones",
                    "Esta norma no tiene votaciones enlazadas.",
                    updated,
                ),
                teclados.navegacion("law_item", law_id),
            )
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.lista_votaciones(
                votes, actualizado=updated, cobertura=coverage
            ),
            teclados.lista_votaciones(
                votes,
                volver="law_item",
                volver_args=(law_id,),
                contexto_norma_id=law_id,
            )
        )
    elif action == "vote_menu":
        await _edit_screen(
            query,
            presentacion.menu_votaciones(updated),
            teclados.menu_votaciones(),
        )
    elif action == "vote_list":
        page = int(args[0])
        votes = await asyncio.to_thread(database.obtener_ultimas_votaciones, (page + 1) * 5 + 1)
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.lista_votaciones(votes, page, updated, coverage),
            teclados.lista_votaciones(votes, page),
        )
    elif action == "vote_date":
        day, page = args[0], int(args[1])
        date_value = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        votes = await asyncio.to_thread(
            database.obtener_votaciones_por_fecha, date_value, (page + 1) * 5 + 1
        )
        if not votes:
            await _show_error_callback(
                query, "Todavía no hay votaciones para ese día."
            )
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.lista_votaciones(votes, page, updated, coverage),
            teclados.lista_votaciones(
                votes,
                page,
                date_value,
                volver="date_months",
                volver_args=(0,),
            ),
        )
    elif action == "vote_item":
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, int(args[0]))
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        _store_explanation_origin(context, "v", int(vote["id"]), "vote_item", int(vote["id"]))
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.ficha_votacion(vote, updated, coverage),
            teclados.ficha_votacion(vote),
        )
    elif action == "vote_full_title":
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, int(args[0]))
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        await _edit_screen(
            query,
            presentacion.titulo_completo(vote.get("titulo"), updated),
            teclados.navegacion("vote_item", vote["id"]),
        )
    elif action == "vote_meaning":
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, int(args[0]))
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        await _edit_screen(
            query,
            presentacion.significado_votacion(vote, updated),
            teclados.navegacion("vote_item", vote["id"]),
        )
    elif action == "vote_explanation":
        vote_id = int(args[0])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        item = _item_for_vote(vote)
        token = _bump_explanation_screen_token(chat_id) if chat_id is not None else 0
        origin_action, origin_args = _report_origin(context, "v", vote_id)
        await _finish_explanation_screen(
            context,
            query,
            item,
            is_vote=True,
            record=vote,
            token=token,
            updated=updated,
            back_action=origin_action,
            back_args=tuple(origin_args),
            screen_chat_id=chat_id,
        )
    elif action == "vote_groups":
        vote_id = int(args[0])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        groups = await asyncio.to_thread(database.obtener_grupos_votacion, vote_id)
        if vote.get("detalle_estado") != "ok" or not groups:
            await _show_error_callback(
                query, "El detalle por grupos ya no está disponible."
            )
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.vista_grupos(vote, groups, updated, coverage),
            teclados.grupos(vote_id, groups),
        )
    elif action == "vote_group":
        vote_id, group_index = int(args[0]), int(args[1])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        groups = await asyncio.to_thread(database.obtener_grupos_votacion, vote_id)
        if vote is None or group_index >= len(groups):
            await _show_error_callback(query, "No se encontró ese grupo.")
            return
        group = groups[group_index]
        rows_by_sense = {
            sense: await asyncio.to_thread(
                database.obtener_diputados_votacion, vote_id, str(group["grupo"]), sense
            )
            for sense in ("si", "no", "abstencion", "no_vota")
        }
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.pantalla_grupo(
                vote, group, rows_by_sense, actualizado=updated, cobertura=coverage
            ),
            reply_markup=teclados.diputados_grupo(
                vote_id,
                group_index,
                [
                    code for sense, code in (
                        ("si", "s"), ("no", "n"), ("abstencion", "a"), ("no_vota", "x")
                    )
                    if rows_by_sense[sense]
                ],
                volver_a_grupos=True,
            ),
        )
    elif action == "vote_deputies":
        vote_id, group_index, sense_code, page = (
            int(args[0]), int(args[1]), args[2], int(args[3])
        )
        sense_by_code = {"s": "si", "n": "no", "a": "abstencion", "x": "no_vota"}
        sense = sense_by_code[sense_code]
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        groups = await asyncio.to_thread(database.obtener_grupos_votacion, vote_id)
        if vote is None or group_index >= len(groups):
            await _show_error_callback(query, "No se encontró ese grupo.")
            return
        group = groups[group_index]
        rows = await asyncio.to_thread(
            database.obtener_diputados_votacion,
            vote_id,
            str(group["grupo"]),
            sense,
        )
        pages = max(1, (len(rows) + 4) // 5)
        if page >= pages:
            await _show_error_callback(query, "No se encontró esa página del grupo.")
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.pantalla_grupo(
                vote,
                group,
                {sense: rows},
                pagina=page,
                actualizado=updated,
                cobertura=coverage,
            ),
            reply_markup=teclados.diputados_grupo(
                vote_id,
                group_index,
                [sense_code],
                pagina=page,
                paginas=pages,
            ),
        )
    elif action == "deputy_item":
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, int(args[0]))
        if deputy is None:
            await _show_error_callback(query, "No se encontró ese diputado.")
            return
        votes, coverage = await asyncio.gather(
            asyncio.to_thread(database.obtener_votos_diputado, int(deputy["id"]), 100),
            asyncio.to_thread(database.obtener_cobertura_nominal),
        )
        summary = await asyncio.to_thread(database.resumen_votos_diputado, int(deputy["id"]))
        coverage = {**coverage, "total": len(votes), "summary": summary}
        await _edit_screen(
            query,
            presentacion.ficha_diputado(deputy, votes, updated, 0, coverage),
            teclados.ficha_diputado(
                int(deputy["id"]), len(votes), 0, "t",
                ["s" if summary.get("si") else ""] +
                ["n" if summary.get("no") else ""] +
                ["a" if summary.get("abstencion") else ""] +
                ["x" if summary.get("no_vota") else ""],
                votaciones=votes,
            ),
        )
    elif action == "deputy_votes":
        deputy_id, page = int(args[0]), int(args[1])
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, deputy_id)
        if deputy is None:
            await _show_error_callback(query, "No se encontró ese diputado.")
            return
        votes, coverage = await asyncio.gather(
            asyncio.to_thread(database.obtener_votos_diputado, deputy_id, 100),
            asyncio.to_thread(database.obtener_cobertura_nominal),
        )
        summary = await asyncio.to_thread(database.resumen_votos_diputado, deputy_id)
        coverage = {**coverage, "total": len(votes), "summary": summary}
        pages = max(1, (len(votes) + 4) // 5)
        if page >= pages:
            await _show_error_callback(query, "No se encontró esa página de votaciones.")
            return
        await _edit_screen(
            query,
            presentacion.ficha_diputado(deputy, votes, updated, page, coverage),
            teclados.ficha_diputado(
                deputy_id, len(votes), page, "t",
                ["s" if summary.get("si") else ""] +
                ["n" if summary.get("no") else ""] +
                ["a" if summary.get("abstencion") else ""] +
                ["x" if summary.get("no_vota") else ""],
                votaciones=votes,
            ),
        )
    elif action == "deputy_filter":
        deputy_id, sense_code, page = int(args[0]), args[1], int(args[2])
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, deputy_id)
        if deputy is None:
            await _show_error_callback(query, "No se encontró ese diputado.")
            return
        sense_by_code = {"t": None, "s": "si", "n": "no", "a": "abstencion", "x": "no_vota"}
        sense = sense_by_code[sense_code]
        all_votes = await asyncio.to_thread(
            database.votos_de_diputado, deputy_id, sense, None, 100, 0
        )
        summary = await asyncio.to_thread(database.resumen_votos_diputado, deputy_id)
        coverage = await asyncio.to_thread(database.obtener_cobertura_nominal)
        coverage = {**coverage, "total": len(all_votes), "summary": summary}
        pages = max(1, (len(all_votes) + 4) // 5)
        if page >= pages:
            await _show_error_callback(query, "No se encontró esa página de votaciones.")
            return
        available = [
            code for code, key in (
                ("s", "si"), ("n", "no"), ("a", "abstencion"), ("x", "no_vota")
            ) if summary.get(key)
        ]
        await _edit_screen(
            query,
            presentacion.ficha_diputado(
                deputy, all_votes, updated, page, coverage, sentido=sense_code
            ),
            teclados.ficha_diputado(
                deputy_id, len(all_votes), page, sense_code, available,
                votaciones=all_votes,
            ),
        )
    elif action == "norma_other_votes":
        current_vote_id, law_id, deputy_id = int(args[0]), int(args[1]), int(args[2])
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, deputy_id)
        others = await asyncio.to_thread(
            database.otras_votaciones_de_norma, law_id, current_vote_id
        )
        decorated = []
        for vote in others:
            row = await asyncio.to_thread(
                database.voto_de_diputado_en_votacion,
                deputy_id,
                int(vote["id"]),
            )
            if row:
                decorated.append({**vote, "sentido": row["sentido"]})
        await _edit_screen(
            query,
            presentacion.pantalla_otras_votaciones_norma(
                decorated, deputy or {}, updated
            ),
            teclados.otras_votaciones_norma(
                decorated, deputy_id, "t", 0, law_id
            ),
        )
    elif action == "norma_vote":
        vote_id, law_id = int(args[0]), int(args[1])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        if vote is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        _store_explanation_origin(context, "v", vote_id, "law_item", law_id)
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        context = {"law_id": law_id}
        await _edit_screen(
            query,
            presentacion.ficha_votacion(vote, updated, coverage, contexto=context),
            teclados.ficha_votacion(vote, contexto=context),
        )
    elif action == "deputy_vote":
        vote_id, deputy_id, sense_code, page = int(args[0]), int(args[1]), args[2], int(args[3])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, deputy_id)
        row = await asyncio.to_thread(database.voto_de_diputado_en_votacion, deputy_id, vote_id)
        if vote is None or deputy is None or row is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        _store_explanation_origin(
            context,
            "v",
            vote_id,
            "deputy_vote",
            vote_id,
            deputy_id,
            sense_code,
            page,
        )
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        norms = await asyncio.to_thread(database.normas_de_votacion, vote_id)
        other_votes = []
        norma_id = norms[0]["id"] if norms else None
        if norma_id:
            other_votes = await asyncio.to_thread(
                database.otras_votaciones_de_norma, norma_id, vote_id
            )
        context = {
            "diputado": deputy,
            "sentido": row["sentido"],
            "sense_code": sense_code,
            "page": page,
            "telematico": row.get("telematico"),
            "telematico_origen": row.get("telematico_origen"),
            "norma_id": norma_id,
            "otras_votaciones": bool(other_votes),
        }
        await _edit_screen(
            query,
            presentacion.ficha_votacion(vote, updated, coverage, contexto=context),
            teclados.ficha_votacion(vote, contexto=context),
        )
    elif action == "deputy_vote_groups":
        vote_id, deputy_id, sense_code, page = int(args[0]), int(args[1]), args[2], int(args[3])
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, deputy_id)
        row = await asyncio.to_thread(database.voto_de_diputado_en_votacion, deputy_id, vote_id)
        groups = await asyncio.to_thread(database.obtener_grupos_votacion, vote_id)
        if vote is None or deputy is None or row is None:
            await _show_error_callback(query, "No se encontró esa votación.")
            return
        group_index = next(
            (index for index, group in enumerate(groups)
             if int(group.get("grupo_id") or 0) == int(row.get("grupo_id") or -1)),
            None,
        )
        if group_index is None:
            group_index = next(
                (index for index, group in enumerate(groups)
                 if str(group.get("grupo")) == str(row.get("grupo_origen"))),
                0,
            )
        if group_index >= len(groups):
            await _show_error_callback(query, "No se encontró el grupo del diputado.")
            return
        group = groups[group_index]
        deputies = await asyncio.to_thread(
            database.obtener_diputados_votacion,
            vote_id,
            str(group["grupo"]),
        )
        pages = max(1, (len(deputies) + 7) // 8)
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.pantalla_lista_diputados_grupo(
                vote, group, deputies, 0, updated
            ),
            teclados.diputados_grupo_contexto(
                vote_id, group_index, deputy_id, sense_code, page,
                deputies, 0, pages,
            ),
        )
    elif action == "group_deputies":
        vote_id, group_index, deputy_id, sense_code, page = (
            int(args[0]), int(args[1]), int(args[2]), args[3], int(args[4])
        )
        vote = await asyncio.to_thread(database.obtener_votacion_por_id, vote_id)
        groups = await asyncio.to_thread(database.obtener_grupos_votacion, vote_id)
        if vote is None or group_index >= len(groups):
            await _show_error_callback(query, "No se encontró ese grupo.")
            return
        group = groups[group_index]
        deputies = await asyncio.to_thread(
            database.obtener_diputados_votacion,
            vote_id,
            str(group["grupo"]),
        )
        pages = max(1, (len(deputies) + 7) // 8)
        if page >= pages:
            await _show_error_callback(query, "No se encontró esa página del grupo.")
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.pantalla_lista_diputados_grupo(
                vote, group, deputies, page, updated
            ),
            teclados.diputados_grupo_contexto(
                vote_id, group_index, deputy_id, sense_code, 0,
                deputies, page, pages,
            ),
        )
    elif action == "group_deputy":
        other_id, vote_id, group_index, sense_code, page = (
            int(args[0]), int(args[1]), int(args[2]), args[3], int(args[4])
        )
        deputy = await asyncio.to_thread(database.obtener_diputado_por_id, other_id)
        if deputy is None:
            await _show_error_callback(query, "No se encontró ese diputado.")
            return
        votes = await asyncio.to_thread(database.obtener_votos_diputado, other_id, 100)
        summary = await asyncio.to_thread(database.resumen_votos_diputado, other_id)
        coverage = await asyncio.to_thread(database.obtener_cobertura_nominal)
        coverage = {**coverage, "total": len(votes), "summary": summary}
        await _edit_screen(
            query,
            presentacion.ficha_diputado(deputy, votes, updated, 0, coverage),
            teclados.ficha_diputado_grupo(
                other_id, vote_id, group_index, sense_code, page,
            ),
        )
    elif action == "date_months":
        page = int(args[0])
        months = await asyncio.to_thread(database.obtener_meses_calendario)
        if not months:
            await _show_error_callback(
                query, "Todavía no hay votaciones guardadas para consultar por fecha."
            )
            return
        await _edit_screen(
            query,
            presentacion.meses_calendario(months, page, updated),
            teclados.meses_calendario(months, page),
        )
    elif action == "calendar":
        month = args[0]
        days = await asyncio.to_thread(database.obtener_calendario, month)
        if not days:
            await _show_error_callback(
                query, "No hay votaciones guardadas en ese mes."
            )
            return
        await _edit_screen(
            query,
            presentacion.calendario(month, days, updated),
            teclados.calendario(month, days),
        )
    elif action == "calendar_day":
        day = args[0]
        date_value = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        votes = await asyncio.to_thread(database.obtener_votaciones_por_fecha, date_value, 30)
        if not votes:
            await _edit_screen(
                query,
                presentacion.estado_vacio(
                    "Todavía no hay votaciones para ese día",
                    "Sin votaciones",
                    updated,
                ),
                teclados.lista_votaciones(
                    [],
                    volver="date_months",
                    volver_args=(0,),
                    volver_label="📅 Elegir otra fecha",
                ),
            )
            return
        coverage = await asyncio.to_thread(database.obtener_cobertura)
        await _edit_screen(
            query,
            presentacion.lista_votaciones(votes, actualizado=updated, cobertura=coverage),
            teclados.lista_votaciones(
                votes,
                fecha=date_value,
                volver="date_months",
                volver_args=(0,),
            ),
        )
    elif action == "help":
        await _edit_screen(
            query,
            presentacion.pantalla_ayuda(updated),
            teclados.detalle("home", "help_detail"),
        )
    elif action == "help_detail":
        await _edit_screen(
            query,
            presentacion.pantalla_como_funciona(updated),
            teclados.navegacion("help"),
        )
    elif action == "sources":
        await _edit_screen(
            query,
            presentacion.pantalla_fuentes_resumen(updated),
            teclados.detalle("home", "sources_detail"),
        )
    elif action == "sources_detail":
        await _edit_screen(
            query,
            presentacion.pantalla_fuentes(updated),
            teclados.con_glosario("sources"),
        )
    else:
        await _show_error_callback(query, "Este botón ya no está disponible.")


async def seguir(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
        chat_id = _chat_id(update)
        if chat_id is None:
            return
        if not context.args:
            await enviar_largo(update, USAGE_SEGUIR)
            return
        reference = " ".join(context.args).strip()
        if not normalizar_busqueda(reference):
            await enviar_largo(update, USAGE_SEGUIR)
            return
        matches = await asyncio.to_thread(database.buscar_normas, reference, 20)
        if not matches:
            await _reply_screen(
                update,
                presentacion.pantalla_mensaje(
                    "Norma no encontrada",
                    "No encontramos una norma con esa referencia.",
                ),
                teclados.navegacion("alerts"),
            )
            return
        if len(matches) > 1:
            await _reply_screen(
                update,
                presentacion.lista_resultados_busqueda(reference, matches, [], []),
                teclados.normas_para_seguir(matches),
            )
            return

        law = matches[0]
        result = await asyncio.to_thread(
            database.agregar_seguimiento,
            chat_id,
            int(law["id"]),
            config.MAX_SEGUIMIENTOS,
        )
        if result == "limit":
            await _reply_screen(
                update,
                presentacion.pantalla_mensaje(
                    "Límite de seguimientos",
                    f"Puedes seguir hasta {config.MAX_SEGUIMIENTOS} normas. "
                    "Deja de seguir una para añadir otra.",
                ),
                teclados.navegacion("alerts"),
            )
            return
        updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
        await _reply_screen(
            update,
            presentacion.ficha_norma(law, actualizado=updated),
            teclados.ficha_norma(law, result in {"added", "existing"}),
        )


async def suscribirse(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    await asyncio.to_thread(database.anadir_suscriptor, chat.id)
    await _reply_screen(
        update,
        presentacion.pantalla_mensaje(
            "Suscripción activada",
            "Recibirás avisos neutrales de nuevos registros oficiales. "
            "Se guardan el identificador del chat y la fecha de suscripción. "
            "Usa /cancelar para darte de baja.",
            await asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
        ),
        teclados.navegacion(),
    )


async def cancelar(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    removed = await asyncio.to_thread(database.quitar_suscriptor, chat.id)
    title = "Suscripción cancelada" if removed else "Sin suscripción activa"
    text = (
        "Ya no recibirás avisos en este chat."
        if removed
        else "Este chat no tenía una suscripción activa."
    )
    await _reply_screen(
        update,
        presentacion.pantalla_mensaje(title, text),
        teclados.navegacion(),
    )


async def como_funciona(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.pantalla_como_funciona(updated),
        teclados.navegacion("help"),
    )


async def fuentes(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    await _reply_screen(
        update,
        presentacion.pantalla_fuentes(updated),
        teclados.con_glosario("sources"),
    )


def _ultimas_lineas_error(ruta: Any, limite: int = 8) -> str:
    path = ruta if hasattr(ruta, "read_text") else __import__("pathlib").Path(ruta)
    if not path.is_file():
        return "Sin líneas registradas."
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    selected = [line for line in lines if " ERROR " in f" {line} "][-limite:]
    if not selected:
        return "Sin errores registrados."
    try:
        token = config.get_telegram_bot_token()
    except RuntimeError:
        token = ""
    if token:
        selected = [line.replace(token, "[telegram-token]") for line in selected]
    selected = [
        re.sub(
            r"https://api\.telegram\.org/bot[^/\s]+/",
            "https://api.telegram.org/bot[telegram-token]/",
            line,
        )
        for line in selected
    ]
    return "\n".join(html.escape(line) for line in selected)


def _ollama_is_active() -> bool:
    try:
        with urlopen(f"{config.OLLAMA_URL}/api/tags", timeout=1.5) as response:
            return response.status == 200
    except (OSError, URLError, TimeoutError):
        return False


async def estado(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    if config.ADMIN_CHAT_ID is None:
        return
    chat = update.effective_chat
    if chat is None or int(chat.id) != config.ADMIN_CHAT_ID:
        return

    updated, coverage, pending, without_boe, subscribers, follows, cg_last_success, cg_last_failure, cg_403, cg_next, cg_ref, acceso = await asyncio.gather(
        asyncio.to_thread(database.get_meta, "ultima_actualizacion"),
        asyncio.to_thread(database.obtener_cobertura),
        asyncio.to_thread(database.contar_detalles_por_estado),
        asyncio.to_thread(lambda: len(database.listar_normas_sin_boe())),
        asyncio.to_thread(database.contar_suscriptores),
        asyncio.to_thread(database.contar_seguimientos_totales),
        asyncio.to_thread(database.get_meta, "congreso_ultimo_exito"),
        asyncio.to_thread(database.get_meta, "congreso_ultimo_fallo"),
        asyncio.to_thread(database.get_meta, "congreso_403_consecutivos"),
        asyncio.to_thread(database.get_meta, "congreso_proximo_reintento"),
        asyncio.to_thread(database.get_meta, "congreso_bloqueo_referencia"),
        asyncio.to_thread(acceso_congreso.estado_acceso),
    )
    updated_text = html.escape(updated or "No disponible")
    primera = html.escape(str(coverage["primera_fecha"] or "No disponible"))
    ultima = html.escape(str(coverage["ultima_fecha"] or "No disponible"))
    cg_last_success = html.escape(cg_last_success or "No disponible")
    cg_last_failure = html.escape(cg_last_failure or "No disponible")
    cg_next = html.escape(cg_next or "No disponible")
    cg_ref = html.escape(cg_ref or "No disponible")
    cg_403 = html.escape(cg_403 or "0")
    transporte = html.escape(str(acceso.get("transporte_actual") or "requests"))
    nav_hoy = acceso.get("navegaciones_hoy") or {}
    nav_fecha = html.escape(str(nav_hoy.get("fecha") or "No disponible"))
    nav_contador = int(nav_hoy.get("contador") or 0)
    ultimo_sondeo = html.escape(str(acceso.get("ultimo_sondeo_requests") or "No disponible"))
    navegador_motivo = html.escape(str(acceso.get("navegador_motivo") or "Disponible"))
    bloqueado = "Sí" if acceso.get("acceso_bloqueado") else "No"
    log_lines = await asyncio.to_thread(_ultimas_lineas_error, config.LOG_FILE)
    worker = context.application.bot_data.get("explanation_worker")
    glossary_version = explicacion_titulos.cargar_glosario()[0]
    explanation_stats, request_stats, ollama_active = await asyncio.gather(
        asyncio.to_thread(
            database.estadisticas_explicaciones_titulo,
            config.OLLAMA_MODEL,
            PROMPT_VERSION,
            glossary_version,
        ),
        asyncio.to_thread(database.resumen_solicitudes_explicacion),
        asyncio.to_thread(_ollama_is_active),
    )
    background_queue, requested_queue = (
        worker.pending_queue_counts() if worker is not None else (0, 0)
    )
    median_latency = explanation_stats["latencia_mediana_s"]
    median_text = (
        f"{median_latency:.2f} s" if median_latency is not None else "Sin datos"
    )
    text = (
        "<b>Estado operativo</b>\n"
        f"Última actualización: {updated_text}\n"
        f"Cobertura: {coverage['total']} votaciones · "
        f"{primera}–{ultima}\n"
        f"Detalle: {coverage['con_detalle']} ok · "
        f"{coverage['sin_detalle']} sin detalle · "
        f"{pending['errores']} con error · "
        f"{pending['pendientes']} pendientes\n"
        f"Congreso: último éxito {cg_last_success}\n"
        f"Congreso: último fallo {cg_last_failure}\n"
        f"Transporte activo: {transporte}\n"
        f"Bloqueos consecutivos: {cg_403}\n"
        f"Referencia de bloqueo: {cg_ref}\n"
        f"Navegaciones hoy ({nav_fecha}): {nav_contador}/{config.NAV_MAX_DIA}\n"
        f"Próximo sondeo requests: {ultimo_sondeo}\n"
        f"Acceso bloqueado: {bloqueado}\n"
        f"Brave: {navegador_motivo}\n"
        f"Normas sin enlace al BOE: {without_boe}\n"
        f"Suscriptores: {subscribers} · Seguimientos: {follows}\n"
        "<b>Explicaciones de títulos</b>\n"
        f"Ollama: {'activo' if ollama_active else 'no disponible'} · "
        f"modelo: {html.escape(config.OLLAMA_MODEL)}\n"
        f"Cola: {background_queue} de fondo · {requested_queue} solicitadas\n"
        f"Solicitudes pendientes: {request_stats['pendiente'] + request_stats['procesando']}\n"
        f"Estados: {explanation_stats['ok']} ok · "
        f"{explanation_stats['rechazado']} rechazadas · "
        f"{explanation_stats['error']} error\n"
        f"Latencia mediana: {median_text} · "
        f"Informes de error: {explanation_stats['informes_error']}\n"
        "<b>Últimos errores del log</b>\n"
        f"<pre>{log_lines}</pre>"
    )
    if update.effective_message is None:
        return
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def error_handler(update: object, context: CallbackContext[Any, Any, Any, Any]) -> None:
    LOGGER.error("Error no controlado al procesar una actualización de Telegram", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(
                presentacion.error_amable(
                    "Se ha producido un error al procesar la solicitud. "
                    "Inténtalo de nuevo más tarde."
                ),
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
                reply_markup=teclados.inicio_error(),
            )
        except TelegramError:
            LOGGER.warning("No se pudo enviar el mensaje de error al usuario")


def configurar_handlers(application: Application) -> None:
    application.add_handler(
        MessageHandler(filters.ALL, _invalidate_explanation_screen),
        group=-1,
    )
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("leyes", leyes))
    application.add_handler(CommandHandler("votaciones", votaciones))
    application.add_handler(CommandHandler("buscar", buscar))
    application.add_handler(CommandHandler("avisos", avisos))
    application.add_handler(CommandHandler("ayuda", ayuda))
    application.add_handler(CommandHandler("glosario", glosario))
    application.add_handler(CommandHandler("ultimas_leyes", ultimas_leyes))
    application.add_handler(CommandHandler("ultimas_votaciones", ultimas_votaciones))
    application.add_handler(CommandHandler("suscribirse", suscribirse))
    application.add_handler(CommandHandler("cancelar", cancelar))
    application.add_handler(CommandHandler("como_funciona", como_funciona))
    application.add_handler(CommandHandler("fuentes", fuentes))
    application.add_handler(CommandHandler("votacion", votacion))
    application.add_handler(CommandHandler("ley", ley))
    application.add_handler(CommandHandler("diputado", diputado))
    application.add_handler(CommandHandler("historial", historial))
    application.add_handler(CommandHandler("seguir", seguir))
    if config.ADMIN_CHAT_ID is not None:
        application.add_handler(CommandHandler("estado", estado))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, buscar_texto)
    )
    patterns = (
        r"^m:",
        r"^l:",
        r"^(?:v:|vg:)",
        r"^(?:d:|dp:|dg:)",
        r"^i:",
        r"^f:",
        r"^e:",
        r"^x:",
    )
    for pattern in patterns:
        application.add_handler(
            CallbackQueryHandler(
                callback_handler,
                pattern=pattern,
            )
        )
    application.add_error_handler(error_handler)
