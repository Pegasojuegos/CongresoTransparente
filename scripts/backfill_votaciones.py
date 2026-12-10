"""Backfill official Congreso votes and validated nominal details without alerts."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database
import scraper
import acceso_congreso

LOGGER = logging.getLogger("backfill_votaciones")
running = True


def stop_handler(_signum: int, _frame: object) -> None:
    global running
    running = False
    LOGGER.info("Ctrl+C recibido; se detendrá tras el registro en curso")


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Fecha no válida: {value!r}; usa AAAA-MM-DD."
        ) from exc


def _validation_context(record: dict[str, object]) -> dict[str, object]:
    return {
        "si": record.get("si"),
        "no": record.get("no"),
        "abstenciones": record.get("abstenciones"),
        "no_votan": record.get("no_votan"),
        "presentes": record.get("presentes"),
        "sesion": record.get("sesion"),
        "numero_votacion": record.get("numero_votacion"),
        "fecha": record.get("fecha"),
    }


def main() -> None:
    global running
    parser = argparse.ArgumentParser(description="Carga histórica oficial de votaciones")
    parser.add_argument("--desde", type=parse_date)
    parser.add_argument("--hasta", type=parse_date)
    parser.add_argument("--legislatura", default="XV")
    parser.add_argument("--max-detalles", type=int, default=30)
    parser.add_argument("--solo-leyes", action="store_true")
    parser.add_argument("--presupuesto", type=int, help="Máximo de navegaciones del ciclo")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.max_detalles < 0:
        parser.error("--max-detalles no puede ser negativo.")
    if not args.legislatura.strip():
        parser.error("--legislatura no puede estar vacía.")
    if args.presupuesto is not None:
        if args.presupuesto < 0:
            parser.error("--presupuesto no puede ser negativo.")
        acceso_congreso._GESTOR._presupuesto_ciclo = args.presupuesto
    signal.signal(signal.SIGINT, stop_handler)
    database.init_db()

    hasta = args.hasta or date.today()
    coverage = database.obtener_cobertura()
    default_start = (
        date.fromisoformat(str(coverage["ultima_fecha"]))
        if coverage["ultima_fecha"]
        else hasta - timedelta(days=90)
    )
    desde = args.desde or default_start
    if desde > hasta:
        parser.error("--desde debe ser anterior o igual a --hasta.")

    current = desde
    days_with_votes = 0
    saved_votes = 0
    details_attempted = 0
    details_ok = 0
    details_absent = 0
    details_errors = 0
    running = True

    while current <= hasta and running:
        estado = acceso_congreso.estado_acceso()
        if estado.get("acceso_bloqueado"):
            LOGGER.info("Acceso bloqueado; el backfill se aplaza hasta intervención manual")
            break
        if acceso_congreso._GESTOR._gastas_ciclo >= acceso_congreso._GESTOR._presupuesto_ciclo:
            LOGGER.info("Presupuesto agotado; reanudar el siguiente periodo permitido")
            break
        LOGGER.info("Consultando %s (%s–%s)", current.isoformat(), desde, hasta)
        try:
            records = scraper.obtener_votaciones_fecha(
                current.isoformat(),
                args.legislatura,
            )
        except (OSError, ValueError) as exc:
            LOGGER.exception("No se pudo procesar %s: %s", current.isoformat(), exc)
            current += timedelta(days=1)
            continue

        valid_records = [
            record
            for record in records
            if record.get("fecha") == current.isoformat()
        ]
        if len(valid_records) != len(records):
            LOGGER.warning(
                "Se descartaron %s registros cuya fecha no coincide con %s",
                len(records) - len(valid_records),
                current.isoformat(),
            )
        if valid_records:
            days_with_votes += 1

        for record in valid_records:
            if not running:
                break
            if args.solo_leyes and not database.existe_ley(
                str(record.get("expediente", ""))
            ):
                continue
            database.guardar_votacion(record)
            vote = database.obtener_votacion(
                str(record["legislatura"]),
                int(record["sesion"]),
                int(record["numero_votacion"]),
            )
            if vote is None:
                LOGGER.error(
                    "No se pudo recuperar el registro guardado: %s/%s/%s",
                    record["legislatura"],
                    record["sesion"],
                    record["numero_votacion"],
                )
                continue
            saved_votes += 1
            if vote["detalle_estado"] == "ok" or details_attempted >= args.max_detalles:
                continue
            if (
                vote["detalle_estado"] == "error_red"
                and int(vote["detalle_intentos"]) >= database.DETALLE_MAX_INTENTOS_RED
            ):
                continue

            details_attempted += 1
            detalle, estado = scraper.obtener_detalle_votacion(
                vote.get("detalle_pdf_url") or vote.get("pdf_url"),
                vote.get("json_url"),
                vote.get("xml_url"),
            )
            if detalle:
                reason = scraper.validar_detalle_con_html(
                    detalle,
                    _validation_context(record),
                )
                if reason:
                    database.eliminar_detalle_votacion(int(vote["id"]))
                    database.actualizar_estado_detalle(
                        int(vote["id"]),
                        "error_validacion",
                        reason,
                    )
                    details_errors += 1
                    LOGGER.error(
                        "Detalle rechazado para %s/%s/%s: %s",
                        vote["legislatura"],
                        vote["sesion"],
                        vote["numero_votacion"],
                        reason,
                    )
                    continue
                try:
                    database.guardar_detalle_votacion(int(vote["id"]), detalle)
                except ValueError as exc:
                    database.eliminar_detalle_votacion(int(vote["id"]))
                    database.actualizar_estado_detalle(
                        int(vote["id"]),
                        "error_validacion",
                        str(exc),
                    )
                    details_errors += 1
                    LOGGER.error(
                        "Detalle rechazado al persistir %s/%s/%s: %s",
                        vote["legislatura"],
                        vote["sesion"],
                        vote["numero_votacion"],
                        exc,
                    )
                else:
                    details_ok += 1
            else:
                database.actualizar_estado_detalle(
                    int(vote["id"]),
                    estado,
                    f"No se pudo obtener el detalle nominal: {estado}",
                )
                if estado == "sin_detalle":
                    details_absent += 1
                else:
                    details_errors += 1

        LOGGER.info(
            "%s: %s votaciones, %s detalles validados, %s sin detalle, %s errores",
            current.isoformat(),
            len(valid_records),
            details_ok,
            details_absent,
            details_errors,
        )
        current += timedelta(days=1)

    LOGGER.info(
        "Backfill terminado: días con votaciones=%s, votaciones guardadas=%s, "
        "detalles nominales=%s, sin detalle=%s, errores=%s (intentos de detalle=%s)",
        days_with_votes,
        saved_votes,
        details_ok,
        details_absent,
        details_errors,
        details_attempted,
    )


if __name__ == "__main__":
    main()
