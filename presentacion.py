"""Pure data-to-HTML presentation helpers for concise Telegram screens."""

from __future__ import annotations

from datetime import date, datetime
import html
import re
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from categorias import etiqueta_resultado, explicacion_tipo, tipo_votacion
from referencias import extraer_referencia

MAX_TELEGRAM_CHARS = 4096
_MADRID = ZoneInfo("Europe/Madrid")
_MONTHS = (
    "ene", "feb", "mar", "abr", "may", "jun",
    "jul", "ago", "sep", "oct", "nov", "dic",
)
_MONTHS_LONG = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
_SENSES = {
    "si": "Sí",
    "sí": "Sí",
    "no": "No",
    "abstencion": "Abstención",
    "abstención": "Abstención",
    "no vota": "No vota",
    "no_vota": "No vota",
}


def formatear_fecha(value: Any) -> str | None:
    """Format ISO or day/month/year dates without relying on process locale."""
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str) and value.strip():
        raw = value.strip()
        parsed = None
        for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                parsed = datetime.strptime(raw, pattern).date()
                break
            except ValueError:
                continue
        if parsed is None:
            return None
    else:
        return None
    return f"{parsed.day} {_MONTHS[parsed.month - 1]} {parsed.year}"


def _fecha_corta(value: Any) -> str | None:
    parsed = None
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S"):
            try:
                parsed = datetime.strptime(value, pattern).date()
                break
            except ValueError:
                continue
    if parsed is None:
        return None
    return f"{parsed.day:02d}/{parsed.month:02d}/{parsed.year % 100:02d}"


def formatear_actualizacion(value: Any) -> str | None:
    """Format an ISO timestamp in Europe/Madrid."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo("UTC"))
    parsed = parsed.astimezone(_MADRID)
    return (
        f"actualizado el {parsed.day} {_MONTHS[parsed.month - 1]} "
        f"{parsed.year}, {parsed:%H:%M}"
    )


def recortar_titulo(text: Any, limite: int = 140) -> str:
    """Trim long titles at a word boundary and add an ellipsis."""
    raw = _plain(text, "Título no disponible")
    if len(raw) <= limite:
        return raw
    if limite <= 1:
        return "…"[:limite]
    prefix = raw[: limite - 1].rsplit(" ", 1)[0].rstrip(" ,;:")
    return (prefix or raw[: limite - 1]).rstrip() + "…"


def _plain(value: Any, fallback: str = "no disponible") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return text if text and text.casefold() != "none" else fallback


def _esc(value: Any, fallback: str = "no disponible") -> str:
    return html.escape(_plain(value, fallback))


def _footer(updated: Any = None) -> str:
    timestamp = formatear_actualizacion(updated)
    text = "Datos del Congreso"
    if timestamp:
        text += f" · {timestamp}"
    return f"<i>{html.escape(text)}</i>"


def _coverage_line(coverage: Mapping[str, Any] | None) -> str:
    if not isinstance(coverage, Mapping):
        return ""
    start = formatear_fecha(coverage.get("primera_fecha"))
    end = formatear_fecha(coverage.get("ultima_fecha"))
    if not start or not end:
        return ""
    return f"<i>Votaciones guardadas del {html.escape(start)} al {html.escape(end)}</i>"


def _demo_notice(record: Mapping[str, Any]) -> str:
    return (
        "<i>Datos de demostración (no son datos reales).</i>"
        if record.get("es_demo")
        else ""
    )


def _screen(lines: Sequence[str], updated: Any = None) -> str:
    result = "\n".join((*lines, "", _footer(updated)))
    if len(result) > MAX_TELEGRAM_CHARS:
        raise ValueError("La pantalla supera el límite de Telegram.")
    return result


def _title_description(title: Any, reference: Any = None) -> str:
    text = _plain(title, "")
    if not text:
        return ""
    text = text.split(" · ")[-1]
    if reference and text.startswith(str(reference)):
        text = text[len(str(reference)):]
    else:
        text = re.sub(
            r"^\s*(?:real\s+decreto[\s-]+ley|decreto[\s-]+ley|"
            r"real\s+decreto\s+legislativo|ley\s+org[aá]nica|ley)\s+"
            r"\d+\s*/\s*\d{4}",
            "",
            text,
            flags=re.IGNORECASE,
        )
    text = re.sub(
        r"^\s*,?\s*de\s+\d{1,2}\s+de\s+[a-záéíóú]+"
        r"(?:\s+de\s+\d{4})?\s*,?\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return text.strip(" ,.;")


def _reference(record: Mapping[str, Any]) -> str | None:
    value = record.get("referencia") or extraer_referencia(
        record.get("titulo") if isinstance(record.get("titulo"), str) else None
    )
    return (
        value
        if isinstance(value, str) and value.strip()
        and value.strip().casefold() != "none"
        else None
    )


def _vote_label(vote: Mapping[str, Any]) -> str:
    kind = _plain(vote.get("tipo_votacion"), "")
    if not kind:
        kind = tipo_votacion(
            vote.get("titulo") if isinstance(vote.get("titulo"), str) else None
        )
    reference = _reference(vote)
    if reference:
        return f"{kind} · {reference}"
    title = _title_description(vote.get("titulo"))
    if title:
        return recortar_titulo(f"{kind} · {title}", 115)
    return kind


def _titulo_corto_votacion(vote: Mapping[str, Any]) -> str:
    title = _plain(vote.get("titulo"), "")
    if not title:
        return ""
    kind = tipo_votacion(title)
    if kind == "Dictamen":
        match = re.search(r"(Cuenta General del Estado\s+\d{4})", title, re.IGNORECASE)
        if match:
            return match.group(1)
    if kind == "Moción":
        match = re.search(r"\bsobre\s+(.+?)(?:\.?\s*$)", title, re.IGNORECASE)
        if match:
            return recortar_titulo(match.group(1), 60)
    if kind == "Proposición no de ley":
        match = re.search(r"(Punto\s+\d+|Agenda\s+2030)", title, re.IGNORECASE)
        if match:
            return match.group(1)
        match = re.search(r"(?:Proposición no de Ley[^,]*,\s*sobre\s+)(.+)", title, re.IGNORECASE)
        if match:
            return recortar_titulo(match.group(1), 60)
    if kind == "Enmienda a la totalidad":
        match = re.search(r"(Proyecto[^,;]*)", title, re.IGNORECASE)
        if match:
            return recortar_titulo(match.group(1), 60)
    description = _title_description(title, _reference(vote))
    return recortar_titulo(description, 60) if description else ""


def _vote_data_line(vote: Mapping[str, Any]) -> str:
    items: list[str] = []
    formatted_date = formatear_fecha(vote.get("fecha"))
    if formatted_date:
        items.append(formatted_date)
    if vote.get("sesion") is not None:
        items.append(f"Sesión {_esc(vote.get('sesion'))}")
    if vote.get("numero_votacion") is not None:
        items.append(f"votación {_esc(vote.get('numero_votacion'))}")
    return " · ".join(items) or "Fecha y sesión no disponibles"


def _counts(vote: Mapping[str, Any]) -> str:
    labels = (("si", "Sí"), ("no", "No"), ("abstenciones", "Abstención"))
    values = [
        f"{label} {_esc(vote[key])}"
        for key, label in labels
        if vote.get(key) is not None
    ]
    return " · ".join(values) if values else "Recuento no disponible"


def _result_label(vote: Mapping[str, Any]) -> str:
    result = vote.get("resultado")
    if result is None or str(result).strip().casefold() in {"", "none"}:
        result = None
    kind = vote.get("tipo_votacion")
    if kind is not None and str(kind).strip().casefold() == "none":
        kind = None
    return etiqueta_resultado(kind, result)


def _group_short_name(group: Mapping[str, Any]) -> str:
    value = _plain(group.get("sigla") or group.get("grupo"), "Grupo")
    if len(value) <= 8:
        return value
    initials = "".join(word[0] for word in re.findall(r"\w+", value) if word)
    return (initials or value[:8])[:8]


def _group_total(group: Mapping[str, Any]) -> int:
    if isinstance(group.get("total"), int):
        return group["total"]
    return sum(
        int(group.get(key) or 0)
        for key in ("si", "no", "abstenciones", "no_votan")
    )


def _sense_label(sense: Any) -> str:
    raw = _plain(sense, "").casefold().replace("_", " ")
    return _SENSES.get(raw, "No disponible")


def pantalla_inicio(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>CongresoTransparente</b>",
            "Consulta normas, votaciones y diputados con datos oficiales del Congreso y el BOE.",
        ),
        actualizado,
    )


def menu_normas(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Leyes y decretos</b>",
            "Elige un filtro para consultar las normas guardadas.",
            "Los decretos-ley los dicta el Gobierno y el Congreso los convalida después.",
        ),
        actualizado,
    )


def menu_votaciones(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Votaciones</b>",
            "Consulta las votaciones recientes o elige una fecha con datos guardados.",
        ),
        actualizado,
    )


def pantalla_ayuda(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Cómo funciona</b>",
            "Busca una norma, una votación o un diputado. Las fichas resumen los datos "
            "disponibles e indican su cobertura.",
            "Algunas fichas incluyen explicaciones automáticas basadas solo en el título; "
            "son experimentales y pueden contener errores.",
        ),
        actualizado,
    )


def pantalla_fuentes_resumen(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Fuentes</b>",
            "Consultamos los datos abiertos oficiales del Congreso y las publicaciones del BOE.",
            "Cada ficha conserva enlaces a la fuente cuando están disponibles.",
            "Las explicaciones automáticas usan solo el título y no sustituyen las fuentes oficiales.",
        ),
        actualizado,
    )


def pantalla_mensaje(titulo: Any, contenido: Any, actualizado: Any = None) -> str:
    return _screen((f"<b>{_esc(titulo)}</b>", _esc(contenido)), actualizado)


def pantalla_avisos(
    suscripcion_activa: bool,
    seguimientos: Sequence[Mapping[str, Any]],
    pagina: int,
    total: int,
    actualizado: Any = None,
    mostrar_lista: bool = True,
) -> str:
    lines = [
        "<b>🔔 Avisos</b>",
        "Avisos de todas las votaciones nuevas: "
        f"<b>{'activada' if suscripcion_activa else 'desactivada'}</b>",
        "",
        "<b>Mis seguimientos</b>",
    ]
    if mostrar_lista:
        if not seguimientos:
            lines.append("Todavía no sigues ninguna norma.")
        for index, law in enumerate(seguimientos, start=pagina * 5 + 1):
            reference = recortar_titulo(
                _reference(law) or _plain(law.get("categoria"), "Norma"),
                60,
            )
            title = recortar_titulo(
                _title_description(law.get("titulo"), reference)
                or law.get("titulo"),
                90,
            )
            lines.append(f"{index}. <b>{_esc(reference)}</b> · <i>{_esc(title)}</i>")
        if total > 5:
            lines.append(f"Página {pagina + 1} de {(total + 4) // 5}")
    else:
        lines.extend(
            (
                f"Normas seguidas: {total}",
                "Abre Mis seguimientos para consultar o dejar de seguir una norma.",
            )
        )
    lines.extend(
        (
            "",
            "Como dato personal, solo se guarda el identificador del chat; "
            "no se guardan el nombre ni otros datos de perfil.",
        )
    )
    return _screen(lines, actualizado)


def confirmacion_borrar_datos(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Borrar mis datos</b>",
            "Se eliminarán la suscripción global, tus seguimientos y el registro "
            "de avisos enviados. Esta acción no se puede deshacer.",
        ),
        actualizado,
    )


def titulo_completo(titulo: Any, actualizado: Any = None) -> str:
    return _screen(
        ("<b>Título completo</b>", _esc(titulo, "Título no disponible")),
        actualizado,
    )


def pantalla_como_funciona(actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Cómo funciona</b>",
            "Iniciativa → tramitación en el Congreso (debate de totalidad, enmiendas, "
            "ponencia y comisión, y Pleno) → Senado (aprueba, enmienda o veta) → "
            "vuelta al Congreso si procede → sanción real → publicación en el BOE "
            "y entrada en vigor.",
            "Los decretos-ley siguen otro procedimiento: el Congreso debate su "
            "convalidación.",
            "Es un resumen simplificado; cada iniciativa puede tener un recorrido distinto.",
            "Las explicaciones automáticas de algunas fichas se basan solo en el título; "
            "son experimentales y pueden contener errores.",
        ),
        actualizado,
    )


def pantalla_fuentes(actualizado: Any = None) -> str:
    links = (
        (
            "https://www.congreso.es/es/opendata/iniciativas",
            "Iniciativas legislativas",
        ),
        ("https://www.congreso.es/opendata/votaciones", "Votaciones del Pleno"),
        ("https://www.congreso.es/es/opendata/diputados", "Diputados y detalle nominal"),
        ("https://www.boe.es/datosabiertos/api/", "API de datos abiertos del BOE"),
    )
    lines = ["<b>Fuentes oficiales</b>", "Consulta los datos directamente en:"]
    lines.extend(
        f'· <a href="{html.escape(url, quote=True)}">{html.escape(label)}</a>'
        for url, label in links
    )
    lines.extend(
        (
            "",
            "Los enlaces son informativos; para efectos jurídicos prevalece la publicación oficial.",
            "Las explicaciones automáticas se basan solo en el título y pueden contener errores.",
        )
    )
    return _screen(lines, actualizado)


_GLOSARIO: tuple[tuple[str, str], ...] = (
    (
        "Convalidación",
        "El Congreso decide si se mantiene o se deroga un decreto-ley.",
    ),
    (
        "Enmienda a la totalidad",
        "Propuesta para devolver una iniciativa o sustituirla por un texto alternativo.",
    ),
    ("Abstención", "Sentido de voto distinto de votar a favor o en contra."),
    ("No vota", "La persona está presente, pero no emite un voto."),
    (
        "Voto telemático",
        "Voto emitido a distancia mediante el sistema autorizado del Congreso.",
    ),
    (
        "Expediente",
        "Identificador asignado a una iniciativa o asunto durante su tramitación.",
    ),
    (
        "Decreto-ley",
        "Norma con rango de ley dictada por el Gobierno en circunstancias de "
        "extraordinaria y urgente necesidad. El artículo 86 de la Constitución "
        "regula su control posterior por el Congreso, sin anticipar el resultado "
        "de ningún caso concreto.",
    ),
    (
        "Proyecto o proposición de ley",
        "Iniciativa legislativa: proyecto de ley si lo presenta el Gobierno y "
        "proposición de ley si la presenta otro sujeto legitimado.",
    ),
    (
        "Grupo parlamentario",
        "Agrupación de diputados constituida para organizar el trabajo parlamentario.",
    ),
)


def pantalla_glosario(actualizado: Any = None) -> str:
    lines = [
        "<b>Glosario</b>",
        "Algunas explicaciones automáticas usan definiciones revisadas de estos términos; "
        "siempre se basan solo en el título y pueden contener errores.",
    ]
    lines.extend(f"<b>{_esc(term)}</b>: {_esc(definition)}" for term, definition in _GLOSARIO)
    return _screen(lines, actualizado)


def lista_resultados_busqueda(
    texto: Any,
    normas: Sequence[Mapping[str, Any]],
    votaciones: Sequence[Mapping[str, Any]],
    diputados: Sequence[Mapping[str, Any]],
    actualizado: Any = None,
) -> str:
    lines = [
        "<b>Resultados de búsqueda</b>",
        f"Texto: {_esc(texto, 'No disponible')}",
        "Elige un resultado en los botones.",
    ]
    sections = (
        ("Normas", normas),
        ("Votaciones", votaciones),
        ("Diputados", diputados),
    )
    for label, records in sections:
        visible = records[:5]
        if not visible:
            continue
        lines.append(f"<b>{label}</b>")
        for record in visible:
            title = (
                record.get("nombre")
                if label == "Diputados"
                else record.get("titulo") or record.get("referencia")
            )
            lines.append(f"· {_esc(recortar_titulo(title, 110), 'No disponible')}")
        if len(records) > 5:
            lines.append("Hay más coincidencias; concreta la búsqueda.")
    return _screen(lines, actualizado)


def sin_resultados_busqueda(texto: Any, actualizado: Any = None) -> str:
    return _screen(
        (
            "<b>Sin resultados</b>",
            f"No encontramos coincidencias para «{_esc(texto, 'ese texto')}».",
            "Prueba con una referencia como 42/2026, un tema o el nombre y apellido "
            "de un diputado.",
        ),
        actualizado,
    )


def significado_votacion(
    votacion: Mapping[str, Any],
    actualizado: Any = None,
) -> str:
    tipo = _plain(votacion.get("tipo_votacion"), "Votación")
    return _screen(
        (
            "<b>¿Qué significa?</b>",
            f"<b>{_esc(tipo)}</b>: {_esc(explicacion_tipo(tipo))}",
            "<b>Sí</b>: voto favorable a la propuesta sometida a votación.",
            "<b>No</b>: voto contrario a la propuesta sometida a votación.",
            "<b>Abstención</b>: no se expresa un voto a favor ni en contra.",
            "<b>No vota</b>: la persona está presente, pero no emite un voto.",
        ),
        actualizado,
    )


def pantalla_explicacion_titulo(
    etiqueta: str,
    referencia: Any,
    resultado: Any,
    *,
    tipo_norma: Any = None,
    tipo_votacion: Any = None,
    punto: int | None = None,
    generado_en: Any = None,
) -> str:
    """Render a bounded title-only explanation screen with its supporting terms."""
    is_vote = tipo_votacion is not None
    title = _plain(referencia, "Explicación")
    heading = f"<b>{_esc(title)}</b> · {_esc(etiqueta)}"
    body = _plain(getattr(resultado, "contenido", None), "Explicación no disponible.")
    body = body[:450].rstrip()
    if body and body[-1] not in ".!?":
        body += "…"

    lines = [heading]
    if is_vote:
        lines.extend(("<b>De qué trata</b>", _esc(body)))
        if punto is not None:
            lines.append(f"<i>Esta es la votación del punto {punto}.</i>")
        vote_type = _plain(tipo_votacion, "Votación")
        lines.extend((
            "<b>Qué se vota</b>",
            _esc(explicacion_tipo(vote_type)),
            "<b>Cómo leer el resultado</b>",
            "Sí: voto favorable · No: voto contrario · "
            "Abstención: ni a favor ni en contra · No vota: sin voto emitido",
        ))
    else:
        lines.extend((
            "<i>Explicación automática basada solo en el título</i>",
            _esc(body),
            "<b>Qué es</b>",
            _esc(_plain(tipo_norma, "Norma")),
        ))

    definitions = tuple(getattr(resultado, "definiciones", ()))
    definition_lines = [
        f"<b>{_esc(definition.termino)}</b>: {_esc(definition.definicion)}"
        for definition in definitions
    ]
    if definition_lines:
        lines.append("<b>Términos</b>")
        lines.extend(definition_lines)

    model = _plain(getattr(resultado, "modelo", None), "")
    if model:
        date_text = ""
        if isinstance(generado_en, str) and len(generado_en) >= 10:
            try:
                date_text = formatear_fecha(generado_en[:10])
            except (TypeError, ValueError):
                date_text = ""
        generated = f"Generado con IA local (modelo {html.escape(model)})"
        if date_text:
            generated += f" el {html.escape(date_text)}"
        lines.append(f"<i>{generated}.</i>")
    elif getattr(resultado, "estado", None) in {"rechazado", "error"}:
        lines.append("<i>Se mantiene la descripción básica.</i>")
    else:
        lines.append("<i>La explicación se está preparando.</i>")
    lines.append("<i>Explicación automática basada solo en el título. "
                 "Función experimental: puede contener errores.</i>")
    footer = _footer()
    while len("\n".join((*lines, "", footer))) > 1000 and definition_lines:
        lines.remove(definition_lines.pop())
        if not definition_lines and "<b>Términos</b>" in lines:
            lines.remove("<b>Términos</b>")
    body_line = _esc(body)
    while len("\n".join((*lines, "", footer))) > 1000 and len(body) > 1:
        excess = len("\n".join((*lines, "", footer))) - 1000
        body = body[:max(1, len(body) - excess - 1)].rstrip() + "…"
        lines[lines.index(body_line)] = _esc(body)
        body_line = _esc(body)
    rendered = _screen(lines)
    if len(rendered) > 1000:
        raise ValueError("La pantalla de explicación supera 1.000 caracteres.")
    return rendered


def lista_normas(
    normas: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    actualizado: Any = None,
    categoria: str = "all",
) -> str:
    page_items = normas[pagina * 5:(pagina + 1) * 5]
    headings = {
        "all": "Leyes y decretos",
        "ley": "Leyes",
        "dec": "Decretos-ley",
        "lo": "Leyes orgánicas",
    }
    lines = [f"<b>{headings.get(categoria, 'Leyes y decretos')}</b>"]
    if not page_items:
        lines.extend(("", "Todavía no hay normas disponibles."))
    for index, law in enumerate(page_items, start=pagina * 5 + 1):
        reference = _reference(law)
        category = _plain(law.get("categoria"), _plain(law.get("estado"), "Norma"))
        title = _title_description(law.get("titulo"), reference)
        summary = recortar_titulo(title or _plain(law.get("titulo")), 100)
        date_text = formatear_fecha(law.get("fecha"))
        detail = f"{index}. "
        if reference:
            detail += f"<b>{_esc(reference)}</b>"
        else:
            detail += f"<b>{_esc(category)}</b>"
        detail += f" · {_esc(category)}"
        if date_text:
            detail += f" · {html.escape(date_text)}"
        if law.get("es_demo"):
            detail += " · demostración"
        lines.extend((detail, f"<i>{_esc(summary)}</i>"))
    if len(normas) > 5:
        lines.append(f"Página {pagina + 1}")
    return _screen(lines, actualizado)


def ficha_norma(
    norma: Mapping[str, Any],
    votaciones: Sequence[Mapping[str, Any]] = (),
    actualizado: Any = None,
) -> str:
    reference = _reference(norma)
    category = _plain(norma.get("categoria"), _plain(norma.get("estado"), "Norma"))
    title = _plain(norma.get("titulo"), "Título no disponible")
    brief = recortar_titulo(_title_description(title, reference) or title, 140)
    heading = f"<b>{_esc(reference)}</b> · {_esc(category)}" if reference else (
        f"<b>{_esc(category)}</b>"
    )
    lines = [heading, f"<i>{_esc(brief)}</i>"]
    date_text = formatear_fecha(norma.get("fecha"))
    if date_text:
        lines.append(html.escape(date_text))
    boe_date = formatear_fecha(norma.get("boe_fecha"))
    if norma.get("boe_url"):
        lines.append(
            f"Publicado en el BOE: {html.escape(boe_date)}"
            if boe_date
            else "Publicado en el BOE"
        )
    elif norma.get("resultado"):
        lines.append(f"Resultado: <b>{_esc(norma.get('resultado'))}</b>")
    if votaciones:
        lines.append(f"Votaciones relacionadas: {len(votaciones)}")
    if notice := _demo_notice(norma):
        lines.append(notice)
    return _screen(lines, actualizado)


def explicacion_minima_boe(
    norma: Mapping[str, Any],
    document: Any,
    *,
    preparando: bool = False,
) -> str:
    """Render factual BOE metadata when an automatic explanation is unavailable."""
    reference = _plain(norma.get("referencia"), "")
    title = _plain(norma.get("titulo"), "Título no disponible")
    heading = f"<b>{_esc(reference)}</b> · Explicación breve" if reference else (
        "<b>Explicación breve</b>"
    )
    lines = [heading, "<i>Función experimental</i>"]
    if preparando:
        lines.append("La explicación de esta norma se está preparando.")
    if rango := _plain(getattr(document, "rango", None), ""):
        lines.append(f"Rango: {_esc(rango)}")
    if department := _plain(getattr(document, "departamento", None), ""):
        lines.append(f"Departamento: {_esc(department)}")
    published = _plain(getattr(document, "fecha_publicacion", None), "")
    if published:
        lines.append(f"Publicado el {_esc(formatear_fecha(published))}")
    subjects = list(getattr(document, "materias", ()) or ())
    if subjects:
        subject_text = ", ".join(_plain(item, "") for item in subjects[:8])
        lines.append(f"Materias: {_esc(recortar_titulo(subject_text, 160))}")

    relations = [
        item
        for item in (getattr(document, "referencias", ()) or ())
        if str(getattr(item, "tipo", "")).upper() in {"MODIFICA", "DEROGA"}
    ]
    if relations:
        relation_text = "; ".join(
            f"{item.tipo}: {item.texto[:50]}"
            for item in relations[:3]
        )
        lines.append(f"Normas relacionadas: {_esc(recortar_titulo(relation_text, 180))}")

    if clause := getattr(document, "entrada_vigor", None):
        quote = clause.cita[:220].rstrip()
        if len(clause.cita) > len(quote):
            quote += "…"
        lines.append(f"Entrada en vigor, cita del texto oficial: «{_esc(quote)}»")
        if clause.fecha_calculada:
            lines.append(
                f"Fecha calculada desde la publicación: "
                f"{_esc(formatear_fecha(clause.fecha_calculada))}"
            )
    if excerpt := _plain(getattr(document, "cita_objeto", None), ""):
        quote = excerpt[:220].rstrip()
        if len(excerpt) > len(quote):
            quote += "…"
        lines.append(f"Extracto del texto oficial: «{_esc(quote)}»")

    url = _plain(norma.get("boe_url"), "")
    parsed = urlparse(url)
    if (
        parsed.scheme == "https"
        and parsed.hostname in {"www.boe.es", "boe.es"}
        and parsed.path == "/diario_boe/txt.php"
    ):
        lines.append(
            f'<a href="{html.escape(url, quote=True)}">🔗 BOE (texto oficial)</a>'
        )
    else:
        lines.append(_esc(title, "Título completo no disponible"))

    result = "\n".join(lines)
    if len(result) > 1500:
        optional = [
            "Normas relacionadas: ",
            "Materias: ",
        ]
        for prefix in optional:
            if len(result) <= 1500:
                break
            lines = [line for line in lines if not line.startswith(prefix)]
            result = "\n".join(lines)
    if len(result) > 1500:
        raise ValueError("La explicación mínima del BOE supera 1.500 caracteres.")
    return result


def lista_votaciones(
    votaciones: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    actualizado: Any = None,
    cobertura: Mapping[str, Any] | None = None,
) -> str:
    page_items = votaciones[pagina * 5:(pagina + 1) * 5]
    lines = ["<b>Últimas votaciones</b>"]
    if not page_items:
        lines.extend(("", "Todavía no hay votaciones disponibles."))
    for index, vote in enumerate(page_items, start=pagina * 5 + 1):
        demo_marker = " · demostración" if vote.get("es_demo") else ""
        lines.extend(
            (
                f"{index}. <b>{_esc(_vote_label(vote))}</b>{demo_marker}",
                f"{html.escape(_vote_data_line(vote))} · "
                f"<b>{_esc(_result_label(vote))}</b>",
            )
        )
    if len(votaciones) > 5:
        lines.append(f"Página {pagina + 1}")
    if coverage_line := _coverage_line(cobertura):
        lines.append(coverage_line)
    return _screen(lines, actualizado)


def ficha_votacion(
    votacion: Mapping[str, Any],
    actualizado: Any = None,
    cobertura: Mapping[str, Any] | None = None,
    contexto: Mapping[str, Any] | None = None,
) -> str:
    title = _title_description(
        votacion.get("titulo"), _reference(votacion)
    )
    lines = [f"<b>{_esc(_vote_label(votacion))}</b>"]
    if title:
        lines.append(f"<i>{_esc(recortar_titulo(title, 140))}</i>")
    if contexto and contexto.get("diputado"):
        deputy = contexto["diputado"]
        vote_sense = contexto.get("sentido")
        lines.append(
            f"Voto de {_esc(deputy.get('nombre'))}"
            f" ({_esc(deputy.get('grupo'))}): {_esc(_sense_label(vote_sense))}"
        )
        if contexto.get("telematico") is True and contexto.get("telematico_origen") == "pdf":
            lines.append("Voto telemático")
    lines.extend(
        (
            html.escape(_vote_data_line(votacion)),
            f"<b>{_esc(_result_label(votacion))}</b>",
            _counts(votacion),
        )
    )
    if votacion.get("detalle_estado") != "ok":
        lines.append("Detalle por grupos aún no disponible")
    if notice := _demo_notice(votacion):
        lines.append(notice)
    if coverage_line := _coverage_line(cobertura):
        lines.append(coverage_line)
    return _screen(lines, actualizado)


def vista_grupos(
    votacion: Mapping[str, Any],
    grupos: Sequence[Mapping[str, Any]],
    actualizado: Any = None,
    cobertura: Mapping[str, Any] | None = None,
) -> str:
    ordered = sorted(
        grupos,
        key=lambda group: (-_group_total(group), _plain(group.get("grupo"), "").casefold()),
    )
    lines = [
        "<b>Cómo votó cada grupo</b>",
        f"<i>{_esc(_vote_label(votacion))} · {html.escape(_vote_data_line(votacion))}</i>",
    ]
    if not grupos:
        lines.append("El detalle por grupos todavía no está disponible.")
        if notice := _demo_notice(votacion):
            lines.append(notice)
        if coverage_line := _coverage_line(cobertura):
            lines.append(coverage_line)
        return _screen(lines, actualizado)
    table = [f"{'Grupo':<8} {'Sí':>3} {'No':>3} {'Abs':>3} {'NV':>3}"]
    for group in ordered:
        table.append(
            f"{_group_short_name(group):<8} "
            f"{int(group.get('si') or 0):>3} "
            f"{int(group.get('no') or 0):>3} "
            f"{int(group.get('abstenciones') or 0):>3} "
            f"{int(group.get('no_votan') or 0):>3}"
        )
    lines.extend(
        (
            "<pre>" + html.escape("\n".join(table)) + "</pre>",
            "<i>Grupos ordenados por número de diputados. NV = no vota.</i>",
        )
    )
    if notice := _demo_notice(votacion):
        lines.append(notice)
    if coverage_line := _coverage_line(cobertura):
        lines.append(coverage_line)
    return _screen(lines, actualizado)


def pantalla_grupo(
    votacion: Mapping[str, Any],
    grupo: Mapping[str, Any],
    diputados_por_sentido: Mapping[str, Sequence[Mapping[str, Any]]],
    pagina: int = 0,
    actualizado: Any = None,
    cobertura: Mapping[str, Any] | None = None,
) -> str:
    short_name = _group_short_name(grupo)
    official_name = _plain(grupo.get("nombre_oficial"), _plain(grupo.get("grupo"), "Grupo"))
    group_title = official_name if official_name.casefold() == short_name.casefold() else (
        f"{official_name} ({short_name})"
    )
    lines = [
        f"<b>{_esc(group_title)}</b>",
        f"<i>{_esc(_vote_label(votacion))} · {html.escape(_vote_data_line(votacion))}</i>",
        (
            f"Sí {_esc(grupo.get('si', 0))} · No {_esc(grupo.get('no', 0))} · "
            f"Abstención {_esc(grupo.get('abstenciones', 0))} · "
            f"No vota {_esc(grupo.get('no_votan', 0))}"
        ),
    ]
    senses = (("si", "Sí"), ("no", "No"), ("abstencion", "Abstención"), ("no_vota", "No vota"))
    for key, label in senses:
        rows = list(diputados_por_sentido.get(key, ()))
        if not rows:
            continue
        names = [
            _plain(row.get("diputado_nombre") or row.get("nombre"), "Nombre no disponible")
            for row in rows
        ]
        start = pagina * 5
        visible = names[start:start + 5]
        lines.append(
            f"<b>{label} ({len(names)})</b>: "
            + html.escape(" · ".join(visible))
        )
        if start + 5 < len(names):
            lines.append(f"Página {pagina + 1} de {(len(names) + 4) // 5}")
    if not any(diputados_por_sentido.get(key) for key, _ in senses):
        lines.append("No hay detalle nominal disponible para este grupo.")
    if notice := _demo_notice(votacion):
        lines.append(notice)
    if coverage_line := _coverage_line(cobertura):
        lines.append(coverage_line)
    return _screen(lines, actualizado)


def pantalla_otras_votaciones_norma(
    votaciones: Sequence[Mapping[str, Any]],
    diputado: Mapping[str, Any],
    actualizado: Any = None,
) -> str:
    lines = ["<b>Otras votaciones de esta norma</b>"]
    for index, vote in enumerate(votaciones, start=1):
        date_text = _fecha_corta(vote.get("fecha"))
        kind = tipo_votacion(vote.get("titulo"))
        if kind == "Votación":
            kind = _plain(vote.get("tipo_votacion"), "Votación")
        reference = _reference(vote)
        title = _titulo_corto_votacion(vote)
        label = f"{kind} · {reference}" if reference else (
            f"{kind} · {title}" if title else kind
        )
        row = vote.get("sentido")
        sense = _sense_label(row)
        lines.append(
            f"{index}. {html.escape(date_text or 'Fecha no disponible')} · "
            f"{html.escape(label)} — {html.escape(sense)}"
        )
    if not votaciones:
        lines.append("No hay otras votaciones guardadas.")
    return _screen(lines, actualizado)


def pantalla_lista_diputados_grupo(
    votacion: Mapping[str, Any],
    grupo: Mapping[str, Any],
    diputados: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    actualizado: Any = None,
) -> str:
    name = _plain(grupo.get("nombre_oficial"), _plain(grupo.get("grupo"), "Grupo"))
    lines = [
        f"<b>{_esc(name)}</b>",
        f"<i>{_esc(_vote_label(votacion))}</i>",
    ]
    page_items = diputados[pagina * 8:(pagina + 1) * 8]
    for index, deputy in enumerate(page_items, start=pagina * 8 + 1):
        deputy_name = _plain(
            deputy.get("diputado_nombre") or deputy.get("nombre"),
            "Nombre no disponible",
        )
        lines.append(f"{index}. {_esc(deputy_name)}")
    if not page_items:
        lines.append("No hay diputados disponibles.")
    pages = max(1, (len(diputados) + 7) // 8)
    if pages > 1:
        lines.append(f"Página {pagina + 1} de {pages}")
    return _screen(lines, actualizado)


def ficha_diputado(
    diputado: Mapping[str, Any],
    votaciones: Sequence[Mapping[str, Any]],
    actualizado: Any = None,
    pagina: int = 0,
    cobertura: Mapping[str, Any] | None = None,
    sentido: str | None = None,
) -> str:
    name = _plain(diputado.get("nombre"), "Nombre no disponible")
    lines = [f"<b>{_esc(name)}</b>"]
    group = _plain(diputado.get("grupo"), "")
    if group:
        lines.append(f"Grupo: {_esc(group)}")
    constituency = _plain(diputado.get("circunscripcion"), "")
    formation = _plain(diputado.get("formacion_electoral"), "")
    place = " · ".join(part for part in (constituency, formation) if part)
    if place:
        lines.append(_esc(place))
    fecha_baja = diputado.get("fecha_baja")
    if fecha_baja:
        baja = formatear_fecha(fecha_baja)
        if baja:
            lines.append(f"Fin de mandato: {html.escape(baja)}")
    lines.append("XV legislatura (2023–2026)")

    total = len(votaciones)
    if cobertura and cobertura.get("total") is not None:
        total = int(cobertura["total"])
    if total:
        dates = [vote.get("fecha") for vote in votaciones if vote.get("fecha")]
        first = formatear_fecha(min(dates)) if dates else None
        last = formatear_fecha(max(dates)) if dates else None
        coverage_text = (
            f"Votaciones con detalle: {total}"
            + (f" ({html.escape(first)} – {html.escape(last)})" if first and last else "")
        )
        lines.append(coverage_text)
    else:
        lines.append("Votaciones con detalle: 0")

    summary = {}
    for vote in votaciones:
        sense = _sense_label(vote.get("sentido"))
        summary[sense] = summary.get(sense, 0) + 1
    if summary:
        labels = ("Sí", "No", "Abstención", "No vota")
        lines.append(" · ".join(f"{label} {summary[label]}" for label in labels if summary.get(label)))
    if not votaciones:
        lines.append("No hay votaciones con detalle disponible para este diputado.")
    page_items = votaciones[pagina * 5:(pagina + 1) * 5]
    for index, vote in enumerate(page_items, start=pagina * 5 + 1):
        date_text = _fecha_corta(vote.get("fecha"))
        kind = tipo_votacion(vote.get("titulo"))
        if kind == "Votación":
            kind = _plain(vote.get("tipo_votacion"), "Votación")
        reference = _reference(vote)
        title = _titulo_corto_votacion(vote)
        label = kind
        if reference:
            label = f"{kind} · {reference}"
        elif title:
            label = f"{kind} · {title}"
        sense = _sense_label(vote.get("sentido"))
        pieces = [piece for piece in (date_text, label, sense) if piece]
        lines.append(f"{index}. " + " — ".join((" · ".join(html.escape(piece) for piece in pieces[:-1]), html.escape(pieces[-1]))))
    pages = max(1, (len(votaciones) + 4) // 5)
    if pages > 1:
        lines.append(f"Página {pagina + 1} de {pages} · últimas {min(len(votaciones), 10)} votaciones.")
    return _screen(lines, actualizado)


def lista_diputados(
    diputados: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    actualizado: Any = None,
) -> str:
    page_items = diputados[pagina * 5:(pagina + 1) * 5]
    lines = ["<b>Diputados coincidentes</b>"]
    if not page_items:
        lines.append("No se encontraron coincidencias.")
    for index, deputy in enumerate(page_items, start=pagina * 5 + 1):
        name = _plain(deputy.get("nombre"), "Nombre no disponible")
        group = _plain(deputy.get("grupo"), "")
        line = f"{index}. <b>{_esc(name)}</b>"
        if group:
            line += f" · {_esc(group)}"
        lines.append(line)
    if len(diputados) > 5:
        lines.append("Hay más coincidencias; concreta la búsqueda para acotar la lista.")
    return _screen(lines, actualizado)


def calendario(
    mes: Any,
    dias: Sequence[Mapping[str, Any]] = (),
    actualizado: Any = None,
) -> str:
    if isinstance(mes, str) and re.fullmatch(r"\d{6}", mes):
        year, month = int(mes[:4]), int(mes[4:])
    elif isinstance(mes, date):
        year, month = mes.year, mes.month
    else:
        raise ValueError("El mes debe tener formato AAAAMM.")
    if not 1 <= month <= 12:
        raise ValueError("El mes debe estar entre 01 y 12.")
    lines = [f"<b>Calendario · {_MONTHS_LONG[month - 1]} {year}</b>"]
    if not dias:
        lines.append("No hay votaciones guardadas para este mes.")
    for day in dias[:31]:
        date_text = formatear_fecha(day.get("fecha"))
        if date_text:
            count = day.get("cantidad")
            suffix = f" · {int(count)} votaciones" if count is not None else ""
            lines.append(f"{html.escape(date_text)}{suffix}")
    return _screen(lines, actualizado)


def meses_calendario(
    meses: Sequence[Mapping[str, Any]],
    pagina: int = 0,
    actualizado: Any = None,
) -> str:
    page_items = meses[pagina * 10:(pagina + 1) * 10]
    lines = ["<b>Votaciones por fecha</b>"]
    if not page_items:
        lines.append("No hay meses con votaciones guardadas.")
    for row in page_items:
        raw_month = str(row.get("mes") or "")
        if not re.fullmatch(r"\d{4}-\d{2}", raw_month):
            continue
        year, month = int(raw_month[:4]), int(raw_month[5:])
        if 1 <= month <= 12:
            count = row.get("cantidad")
            suffix = f" · {int(count)} votaciones" if count is not None else ""
            lines.append(f"{_MONTHS_LONG[month - 1]} {year}{suffix}")
    if len(meses) > 10:
        lines.append(f"Página {pagina + 1}")
    return _screen(lines, actualizado)


def estado_vacio(
    mensaje: Any = "Todavía no hay datos disponibles.",
    titulo: Any = "Sin datos",
    actualizado: Any = None,
) -> str:
    return _screen((f"<b>{_esc(titulo)}</b>", _esc(mensaje)), actualizado)


def error_amable(
    mensaje: Any = "No se ha podido completar la consulta. Inténtalo de nuevo más tarde.",
    accion: Any = None,
) -> str:
    lines = ["<b>No se pudo completar la consulta</b>", _esc(mensaje)]
    if accion:
        lines.append(f"Prueba con: {_esc(accion)}")
    return _screen(lines)
