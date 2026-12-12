"""Inline keyboard builders for presentation screens."""

from __future__ import annotations

from typing import Any, Mapping, Sequence
from urllib.parse import urlparse
import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import callbacks
import config

_MONTHS = (
    "ene", "feb", "mar", "abr", "may", "jun",
    "jul", "ago", "sep", "oct", "nov", "dic",
)


def _button(label: str, action: str, *args: object) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        label,
        callback_data=callbacks.codificar_callback(action, *args),
    )


def _navigation(back_action: str = "home", *back_args: object) -> list[InlineKeyboardButton]:
    return [
        _button("◀ Volver", back_action, *back_args),
        _button("🏠 Inicio", "home"),
    ]


def _url_button(url: Any, label: str) -> InlineKeyboardButton | None:
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return InlineKeyboardButton(label, url=url)


def inicio() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("📜 Leyes y decretos", "law_menu"), _button("🗳️ Votaciones", "vote_menu")],
            [
                _button("🔎 Buscar", "search"),
                _button("🙋 Diputados", "deputy_search"),
                _button("🔔 Avisos", "alerts"),
            ],
            [_button("ℹ️ Cómo funciona", "help"), _button("📚 Fuentes", "sources")],
        ]
    )


def menu_normas() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                _button("Todas", "law_list", "all", 0),
                _button("Leyes", "law_list", "ley", 0),
                _button("Decretos-ley", "law_list", "dec", 0),
            ],
            _navigation(),
        ]
    )


def menu_votaciones() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("Recientes", "vote_list", 0), _button("📅 Por fecha", "date_months", 0)],
            _navigation(),
        ]
    )


def lista_normas(
    normas: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    categoria: str = "all",
) -> InlineKeyboardMarkup:
    rows = [
        [_button(str(index), "law_item", law["id"])]
        for index, law in enumerate(normas[pagina * 5:(pagina + 1) * 5], start=1)
        if law.get("id") is not None
    ]
    rows.append(
        [
            _button("Todas", "law_list", "all", 0),
            _button("Leyes", "law_list", "ley", 0),
            _button("Decretos-ley", "law_list", "dec", 0),
        ]
    )
    page_buttons = []
    if pagina > 0:
        page_buttons.append(_button("◀ Anterior", "law_list", categoria, pagina - 1))
    if len(normas) > (pagina + 1) * 5:
        page_buttons.append(_button("Siguiente ▶", "law_list", categoria, pagina + 1))
    if page_buttons:
        rows.append(page_buttons)
    rows.append(_navigation("law_menu"))
    return InlineKeyboardMarkup(rows)


def ficha_norma(
    norma: Mapping[str, Any],
    siguiendo: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if norma.get("id") is not None:
        rows.append(
            [
                _button(
                    "🔕 Dejar de seguir" if siguiendo else "🔔 Seguir",
                    "follow_remove" if siguiendo else "follow_add",
                    norma["id"],
                )
            ]
        )
        rows.append([_button("📄 Título completo", "law_full_title", norma["id"])])
        if config.EXPLICACION_ACTIVO:
            rows.append([_button("ℹ️ En palabras sencillas", "law_explanation", norma["id"])])
        rows.append([_button("🗳️ Votaciones", "law_votes", norma["id"])])
    links = []
    if button := _url_button(norma.get("fuente_url"), "📄 Documento del Congreso"):
        links.append(button)
    if button := _url_button(norma.get("boe_url"), "🔗 BOE"):
        links.append(button)
    if links:
        rows.append(links)
    rows.append(_navigation("law_menu"))
    return InlineKeyboardMarkup(rows)


def avisos(
    suscripcion_activa: bool,
    seguimientos: Sequence[Mapping[str, Any]],
    pagina: int,
    total: int,
    mostrar_lista: bool = True,
) -> InlineKeyboardMarkup:
    rows = [
        [
            _button(
                "Desactivar avisos globales"
                if suscripcion_activa
                else "Activar avisos globales",
                "follow_toggle",
            )
        ]
    ]
    if not mostrar_lista:
        rows.append([_button("Mis seguimientos", "follow_list", 0)])
    else:
        for law in seguimientos:
            law_id = law.get("id")
            if law_id is None:
                continue
            reference = str(law.get("referencia") or law.get("categoria") or "Norma")
            reference = reference.replace("\n", " ").strip()[:40]
            rows.append(
                [
                    _button(f"📄 {reference}", "law_item", law_id),
                    _button("🔕 Dejar de seguir", "follow_remove", law_id),
                ]
            )
    page_buttons = []
    if mostrar_lista and pagina > 0:
        page_buttons.append(_button("◀ Anterior", "follow_list", pagina - 1))
    if mostrar_lista and (pagina + 1) * 5 < total:
        page_buttons.append(_button("Siguiente ▶", "follow_list", pagina + 1))
    if page_buttons:
        rows.append(page_buttons)
    rows.append([_button("🗑 Borrar mis datos", "follow_clear")])
    rows.append(_navigation())
    return InlineKeyboardMarkup(rows)


def confirmar_borrar_datos() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                _button("Confirmar borrado", "follow_clear_confirm"),
                _button("Cancelar", "alerts"),
            ],
            _navigation("alerts"),
        ]
    )


def normas_para_seguir(normas: Sequence[Mapping[str, Any]]) -> InlineKeyboardMarkup:
    rows = []
    for law in normas[:20]:
        if law.get("id") is None:
            continue
        reference = str(law.get("referencia") or "Norma")[:35]
        title = str(law.get("titulo") or "").replace("\n", " ").strip()
        if len(title) > 30:
            title = title[:29].rstrip() + "…"
        label = f"🔔 {reference}" + (f" · {title}" if title else "")
        if len(label) > 60:
            label = label[:59].rstrip() + "…"
        rows.append([_button(label, "follow_add", law["id"])])
    rows.append(_navigation("alerts"))
    return InlineKeyboardMarkup(rows)


def aviso_votacion(
    votacion_id: int,
    norma_id: int | None,
    siguiendo: bool,
    mostrar_explicacion: bool = False,
) -> InlineKeyboardMarkup:
    buttons = [_button("🗳️ Ver votación", "vote_item", votacion_id)]
    if mostrar_explicacion:
        buttons.append(_button("ℹ️ Explicación", "vote_explanation", votacion_id))
    if norma_id is not None:
        buttons.append(
            _button(
                "🔕 Dejar de seguir" if siguiendo else "🔔 Seguir norma",
                "follow_remove" if siguiendo else "follow_add",
                norma_id,
            )
        )
    return InlineKeyboardMarkup([buttons])


def aviso_explicacion(origen: str) -> InlineKeyboardMarkup:
    if origen.startswith("l:") and origen[2:].isdecimal():
        return InlineKeyboardMarkup(
            [[_button("ℹ️ Explicación", "law_explanation", int(origen[2:]))]]
        )
    if origen.startswith("v:") and origen[2:].isdecimal():
        return InlineKeyboardMarkup(
            [[_button("ℹ️ Explicación", "vote_explanation", int(origen[2:]))]]
        )
    raise ValueError("Origen de solicitud de explicación no válido.")


def aviso_boe(norma: Mapping[str, Any]) -> InlineKeyboardMarkup:
    buttons: list[InlineKeyboardButton] = []
    if button := _url_button(norma.get("boe_url"), "🔗 BOE"):
        buttons.append(button)
    if norma.get("id") is not None:
        buttons.append(_button("🔕 Dejar de seguir", "follow_remove", norma["id"]))
    return InlineKeyboardMarkup([buttons] if buttons else [])


def lista_votaciones(
    votaciones: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    fecha: str | None = None,
    volver: str = "vote_menu",
    volver_args: Sequence[object] = (),
    volver_label: str = "◀ Volver",
    contexto_norma_id: int | None = None,
) -> InlineKeyboardMarkup:
    rows = [
        [_button(
            str(index),
            "norma_vote" if contexto_norma_id else "vote_item",
            *( (vote["id"], contexto_norma_id) if contexto_norma_id else (vote["id"],) )
        )]
        for index, vote in enumerate(votaciones[pagina * 5:(pagina + 1) * 5], start=1)
        if vote.get("id") is not None
    ]
    page_buttons = []
    if pagina > 0:
        page_buttons.append(
            _button(
                "◀ Anterior",
                "vote_date",
                fecha.replace("-", ""),
                pagina - 1,
            )
            if fecha
            else _button("◀ Anterior", "vote_list", pagina - 1)
        )
    if len(votaciones) > (pagina + 1) * 5:
        page_buttons.append(
            _button("Siguiente ▶", "vote_date", fecha.replace("-", ""), pagina + 1)
            if fecha
            else _button("Siguiente ▶", "vote_list", pagina + 1)
        )
    if page_buttons:
        rows.append(page_buttons)
    rows.append(
        [
            _button(volver_label, volver, *volver_args),
            _button("🏠 Inicio", "home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def ficha_votacion(
    votacion: Mapping[str, Any],
    contexto: Mapping[str, Any] | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if votacion.get("id") is not None:
        rows.append([_button("📄 Título completo", "vote_full_title", votacion["id"])])
        if config.EXPLICACION_ACTIVO:
            rows.append([_button("ℹ️ Explicación", "vote_explanation", votacion["id"])])
    if votacion.get("detalle_estado") == "ok" and votacion.get("id") is not None:
        rows.append([_button("👥 Por grupos", "vote_groups", votacion["id"])])
    if contexto:
        deputy = contexto.get("diputado")
        if deputy:
            diputado_id = int(deputy.get("id") or 0)
            sense = str(contexto.get("sense_code") or "t")
            page = int(contexto.get("page") or 0)
            rows.append([
                _button("🙋 Ver ficha", "deputy_item", diputado_id),
                _button(
                    "👥 Su grupo en esta votación",
                    "deputy_vote_groups",
                    votacion["id"], diputado_id, sense, page,
                ),
            ])
            if contexto.get("otras_votaciones"):
                rows.append([_button(
                    "🗳️ Otras votaciones de esta norma",
                    "norma_other_votes",
                    votacion["id"], int(contexto["norma_id"]), diputado_id,
                )])
        law_id = contexto.get("law_id")
        if law_id:
            rows.append([
                _button("◀ Volver a la norma", "law_item", int(law_id)),
                _button("🏠 Inicio", "home"),
            ])
        elif deputy:
            apellido = str(deputy.get("nombre") or "diputado").split(",")[0].strip()
            rows.append([
                _button(
                    f"◀ Volver a la lista de {apellido}",
                    "deputy_filter", diputado_id, sense, page,
                ),
                _button("🏠 Inicio", "home"),
            ])
    source_fields = (
        ("detalle_pdf_url", "📄 Detalle de la votación (PDF)"),
        ("pdf_url", "📄 Detalle de la votación (PDF)"),
        ("xml_url", "📄 Datos XML"),
        ("json_url", "📄 Datos JSON"),
        ("diario_url", "📄 Diario de Sesiones"),
        ("zip_url", "📄 Datos de la sesión (ZIP)"),
    )
    seen_urls: set[str] = set()
    for field, label in source_fields:
        url = votacion.get(field)
        if not isinstance(url, str) or url in seen_urls:
            continue
        if field in {"detalle_pdf_url", "pdf_url"} and "/public_oficiales/" in urlparse(url).path.lower():
            label = "📄 Diario de Sesiones"
        elif field == "diario_url":
            label = "📄 Diario de Sesiones"
        if button := _url_button(url, label):
            rows.append([button])
            seen_urls.add(url)
    if not contexto:
        rows.append(_navigation("vote_menu"))
    return InlineKeyboardMarkup(rows)


def explicacion_norma(
    norma: Mapping[str, Any],
    *,
    solicitar: bool = False,
    solicitada: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if button := _url_button(norma.get("boe_url"), "🔗 BOE"):
        rows.append([button])
    if norma.get("id") is not None:
        rows.append([_button("📄 Título completo", "law_full_title", norma["id"])])
        if solicitada:
            rows.append([_button("Explicación solicitada", "explanation_wait")])
        elif solicitar:
            rows.append([_button("Solicitar explicación", "law_request", norma["id"])])
        rows.append([_button("Informar de un error", "explanation_report", "l", norma["id"])])
        rows.append(_navigation("law_item", norma["id"]))
    else:
        rows.append(_navigation("home"))
    return InlineKeyboardMarkup(rows)


def explicacion_votacion(
    votacion: Mapping[str, Any],
    back_action: str = "vote_item",
    *back_args: object,
    solicitar: bool = False,
    solicitada: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if votacion.get("id") is not None:
        rows.append([_button("📄 Título completo", "vote_full_title", votacion["id"])])
        if solicitada:
            rows.append([_button("Explicación solicitada", "explanation_wait")])
        elif solicitar:
            rows.append([_button("Solicitar explicación", "vote_request", votacion["id"])])
        rows.append([_button("Informar de un error", "explanation_report", "v", votacion["id"])])
        rows.append(_navigation(back_action, *(back_args or (votacion["id"],))))
    else:
        rows.append(_navigation("home"))
    return InlineKeyboardMarkup(rows)


def resultados_busqueda(
    normas: Sequence[Mapping[str, Any]],
    votaciones: Sequence[Mapping[str, Any]],
    diputados: Sequence[Mapping[str, Any]],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    categories = (
        (normas, "📜", "law_item", "titulo"),
        (votaciones, "🗳️", "vote_item", "titulo"),
        (diputados, "🙋", "deputy_item", "nombre"),
    )
    for records, icon, action, field in categories:
        for record in records[:5]:
            if record.get("id") is None:
                continue
            label = str(record.get(field) or record.get("referencia") or "No disponible")
            label = label.replace("\n", " ").strip()
            if len(label) > 48:
                label = label[:47].rstrip() + "…"
            rows.append([_button(f"{icon} {label}", action, record["id"])])
    rows.append(_navigation())
    return InlineKeyboardMarkup(rows)


def ficha_diputado(
    diputado_id: int,
    total_votaciones: int,
    pagina: int = 0,
    sentido: str = "t",
    sentidos_disponibles: Sequence[str] = (),
    visibles: int | None = None,
    votaciones: Sequence[Mapping[str, Any]] = (),
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    pages = max(1, (total_votaciones + 4) // 5)
    page_votes = votaciones[pagina * 5:(pagina + 1) * 5]
    if page_votes:
        rows.append([
            _button(str(pagina * 5 + index), "deputy_vote",
                    vote["id"], diputado_id, sentido, pagina)
            for index, vote in enumerate(page_votes, start=1)
            if vote.get("id") is not None
        ])
    filter_labels = (
        ("t", "Todas"), ("s", "Sí"), ("n", "No"),
        ("a", "Abstención"), ("x", "No vota"),
    )
    filter_buttons = [
        _button(label, "deputy_filter", diputado_id, code, 0)
        for code, label in filter_labels
        if code == "t" or code in sentidos_disponibles
    ]
    rows.append(filter_buttons)
    if pages > 1:
        page_buttons = []
        if pagina > 0:
            page_buttons.append(
                _button(
                    "◀ Anterior",
                    "deputy_filter" if sentido != "t" else "deputy_votes",
                    *((diputado_id, sentido, pagina - 1) if sentido != "t"
                      else (diputado_id, pagina - 1)),
                )
            )
        if pagina + 1 < pages:
            page_buttons.append(
                _button(
                    "Siguiente ▶",
                    "deputy_filter" if sentido != "t" else "deputy_votes",
                    *((diputado_id, sentido, pagina + 1) if sentido != "t"
                      else (diputado_id, pagina + 1)),
                )
            )
        rows.append(page_buttons)
    rows.append([
        _button("🔎 Buscar otro", "deputy_search"),
        _button("🏠 Inicio", "home"),
    ])
    return InlineKeyboardMarkup(rows)


def otras_votaciones_norma(
    votaciones: Sequence[Mapping[str, Any]],
    diputado_id: int,
    sense_code: str,
    page: int,
    law_id: int,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for index, vote in enumerate(votaciones, start=1):
        if vote.get("id") is not None:
            rows.append([_button(
                str(index),
                "deputy_vote",
                vote["id"], diputado_id, sense_code, page,
            )])
    rows.append([
        _button("◀ Volver a la norma", "law_item", law_id),
        _button("🏠 Inicio", "home"),
    ])
    return InlineKeyboardMarkup(rows)


def diputados_grupo_contexto(
    votacion_id: int,
    group_index: int,
    origen_diputado_id: int,
    sense_code: str,
    origen_page: int,
    diputados: Sequence[Mapping[str, Any]],
    pagina: int,
    paginas: int,
) -> InlineKeyboardMarkup:
    page_items = diputados[pagina * 8:(pagina + 1) * 8]
    rows: list[list[InlineKeyboardButton]] = []
    for index in range(0, len(page_items), 2):
        pair = []
        for deputy in page_items[index:index + 2]:
            if deputy.get("id") is not None:
                pair.append(_button(
                    str(deputy.get("nombre") or deputy.get("diputado_nombre") or "Diputado"),
                    "group_deputy",
                    deputy["id"], votacion_id, group_index, sense_code, pagina,
                ))
        if pair:
            rows.append(pair)
    page_buttons = []
    if pagina > 0:
        page_buttons.append(_button(
            "◀ Anterior", "group_deputies",
            votacion_id, group_index, origen_diputado_id, sense_code, pagina - 1,
        ))
    if pagina + 1 < paginas:
        page_buttons.append(_button(
            "Siguiente ▶", "group_deputies",
            votacion_id, group_index, origen_diputado_id, sense_code, pagina + 1,
        ))
    if page_buttons:
        rows.append(page_buttons)
    rows.append([
        _button("◀ Volver", "deputy_vote",
                votacion_id, origen_diputado_id, sense_code, origen_page),
        _button("🏠 Inicio", "home"),
    ])
    return InlineKeyboardMarkup(rows)


def ficha_diputado_grupo(
    diputado_id: int,
    votacion_id: int,
    group_index: int,
    sense_code: str,
    pagina: int,
) -> InlineKeyboardMarkup:
    rows = [[
        _button(
            "◀ Volver a la lista del grupo",
            "group_deputies",
            votacion_id, group_index, diputado_id, sense_code, pagina,
        ),
        _button("🏠 Inicio", "home"),
    ]]
    return InlineKeyboardMarkup(rows)


def grupos(
    votacion_id: int,
    grupos_votacion: Sequence[Mapping[str, Any]],
) -> InlineKeyboardMarkup:
    buttons = [
        _button(
            html.unescape(str(group.get("sigla") or group.get("grupo") or "Grupo"))[:20],
            "vote_group",
            votacion_id,
            index,
        )
        for index, group in enumerate(grupos_votacion)
    ]
    rows = [buttons[index:index + 3] for index in range(0, len(buttons), 3)]
    rows.append(_navigation("vote_item", votacion_id))
    return InlineKeyboardMarkup(rows)


def diputados_grupo(
    votacion_id: int,
    group_index: int,
    senses: Sequence[str],
    pagina: int = 0,
    paginas: int = 1,
    volver_a_grupos: bool = False,
) -> InlineKeyboardMarkup:
    sense_labels = {"s": "Sí", "n": "No", "a": "Abstención", "x": "No vota"}
    rows = [
        [_button(f"Ver {sense_labels.get(sense, sense)}", "vote_deputies",
                 votacion_id, group_index, sense, 0)]
        for sense in senses
    ]
    if pagina > 0 or pagina + 1 < paginas:
        page_sense = senses[0] if len(senses) == 1 else "s"
        page_buttons = []
        if pagina > 0:
            page_buttons.append(
                _button("◀ Anterior", "vote_deputies",
                        votacion_id, group_index, page_sense, pagina - 1)
            )
        if pagina + 1 < paginas:
            page_buttons.append(
                _button("Siguiente ▶", "vote_deputies",
                        votacion_id, group_index, page_sense, pagina + 1)
            )
        rows.append(page_buttons)
    rows.append(
        _navigation("vote_groups", votacion_id)
        if volver_a_grupos
        else _navigation("vote_group", votacion_id, group_index)
    )
    return InlineKeyboardMarkup(rows)


def meses_calendario(
    meses: Sequence[Mapping[str, Any]],
    pagina: int = 0,
) -> InlineKeyboardMarkup:
    buttons = [
        _button(
            (
                f"{_MONTHS[int(str(row['mes'])[5:]) - 1]} "
                f"{str(row['mes'])[:4]}"
            ),
            "calendar",
            str(row["mes"]).replace("-", ""),
        )
        for row in meses[pagina * 10:(pagina + 1) * 10]
        if row.get("mes")
    ]
    rows = [buttons[index:index + 2] for index in range(0, len(buttons), 2)]
    page_buttons = []
    if pagina > 0:
        page_buttons.append(_button("◀ Anterior", "date_months", pagina - 1))
    if len(meses) > (pagina + 1) * 10:
        page_buttons.append(_button("Siguiente ▶", "date_months", pagina + 1))
    if page_buttons:
        rows.append(page_buttons)
    rows.append(_navigation("vote_menu"))
    return InlineKeyboardMarkup(rows)


def calendario(
    month: str,
    days: Sequence[Mapping[str, Any]],
) -> InlineKeyboardMarkup:
    buttons = [
        _button(
            str(day["fecha"])[-2:],
            "calendar_day",
            str(day["fecha"]).replace("-", ""),
        )
        for day in days
        if day.get("fecha")
    ]
    rows = [buttons[index:index + 5] for index in range(0, len(buttons), 5)]
    rows.append(_navigation("date_months", 0))
    return InlineKeyboardMarkup(rows)


def detalle(
    action: str,
    detail_action: str,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("Más detalle", detail_action)],
            [_button("📚 Glosario", "glossary")],
            _navigation(action),
        ]
    )


def con_glosario(back_action: str = "home") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [_button("📚 Glosario", "glossary")],
            _navigation(back_action),
        ]
    )


def navegacion(
    back_action: str = "home",
    *back_args: object,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([_navigation(back_action, *back_args)])


def inicio_error() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([_navigation()])
