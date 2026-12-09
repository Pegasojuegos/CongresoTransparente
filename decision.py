"""Decision layer: identify new records and compose neutral notifications."""

from collections.abc import Callable, Iterable, Mapping
from typing import Any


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
        resumen = f"⚠️ DATOS DE DEMOSTRACIÓN, no son reales\n{resumen}"
    return resumen
