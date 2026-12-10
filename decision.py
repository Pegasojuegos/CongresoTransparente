"""Decision layer: identify new records and compose neutral notifications."""

from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime, timedelta
import html
from typing import Any

from categorias import tipo_votacion
from presentacion import formatear_fecha


def detectar_novedades(
    registros_nuevos: Iterable[Mapping[str, Any]],
    existe_fn: Callable[[str], bool],
) -> list[dict[str, Any]]:
    """Return records whose source identifier is not present in the database."""
    novedades: list[dict[str, Any]] = []
    for record in registros_nuevos:
        expediente = record.get("expediente")
        if not isinstance(expediente, str) or not expediente:
            continue
        if not existe_fn(expediente):
            novedades.append(dict(record))
    return novedades


def construir_aviso(novedad: Mapping[str, Any]) -> str:
    """Build a factual notification without interpreting political meaning."""
    titulo = str(novedad.get("titulo") or "Registro sin título")
    fecha = str(novedad.get("fecha") or "fecha no disponible")
    tipo = "votación" if "si" in novedad and "no" in novedad else "iniciativa legislativa"
    resultado = novedad.get("resultado")
    if tipo == "votación":
        resumen = (
            f"Nueva votación del Pleno: {titulo}\n"
            f"Fecha: {fecha}. Resultado registrado: {resultado or 'no disponible'} "
            f"(Sí: {novedad.get('si', 0)}, No: {novedad.get('no', 0)}, "
            f"Abstenciones: {novedad.get('abstenciones', 0)})."
        )
    else:
        resumen = f"Nueva iniciativa legislativa registrada: {titulo}\nFecha: {fecha}."
    fuente = novedad.get("fuente_url") or novedad.get("detalle_url")
    if fuente:
        resumen += f"\nFuente oficial: {fuente}"
    if novedad.get("boe_url"):
        resumen += f"\nPublicación BOE: {novedad['boe_url']}"
    if novedad.get("es_demo"):
        resumen = f"DATOS DE DEMOSTRACIÓN, no son reales\n{resumen}"
    return resumen


def votacion_en_ventana_reciente(
    votacion: Mapping[str, Any],
    dias: int,
    hoy: date | None = None,
) -> bool:
    if dias <= 0:
        return False
    value = votacion.get("fecha")
    if isinstance(value, datetime):
        fecha = value.date()
    elif isinstance(value, date):
        fecha = value
    elif isinstance(value, str):
        try:
            fecha = date.fromisoformat(value.strip()[:10])
        except ValueError:
            return False
    else:
        return False
    current_day = hoy or date.today()
    return current_day - timedelta(days=dias - 1) <= fecha <= current_day


def crear_evento_votacion(
    votacion: Mapping[str, Any],
    norma: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    vote_id = votacion.get("id")
    if not isinstance(vote_id, int) or isinstance(vote_id, bool):
        return None
    return {
        "tipo": "nueva_votacion",
        "evento_clave": f"votacion:{vote_id}",
        "votacion": dict(votacion),
        "norma": dict(norma) if norma else None,
    }


def crear_evento_boe(norma: Mapping[str, Any]) -> dict[str, Any] | None:
    norma_id = norma.get("id")
    if (
        not isinstance(norma_id, int)
        or isinstance(norma_id, bool)
        or not norma.get("boe_detectado_en")
    ):
        return None
    return {
        "tipo": "publicada_en_boe",
        "evento_clave": f"boe:{norma_id}",
        "norma": dict(norma),
    }


def _safe(value: Any, fallback: str, limit: int = 120) -> str:
    if value is None:
        text = fallback
    else:
        text = str(value).strip()
        if not text or text.casefold() == "none":
            text = fallback
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return html.escape(text)


def construir_aviso_votacion(
    evento: Mapping[str, Any],
    siguiendo: bool,
) -> str:
    votacion = evento.get("votacion")
    norma = evento.get("norma")
    votacion = votacion if isinstance(votacion, Mapping) else {}
    norma = norma if isinstance(norma, Mapping) else {}
    reference = votacion.get("referencia") or norma.get("referencia")
    title = votacion.get("titulo")
    kind = votacion.get("tipo_votacion") or tipo_votacion(
        title if isinstance(title, str) else None
    )
    date_text = formatear_fecha(votacion.get("fecha")) or "fecha no disponible"
    session = votacion.get("sesion")
    session_text = str(session) if session is not None else "no disponible"
    result = votacion.get("resultado")
    result_text = str(result).strip() if result is not None else ""
    if not result_text or result_text.casefold() == "none":
        result_text = "no disponible"
    return (
        f"<b>{'Novedad en una norma que sigues' if siguiendo else 'Nueva votación'}</b>\n"
        f"{_safe(reference, 'Votación sin norma enlazada')} · "
        f"{_safe(kind, 'Votación')}: {_safe(result_text, 'no disponible')}\n"
        f"Sí {_safe(votacion.get('si'), '0', 24)} · "
        f"No {_safe(votacion.get('no'), '0', 24)} · "
        f"Abstención {_safe(votacion.get('abstenciones'), '0', 24)}\n"
        f"{html.escape(date_text)} · Sesión {html.escape(session_text)}"
    )


def construir_aviso_boe(evento: Mapping[str, Any]) -> str:
    norma = evento.get("norma")
    norma = norma if isinstance(norma, Mapping) else {}
    detected = norma.get("boe_detectado_en")
    if isinstance(detected, str):
        detected = detected[:10]
    date_text = (
        formatear_fecha(norma.get("boe_fecha"))
        or formatear_fecha(detected)
        or "fecha no disponible"
    )
    return (
        "<b>Norma publicada en el BOE</b>\n"
        f"{_safe(norma.get('referencia'), 'Norma')} · {html.escape(date_text)}"
    )
