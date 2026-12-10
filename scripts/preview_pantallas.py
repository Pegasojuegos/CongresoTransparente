"""Print presentation screens using only records already saved in the database."""

from __future__ import annotations

import logging
from pathlib import Path
import sys

from telegram import InlineKeyboardMarkup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
import database
import presentacion
import teclados

LOGGER = logging.getLogger("preview_pantallas")


def _show(
    label: str,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> None:
    print(f"\n===== {label} =====\n{text}")
    if keyboard is not None:
        labels = [
            " | ".join(button.text for button in row)
            for row in keyboard.inline_keyboard
        ]
        print("Botones: " + " / ".join(labels))


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    db_path = Path(config.DB_PATH)
    if not db_path.is_file():
        LOGGER.error("Base de datos no encontrada: %s", db_path)
        return 1

    updated = database.get_meta("ultima_actualizacion")
    coverage = database.obtener_cobertura()
    laws = database.obtener_normas_categoria("all", 11)
    _show("Inicio", presentacion.pantalla_inicio(updated), teclados.inicio())
    _show(
        "Menú de leyes y decretos",
        presentacion.menu_normas(updated),
        teclados.menu_normas(),
    )
    for category in ("all", "ley", "dec"):
        filtered = database.obtener_normas_categoria(category, 11)
        _show(
            f"Normas · filtro {category}",
            presentacion.lista_normas(filtered, actualizado=updated, categoria=category),
            teclados.lista_normas(filtered, categoria=category),
        )
    _show(
        "Menú de votaciones",
        presentacion.menu_votaciones(updated),
        teclados.menu_votaciones(),
    )
    votes = database.obtener_ultimas_votaciones(11)
    _show(
        "Lista de votaciones recientes",
        presentacion.lista_votaciones(votes, actualizado=updated, cobertura=coverage),
        teclados.lista_votaciones(votes),
    )

    if laws:
        law = laws[0]
        related_votes = database.votaciones_de_norma(int(law["id"]))
        _show(
            "Ficha de norma",
            presentacion.ficha_norma(law, related_votes, updated),
            teclados.ficha_norma(law),
        )
        if related_votes:
            _show(
                "Votaciones enlazadas a la norma",
                presentacion.lista_votaciones(
                    related_votes, actualizado=updated, cobertura=coverage
                ),
                teclados.lista_votaciones(
                    related_votes,
                    volver="law_item",
                    volver_args=(law["id"],),
                ),
            )
        else:
            _show(
                "Norma sin votaciones enlazadas",
                presentacion.pantalla_mensaje(
                    "Sin votaciones", "Esta norma no tiene votaciones enlazadas."
                ),
                teclados.navegacion("law_item", law["id"]),
            )
    if votes:
        _show(
            "Ficha de votación reciente",
            presentacion.ficha_votacion(votes[0], updated, coverage),
            teclados.ficha_votacion(votes[0]),
        )

    detailed_vote = next(
        (vote for vote in votes if vote.get("detalle_estado") == "ok"),
        None,
    )
    if detailed_vote is None:
        detailed_vote = next(
            (
                vote for vote in database.obtener_ultimas_votaciones(50)
                if vote.get("detalle_estado") == "ok"
            ),
            None,
        )
    if detailed_vote:
        groups = database.obtener_grupos_votacion(int(detailed_vote["id"]))
        _show(
            "Vista por grupos",
            presentacion.vista_grupos(detailed_vote, groups, updated, coverage),
            teclados.grupos(int(detailed_vote["id"]), groups),
        )
        if groups:
            group = groups[0]
            rows = {
                sense: database.obtener_diputados_votacion(
                    int(detailed_vote["id"]), str(group["grupo"]), sense
                )
                for sense in ("si", "no", "abstencion", "no_vota")
            }
            _show(
                "Pantalla de grupo",
                presentacion.pantalla_grupo(
                    detailed_vote, group, rows, actualizado=updated, cobertura=coverage
                ),
                teclados.diputados_grupo(
                    int(detailed_vote["id"]),
                    0,
                    [
                        sense_code for sense, sense_code in (
                            ("si", "s"), ("no", "n"),
                            ("abstencion", "a"), ("no_vota", "x"),
                        )
                        if rows[sense]
                    ],
                ),
            )
            sample = next(
                (row for group_rows in rows.values() for row in group_rows),
                None,
            )
            if sample and sample.get("diputado_id") is not None:
                deputy = database.obtener_diputado_por_id(int(sample["diputado_id"]))
                if deputy:
                    deputy_votes = database.obtener_votos_diputado(int(deputy["id"]), 10)
                    _show(
                        "Ficha de diputado",
                        presentacion.ficha_diputado(deputy, deputy_votes, updated),
                        teclados.ficha_diputado(
                            int(deputy["id"]), len(deputy_votes), 0, "t",
                            votaciones=deputy_votes,
                        ),
                    )
                    if deputy_votes:
                        vote = deputy_votes[0]
                        row = database.voto_de_diputado_en_votacion(
                            int(deputy["id"]), int(vote["id"])
                        )
                        context = {
                            "diputado": deputy,
                            "sentido": row["sentido"] if row else None,
                            "sense_code": "t",
                            "page": 0,
                            "telematico": row.get("telematico") if row else False,
                            "telematico_origen": row.get("telematico_origen") if row else None,
                        }
                        _show(
                            "Ficha de votación en contexto de diputado",
                            presentacion.ficha_votacion(
                                vote, updated, coverage, contexto=context
                            ),
                            teclados.ficha_votacion(vote, contexto=context),
                        )

    months = database.obtener_meses_calendario()
    _show(
        "Meses con votaciones guardadas",
        presentacion.meses_calendario(months, actualizado=updated),
        teclados.meses_calendario(months),
    )
    if months:
        month = str(months[0]["mes"]).replace("-", "")
        days = database.obtener_calendario(month)
        _show(
            "Calendario con días de datos",
            presentacion.calendario(month, days, updated),
            teclados.calendario(month, days),
        )
        if days:
            date_value = str(days[0]["fecha"])
            day_votes = database.obtener_votaciones_por_fecha(date_value, 30)
            _show(
                "Votaciones de un día",
                presentacion.lista_votaciones(
                    day_votes, actualizado=updated, cobertura=coverage
                ),
                teclados.lista_votaciones(
                    day_votes,
                    fecha=date_value,
                    volver="date_months",
                    volver_args=(0,),
                ),
            )
    _show(
        "Cómo funciona · resumen",
        presentacion.pantalla_ayuda(updated),
        teclados.detalle("home", "help_detail"),
    )
    _show(
        "Cómo funciona · detalle",
        presentacion.pantalla_como_funciona(updated),
        teclados.navegacion("help"),
    )
    _show(
        "Fuentes · resumen",
        presentacion.pantalla_fuentes_resumen(updated),
        teclados.detalle("home", "sources_detail"),
    )
    _show(
        "Fuentes · detalle",
        presentacion.pantalla_fuentes(updated),
        teclados.navegacion("sources"),
    )
    _show(
        "Estado vacío",
        presentacion.estado_vacio("Todavía no hay votaciones para ese día"),
        teclados.lista_votaciones([], volver="date_months", volver_args=(0,)),
    )
    _show("Error amable", presentacion.error_amable(), teclados.inicio_error())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
