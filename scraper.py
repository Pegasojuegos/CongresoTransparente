"""Perception layer for official parliamentary and BOE sources.

URLs and structure last checked against the supplied Congreso fixtures on
2026-12-04: https://www.congreso.es/es/opendata/iniciativas,
https://www.congreso.es/opendata/votaciones, and the BOE sumario API
https://boe.es/datosabiertos/api/boe/sumario/{AAAAMMDD}. If these sites change,
review the JSON index links, the session/vote markup under
#portlet_votaciones .cuerpo-votaciones, navigation parameters, robots.txt
policies, and the BOE sumario's Section I item and URL fields.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import unicodedata
import collections
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup, Tag

import config
import acceso_congreso
from referencias import extraer_referencia

LOGGER = logging.getLogger(__name__)

INICIATIVAS_INDEX_URL = "https://www.congreso.es/es/opendata/iniciativas"
VOTACIONES_URL = "https://www.congreso.es/opendata/votaciones"
DIPUTADOS_INDEX_URL = "https://www.congreso.es/es/opendata/diputados"
BOE_SUMARIO_URL = "https://boe.es/datosabiertos/api/boe/sumario/{date}"
USER_AGENT = (
    "CongresoTransparente/1.0 "
    "(https://github.com/Pegasojuegos/CongresoTransparente)"
)

_CONGRESO_STATUS_LOCK = threading.Lock()
_CONGRESO_STATUS: dict[str, Any] = {
    "bloqueado": False,
    "codigo": None,
    "referencia": None,
}


def _referencia_bloqueo(response: requests.Response) -> str | None:
    text = getattr(response, "text", "") or ""
    match = re.search(r"Reference\s*#\s*([0-9.]+)", text, re.IGNORECASE)
    if match:
        return f"Reference #{match.group(1)}"
    headers = getattr(response, "headers", {}) or {}
    header = headers.get("X-Akamai-Reference", "")
    return header.strip() if header else None


def reset_congreso_status() -> None:
    with _CONGRESO_STATUS_LOCK:
        _CONGRESO_STATUS.clear()
        _CONGRESO_STATUS.update({"bloqueado": False, "codigo": None, "referencia": None})


def obtener_estado_acceso_congreso() -> dict[str, Any]:
    with _CONGRESO_STATUS_LOCK:
        return dict(_CONGRESO_STATUS)


class _RespuestaCongreso:
    def __init__(self, resultado: acceso_congreso.Resultado):
        self.status_code = resultado.status
        self.content = resultado.contenido
        self.text = resultado.contenido.decode("utf-8", errors="replace")
        self.headers = {}
        if resultado.referencia_bloqueo:
            self.headers["X-Akamai-Reference"] = resultado.referencia_bloqueo
        self.ok = 200 <= resultado.status < 300

    def raise_for_status(self) -> None:
        if not self.ok:
            raise requests.HTTPError(f"HTTP {self.status_code}")

_SESSION: requests.Session | None = None
_SESSION_LOCK = threading.Lock()
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST_BY_HOST: dict[str, float] = {}
_ROBOTS_BY_HOST: dict[str, RobotFileParser | None] = {}
BOE_CACHE_DIR = Path(__file__).resolve().parent / "data" / "cache" / "boe"


def _session() -> requests.Session:
    global _SESSION
    with _SESSION_LOCK:
        if _SESSION is None:
            _SESSION = requests.Session()
            _SESSION.headers.update(
                {
                    "User-Agent": USER_AGENT,
                    "Accept-Language": "es-ES,es;q=0.9",
                }
            )
        return _SESSION


def _request(
    url: str,
    *,
    accept: str = "text/html,application/json",
    params: dict[str, str] | None = None,
    allow_not_found: bool = False,
) -> requests.Response | None:
    """Fetch one URL politely; a denied or unavailable robots.txt blocks its host."""
    host_inicial = (urlparse(url).hostname or "").lower()
    if host_inicial in {"congreso.es", "www.congreso.es"} and getattr(_session, "__name__", "") == "_session":
        if _SESSION is None:
            acceso_congreso._GESTOR.requests = acceso_congreso.TransporteRequests(session=_session())
            acceso_congreso._GESTOR.estado["transporte_actual"] = "requests"
        if params:
            url = requests.Request("GET", url, params=params).prepare().url
        accept_lower = accept.lower()
        if "json" in accept_lower:
            tipo = "json"
        elif "xml" in accept_lower:
            tipo = "xml"
        elif "pdf" in accept_lower:
            tipo = "pdf"
        elif "zip" in accept_lower:
            tipo = "zip"
        else:
            tipo = "html"
        resultado = acceso_congreso.obtener(url, tipo)
        compat = _RespuestaCongreso(resultado)
        texto = compat.text
        if acceso_congreso.bloqueo(resultado.status, texto):
            with _CONGRESO_STATUS_LOCK:
                _CONGRESO_STATUS.update({
                    "bloqueado": True,
                    "codigo": resultado.status,
                    "referencia": resultado.referencia_bloqueo,
                })
            return None
        if allow_not_found and resultado.status == 404:
            return compat
        if resultado.status == 425 or resultado.status == 423:
            return None
        if resultado.status == 0:
            return None
        if resultado.status >= 400:
            return None
        return compat
    host = urlparse(url).netloc
    session = _session()
    with _REQUEST_LOCK:
        if host not in _ROBOTS_BY_HOST:
            robots_url = f"{urlparse(url).scheme}://{host}/robots.txt"
            parser: RobotFileParser | None = None
            try:
                robots_response = session.get(robots_url, timeout=config.REQUEST_TIMEOUT)
                _LAST_REQUEST_BY_HOST[host] = time.monotonic()
                if robots_response.ok:
                    parser = RobotFileParser()
                    parser.set_url(robots_url)
                    parser.parse(robots_response.text.splitlines())
                    LOGGER.info("robots.txt consultado en %s", robots_url)
                elif robots_response.status_code == 404:
                    LOGGER.info("robots.txt no publicado en %s; se permite continuar", robots_url)
                else:
                    if robots_response.status_code in (403, 429):
                        with _CONGRESO_STATUS_LOCK:
                            _CONGRESO_STATUS.update({
                                "bloqueado": True,
                                "codigo": robots_response.status_code,
                                "referencia": _referencia_bloqueo(robots_response),
                            })
                        return None
                    LOGGER.warning(
                        "No se pudo consultar robots.txt en %s (HTTP %s); se permite continuar",
                        robots_url,
                        robots_response.status_code,
                    )
            except requests.RequestException:
                _LAST_REQUEST_BY_HOST[host] = time.monotonic()
                LOGGER.warning("No se pudo consultar robots.txt en %s; se permite continuar", robots_url)
            _ROBOTS_BY_HOST[host] = parser

        robots = _ROBOTS_BY_HOST[host]
        if robots is not None and not robots.can_fetch(USER_AGENT, url):
            LOGGER.warning("robots.txt no permite consultar %s", url)
            return None

        previous = _LAST_REQUEST_BY_HOST.get(host)
        if previous is not None:
            wait = 1.0 - (time.monotonic() - previous)
            if wait > 0:
                time.sleep(wait)
        try:
            response = session.get(
                url,
                headers={"Accept": accept},
                params=params,
                timeout=config.REQUEST_TIMEOUT,
            )
            _LAST_REQUEST_BY_HOST[host] = time.monotonic()
            if allow_not_found and response.status_code == 404:
                return response
            if response.status_code in (403, 429):
                with _CONGRESO_STATUS_LOCK:
                    _CONGRESO_STATUS.update({
                        "bloqueado": True,
                        "codigo": response.status_code,
                        "referencia": _referencia_bloqueo(response),
                    })
                return None
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            _LAST_REQUEST_BY_HOST[host] = time.monotonic()
            LOGGER.warning("Error al consultar %s: %s", url, exc)
            return None


def resolver_enlace_json_indice(html: str, base_url: str = INICIATIVAS_INDEX_URL) -> str | None:
    """Resolve the current approved-initiatives JSON link from its index HTML."""
    try:
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            if "IniciativasLegislativasAprobadas" in href and urlparse(href).path.lower().endswith(".json"):
                return urljoin(base_url, href)
    except (AttributeError, TypeError, ValueError) as exc:
        LOGGER.warning("No se pudo analizar el índice de iniciativas: %s", exc)
    LOGGER.warning("No se encontró el enlace JSON de iniciativas legislativas aprobadas en el índice")
    return None


def parsear_json_iniciativas(contenido: str | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse the observed JSON list into database-ready law records."""
    try:
        payload = json.loads(contenido) if isinstance(contenido, str) else contenido
        if not isinstance(payload, list):
            raise ValueError("La raíz JSON no es una lista")

        records: list[dict[str, Any]] = []
        expected = {
            "TIPO",
            "NUMERO_LEY",
            "TITULO_LEY",
            "NUMERO_BOLETIN",
            "FECHA_BOLETIN",
            "FECHA_LEY",
            "PDF",
        }
        for index, row in enumerate(payload):
            if not isinstance(row, dict) or not expected.issubset(row):
                raise ValueError(f"El registro {index} no contiene los campos esperados")
            source_fields = (
                row["TIPO"],
                row["NUMERO_LEY"],
                row["FECHA_LEY"],
                row["TITULO_LEY"],
            )
            digest = hashlib.sha256("\x1f".join(source_fields).encode("utf-8")).hexdigest()
            records.append(
                {
                    "expediente": f"json:{digest}",
                    "titulo": row["TITULO_LEY"],
                    "fecha": _parse_date(row["FECHA_LEY"]),
                    "estado": row["TIPO"],
                    "resultado": None,
                    "fuente_url": row["PDF"],
                    "boe_url": None,
                    "es_demo": 0,
                    "numero_ley": row["NUMERO_LEY"],
                    "numero_boletin": row["NUMERO_BOLETIN"],
                    "fecha_boletin": _parse_date(row["FECHA_BOLETIN"]),
                }
            )
        return records
    except (json.JSONDecodeError, TypeError, ValueError, KeyError) as exc:
        LOGGER.warning("No se pudo analizar el JSON de iniciativas: %s", exc)
        return []


def _parse_date(value: str) -> str:
    return datetime.strptime(value, "%d/%m/%Y").date().isoformat()


def obtener_iniciativas_aprobadas() -> list[dict[str, Any]]:
    """Download the index and its current approved-initiatives JSON file."""
    index_response = _request(INICIATIVAS_INDEX_URL)
    if index_response is None:
        return []
    json_url = resolver_enlace_json_indice(index_response.text)
    if json_url is None:
        return []
    json_response = _request(json_url, accept="application/json")
    if json_response is None:
        return []
    return parsear_json_iniciativas(json_response.text)


def calcular_resultado(si: int, no: int) -> str:
    if si > no:
        return "Aprobada"
    if no > si:
        return "Rechazada"
    return "Empate"


def _text(element: Tag | None) -> str:
    return " ".join(element.stripped_strings) if element else ""


def _find_session_details(heading: Tag) -> tuple[int, str, str] | None:
    match = re.search(r"Sesión\s+Plenaria\s+número\s+(\d+)", _text(heading), re.IGNORECASE)
    if not match:
        return None
    row = heading.find_parent("div", class_="row")
    if row is None:
        return None
    date_match = re.search(r"Fecha\s*:\s*(\d{2}/\d{2}/\d{4})", row.get_text(" ", strip=True), re.IGNORECASE)
    zip_link = next(
        (
            anchor
            for anchor in row.find_all("a", href=True)
            if anchor.has_attr("download") and _text(anchor).casefold() == "zip"
        ),
        None,
    )
    if date_match is None or zip_link is None:
        return None
    return int(match.group(1)), _parse_date(date_match.group(1)), zip_link["href"]


def _vote_record(
    heading: Tag,
    session: tuple[int, str, str],
    base_url: str,
) -> dict[str, Any] | None:
    accordion = heading.find_parent("div", class_="accord")
    if accordion is None:
        return None
    expediente_link = accordion.select_one("a.n_exp[href]")
    results = accordion.select_one(".result_vot")
    if expediente_link is None or results is None:
        return None

    expediente_text = _text(expediente_link)
    expediente_match = re.search(r"Núm\.\s*expte\.\s*([^\s)]+)", expediente_text, re.IGNORECASE)
    if expediente_match is None:
        return None

    counts: dict[str, int] = {}
    for paragraph in results.find_all("p"):
        match = re.fullmatch(r"\s*(Si|Sí|No|Abstenciones)\s*:\s*(\d+)\s*", _text(paragraph), re.IGNORECASE)
        if match:
            label = match.group(1).casefold()
            canonical = "si" if label in {"si", "sí"} else label
            if canonical in counts:
                return None
            counts[canonical] = int(match.group(2))
    if set(counts) != {"si", "no", "abstenciones"}:
        return None

    detail_link = next(
        (a for a in results.find_all("a", href=True) if _text(a).casefold() == "detalle"),
        None,
    )
    title = _text(heading)
    if not title or detail_link is None:
        return None
    session_number, session_date, zip_url = session
    si, no = counts["si"], counts["no"]
    return {
        "expediente": expediente_match.group(1),
        "sesion": session_number,
        "fecha": session_date,
        "titulo": title,
        "si": si,
        "no": no,
        "abstenciones": counts["abstenciones"],
        "no_votan": counts.get("no_votan"),
        "presentes": sum(
            counts[field] for field in ("si", "no", "abstenciones")
        ),
        "resultado": calcular_resultado(si, no),
        "detalle_url": urljoin(base_url, detail_link["href"]),
        "zip_url": urljoin(base_url, zip_url),
        "es_demo": 0,
    }


def parsear_votaciones_html(html: str, base_url: str = VOTACIONES_URL) -> list[dict[str, Any]]:
    """Parse sessions and votes from the observed Congreso voting page structure."""
    try:
        soup = BeautifulSoup(html, "html.parser")
        container = soup.select_one("#portlet_votaciones .cuerpo-votaciones")
        if container is None:
            raise ValueError("No se encontró #portlet_votaciones .cuerpo-votaciones")
        session_heading = container.find(
            "h3",
            string=re.compile(r"Sesión\s+Plenaria", re.IGNORECASE),
        )
        if session_heading is None:
            if "No hay votaciones" in container.get_text(" ", strip=True):
                return []
            raise ValueError("La página no contiene una sesión plenaria")
        session = _find_session_details(session_heading)
        if session is None:
            raise ValueError("Sesión sin número, fecha o enlace ZIP reconocible")
        session_number, session_date, zip_url = session
        zip_url = urljoin(base_url, zip_url)

        legislatura_match = re.search(r"/Leg(\d+)/", zip_url, re.IGNORECASE)
        legislatura_by_number = {"15": "XV", "14": "XIV", "13": "XIII"}
        legislatura = (
            legislatura_by_number.get(legislatura_match.group(1), "")
            if legislatura_match
            else ""
        )

        records: list[dict[str, Any]] = []
        h4_title = ""
        h5_title = ""
        inherited_expediente = ""
        recognized = False
        fallback_number = 0

        for element in container.find_all(["h4", "h5", "h6"]):
            if element.name == "h4":
                h4_title = _text(element)
                continue
            if element.name == "h5" and "con_est" not in (element.get("class") or []):
                h5_title = _text(element)
                continue
            if element.name == "h5":
                h5_title = _text(element)
                if "votación separada por puntos" in h5_title.casefold():
                    continue

            text = _text(element)
            if not text:
                continue
            if element.name == "h6" and "con_est" not in (element.get("class") or []):
                continue

            accordion = element.find_parent("div", class_="accord")
            if accordion is None:
                continue
            expediente_link = accordion.select_one("a.n_exp[href]")
            if expediente_link is not None:
                expediente_match = re.search(
                    r"Núm\.\s*expte\.\s*([^\s)]+)",
                    _text(expediente_link),
                    re.IGNORECASE,
                )
                if expediente_match:
                    inherited_expediente = expediente_match.group(1)
            expediente = inherited_expediente
            if not expediente:
                continue

            results = accordion.select_one(".result_vot")
            if results is None:
                continue
            counts: dict[str, int] = {}
            for paragraph in results.find_all("p"):
                match = re.fullmatch(
                    r"\s*(Si|Sí|No|Abstenciones|No votan)\s*:\s*(\d+)\s*",
                    _text(paragraph),
                    re.IGNORECASE,
                )
                if match:
                    label = match.group(1).casefold()
                    counts[
                        "si"
                        if label in {"si", "sí"}
                        else "no_votan"
                        if label == "no votan"
                        else label
                    ] = int(match.group(2))
            if not {"si", "no", "abstenciones"} .issubset(counts):
                continue

            links: dict[str, str | None] = {
                "detalle_pdf_url": None,
                "diario_url": None,
                "xml_url": None,
                "json_url": None,
            }
            for anchor in results.select("a[href]"):
                label = _text(anchor).casefold()
                href = urljoin(base_url, anchor["href"])
                category = clasificar_url_votacion(href)
                if (
                    category in links
                    and links[category] is None
                    and (
                        (category == "detalle_pdf_url" and label == "detalle")
                        or (category == "diario_url" and label == "detalle")
                        or (category == "xml_url" and label == "xml")
                        or (category == "json_url" and label == "json")
                    )
                ):
                    links[category] = href

            number_match = None
            for href in (
                links["detalle_pdf_url"],
                links["xml_url"],
                links["json_url"],
            ):
                if href:
                    number_match = re.search(r"/Votacion(\d+)/", href, re.IGNORECASE)
                    if number_match:
                        break
            if number_match is None:
                fallback_number += 1
                vote_number = fallback_number
            else:
                vote_number = int(number_match.group(1))

            title_parts = [
                part
                for part in (
                    h4_title,
                    h5_title,
                    text if element.name == "h6" else "",
                )
                if part
            ]
            title = " · ".join(dict.fromkeys(title_parts))
            initiative_title = None
            if element.name in {"h5", "h6"} and not re.fullmatch(
                r"Punto\s+\d+\.?", text, re.IGNORECASE
            ):
                initiative_title = re.sub(
                    r"\s*\(Pública por llamamiento\)\s*$",
                    "",
                    text,
                    flags=re.IGNORECASE,
                ).strip()
            si, no = counts["si"], counts["no"]
            records.append(
                {
                    "legislatura": legislatura,
                    "sesion": session_number,
                    "numero_votacion": vote_number,
                    "fecha": session_date,
                    "expediente": expediente,
                    "titulo": title,
                    "titulo_iniciativa": initiative_title,
                    "si": si,
                    "no": no,
                    "abstenciones": counts["abstenciones"],
                    "no_votan": counts.get("no_votan"),
                    "resultado": calcular_resultado(si, no),
                    "pdf_url": links["detalle_pdf_url"],
                    "detalle_pdf_url": links["detalle_pdf_url"],
                    "diario_url": links["diario_url"],
                    "detalle_url": links["detalle_pdf_url"] or links["diario_url"],
                    "xml_url": links["xml_url"],
                    "json_url": links["json_url"],
                    "zip_url": zip_url,
                    "detalle_estado": "pendiente",
                    "detalle_intentos": 0,
                    "detalle_error": None,
                    "es_demo": 0,
                }
            )
            recognized = True

        if not recognized:
            if "No hay votaciones" in container.get_text(" ", strip=True):
                return []
            raise ValueError("La página no contiene votaciones reconocibles")
        unique_records: dict[tuple[str, int, int], dict[str, Any]] = {}
        for record in records:
            key = (
                str(record["legislatura"]),
                int(record["sesion"]),
                int(record["numero_votacion"]),
            )
            existing = unique_records.get(key)
            if existing is None:
                unique_records[key] = record
            elif " · Punto " in str(record["titulo"]) and " · Punto " not in str(existing["titulo"]):
                unique_records[key] = record
        return list(unique_records.values())
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        LOGGER.warning("Estructura HTML de votaciones no reconocida: %s", exc)
        return []


def obtener_votaciones() -> list[dict[str, Any]]:
    response = _request(VOTACIONES_URL)
    if response is None:
        return []
    return parsear_votaciones_html(response.text, VOTACIONES_URL)


def obtener_votaciones_fecha(fecha: str | date, legislatura: str = "XV") -> list[dict[str, Any]]:
    """Fetch and strictly validate one Congreso voting date."""
    if isinstance(fecha, date):
        requested = fecha
    else:
        try:
            requested = datetime.strptime(str(fecha), "%Y-%m-%d").date()
        except ValueError:
            try:
                requested = datetime.strptime(str(fecha), "%d/%m/%Y").date()
            except ValueError as exc:
                raise ValueError("La fecha debe usar AAAA-MM-DD o dd/mm/aaaa.") from exc

    if not isinstance(legislatura, str) or not legislatura.strip():
        raise ValueError("Legislatura no válida.")

    url = "https://www.congreso.es/es/opendata/votaciones"
    response = _request(
        url,
        accept="text/html",
        params={
            "p_p_id": "votaciones",
            "p_p_lifecycle": "0",
            "p_p_state": "normal",
            "p_p_mode": "view",
            "targetLegislatura": legislatura,
            "targetDate": requested.strftime("%d/%m/%Y"),
        },
    )
    if response is None:
        return []
    records = parsear_votaciones_html(response.text, url)
    return [record for record in records if record.get("fecha") == requested.isoformat()]


def clasificar_url_votacion(url: str) -> str | None:
    """Classify a voting source by its official URL path, not its link label."""
    path = urlparse(url).path.lower()
    if "/public_oficiales/" in path:
        return "diario_url"
    if "/webpublica/opendata/votaciones/" not in path:
        return None
    return {
        ".pdf": "detalle_pdf_url",
        ".xml": "xml_url",
        ".json": "json_url",
        ".zip": "zip_url",
    }.get(Path(path).suffix)


def parsear_detalle_votacion_json(contenido: str | dict[str, Any]) -> dict[str, Any]:
    """Normalize the Congreso JSON detail format."""
    try:
        payload = json.loads(contenido) if isinstance(contenido, str) else contenido
        if not isinstance(payload, dict):
            raise ValueError("La raíz del detalle JSON no es un objeto")
        informacion = payload["informacion"]
        totales = payload["totales"]
        votos = payload["votaciones"]
        if not isinstance(informacion, dict) or not isinstance(totales, dict):
            raise ValueError("El detalle JSON no contiene informacion/totales")
        if not isinstance(votos, list):
            raise ValueError("El detalle JSON no contiene votaciones nominales")

        date_match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(informacion.get("fecha", "")))
        fecha_iso = None
        if date_match:
            fecha_iso = f"{date_match.group(3)}-{int(date_match.group(2)):02d}-{int(date_match.group(1)):02d}"

        sentidos_map = {
            "sí": "si",
            "si": "si",
            "no": "no",
            "abstención": "abstencion",
            "abstenciones": "abstencion",
            "no vota": "no_vota",
        }
        diputados: list[dict[str, Any]] = []
        grupos: dict[str, dict[str, int]] = {}
        for row in votos:
            if not isinstance(row, dict):
                raise ValueError("Fila nominal inválida")
            nombre = str(row.get("diputado") or "").strip()
            grupo = str(row.get("grupo") or "").strip()
            sentido = sentidos_map.get(str(row.get("voto") or "").strip().casefold())
            if not nombre or not grupo or sentido is None:
                raise ValueError("Fila nominal sin diputado, grupo o sentido")
            telematico = str(row.get("asiento") or "").strip().casefold() == "telematico"
            diputados.append(
                {
                    "diputado_nombre": nombre,
                    "grupo": grupo,
                    "sentido": sentido,
                    "telematico": telematico,
                }
            )
            totals = grupos.setdefault(
                grupo,
                {"si": 0, "no": 0, "abstencion": 0, "no_vota": 0},
            )
            totals[sentido] += 1

        resumen_grupos: list[dict[str, Any]] = []
        for grupo, totals in grupos.items():
            resumen_grupos.append(
                {
                    "grupo": grupo,
                    "si": totals["si"],
                    "no": totals["no"],
                    "abstenciones": totals["abstencion"],
                    "no_votan": totals["no_vota"],
                    "total": sum(totals.values()),
                }
            )

        sentido_totales = dict(collections.Counter(
            row["sentido"] for row in diputados
        ))
        totales_normalizados = {
            "presentes": int(totales.get("presentes", 0)),
            "si": int(totales.get("afavor", 0)),
            "no": int(totales.get("enContra", 0)),
            "abstenciones": int(totales.get("abstenciones", 0)),
            "no_votan": int(totales.get("noVotan", 0)),
        }
        for key, total in (
            ("si", totales_normalizados["si"]),
            ("no", totales_normalizados["no"]),
            ("abstencion", totales_normalizados["abstenciones"]),
            ("no_vota", totales_normalizados["no_votan"]),
        ):
            if sentido_totales.get(key, 0) != total:
                raise ValueError(
                    f"El detalle JSON no coincide en el sentido {key}: "
                    f"filas={sentido_totales.get(key, 0)}, total={total}"
                )

        return {
            "sesion": int(informacion["sesion"]),
            "numero_votacion": int(informacion["numeroVotacion"]),
            "fecha": fecha_iso,
            "titulo": str(informacion.get("titulo") or ""),
            "expediente": str(informacion.get("textoExpediente") or ""),
            "titulo_iniciativa": str(informacion.get("textoExpediente") or "").strip() or None,
            "totales": totales_normalizados,
            "grupos": resumen_grupos,
            "diputados": diputados,
        }
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        LOGGER.warning("No se pudo analizar el detalle JSON de votación: %s", exc)
        raise


def _xml_child(parent: ET.Element, name: str) -> ET.Element | None:
    wanted = name.casefold()
    return next(
        (
            child
            for child in parent
            if child.tag.rsplit("}", 1)[-1].casefold() == wanted
        ),
        None,
    )


def _xml_text(parent: ET.Element, name: str) -> str:
    element = _xml_child(parent, name)
    return (element.text or "").strip() if element is not None else ""


def parsear_detalle_votacion_xml(contenido: str | bytes) -> dict[str, Any]:
    """Normalize the Congreso XML detail format to the nominal JSON model."""
    try:
        if isinstance(contenido, str):
            contenido = re.sub(
                r"^\s*<\?xml[^?]*\?>",
                "",
                contenido,
                count=1,
                flags=re.IGNORECASE,
            ).encode("utf-8")
        root = ET.fromstring(contenido)
        info = _xml_child(root, "Informacion")
        totals = _xml_child(root, "Totales")
        votes_element = _xml_child(root, "Votaciones")
        if info is None or totals is None or votes_element is None:
            raise ValueError("El XML no contiene Informacion, Totales y Votaciones")
        votes = []
        for item in votes_element:
            if item.tag.rsplit("}", 1)[-1].casefold() != "votacion":
                continue
            votes.append(
                {
                    "diputado": _xml_text(item, "Diputado"),
                    "grupo": _xml_text(item, "Grupo"),
                    "voto": _xml_text(item, "Voto"),
                    "asiento": _xml_text(item, "Asiento"),
                }
            )
        normalized = {
            "informacion": {
                "sesion": _xml_text(info, "Sesion"),
                "numeroVotacion": _xml_text(info, "NumeroVotacion"),
                "fecha": _xml_text(info, "Fecha"),
                "titulo": _xml_text(info, "Titulo"),
                "textoExpediente": _xml_text(info, "TextoExpediente"),
            },
            "totales": {
                "presentes": _xml_text(totals, "Presentes"),
                "afavor": _xml_text(totals, "AFavor"),
                "enContra": _xml_text(totals, "EnContra"),
                "abstenciones": _xml_text(totals, "Abstenciones"),
                "noVotan": _xml_text(totals, "NoVotan"),
            },
            "votaciones": votes,
        }
        for key in ("presentes", "afavor", "enContra", "abstenciones", "noVotan"):
            normalized["totales"][key] = int(normalized["totales"][key] or 0)
        return parsear_detalle_votacion_json(normalized)
    except (ET.ParseError, TypeError, ValueError, KeyError) as exc:
        LOGGER.warning("No se pudo analizar el XML de detalle de votación: %s", exc)
        raise ValueError(f"XML de detalle inválido: {exc}") from exc


def parsear_detalle_votacion_pdf(ruta: str) -> dict[str, Any]:
    """Parse official Congreso detail PDFs when no JSON/XML is available."""
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError("Instala pdfplumber para analizar detalles PDF") from exc

    try:
        with pdfplumber.open(ruta) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as exc:
        raise ValueError(f"No se pudo leer el PDF de votación: {exc}") from exc

    session_match = re.search(r"Sesión:\s*(\d+).*Votación:\s*(\d+).*Fecha:\s*(\d{1,2}-\d{1,2}-\d{4})", text, re.I)
    header_matches = {}
    for line in text.splitlines():
        match = re.match(
            r"^\s*(PRESENTES|SI|NO|ABSTENCIONES|NO VOTAN)\s+(\d+)",
            line,
            re.I,
        )
        if match:
            header_matches[match.group(1).casefold()] = int(match.group(2))
    if not session_match or not {"presentes", "si", "no", "abstenciones", "no votan"} .issubset(header_matches):
        raise ValueError("No se pudo extraer cabecera de totales del PDF")

    date_text = session_match.group(3)
    fecha = datetime.strptime(date_text, "%d-%m-%Y").date().isoformat()
    totales = {
        "presentes": header_matches["presentes"],
        "si": header_matches["si"],
        "no": header_matches["no"],
        "abstenciones": header_matches["abstenciones"],
        "no_votan": header_matches["no votan"],
    }

    sections = re.split(r"\n\s*(SÍ|NO|ABSTENCIONES|NO VOTAN)\s*\n", text, flags=re.I)
    diputados: list[dict[str, Any]] = []
    grupos: dict[str, dict[str, int]] = {}
    sentido_actual = "si"
    section_map = {
        "sÍ": "si",
        "sí": "si",
        "no": "no",
        "abstenciones": "abstencion",
        "no votan": "no_vota",
    }
    for index, block in enumerate(sections):
        normalized_heading = block.strip().casefold()
        if normalized_heading in section_map:
            sentido_actual = section_map[normalized_heading]
            continue
        if not isinstance(block, str):
            continue
        current_group = ""
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("Grupo "):
                current_group = line
                continue
            if not current_group:
                continue
            match = re.match(r"(?:TELEMÁTICO\s*-\s*)?(.+?)\s+-\s+(.+)$", line, re.I)
            if not match:
                continue
            suffix, nombre = match.groups()
            telematico = line.casefold().startswith("telemático")
            if telematico:
                suffix = ""
                nombre = re.sub(r"^TELEMÁTICO\s*-\s*", "", line, flags=re.I)
            if not nombre:
                continue
            sentido_key = {
                "si": "si",
                "no": "no",
                "abstencion": "abstencion",
                "no_vota": "no_vota",
            }[sentido_actual]
            diputados.append(
                {
                    "diputado_nombre": nombre.strip(),
                    "grupo": current_group,
                    "sentido": sentido_key,
                    "telematico": telematico,
                }
            )
            totals = grupos.setdefault(
                current_group,
                {"si": 0, "no": 0, "abstencion": 0, "no_vota": 0},
            )
            totals[sentido_key] += 1

    resumen_grupos = [
        {
            "grupo": grupo,
            "si": totals["si"],
            "no": totals["no"],
            "abstenciones": totals["abstencion"],
            "no_votan": totals["no_vota"],
            "total": sum(totals.values()),
        }
        for grupo, totals in grupos.items()
    ]
    return {
        "sesion": int(session_match.group(1)),
        "numero_votacion": int(session_match.group(2)),
        "fecha": fecha,
        "titulo": "",
        "expediente": "",
        "totales": totales,
        "grupos": resumen_grupos,
        "diputados": diputados,
    }


def obtener_detalle_votacion(
    pdf_url: str | None,
    json_url: str | None,
    xml_url: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Resolve nominal detail in JSON, XML, then detail-PDF order."""
    network_error = False
    validation_error: str | None = None
    if json_url:
        try:
            target = descargar_archivo_cache(json_url, Path(urlparse(json_url).path).name)
            detalle = parsear_detalle_votacion_json(target.read_text(encoding="utf-8"))
            return detalle, "ok"
        except requests.RequestException as exc:
            LOGGER.warning("Error de red descargando detalle JSON: %s", exc)
            network_error = True
        except (ValueError, json.JSONDecodeError, KeyError) as exc:
            LOGGER.warning("Detalle JSON inválido: %s", exc)
            validation_error = str(exc)
    if xml_url:
        try:
            target = descargar_archivo_cache(xml_url, Path(urlparse(xml_url).path).name)
            detalle = parsear_detalle_votacion_xml(target.read_bytes())
            return detalle, "ok"
        except requests.RequestException as exc:
            LOGGER.warning("Error de red descargando detalle XML: %s", exc)
            network_error = True
        except (ValueError, ET.ParseError, KeyError) as exc:
            LOGGER.warning("Detalle XML inválido: %s", exc)
            validation_error = str(exc)
    if pdf_url:
        if clasificar_url_votacion(pdf_url) != "detalle_pdf_url":
            LOGGER.info("El enlace PDF no apunta a un detalle nominal: %s", pdf_url)
            pdf_url = None
    if pdf_url:
        try:
            target = descargar_archivo_cache(pdf_url, Path(urlparse(pdf_url).path).name)
            detalle = parsear_detalle_votacion_pdf(str(target))
            return detalle, "ok"
        except requests.RequestException as exc:
            LOGGER.warning("Error de red descargando detalle PDF: %s", exc)
            network_error = True
        except (ValueError, RuntimeError) as exc:
            LOGGER.warning("Detalle PDF inválido: %s", exc)
            validation_error = str(exc)
    if validation_error:
        return None, "error_validacion"
    if network_error:
        return None, "error_red"
    return None, "sin_detalle"


def descargar_archivo_cache(url: str, nombre: str) -> Path:
    """Download an official detail file once into the local cache."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("URL de detalle vacía")
    cache_dir = Path("data/cache/votaciones")
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", nombre)
    target = cache_dir / safe_name
    if target.exists():
        return target
    response = _request(url, accept="application/json,application/xml,application/pdf")
    if response is None:
        raise requests.RequestException(f"No se pudo descargar {url}")
    target.write_bytes(response.content)
    return target


def validar_detalle_con_html(detalle: dict[str, Any], html: dict[str, Any]) -> str | None:
    """Validate document, each group, individual rows, and HTML results."""
    if not isinstance(detalle.get("diputados"), list) or not detalle["diputados"]:
        return "El detalle no contiene filas nominales."
    if not isinstance(detalle.get("grupos"), list) or not detalle["grupos"]:
        return "El detalle no contiene desglose por grupos."
    sense_fields = {
        "si": "si",
        "no": "no",
        "abstencion": "abstenciones",
        "no_vota": "no_votan",
    }
    group_counts: dict[str, collections.Counter[str]] = {}
    seen: set[str] = set()
    deputy_counts: collections.Counter[str] = collections.Counter()
    deputy_group_counts: dict[str, collections.Counter[str]] = {}
    for row in detalle["diputados"]:
        if not isinstance(row, dict):
            return "Fila nominal inválida."
        name = str(row.get("diputado_nombre") or "").strip()
        group = str(row.get("grupo") or "").strip()
        sense = str(row.get("sentido") or "")
        if not name or not group or sense not in sense_fields:
            return "Fila nominal sin nombre, grupo o sentido válido."
        normalized_name = _normalize_text(name)
        if normalized_name in seen:
            return f"Diputado duplicado: {name}."
        seen.add(normalized_name)
        field = sense_fields[sense]
        deputy_counts[field] += 1
        deputy_group_counts.setdefault(group, collections.Counter())[field] += 1
    for row in detalle["grupos"]:
        if not isinstance(row, dict) or not row.get("grupo"):
            return "Grupo inválido en detalle nominal."
        group = str(row["grupo"])
        if group in group_counts:
            return f"Grupo duplicado: {group}."
        counts = collections.Counter(
            {
                "si": int(row.get("si", 0)),
                "no": int(row.get("no", 0)),
                "abstenciones": int(row.get("abstenciones", 0)),
                "no_votan": int(row.get("no_votan", 0)),
            }
        )
        if int(row.get("total", sum(counts.values()))) != sum(counts.values()):
            return f"Total de grupo incompatible: {group}."
        group_counts[group] = counts
    if set(group_counts) != set(deputy_group_counts):
        return "Los grupos del resumen no coinciden con los nombres nominales."
    for group, counts in group_counts.items():
        if any(counts[key] != deputy_group_counts[group][key] for key in sense_fields.values()):
            return f"Los sentidos del grupo {group} no coinciden con las filas nominales."
    totals = detalle.get("totales") or {}
    for field in sense_fields.values():
        document_total = int(totals.get(field, -1))
        group_total = sum(group[field] for group in group_counts.values())
        html_total = html.get(field)
        if (
            document_total < 0
            or document_total != group_total
            or document_total != deputy_counts[field]
            or (html_total is not None and document_total != int(html_total))
        ):
            return (
                f"Totales incompatibles para {field}: documento={document_total}, "
                f"grupos={group_total}, diputados={deputy_counts[field]}, "
                f"HTML={html_total}."
            )
    document_presentes = int(totals.get("presentes", -1))
    expected_presentes = sum(
        int(totals.get(field, -1)) for field in ("si", "no", "abstenciones")
    )
    html_presentes = html.get("presentes")
    if html_presentes is None and all(
        html.get(field) is not None for field in ("si", "no", "abstenciones")
    ):
        html_presentes = sum(
            int(html[field]) for field in ("si", "no", "abstenciones")
        )
    if (
        document_presentes < 0
        or document_presentes != expected_presentes
        or (html_presentes is not None and document_presentes != int(html_presentes))
    ):
        return (
            f"Total de presentes incompatible: documento={document_presentes}, "
            f"sentidos={expected_presentes}, HTML={html_presentes}."
        )
    for field in ("sesion", "numero_votacion", "fecha"):
        expected = html.get(field)
        if expected is not None and detalle.get(field) != expected:
            return f"{field} del detalle no coincide con la votación."
    return None


def resolver_enlaces_diputados(html: str) -> tuple[str | None, str | None]:
    """Resolve the live active and ceased deputy JSON links from the Congreso index."""
    active_url = None
    ceased_url = None
    soup = BeautifulSoup(html, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = urljoin(DIPUTADOS_INDEX_URL, anchor["href"].strip())
        path = urlparse(href).path
        filename = Path(path).name.casefold()
        if not filename.endswith(".json"):
            continue
        if "diputadosactivos" in filename:
            active_url = href
        elif "diputadosdebaja" in filename:
            ceased_url = href
    return active_url, ceased_url


def obtener_diputados_oficiales() -> list[dict[str, Any]]:
    """Download active and ceased XV deputy datasets directly from the Congreso."""
    index = _request(DIPUTADOS_INDEX_URL)
    if index is None:
        return []
    active_url, ceased_url = resolver_enlaces_diputados(index.text)
    records: list[dict[str, Any]] = []
    for url, estado in ((active_url, "activo"), (ceased_url, "baja")):
        if not url:
            continue
        response = _request(url, accept="application/json")
        if response is None:
            continue
        try:
            parsed = parsear_diputados_json(response.text)
        except ValueError:
            continue
        for record in parsed:
            record["estado"] = estado
            records.append(record)
    return records


def parsear_diputados_json(contenido: str | list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize the Congreso active-deputies JSON dataset."""
    payload = json.loads(contenido) if isinstance(contenido, str) else contenido
    if not isinstance(payload, list):
        raise ValueError("El JSON de diputados no contiene una lista")
    records: list[dict[str, Any]] = []
    for index, row in enumerate(payload):
        if not isinstance(row, dict):
            raise ValueError(f"El diputado {index} no es un objeto")
        nombre = str(row.get("NOMBRE") or "").strip()
        if not nombre:
            raise ValueError(f"El diputado {index} no tiene nombre")
        records.append(
            {
                "legislatura": "XV",
                "nombre": nombre,
                "nombre_normalizado": _normalize_text(nombre),
                "circunscripcion": row.get("CIRCUNSCRIPCION"),
                "formacion_electoral": row.get("FORMACIONELECTORAL"),
                "fecha_alta": row.get("FECHAALTA"),
                "fecha_condicion_plena": row.get("FECHACONDICIONPLENA"),
                "fecha_alta_grupo": row.get("FECHAALTAENGRUPOPARLAMENTARIO"),
                "fecha_baja": row.get("FECHABAJA"),
                "fecha_baja_grupo": row.get("FECHABAJAENGRUPOPARLAMENTARIO"),
                "grupo": row.get("GRUPOPARLAMENTARIO"),
                "biografia": row.get("BIOGRAFIA"),
                "estado": "activo" if not row.get("FECHABAJA") else "baja",
            }
        )
    return records


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def _section_one_items(payload: Any) -> Iterator[dict[str, Any]]:
    """Yield item dictionaries found under a section explicitly identified as I."""
    roman_sections = {
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
        "XI", "XII", "XIII", "XIV", "XV",
    }

    def walk(node: Any, section_one: bool = False) -> Iterator[dict[str, Any]]:
        if isinstance(node, dict):
            code = str(node.get("codigo", "")).strip().upper()
            name = node.get("nombre")
            section_name = ""
            if isinstance(name, str):
                match = re.match(
                    r"^\s*(I{1,3}|IV|V?I{0,3}|IX|X{1,3})\s*\.",
                    name,
                    re.IGNORECASE,
                )
                if match:
                    section_name = match.group(1).upper()
                else:
                    match = re.match(
                        r"^\s*secci[oó]n\s+(I{1,3}|IV|V?I{0,3}|IX|X{1,3})\b",
                        name,
                        re.IGNORECASE,
                    )
                    if match:
                        section_name = match.group(1).upper()
            if section_name:
                section_one = section_name == "I"
            elif code in roman_sections:
                section_one = code == "I"

            identifier = node.get("identificador") or node.get("id")
            if section_one and isinstance(identifier, str) and re.fullmatch(r"BOE-A-\d{4}-\d+", identifier):
                yield node
            for value in node.values():
                yield from walk(value, section_one)
        elif isinstance(node, list):
            for item in node:
                yield from walk(item, section_one)

    yield from walk(payload)


def _item_title(item: dict[str, Any]) -> str:
    for key in ("titulo", "title", "tituloDocumento"):
        value = item.get(key)
        if isinstance(value, str):
            return value
    return ""


def _item_urls(item: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    for key in ("url_html", "urlHtml", "url_pdf", "url_pdf_html"):
        value = item.get(key)
        if isinstance(value, str):
            urls.append(value)
        elif isinstance(value, dict):
            for nested in value.values():
                if isinstance(nested, str):
                    urls.append(nested)
    for key, value in item.items():
        if key in {"url_html", "urlHtml", "url_pdf", "url_pdf_html"}:
            continue
        if isinstance(value, str) and "url" in key.casefold():
            urls.append(value)
        elif isinstance(value, dict):
            urls.extend(
                nested
                for nested in value.values()
                if isinstance(nested, str) and nested.startswith(("http://", "https://"))
            )
    return urls


def _approximate_date(value: str | date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise ValueError(f"Fecha aproximada no válida: {value!r}.")


_DISPOSITION_DATE = re.compile(
    r"""
    ^\s*
    (?:real\s+decreto[\-\u2010-\u2015\u2212]ley
      |real\s+decreto\s+legislativo
      |ley\s+org[aá]nica
      |ley)
    \s+\d+\s*/\s*\d{4}\s*,\s*de\s+
    (?P<day>\d{1,2})\s+de\s+
    (?P<month>enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)
    \b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def _disposition_info(title: str) -> tuple[str, date] | None:
    """Read an instrument's own reference and enactment date, not a cited one."""
    reference = extraer_referencia(title)
    match = _DISPOSITION_DATE.search(title)
    if reference is None or match is None:
        return None
    try:
        disposition_date = date(
            int(reference.rsplit("/", 1)[1]),
            _MONTHS[match.group("month").casefold()],
            int(match.group("day")),
        )
    except ValueError:
        return None
    return reference, disposition_date


def _boe_cache_paths(summary_date: date) -> tuple[Path, Path]:
    stem = summary_date.strftime("%Y%m%d")
    return BOE_CACHE_DIR / f"{stem}.json", BOE_CACHE_DIR / f"{stem}.no-summary"


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(content, encoding="utf-8")
    temporary_path.replace(path)


def _is_boe_summary(payload: Any, summary_date: date) -> bool:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return False
    summary = payload["data"].get("sumario")
    if not isinstance(summary, dict) or not isinstance(summary.get("metadatos"), dict):
        return False
    return summary["metadatos"].get("fecha_publicacion") == summary_date.strftime("%Y%m%d")


def _obtener_sumario_boe(
    summary_date: date,
    *,
    permitir_peticion: bool = True,
) -> tuple[dict[str, Any] | None, bool]:
    """Load a cached BOE summary or fetch it; the bool reports a network attempt."""
    cache_path, missing_path = _boe_cache_paths(summary_date)
    if cache_path.is_file():
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Caché BOE inválida para %s: %s", summary_date, exc)
        else:
            if _is_boe_summary(payload, summary_date):
                return payload, False
            LOGGER.warning("La caché BOE de %s tiene una estructura no válida", summary_date)
    if missing_path.is_file():
        return None, False
    if not permitir_peticion:
        return None, False

    url = BOE_SUMARIO_URL.format(date=summary_date.strftime("%Y%m%d"))
    response = _request(
        url,
        accept="application/json",
        allow_not_found=True,
    )
    if response is None:
        return None, True
    if response.status_code == 404:
        try:
            _atomic_write(missing_path, summary_date.isoformat() + "\n")
        except OSError as exc:
            LOGGER.warning("No se pudo guardar la ausencia de sumario %s: %s", summary_date, exc)
        else:
            LOGGER.info("El BOE no publica sumario para %s", summary_date)
        return None, True
    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError) as exc:
        LOGGER.warning("JSON inválido en el sumario BOE %s: %s", url, exc)
        return None, True
    if not _is_boe_summary(payload, summary_date):
        LOGGER.warning("El sumario BOE %s no contiene la estructura esperada", url)
        return None, True
    try:
        _atomic_write(
            cache_path,
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        )
    except OSError as exc:
        LOGGER.warning("No se pudo cachear el sumario BOE %s: %s", summary_date, exc)
    return payload, True


def buscar_datos_publicacion_boe(
    titulo: str,
    fecha_disposicion: str | date | datetime,
    *,
    max_peticiones: int | None = None,
) -> tuple[dict[str, str] | None, int]:
    """Find the earliest unique Section I publication by exact reference and date."""
    if not isinstance(titulo, str) or not titulo.strip():
        return None, 0
    info = _disposition_info(titulo)
    if info is None:
        LOGGER.info("No se busca BOE: el título no es una disposición con fecha propia: %s", titulo)
        return None, 0
    wanted_reference, title_date = info
    try:
        record_date = _approximate_date(fecha_disposicion)
    except (TypeError, ValueError) as exc:
        LOGGER.warning("No se puede buscar la publicación BOE: %s", exc)
        return None, 0
    if title_date != record_date:
        LOGGER.warning(
            "No se busca BOE: la fecha del título (%s) no coincide con la fecha de la norma (%s)",
            title_date,
            record_date,
        )
        return None, 0

    kind = wanted_reference.split(" ", 1)[0]
    window = (
        config.BOE_VENTANA_DIAS_RDL
        if kind == "RDL"
        else config.BOE_VENTANA_DIAS_LEYES
    )
    requested = 0
    for offset in range(window + 1):
        summary_date = title_date + timedelta(days=offset)
        can_request = max_peticiones is None or requested < max_peticiones
        payload, network_request = _obtener_sumario_boe(
            summary_date,
            permitir_peticion=can_request,
        )
        requested += int(network_request)
        if payload is None:
            cache_path, missing_path = _boe_cache_paths(summary_date)
            if missing_path.is_file():
                continue
            if not can_request or not cache_path.is_file():
                LOGGER.info(
                    "Ventana BOE incompleta para %s (%s); falta consultar %s",
                    wanted_reference,
                    title_date,
                    summary_date,
                )
            else:
                LOGGER.warning(
                    "No se pudo verificar el sumario BOE de %s para %s",
                    summary_date,
                    wanted_reference,
                )
            return None, requested

        candidates: list[dict[str, str]] = []
        for item in _section_one_items(payload):
            candidate_title = _item_title(item)
            candidate_info = _disposition_info(candidate_title)
            if candidate_info != (wanted_reference, title_date):
                continue
            identifier = item.get("identificador") or item.get("id")
            if not isinstance(identifier, str) or not re.fullmatch(r"BOE-A-\d{4}-\d+", identifier):
                continue
            html_url = next(
                (
                    candidate
                    for candidate in _item_urls(item)
                    if "html" in candidate.casefold()
                ),
                None,
            )
            official_urls = []
            for candidate in ([html_url] if html_url else _item_urls(item)):
                if not candidate:
                    continue
                candidate = urljoin("https://www.boe.es", candidate)
                parsed = urlparse(candidate)
                if (
                    parsed.scheme == "https"
                    and (parsed.hostname or "").casefold() in {"boe.es", "www.boe.es"}
                ):
                    official_urls.append(candidate)
            if official_urls:
                candidates.append(
                    {
                        "boe_url": official_urls[0],
                        "boe_id": identifier,
                        "boe_fecha": summary_date.isoformat(),
                    }
                )
        if len(candidates) > 1:
            LOGGER.warning(
                "Coincidencia BOE ambigua para %s (%s): %s candidatos en %s",
                wanted_reference,
                title_date,
                [candidate["boe_id"] for candidate in candidates],
                summary_date,
            )
            return None, requested
        if candidates:
            return {
                **candidates[0],
                "boe_detectado_en": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
            }, requested
    LOGGER.info(
        "Sin publicación BOE inequívoca para %s (%s) en ventana de %s días",
        wanted_reference,
        title_date,
        window,
    )
    return None, requested


def buscar_publicacion_boe(
    titulo_o_referencia: str,
    fecha_aprox: str | date | datetime,
) -> str | None:
    """Return a BOE URL only when reference and disposition date match exactly."""
    match, _ = buscar_datos_publicacion_boe(titulo_o_referencia, fecha_aprox)
    return match["boe_url"] if match else None


def obtener_noticias_o_leyes() -> dict[str, Any]:
    """Run the two Congreso sources once and return normalized records and status."""
    reset_congreso_status()
    try:
        leyes = obtener_iniciativas_aprobadas()
        votaciones = obtener_votaciones()
    except (requests.RequestException, ValueError) as exc:
        LOGGER.warning("Fallo al actualizar las fuentes del Congreso: %s", exc)
        return {
            "leyes": [],
            "votaciones": [],
            "ok": False,
            "acceso": obtener_estado_acceso_congreso(),
        }
    return {
        "leyes": leyes,
        "votaciones": votaciones,
        "ok": bool(leyes or votaciones),
        "acceso": obtener_estado_acceso_congreso(),
    }
