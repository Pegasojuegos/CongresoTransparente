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
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any, Iterator
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup, Tag

import config

LOGGER = logging.getLogger(__name__)

INICIATIVAS_INDEX_URL = "https://www.congreso.es/es/opendata/iniciativas"
VOTACIONES_URL = "https://www.congreso.es/opendata/votaciones"
BOE_SUMARIO_URL = "https://boe.es/datosabiertos/api/boe/sumario/{date}"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_SESSION: requests.Session | None = None
_SESSION_LOCK = threading.Lock()
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST_BY_HOST: dict[str, float] = {}
_ROBOTS_BY_HOST: dict[str, RobotFileParser | None] = {}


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


def _request(url: str, *, accept: str = "text/html,application/json") -> requests.Response | None:
    """Fetch one URL politely; a denied or unavailable robots.txt blocks its host."""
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
                    LOGGER.warning(
                        "No se pudo consultar robots.txt en %s (HTTP %s); se permite continuar",
                        robots_url,
                        robots_response.status_code,
                    )
            except requests.RequestException:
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
                timeout=config.REQUEST_TIMEOUT,
            )
            _LAST_REQUEST_BY_HOST[host] = time.monotonic()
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

        sessions: dict[int, tuple[int, str, str]] = {}
        records: list[dict[str, Any]] = []
        current_session: tuple[int, str, str] | None = None
        recognized = False
        for element in container.find_all(["h3", "h5"]):
            if element.name == "h3":
                if re.search(r"Sesión\s+Plenaria\s+número", _text(element), re.IGNORECASE):
                    recognized = True
                    current_session = _find_session_details(element)
                    if current_session is None:
                        raise ValueError("Sesión sin número, fecha o enlace ZIP reconocible")
                    sessions[current_session[0]] = current_session
            elif "con_est" in (element.get("class") or []):
                recognized = True
                if current_session is None:
                    raise ValueError("Votación sin una sesión anterior")
                record = _vote_record(element, current_session, base_url)
                if record is None:
                    raise ValueError("Votación sin expediente, recuentos o enlace de detalle")
                records.append(record)

        if not recognized or not sessions or not records:
            raise ValueError("La página no contiene sesiones y votaciones reconocibles")
        return records
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        LOGGER.warning("Estructura HTML de votaciones no reconocida: %s", exc)
        return []


def obtener_votaciones() -> list[dict[str, Any]]:
    response = _request(VOTACIONES_URL)
    if response is None:
        return []
    return parsear_votaciones_html(response.text, VOTACIONES_URL)


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def _is_section_one(section: str) -> bool:
    normalized = _normalize_text(section)
    return bool(
        re.search(r"(?:^|\s)(?:seccion\s+i|seccion\s+1|i|1)(?:$|\s)", normalized)
    )


def _section_one_items(payload: Any) -> Iterator[dict[str, Any]]:
    """Yield item dictionaries found under a section explicitly identified as I."""
    def walk(node: Any, section_one: bool = False) -> Iterator[dict[str, Any]]:
        if isinstance(node, dict):
            section_label = " ".join(
                str(node.get(key, ""))
                for key in ("codigo", "nombre", "titulo", "seccion")
                if isinstance(node.get(key), (str, int))
            )
            section_one = section_one or _is_section_one(section_label)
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
    for key, value in item.items():
        if isinstance(value, str) and (
            "url" in key.casefold() or value.startswith("https://www.boe.es/")
        ):
            urls.append(value)
        elif isinstance(value, dict):
            for nested in value.values():
                if isinstance(nested, str) and nested.startswith(("http://", "https://")):
                    urls.append(nested)
    return urls


def _clear_title_match(wanted: str, candidate: str) -> bool:
    normalized_wanted = _normalize_text(wanted)
    normalized_candidate = _normalize_text(candidate)
    if not normalized_wanted or not normalized_candidate:
        return False
    if normalized_wanted in normalized_candidate or normalized_candidate in normalized_wanted:
        return True
    return SequenceMatcher(None, normalized_wanted, normalized_candidate).ratio() >= 0.96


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


def buscar_publicacion_boe(titulo_o_referencia: str, fecha_aprox: str | date | datetime) -> str | None:
    """Return a BOE URL only for a clear Section I title or BOE-ID match."""
    if not isinstance(titulo_o_referencia, str) or not titulo_o_referencia.strip():
        return None
    try:
        center = _approximate_date(fecha_aprox)
    except (TypeError, ValueError) as exc:
        LOGGER.warning("No se puede buscar la publicación BOE: %s", exc)
        return None

    reference_match = re.search(r"BOE-A-\d{4}-\d+", titulo_o_referencia, re.IGNORECASE)
    wanted_id = reference_match.group(0).upper() if reference_match else None
    for offset in range(-2, 3):
        summary_date = center + timedelta(days=offset)
        url = BOE_SUMARIO_URL.format(date=summary_date.strftime("%Y%m%d"))
        response = _request(url, accept="application/json")
        if response is None:
            continue
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            LOGGER.warning("JSON inválido en el sumario BOE %s: %s", url, exc)
            continue

        for item in _section_one_items(payload):
            identifier = item.get("identificador") or item.get("id")
            title = _item_title(item)
            matches = (
                wanted_id is not None and isinstance(identifier, str) and identifier.upper() == wanted_id
            ) or (wanted_id is None and _clear_title_match(titulo_o_referencia, title))
            if not matches:
                continue
            official_urls = []
            for candidate in _item_urls(item):
                if candidate.startswith("/"):
                    candidate = urljoin("https://www.boe.es", candidate)
                if urlparse(candidate).scheme in {"http", "https"} and "boe.es" in urlparse(candidate).netloc:
                    official_urls.append(candidate)
            if official_urls:
                return official_urls[0]
    return None


def obtener_noticias_o_leyes() -> dict[str, Any]:
    """Run the two Congreso sources once and return normalized records and status."""
    try:
        leyes = obtener_iniciativas_aprobadas()
        votaciones = obtener_votaciones()
    except (requests.RequestException, ValueError) as exc:
        LOGGER.warning("Fallo al actualizar las fuentes del Congreso: %s", exc)
        return {"leyes": [], "votaciones": [], "ok": False}
    return {
        "leyes": leyes,
        "votaciones": votaciones,
        "ok": bool(leyes or votaciones),
    }
