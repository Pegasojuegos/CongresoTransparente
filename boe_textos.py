"""Official BOE HTML retrieval, caching, and factual document extraction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

import database

LOGGER = logging.getLogger(__name__)
USER_AGENT = (
    "CongresoTransparente/1.0 "
    "(https://github.com/Pegasojuegos/CongresoTransparente)"
)
BOE_HOSTS = {"boe.es", "www.boe.es"}
BOE_ID_RE = re.compile(r"BOE-A-\d{4}-\d+\Z")
REFERENCE_ID_RE = re.compile(r"BOE-[AB]-\d{4}-\d+")
RELATION_RE = re.compile(
    r"\b(DE(?:ROGA|ROGAN)|MODIFICA(?:N)?|AÑADE|SUPRIME|CITA|"
    r"DE CONFORMIDAD|CORRECCIÓN(?:\s+DE\s+ERRORES)?)\b",
    re.IGNORECASE,
)
DATE_RE = re.compile(r"\b\d{2}/\d{2}/\d{4}\b")


class BOEError(RuntimeError):
    """A BOE page could not be safely retrieved or parsed."""


class BOERobotsDisallowed(BOEError):
    """robots.txt does not allow fetching this URL."""


@dataclass(frozen=True)
class ReferenciaBOE:
    boe_id: str | None
    tipo: str
    texto: str
    grupo: str


@dataclass(frozen=True)
class ClausulaEntradaVigor:
    cita: str
    fecha_calculada: str | None


@dataclass(frozen=True)
class DocumentoBOE:
    boe_id: str
    url: str
    titulo: str
    rango: str | None
    departamento: str | None
    fecha_publicacion: str | None
    materias: tuple[str, ...]
    referencias: tuple[ReferenciaBOE, ...]
    texto: str
    preambulo: str
    indice: tuple[str, ...]
    articulos: tuple[tuple[str, str], ...]
    tiene_preambulo: bool
    n_articulos: int
    cita_objeto: str | None
    entrada_vigor: ClausulaEntradaVigor | None

    def metadata(self) -> dict[str, Any]:
        values = asdict(self)
        values["materias"] = list(self.materias)
        values["referencias"] = [asdict(item) for item in self.referencias]
        values["indice"] = list(self.indice)
        values["articulos"] = [
            {"encabezado": heading, "texto": text}
            for heading, text in self.articulos
        ]
        return values


def _plain(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\u2003", " ").split())


def _normalize_label(value: str) -> str:
    return _plain(value).rstrip(":").casefold()


def _top_level_article_headings(panel: Tag) -> list[Tag]:
    headings: list[Tag] = []
    for heading in panel.select(".articulo"):
        if heading.name not in {"h4", "h5", "h6"}:
            continue
        if heading.find_parent("blockquote") is not None:
            continue
        headings.append(heading)
    return headings


def _section_text(heading: Tag, next_headings: set[int]) -> str:
    parts: list[str] = []
    for node in heading.next_elements:
        if isinstance(node, Tag) and id(node) in next_headings:
            break
        if isinstance(node, NavigableString):
            text = _plain(str(node))
            if text:
                parts.append(text)
    return _plain(" ".join(parts))


def _parse_metadata(soup: BeautifulSoup) -> dict[str, str]:
    result: dict[str, str] = {}
    metadata = soup.select_one(".metadatosDoc .metadatos")
    if metadata:
        for label in metadata.select("dt"):
            value = label.find_next_sibling("dd")
            if value:
                result[_normalize_label(label.get_text(" ", strip=True))] = _plain(
                    value.get_text(" ", strip=True)
                )
    return result


def _analysis_sections(analysis: Tag) -> list[tuple[str, Tag]]:
    sections: list[tuple[str, Tag]] = []
    for heading in analysis.find_all(["h4", "h5", "h6"]):
        content = heading.find_next_sibling("ul")
        if content is not None:
            sections.append((_plain(heading.get_text(" ", strip=True)), content))
    return sections


def _extract_references(
    sections: list[tuple[str, Tag]],
) -> tuple[ReferenciaBOE, ...]:
    found: list[ReferenciaBOE] = []
    for group, listing in sections:
        group_lower = group.casefold()
        if not group_lower.startswith("referencias "):
            continue
        for item in listing.find_all("li", recursive=False):
            text = _plain(item.get_text(" ", strip=True))
            if not text:
                continue
            ids = REFERENCE_ID_RE.findall(text)
            relations = list(dict.fromkeys(match.group(0).upper() for match in RELATION_RE.finditer(text)))
            if not relations:
                relations = ["REFERENCIA"]
            for relation in relations:
                found.append(
                    ReferenciaBOE(
                        boe_id=ids[0] if ids else None,
                        tipo=relation,
                        texto=text,
                        grupo=group,
                    )
                )
    return tuple(found)


def _publication_date(analysis: Tag | None) -> str | None:
    if analysis is None:
        return None
    first_list = analysis.find("ul", recursive=False)
    if first_list is None:
        return None
    text = _plain(first_list.get_text(" ", strip=True))
    match = re.search(
        r"Fecha de publicación:\s*(\d{2}/\d{2}/\d{4})",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None


def _preamble_text(panel: Tag, headings: list[Tag]) -> str:
    if not headings:
        return _plain(panel.get_text(" ", strip=True))
    parts: list[str] = []
    for node in panel.descendants:
        if node is headings[0]:
            break
        if isinstance(node, NavigableString):
            parts.append(str(node))
    return _plain(" ".join(parts))


def _has_preamble(panel: Tag, preamble: str) -> bool:
    full_text = _plain(panel.get_text(" ", strip=True)).casefold()
    if "preámbulo" in full_text or "exposición de motivos" in full_text:
        return True
    return bool(
        preamble
        and re.search(
            r"\b(?:I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII|XIII|XIV|XV|XVI|"
            r"XVII|XVIII|XIX|XX)\.?\s",
            preamble,
        )
    )


def _object_excerpt(sections: tuple[tuple[str, str], ...]) -> str | None:
    for heading, body in sections:
        if not re.match(r"^artículo\b", heading, re.IGNORECASE):
            continue
        if re.search(r"\bobjeto\b", heading, re.IGNORECASE):
            excerpt = (
                body
                if body.casefold().startswith(heading.casefold())
                else f"{heading} {body}"
            )
            return excerpt[:300].rstrip()
        sentence = re.search(
            r"(?:La presente (?:ley|norma|real decreto-ley)|"
            r"Esta ley|Este real decreto-ley)\s+(?:tiene|tendrá)\s+por objeto\b"
            r"[^.]*\.|El objeto de (?:la presente ley|este real decreto-ley)"
            r"\s+es\b[^.]*\.",
            body,
            re.IGNORECASE,
        )
        if sentence:
            return sentence.group(0)[:300].rstrip()
    return None


def _in_force_clause(
    sections: tuple[tuple[str, str], ...], publication_date: str | None
) -> ClausulaEntradaVigor | None:
    for heading, body in sections:
        if not re.match(r"^disposición final\b", heading, re.IGNORECASE):
            continue
        if not re.search(r"entrada en vigor", f"{heading} {body}", re.IGNORECASE):
            continue
        clauses = list(
            re.finditer(
                r"[^.!?]*\bentrará\s+en\s+vigor\b[^.!?]*[.!?]?",
                body,
                re.IGNORECASE,
            )
        )
        if not clauses:
            continue
        quote = _plain(clauses[0].group(0))
        if len(clauses) > 1:
            later_clause = re.search(
                r"\bentrará\s+en\s+vigor\b[^.!?]*[.!?]?",
                clauses[1].group(0),
                re.IGNORECASE,
            )
            if later_clause:
                quote = _plain(quote + " … " + later_clause.group(0))
        quote = quote[:300].rstrip()
        calculated: str | None = None
        normalized = _plain(quote).casefold()
        has_qualification = bool(
            re.search(
                r"\b(?:no obstante|salvo|excepto|con la salvedad|con excepción)\b",
                body,
                re.IGNORECASE,
            )
        )
        if len(clauses) == 1 and not has_qualification and re.fullmatch(
            r"(?:\d+\.\s*)?(?:(?:el|la) presente [^.]+? )?entrará en vigor el día siguiente al de su publicación"
            r"(?: en el «?boletín oficial del estado»?)?[.]?",
            normalized,
        ) and publication_date:
            try:
                calculated = (
                    date.fromisoformat(publication_date) + timedelta(days=1)
                ).isoformat()
            except ValueError:
                calculated = None
        return ClausulaEntradaVigor(cita=quote, fecha_calculada=calculated)
    return None


def parse_boe_html(html: bytes | str, boe_id: str, url: str) -> DocumentoBOE:
    if not BOE_ID_RE.fullmatch(boe_id):
        raise ValueError(f"Identificador BOE no válido: {boe_id!r}")
    soup = BeautifulSoup(html, "html.parser")
    panel = soup.select_one("#DOdocText")
    if panel is None:
        raise BOEError(f"{boe_id}: el HTML no contiene #DOdocText.")
    analysis = soup.select_one(".analisisDoc")
    if analysis is None:
        raise BOEError(f"{boe_id}: el HTML no contiene .analisisDoc.")

    metadata = _parse_metadata(soup)
    first_list = analysis.find("ul", recursive=False)
    basic = _plain(first_list.get_text(" ", strip=True)) if first_list else ""
    range_match = re.search(r"\bRango:\s*(.*?)\s+Fecha de disposición:", basic)
    range_name = _plain(range_match.group(1)) if range_match else None
    sections = _analysis_sections(analysis)
    matters: list[str] = []
    for label, listing in sections:
        if label.casefold() == "materias":
            matters = [
                _plain(item.get_text(" ", strip=True))
                for item in listing.find_all("li", recursive=False)
                if _plain(item.get_text(" ", strip=True))
            ]
            break

    headings = _top_level_article_headings(panel)
    heading_ids = {id(heading) for heading in headings}
    article_sections: list[tuple[str, str]] = []
    for index, heading in enumerate(headings):
        body = _section_text(
            heading,
            {id(item) for item in headings[index + 1 :]} | heading_ids,
        )
        title = _plain(heading.get_text(" ", strip=True))
        article_sections.append((title, body))

    document_text = "\n\n".join(
        _plain(part) for part in panel.stripped_strings if _plain(part)
    )
    preamble = _preamble_text(panel, headings)
    article_index = tuple(title for title, _ in article_sections)
    title_element = panel.find(["h1", "h2"])
    title = _plain(title_element.get_text(" ", strip=True)) if title_element else ""
    if not title:
        title = _plain(soup.title.get_text(" ", strip=True)) if soup.title else boe_id

    return DocumentoBOE(
        boe_id=boe_id,
        url=url,
        titulo=title,
        rango=range_name,
        departamento=metadata.get("departamento"),
        fecha_publicacion=_publication_date(analysis),
        materias=tuple(matters),
        referencias=_extract_references(sections),
        texto=document_text,
        preambulo=preamble,
        indice=article_index,
        articulos=tuple(article_sections),
        tiene_preambulo=_has_preamble(panel, preamble),
        n_articulos=sum(
            1
            for heading, _ in article_sections
            if re.match(r"^Artículo\b", heading, re.IGNORECASE)
        ),
        cita_objeto=_object_excerpt(tuple(article_sections)),
        entrada_vigor=_in_force_clause(
            tuple(article_sections), _publication_date(analysis)
        ),
    )


def _canonical_boe_url(boe_id: str) -> str:
    return f"https://www.boe.es/diario_boe/txt.php?id={boe_id}"


def _validate_boe_url(url: str, boe_id: str) -> None:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in BOE_HOSTS
        or parsed.path != "/diario_boe/txt.php"
        or query.get("id") != [boe_id]
        or not BOE_ID_RE.fullmatch(boe_id)
    ):
        raise BOEError("Solo se permiten URL oficiales BOE txt.php con el ID esperado.")


class BOEClient:
    """Fetch and retain official BOE HTML while enforcing its current robots rules."""

    def __init__(
        self,
        cache_dir: str | Path = "data/cache/boe_textos",
        *,
        session: requests.Session | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        database_module: Any = database,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = session or requests.Session()
        self.clock = clock
        self.sleep = sleep
        self.database = database_module
        self._last_request: float | None = None
        self._robots_day: str | None = None
        self._robots: RobotFileParser | None = None
        self._lock = threading.Lock()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _rate_limit(self) -> None:
        with self._lock:
            now = self.clock()
            if self._last_request is not None:
                delay = 1.1 - (now - self._last_request)
                if delay > 0:
                    self.sleep(delay)
            self._last_request = self.clock()

    def ensure_daily_robots(self, today: date | None = None) -> str:
        day = (today or date.today()).isoformat()
        if self._robots_day == day and self._robots is not None:
            return self._robots_hash
        robots_url = "https://www.boe.es/robots.txt"
        cache_file = self.cache_dir / f"robots-{day}.txt"
        metadata_file = self.cache_dir / f"robots-{day}.json"
        if cache_file.exists() and metadata_file.exists():
            contents = cache_file.read_bytes()
        else:
            self._rate_limit()
            try:
                response = self.session.get(robots_url, timeout=20)
            except requests.RequestException as exc:
                raise BOEError(f"No se pudo consultar robots.txt del BOE: {exc}") from exc
            if response.status_code != 200:
                raise BOEError(
                    f"robots.txt del BOE respondió HTTP {response.status_code}; "
                    "se bloquean descargas hasta poder verificar las reglas."
                )
            contents = response.content
            cache_file.write_bytes(contents)
            metadata_file.write_text(
                json.dumps(
                    {
                        "url": robots_url,
                        "user_agent": USER_AGENT,
                        "consultado_en": datetime.now(timezone.utc).isoformat(),
                        "sha256": hashlib.sha256(contents).hexdigest(),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        parser = RobotFileParser(robots_url)
        parser.parse(contents.decode("utf-8", errors="replace").splitlines())
        self._robots = parser
        self._robots_day = day
        self._robots_hash = hashlib.sha256(contents).hexdigest()
        return self._robots_hash

    def _is_allowed(self, url: str, today: date | None = None) -> bool:
        self.ensure_daily_robots(today)
        assert self._robots is not None
        return self._robots.can_fetch(USER_AGENT, url)

    def get_document(
        self,
        boe_id: str,
        url: str | None = None,
        *,
        refresh: bool = False,
        today: date | None = None,
    ) -> tuple[DocumentoBOE, bytes, str, Path]:
        target_url = url or _canonical_boe_url(boe_id)
        _validate_boe_url(target_url, boe_id)
        self.ensure_daily_robots(today)
        body_path = self.cache_dir / f"boe-{boe_id}.html"
        db_row = self.database.obtener_texto_boe(boe_id)
        cached_path = Path(db_row["ruta_cache"]) if db_row else body_path
        if not refresh and cached_path.is_file():
            content = cached_path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
        else:
            if not self._is_allowed(target_url, today):
                raise BOERobotsDisallowed(
                    f"robots.txt del BOE no permite descargar {target_url}"
                )
            self._rate_limit()
            try:
                response = self.session.get(target_url, timeout=30)
                response.raise_for_status()
            except requests.RequestException as exc:
                raise BOEError(f"No se pudo descargar el texto del BOE: {exc}") from exc
            content = response.content
            digest = hashlib.sha256(content).hexdigest()
            temporary = body_path.with_suffix(".html.tmp")
            temporary.write_bytes(content)
            temporary.replace(body_path)
            cached_path = body_path

        document = parse_boe_html(content, boe_id, target_url)
        cached_at = datetime.fromtimestamp(
            cached_path.stat().st_mtime, timezone.utc
        ).isoformat(timespec="seconds")
        self.database.guardar_texto_boe(
            {
                "boe_id": boe_id,
                "url": target_url,
                "hash": digest,
                "descargado_en": (
                    db_row["descargado_en"]
                    if db_row and digest == db_row["hash"]
                    else cached_at
                ),
                "tamano": len(content),
                "ruta_cache": str(cached_path.resolve()),
                "tiene_preambulo": document.tiene_preambulo,
                "n_articulos": document.n_articulos,
            }
        )
        return document, content, digest, cached_path
