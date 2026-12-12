"""Background title-explanation queue and shared model-generation lock."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import heapq
import logging
from pathlib import Path
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator, Mapping, Sequence

import config
import database
from explicacion_prompts import PROMPT_VERSION
from explicacion_titulos import (
    ExplicacionError,
    OllamaTituloClient,
    ResultadoExplicacion,
    cargar_glosario,
    contexto_norma,
    contexto_votacion,
    es_votacion_por_punto,
    generar_explicacion,
    generar_explicacion_votacion,
    hash_titulo,
    normalizar_titulo,
    titulo_para_votacion,
)

LOGGER = logging.getLogger(__name__)
MODEL_LOCK = Path(config.DB_PATH).with_suffix(".explanations.lock")
REQUEST_PRIORITY = -(1 << 60)


@contextmanager
def generation_lock(*, blocking: bool) -> Iterator[bool]:
    """Prevent worker and batch script from running Ollama concurrently."""
    MODEL_LOCK.parent.mkdir(parents=True, exist_ok=True)
    with MODEL_LOCK.open("a", encoding="utf-8") as lock_file:
        operation = fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB)
        try:
            fcntl.flock(lock_file.fileno(), operation)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


@dataclass(frozen=True)
class ExplicacionItem:
    tipo: str
    entidad_id: int
    titulo: str
    contexto: str
    fecha: str
    numero_punto: int | None = None
    respaldo_directo: bool = False

    @property
    def hash(self) -> str:
        return hash_titulo(self.titulo)


def listar_titulos_unicos(
    incluir: Sequence[str] = ("normas", "votaciones"),
) -> list[ExplicacionItem]:
    """Return unique, recent-first explanation inputs from the local database."""
    selected = set(incluir)
    invalid = selected - {"normas", "votaciones"}
    if invalid:
        raise ValueError(f"Tipos de elemento no válidos: {', '.join(sorted(invalid))}.")
    candidates: list[ExplicacionItem] = []
    with database._connection() as connection:
        if "normas" in selected:
            for row in connection.execute(
                "SELECT id,titulo,categoria,estado,fecha FROM leyes "
                "WHERE es_demo=0 AND titulo IS NOT NULL AND TRIM(titulo)!=''"
            ):
                title = normalizar_titulo(str(row["titulo"]))
                candidates.append(
                    ExplicacionItem(
                        "norma",
                        int(row["id"]),
                        title,
                        contexto_norma(
                            {"categoria": row["categoria"], "estado": row["estado"]}
                        ),
                        str(row["fecha"] or ""),
                    )
                )
        if "votaciones" in selected:
            for row in connection.execute(
                "SELECT id,titulo,titulo_iniciativa,tipo_votacion,fecha,sesion,"
                "numero_votacion FROM votaciones "
                "WHERE es_demo=0 AND titulo IS NOT NULL AND TRIM(titulo)!=''"
            ):
                vote = dict(row)
                title = titulo_para_votacion(vote)
                if title:
                    candidates.append(
                        ExplicacionItem(
                            "votacion",
                            int(row["id"]),
                            normalizar_titulo(title),
                            contexto_votacion(vote),
                            str(row["fecha"] or ""),
                            _point_number(str(row["titulo"])),
                        )
                    )
                elif es_votacion_por_punto(str(row["titulo"])):
                    candidates.append(
                        ExplicacionItem(
                            "votacion",
                            int(row["id"]),
                            normalizar_titulo(str(row["titulo"])),
                            contexto_votacion(vote),
                            str(row["fecha"] or ""),
                            _point_number(str(row["titulo"])),
                            respaldo_directo=True,
                        )
                    )

    candidates.sort(key=lambda item: (item.fecha, item.tipo, item.entidad_id), reverse=True)
    unique: dict[str, ExplicacionItem] = {}
    for item in candidates:
        unique.setdefault(item.hash, item)
    return list(unique.values())


def _point_number(title: str) -> int | None:
    import re

    match = re.search(r"(?:^| · )Punto\s+(\d+)\b", title, re.IGNORECASE)
    return int(match.group(1)) if match else None


def item_para_votacion(vote: Mapping[str, Any]) -> ExplicacionItem:
    title = titulo_para_votacion(vote)
    point = _point_number(str(vote.get("titulo") or ""))
    direct_fallback = title is None
    return ExplicacionItem(
        "votacion",
        int(vote["id"]),
        normalizar_titulo(title or str(vote.get("titulo") or "")),
        contexto_votacion(vote),
        str(vote.get("fecha") or ""),
        point,
        respaldo_directo=direct_fallback,
    )


def _item_for_request(request: Mapping[str, Any]) -> ExplicacionItem | None:
    origin = str(request.get("origen") or "")
    match = __import__("re").fullmatch(r"([lv]):([1-9]\d*)", origin)
    if match is None:
        return None
    entity_id = int(match.group(2))
    if match.group(1) == "l":
        law = database.obtener_norma_por_id(entity_id)
        if law is None:
            return None
        return ExplicacionItem(
            "norma",
            entity_id,
            normalizar_titulo(str(law.get("titulo") or "")),
            contexto_norma(law),
            str(law.get("fecha") or ""),
        )
    vote = database.obtener_votacion_por_id(entity_id)
    return item_para_votacion(vote) if vote is not None else None


def _has_current_record(item: ExplicacionItem, model: str, glossary_version: str) -> bool:
    record = database.obtener_explicacion_titulo(
        item.hash,
        model,
        PROMPT_VERSION,
        glossary_version,
    )
    return bool(record and record.get("estado") in {"ok", "rechazado"})


def _is_transient_generation_error(result: ResultadoExplicacion) -> bool:
    reason = str(result.motivo or "").casefold()
    return any(
        marker in reason
        for marker in (
            "no disponible",
            "agotó el tiempo",
            "timeout",
            "tiempo de ollama",
        )
    )


def _generate(
    item: ExplicacionItem,
    client: OllamaTituloClient,
    glossary_version: str,
    glossary: Sequence[Any],
) -> ResultadoExplicacion:
    if item.respaldo_directo:
        return generar_explicacion_votacion(
            {
                "id": item.entidad_id,
                "titulo": item.titulo,
                "sesion": 130,
                "numero_votacion": item.numero_punto,
                "tipo_votacion": item.contexto,
            },
            model_client=client,
            glosario_version=glossary_version,
            glosario=glossary,
        )
    if item.tipo == "votacion":
        return generar_explicacion(
            item.titulo,
            item.contexto,
            model_client=client,
            glosario_version=glossary_version,
            glosario=glossary,
            numero_punto=item.numero_punto,
            votacion=True,
        )
    return generar_explicacion(
        item.titulo,
        item.contexto,
        model_client=client,
        glosario_version=glossary_version,
        glosario=glossary,
    )


def _prewarm_if_available(client: OllamaTituloClient) -> bool:
    with generation_lock(blocking=False) as acquired:
        if not acquired:
            return False
        client.prewarm()
        return True


class ExplicacionWorker:
    """Single-concurrency async worker; model calls run off the event loop."""

    def __init__(
        self,
        client: OllamaTituloClient | None = None,
        *,
        db_module: Any = database,
        queue_max: int | None = None,
        startup_limit: int | None = None,
        backoff_initial: float = 30,
        backoff_max: float = 900,
        sleep: Any = asyncio.sleep,
        request_notifier: Any = None,
    ) -> None:
        self.client = client or OllamaTituloClient()
        self.db = db_module
        self.queue: asyncio.PriorityQueue[tuple[int, int, ExplicacionItem]] = (
            asyncio.PriorityQueue(maxsize=queue_max or config.EXPLICACION_COLA_MAX)
        )
        self.startup_limit = startup_limit or config.EXPLICACION_LOTE_ARRANQUE
        self.backoff_initial = backoff_initial
        self.backoff_max = backoff_max
        self.sleep = sleep
        self.request_notifier = request_notifier
        self._counter = 0
        self._queued: set[str] = set()
        self._task: asyncio.Task[None] | None = None
        self.glossary_version, self.glossary = cargar_glosario()

    def start(self) -> asyncio.Task[None]:
        if self._task is not None and not self._task.done():
            return self._task
        self._task = asyncio.create_task(self.run(), name="explicacion-titulos-worker")
        return self._task

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def enqueue(
        self,
        item: ExplicacionItem,
        *,
        newest: bool = False,
        requested: bool = False,
    ) -> bool:
        if item.respaldo_directo:
            return False
        key = item.hash
        if key in self._queued:
            if requested:
                for index, (priority, _, queued_item) in enumerate(
                    self.queue._queue
                ):
                    if queued_item.hash == key and priority != REQUEST_PRIORITY:
                        self.queue._queue.pop(index)
                        self.queue.task_done()
                        heapq.heapify(self.queue._queue)
                        self._counter += 1
                        self.queue.put_nowait(
                            (REQUEST_PRIORITY, self._counter, queued_item)
                        )
                        break
            return False
        if not requested:
            try:
                if await asyncio.to_thread(
                    _has_current_record,
                    item,
                    self.client.model,
                    self.glossary_version,
                ):
                    return False
            except sqlite3.Error:
                LOGGER.exception("No se pudo consultar la caché antes de encolar %s", key)
                return False
        timestamp = int(time.time())
        try:
            timestamp = int(time.mktime(time.strptime(item.fecha[:10], "%Y-%m-%d")))
        except (ValueError, OverflowError):
            pass
        priority = REQUEST_PRIORITY if requested else -timestamp
        self._counter += 1
        try:
            self.queue.put_nowait((priority, self._counter, item))
        except asyncio.QueueFull:
            LOGGER.warning("Cola de explicaciones llena; se omite título %s", key)
            return False
        self._queued.add(key)
        return True

    async def enqueue_recent(self, limit: int | None = None) -> int:
        items = await asyncio.to_thread(listar_titulos_unicos)
        enqueued = 0
        maximum = self.startup_limit if limit is None else limit
        for item in items:
            if enqueued >= maximum:
                break
            if await self.enqueue(item, newest=True):
                enqueued += 1
        return enqueued

    async def enqueue_after_update(self) -> int:
        return await self.enqueue_recent(limit=config.EXPLICACION_COLA_MAX)

    def pending_queue_counts(self) -> tuple[int, int]:
        requested = sum(1 for entry in self.queue._queue if entry[0] == REQUEST_PRIORITY)
        return len(self.queue._queue) - requested, requested

    async def _recover_pending_requests(self) -> None:
        await asyncio.to_thread(database.restablecer_solicitudes_explicacion)
        requests = await asyncio.to_thread(database.listar_solicitudes_explicacion)
        queued_hashes: set[str] = set()
        for request in requests:
            title_hash = str(request["texto_hash"])
            if title_hash in queued_hashes:
                continue
            item = await asyncio.to_thread(_item_for_request, request)
            if item is None or item.respaldo_directo or item.hash != title_hash:
                await asyncio.to_thread(
                    database.borrar_solicitud_explicacion, int(request["id"])
                )
                continue
            queued_hashes.add(title_hash)
            await self.enqueue(item, newest=True, requested=True)

    async def _process_expired_requests(self) -> None:
        cutoff = (
            datetime.now(timezone.utc)
            - timedelta(hours=config.EXPLICACION_SOLICITUD_CADUCIDAD_HORAS)
        ).isoformat(timespec="seconds")
        expired = await asyncio.to_thread(
            database.listar_solicitudes_explicacion_caducadas,
            cutoff,
        )
        for request in expired:
            if self.request_notifier is None:
                continue
            try:
                delivered = await self.request_notifier(request, "caducada")
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                LOGGER.exception(
                    "No se pudo notificar la caducidad de la solicitud %s",
                    request["id"],
                )
                delivered = False
            if delivered:
                await asyncio.to_thread(
                    database.borrar_solicitud_explicacion,
                    int(request["id"]),
                )

    async def _notify_requests(self, item: ExplicacionItem, state: str) -> None:
        if self.request_notifier is None:
            return
        requests = await asyncio.to_thread(
            database.listar_solicitudes_explicacion,
            item.hash,
        )
        for request in requests:
            try:
                delivered = await self.request_notifier(request, state)
            except (OSError, sqlite3.Error, ValueError, RuntimeError):
                LOGGER.exception(
                    "No se pudo notificar la solicitud %s",
                    request["id"],
                )
                delivered = False
            if delivered:
                await asyncio.to_thread(
                    database.borrar_solicitud_explicacion,
                    int(request["id"]),
                )
            else:
                await asyncio.to_thread(
                    database.actualizar_estado_solicitud_explicacion,
                    int(request["id"]),
                    "pendiente",
                )

    async def run(self) -> None:
        try:
            prewarmed = await asyncio.to_thread(_prewarm_if_available, self.client)
            if not prewarmed:
                LOGGER.info("Precalentamiento omitido: un lote ya usa Ollama")
        except ExplicacionError:
            LOGGER.exception("No se pudo precalentar Ollama; el worker seguirá con reintentos")
        await self._process_expired_requests()
        await self._recover_pending_requests()
        await self.enqueue_recent()
        backoff = self.backoff_initial
        while True:
            await self._process_expired_requests()
            try:
                priority, sequence, item = await asyncio.wait_for(
                    self.queue.get(), timeout=60
                )
            except TimeoutError:
                await self._recover_pending_requests()
                continue
            try:
                await asyncio.to_thread(
                    database.actualizar_solicitudes_hash_explicacion,
                    item.hash,
                    "procesando",
                )
                with generation_lock(blocking=False) as acquired:
                    if not acquired:
                        LOGGER.info("Generación ocupada por un lote; worker en pausa")
                        await asyncio.to_thread(
                            database.actualizar_solicitudes_hash_explicacion,
                            item.hash,
                            "pendiente",
                        )
                        await self.sleep(backoff)
                        await self._requeue(priority, sequence, item)
                        continue
                    result = await asyncio.to_thread(
                        _generate,
                        item,
                        self.client,
                        self.glossary_version,
                        self.glossary,
                    )
                if result.estado == "error":
                    if _is_transient_generation_error(result):
                        await asyncio.to_thread(
                            database.actualizar_solicitudes_hash_explicacion,
                            item.hash,
                            "pendiente",
                        )
                        LOGGER.warning(
                            "Ollama no disponible para %s; reintento en %.0f s",
                            item.hash,
                            backoff,
                        )
                        await self.sleep(backoff)
                        backoff = min(backoff * 2, self.backoff_max)
                        await self._requeue(priority, sequence, item)
                    else:
                        await self._notify_requests(item, "error")
                        LOGGER.warning(
                            "Error definitivo de explicación para %s: %s",
                            item.hash,
                            result.motivo,
                        )
                        backoff = self.backoff_initial
                        self._queued.discard(item.hash)
                else:
                    await self._notify_requests(item, result.estado)
                    LOGGER.info(
                        "Explicación %s para %s (%.2f s)",
                        result.estado,
                        item.hash,
                        result.duracion_s,
                    )
                    backoff = self.backoff_initial
                    self._queued.discard(item.hash)
            except asyncio.CancelledError:
                self._queued.discard(item.hash)
                raise
            except (OSError, sqlite3.Error, ValueError):
                LOGGER.exception("Error del worker al generar título %s", item.hash)
                await self.sleep(backoff)
                backoff = min(backoff * 2, self.backoff_max)
                await self._requeue(priority, sequence, item)
            finally:
                self.queue.task_done()

    async def _requeue(
        self,
        priority: int,
        sequence: int,
        item: ExplicacionItem,
    ) -> None:
        await self.sleep(0)
        try:
            self.queue.put_nowait((priority, sequence, item))
        except asyncio.QueueFull:
            self._queued.discard(item.hash)
            LOGGER.error("No se pudo reencolar el título %s", item.hash)
