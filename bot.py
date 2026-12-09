"""Telegram action layer for the transparency softbot."""

from __future__ import annotations

import asyncio
import html
import logging
import re
from typing import Any
from urllib.parse import urlparse

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackContext,
    CommandHandler,
)

import database

LOGGER = logging.getLogger(__name__)
TELEGRAM_MESSAGE_LIMIT = 4096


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


async def enviar_largo(update: Update, texto: str) -> None:
    """Send long HTML through Telegram in complete, size-limited message chunks."""
    message = update.effective_message
    if message is None:
        return
    for chunk in dividir_mensaje(texto):
        await message.reply_text(chunk, parse_mode=ParseMode.HTML, disable_web_page_preview=True)


def _safe_link(url: Any, label: str) -> str:
    if not isinstance(url, str):
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return f'<a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'


def _date(value: Any) -> str:
    return html.escape(str(value)) if value else "No disponible"


def _law_block(ley: dict[str, Any]) -> str:
    title = html.escape(str(ley.get("titulo") or "Sin título"))
    lines = [f"<b>{title}</b>", f"Fecha: {_date(ley.get('fecha'))}"]
    if ley.get("estado"):
        lines.append(f"Tipo según la fuente: {html.escape(str(ley['estado']))}")
    lines.append(
        "Resultado de votación: "
        + html.escape(str(ley["resultado"]))
        if ley.get("resultado")
        else "Resultado de votación: no consta en esta fuente"
    )
    source = _safe_link(ley.get("fuente_url"), "Congreso de los Diputados")
    if source:
        lines.append(f"Fuente: {source}")
    boe = _safe_link(ley.get("boe_url"), "Boletín Oficial del Estado (BOE)")
    if boe:
        lines.append(f"Publicación: {boe}")
    if ley.get("es_demo"):
        lines.insert(0, "<b>⚠️ DATOS DE DEMOSTRACIÓN, no son reales</b>")
    return "\n".join(lines)


def _vote_block(vote: dict[str, Any]) -> str:
    title = html.escape(str(vote.get("titulo") or "Sin título"))
    lines = [
        f"<b>{title}</b>",
        f"Fecha: {_date(vote.get('fecha'))} · Sesión plenaria: {html.escape(str(vote.get('sesion') or 'No disponible'))}",
        (
            f"Resultado: {html.escape(str(vote.get('resultado') or 'No disponible'))} "
            f"(Sí: {html.escape(str(vote.get('si', 'No disponible')))}, "
            f"No: {html.escape(str(vote.get('no', 'No disponible')))}, "
            f"Abstenciones: {html.escape(str(vote.get('abstenciones', 'No disponible')))})"
        ),
    ]
    detail = _safe_link(vote.get("detalle_url"), "Diario de Sesiones (Congreso)")
    archive = _safe_link(vote.get("zip_url"), "ZIP oficial de la sesión")
    if detail:
        lines.append(f"Fuente: {detail}")
    if archive:
        lines.append(f"Datos de la sesión: {archive}")
    if vote.get("es_demo"):
        lines.insert(0, "<b>⚠️ DATOS DE DEMOSTRACIÓN, no son reales</b>")
    return "\n".join(lines)


async def start(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    await enviar_largo(
        update,
        "<b>CongresoTransparente</b> recopila información pública sobre iniciativas "
        "legislativas aprobadas y votaciones del Pleno del Congreso de los Diputados.\n\n"
        "Comandos: /ultimas_leyes, /ultimas_votaciones, /suscribirse, /cancelar, "
        "/como_funciona y /fuentes.",
    )


async def ultimas_leyes(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    laws = await asyncio.to_thread(database.obtener_ultimas_leyes, 5)
    blocks = [_law_block(law) for law in laws]
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    text = "<b>Últimas iniciativas legislativas</b>\n\n"
    text += "\n\n".join(blocks) if blocks else "No hay iniciativas guardadas."
    text += f"\n\nÚltima actualización: {html.escape(str(updated or 'No disponible'))}"
    await enviar_largo(update, text)


async def ultimas_votaciones(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    votes = await asyncio.to_thread(database.obtener_ultimas_votaciones, 5)
    blocks = [_vote_block(vote) for vote in votes]
    updated = await asyncio.to_thread(database.get_meta, "ultima_actualizacion")
    text = "<b>Últimas votaciones del Pleno</b>\n\n"
    text += "\n\n".join(blocks) if blocks else "No hay votaciones guardadas."
    text += f"\n\nÚltima actualización: {html.escape(str(updated or 'No disponible'))}"
    await enviar_largo(update, text)


async def suscribirse(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    await asyncio.to_thread(database.anadir_suscriptor, chat.id)
    await enviar_largo(
        update,
        "Suscripción activada. Recibirás avisos neutrales de nuevos registros oficiales. "
        "El único dato personal guardado es el identificador de este chat (chat_id); "
        "también se registra la fecha de suscripción. "
        "Usa /cancelar para darte de baja.",
    )


async def cancelar(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    chat = update.effective_chat
    if chat is None:
        return
    removed = await asyncio.to_thread(database.quitar_suscriptor, chat.id)
    text = "Suscripción cancelada." if removed else "Este chat no tenía una suscripción activa."
    await enviar_largo(update, text)


async def como_funciona(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    await enviar_largo(
        update,
        "<b>Cómo se tramita una ley (resumen simplificado)</b>\n\n"
        "1. La iniciativa puede proceder del Gobierno, diputados o senadores, comunidades "
        "autónomas o iniciativa popular.\n\n"
        "2. En el Congreso puede haber debate de totalidad, enmiendas, ponencia y comisión, "
        "y votación en el Pleno.\n\n"
        "3. El texto pasa al Senado, que puede aprobarlo, introducir enmiendas o vetarlo.\n\n"
        "4. Si el Senado enmienda o veta, el texto vuelve al Congreso, que decide por mayoría.\n\n"
        "5. El Rey sanciona la ley.\n\n"
        "6. Se publica en el BOE y entra en vigor según lo establecido en la norma.\n\n"
        "Este es un resumen simplificado. Los reales decretos-leyes siguen un procedimiento "
        "distinto y deben someterse a convalidación del Congreso en 30 días.",
    )


async def fuentes(update: Update, context: CallbackContext[Any, Any, Any, Any]) -> None:
    await enviar_largo(
        update,
        "<b>Fuentes oficiales</b>\n\n"
        '• <a href="https://www.congreso.es/es/opendata/iniciativas">Congreso de los Diputados: '
        "datos abiertos de iniciativas legislativas aprobadas</a>.\n"
        '• <a href="https://www.congreso.es/opendata/votaciones">Congreso de los Diputados: '
        "votaciones del Pleno</a>.\n"
        '• <a href="https://www.boe.es/datosabiertos/api/">BOE: API de datos abiertos y sumarios</a>.\n\n'
        "Los textos consolidados del BOE son informativos; para efectos jurídicos prevalece "
        "la publicación oficial. El bot ofrece datos y enlaces, no interpretación política.",
    )


async def error_handler(update: object, context: CallbackContext[Any, Any, Any, Any]) -> None:
    LOGGER.error("Error no controlado al procesar una actualización de Telegram", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message is not None:
        try:
            await update.effective_message.reply_text(
                "Se ha producido un error al procesar la solicitud. Inténtalo de nuevo más tarde."
            )
        except TelegramError:
            LOGGER.warning("No se pudo enviar el mensaje de error al usuario")


def configurar_handlers(application: Application) -> None:
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("ultimas_leyes", ultimas_leyes))
    application.add_handler(CommandHandler("ultimas_votaciones", ultimas_votaciones))
    application.add_handler(CommandHandler("suscribirse", suscribirse))
    application.add_handler(CommandHandler("cancelar", cancelar))
    application.add_handler(CommandHandler("como_funciona", como_funciona))
    application.add_handler(CommandHandler("fuentes", fuentes))
    application.add_error_handler(error_handler)
