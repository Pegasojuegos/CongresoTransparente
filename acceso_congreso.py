"""Acceso controlado y polite a las fuentes publicas del Congreso."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import shutil
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, RLock
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

import requests

import config

LOGGER = logging.getLogger(__name__)

USER_AGENT = "CongresoTransparente/1.0 (+https://github.com/Pegasojuegos/CongresoTransparente)"
ESTADO_PATH = Path("data/estado_acceso.json")
CACHE_DIR = Path("data/cache/congreso")
ROBOTS_URL = "https://www.congreso.es/robots.txt"
CHALLENGE_RE = re.compile(r"captcha|recaptcha|hcaptcha|challenge|are you human|security check", re.I)


@dataclass(frozen=True)
class Resultado:
    status: int
    contenido: bytes
    transporte: str
    ts: str
    referencia_bloqueo: str | None = None


class TransporteRequests:
    def __init__(self, session: requests.Session | None = None, sleeper=None, monotonic=None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.sleeper = sleeper or time.sleep
        self.monotonic = monotonic or time.monotonic
        self._last_request: float | None = None

    def obtener(self, url: str, tipo: str, referer: str | None = None) -> Resultado:
        if self._last_request is not None:
            espera = max(4.0 - (self.monotonic() - self._last_request), 0)
            if espera:
                self.sleeper(espera)
        try:
            respuesta = self.session.get(
                url,
                headers={"Accept": _accept(tipo), "Referer": referer} if referer else {"Accept": _accept(tipo)},
                timeout=config.REQUEST_TIMEOUT,
            )
        except requests.RequestException as exc:
            LOGGER.warning("Error de red al consultar %s: %s", url, exc)
            self._last_request = self.monotonic()
            return Resultado(
                0,
                b"",
                "requests",
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                None,
            )
        self._last_request = self.monotonic()
        contenido = respuesta.content
        texto = respuesta.text or ""
        referencia = extraer_referencia(texto) or respuesta.headers.get("X-Akamai-Reference")
        return Resultado(
            respuesta.status_code,
            contenido,
            "requests",
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            referencia if bloqueo(respuesta.status_code, texto) else None,
        )


class TransporteNavegador:
    def __init__(self, puerto: int | None = None, perfil: Path | None = None, sleeper=None, now=None):
        self.puerto = puerto or int(config.NAV_CDP_PORT)
        self.perfil = perfil or Path(config.NAV_PERFIL)
        self.sleeper = sleeper or time.sleep
        self.now = now or time.time
        self._lock = RLock()
        self._proceso: subprocess.Popen | None = None
        self._navegador = None
        self._contexto = None
        self._pagina = None
        self._last_activity = 0.0

    def disponible(self) -> tuple[bool, str]:
        if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
            return False, "No hay pantalla: falta DISPLAY o WAYLAND_DISPLAY."
        if shutil.which("flatpak") is None:
            return False, "No está instalado flatpak."
        result = subprocess.run(
            ["flatpak", "info", "com.brave.Browser"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            return False, "Falta la aplicación Flatpak com.brave.Browser."
        return True, ""

    def _esperar_cdp(self, timeout: float = 40.0) -> bool:
        fin = time.monotonic() + timeout
        url = f"http://127.0.0.1:{self.puerto}/json/version"
        while time.monotonic() < fin:
            try:
                with urllib.request.urlopen(url, timeout=2) as response:
                    if response.status == 200:
                        return True
            except Exception:
                time.sleep(1)
        return False

    def _conectar_cdp(self) -> str:
        try:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
            self._navegador = self._playwright.chromium.connect_over_cdp(
                f"http://127.0.0.1:{self.puerto}"
            )
            contextos = self._navegador.contexts
            self._contexto = contextos[0] if contextos else self._navegador.new_context()
            paginas = self._contexto.pages
            self._pagina = paginas[0] if paginas else self._contexto.new_page()
            return ""
        except Exception as exc:
            return f"No se pudo conectar Brave por CDP: {exc}"

    def _abrir(self) -> str:
        ok, motivo = self.disponible()
        if not ok:
            return motivo
        if self._last_activity and self.now() - self._last_activity >= config.NAV_IDLE_CIERRE_MIN * 60:
            self.cerrar_sesion()
        if self._esperar_cdp(timeout=1):
            return self._conectar_cdp()
        self.perfil.mkdir(parents=True, exist_ok=True)
        comando = config.NAV_COMANDO.split()
        comando.extend([
            f"--remote-debugging-port={self.puerto}",
            f"--user-data-dir={self.perfil}",
            "--no-first-run",
            "--no-default-browser-check",
            "about:blank",
        ])
        try:
            self._proceso = subprocess.Popen(
                comando,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            return f"No se pudo lanzar Brave: {exc}"
        if not self._esperar_cdp():
            if self._proceso.poll() is None:
                self._proceso.terminate()
                self._proceso.wait(timeout=5)
            self._proceso = None
            return "Brave no abrió el puerto CDP; no se continuó."

        try:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
            self._navegador = self._playwright.chromium.connect_over_cdp(
                f"http://127.0.0.1:{self.puerto}"
            )
            contextos = self._navegador.contexts
            self._contexto = contextos[0] if contextos else self._navegador.new_context()
            paginas = self._contexto.pages
            self._pagina = paginas[0] if paginas else self._contexto.new_page()
        except Exception as exc:
            return f"No se pudo conectar Brave por CDP: {exc}"
        return ""

    def obtener(self, url: str, tipo: str, referer: str | None = None) -> Resultado:
        with self._lock:
            motivo = self._abrir()
            if motivo:
                return Resultado(0, b"", "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)
            espera = random.lognormvariate(
                max(0.0, __import__("math").log(max(config.NAV_RETARDO_MIN, 4))),
                0.35,
            )
            espera = min(max(espera, max(config.NAV_RETARDO_MIN, 4)), config.NAV_RETARDO_MAX)
            self.sleeper(espera)
            try:
                if url.lower().endswith(".csv"):
                    contenido = self._fetch_mismo_origen(url)
                    status = 200 if contenido else 0
                    texto = contenido.decode("utf-8", errors="replace")
                    referencia = extraer_referencia(texto)
                    self._last_activity = self.now()
                    return Resultado(status, contenido, "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), referencia if bloqueo(status, texto) else None)
                if tipo == "zip" or url.lower().endswith((".pdf", ".zip", ".csv")):
                    return self._descarga_navegador(url, tipo, referer)
                respuesta = self._pagina.goto(
                    url,
                    wait_until="domcontentloaded",
                    referer=referer,
                )
                status = respuesta.status if respuesta else self._pagina.evaluate("window.performance.getEntries().length > 0 ? 200 : 0")
                contenido = respuesta.body() if respuesta else b""
                if not contenido:
                    contenido = self._fetch_mismo_origen(url)
                texto = contenido.decode("utf-8", errors="replace")
                referencia = extraer_referencia(texto)
                self._last_activity = self.now()
                return Resultado(status, contenido, "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), referencia if bloqueo(status, texto) else None)
            except Exception as exc:
                LOGGER.error("No se pudo obtener %s con Brave: %s", url, exc)
                return Resultado(0, b"", "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)

    def _fetch_mismo_origen(self, url: str) -> bytes:
        if not self._pagina:
            return b""
        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        actual = self._pagina.evaluate("location.origin")
        if actual != base:
            return b""
        valor = self._pagina.evaluate(
            """async (url) => {
                const r = await fetch(url, {credentials: 'include'});
                return Array.from(new Uint8Array(await r.arrayBuffer()));
            }""",
            url,
        )
        return bytes(valor)

    def _descarga_navegador(self, url: str, tipo: str, referer: str | None) -> Resultado:
        try:
            with self._pagina.expect_download(timeout=30000) as descarga_info:
                self._pagina.goto(url, wait_until="domcontentloaded", referer=referer)
            descarga = descarga_info.value
            destino = descarga.path()
            contenido = Path(destino).read_bytes() if destino else b""
            status = 200 if contenido else 0
            self._last_activity = self.now()
            return Resultado(status, contenido, "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)
        except Exception:
            respuesta = self._pagina.goto(url, wait_until="domcontentloaded", referer=referer)
            contenido = respuesta.body() if respuesta else b""
            status = respuesta.status if respuesta else 0
            self._last_activity = self.now()
            return Resultado(status, contenido, "navegador", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)

    def cerrar_sesion(self) -> None:
        with self._lock:
            if self._contexto is not None and self._proceso is not None:
                try:
                    self._contexto.close()
                except Exception:
                    pass
            self._pagina = None
            self._contexto = None
            self._navegador = None
            if getattr(self, "_playwright", None):
                try:
                    self._playwright.stop()
                except Exception:
                    pass
                self._playwright = None
            if self._proceso is not None:
                if self._proceso.poll() is None:
                    self._proceso.terminate()
                    try:
                        self._proceso.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self._proceso.kill()
                self._proceso = None


def _accept(tipo: str) -> str:
    return {
        "html": "text/html",
        "json": "application/json",
        "xml": "application/xml,text/xml",
        "pdf": "application/pdf",
        "zip": "application/zip",
    }.get(tipo, "*/*")


def extraer_referencia(texto: str) -> str | None:
    match = re.search(r"Reference\s*#\s*([0-9.]+)", texto or "", re.I)
    return f"Reference #{match.group(1)}" if match else None


def bloqueo(status: int, texto: str) -> bool:
    lower = (texto or "").lower()
    return status in (403, 429) or "access denied" in lower or "errors.edgesuite.net" in lower or bool(CHALLENGE_RE.search(lower))


def _estado_defecto() -> dict:
    hoy = date.today().isoformat()
    return {
        "transporte_actual": "requests",
        "ultimo_sondeo_requests": None,
        "ultimo_exito": None,
        "ultimo_fallo": None,
        "bloqueos_consecutivos": 0,
        "referencia_bloqueo": None,
        "navegaciones_hoy": {"fecha": hoy, "contador": 0},
        "acceso_bloqueado": False,
        "bloqueado_hasta": None,
        "navegador_motivo": None,
    }


def cargar_estado(path: Path = ESTADO_PATH) -> dict:
    try:
        if path.exists():
            estado = json.loads(path.read_text(encoding="utf-8"))
            defecto = _estado_defecto()
            defecto.update(estado)
            return defecto
    except (OSError, json.JSONDecodeError):
        LOGGER.exception("No se pudo leer el estado persistente de acceso")
    return _estado_defecto()


def guardar_estado(estado: dict, path: Path = ESTADO_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class GestorAcceso:
    def __init__(
        self,
        requests_transport: TransporteRequests | None = None,
        navegador_transport: TransporteNavegador | None = None,
        estado_path: Path = ESTADO_PATH,
        cache_dir: Path = CACHE_DIR,
        clock=None,
        sleeper=None,
        rng=None,
    ):
        self.requests = requests_transport or TransporteRequests()
        self.navegador = navegador_transport or TransporteNavegador()
        self.estado_path = estado_path
        self.cache_dir = cache_dir
        self.now = clock or (lambda: datetime.now(timezone.utc))
        self.sleeper = sleeper or time.sleep
        self.rng = rng or random
        self.estado = cargar_estado(self.estado_path)
        self._lock = Lock()
        self._presupuesto_ciclo = int(getattr(config, "NAV_MAX_CICLO", 20))
        self._gastas_ciclo = 0
        self._robots_cache: dict[str, str] = {}
        self._robots: RobotFileParser | None = None
        self._navegaciones_lote = 0
        self._objetivo_lote = self.rng.randint(config.NAV_LOTE_MIN, config.NAV_LOTE_MAX)

    def estado_publico(self) -> dict:
        with self._lock:
            estado = dict(self.estado)
            estado["navegaciones_hoy"] = dict(estado.get("navegaciones_hoy") or {})
            ok, motivo = self.navegador.disponible()
            if not ok:
                estado["navegador_motivo"] = motivo
            return estado

    def sondear_requests(self) -> Resultado:
        return self.requests.obtener(ROBOTS_URL, "html")

    def obtener(self, url: str, tipo: str, referer: str | None = None) -> Resultado:
        if urlparse(url).hostname not in {"congreso.es", "www.congreso.es"}:
            raise ValueError("acceso_congreso.obtener solo acepta URLs de congreso.es")
        tipo = tipo.lower()
        if tipo not in {"html", "json", "xml", "pdf", "zip"}:
            raise ValueError("tipo debe ser html, json, xml, pdf o zip")
        with self._lock:
            return self._obtener(url, tipo, referer)

    def _obtener(self, url: str, tipo: str, referer: str | None) -> Resultado:
        if self.estado.get("acceso_bloqueado"):
            return Resultado(403, b"", "ninguno", self.now().isoformat(timespec="seconds"), self.estado.get("referencia_bloqueo"))
        bloqueado_hasta = self.estado.get("bloqueado_hasta")
        if bloqueado_hasta:
            try:
                hasta = datetime.fromisoformat(bloqueado_hasta)
                if hasta.tzinfo is None:
                    hasta = hasta.replace(tzinfo=timezone.utc)
                if self.now() < hasta:
                    return Resultado(429, b"", self.estado.get("transporte_actual", "navegador"), self.now().isoformat(timespec="seconds"), self.estado.get("referencia_bloqueo"))
            except ValueError:
                pass
        if not self._ventana_permitida():
            return Resultado(423, b"", self.estado.get("transporte_actual", "requests"), self.now().isoformat(timespec="seconds"), None)
        if self._gastas_ciclo >= self._presupuesto_ciclo:
            LOGGER.info("Presupuesto del ciclo agotado; operación aplazada")
            return Resultado(425, b"", self.estado.get("transporte_actual", "requests"), self.now().isoformat(timespec="seconds"), None)

        hoy = self.now().date().isoformat()
        nav = self.estado.setdefault("navegaciones_hoy", {"fecha": hoy, "contador": 0})
        if nav.get("fecha") != hoy:
            nav = {"fecha": hoy, "contador": 0}
            self.estado["navegaciones_hoy"] = nav
        if int(nav.get("contador", 0)) >= int(config.NAV_MAX_DIA):
            LOGGER.info("Máximo diario del Congreso alcanzado; operación aplazada")
            return Resultado(425, b"", self.estado.get("transporte_actual", "requests"), self.now().isoformat(timespec="seconds"), None)

        cacheado = self._leer_cache(url, tipo)
        if cacheado is not None:
            return cacheado

        modo = getattr(config, "ACCESO_CONGRESO", "auto")
        actual = self.estado.get("transporte_actual", "requests")
        resultado: Resultado
        if modo == "requests":
            resultado = self.requests.obtener(url, tipo, referer)
            if bloqueo(resultado.status, resultado.contenido.decode("utf-8", errors="replace")):
                self._registrar_bloqueo(resultado, "requests")
        elif modo == "navegador":
            resultado = self._obtener_navegador(url, tipo, referer)
        elif actual == "navegador":
            sondeo = self._sondear_si_toca()
            if sondeo is not None and sondeo.status == 200:
                actual = "requests"
                self.estado["transporte_actual"] = "requests"
                guardar_estado(self.estado, self.estado_path)
                resultado = self.requests.obtener(url, tipo, referer)
                if bloqueo(resultado.status, resultado.contenido.decode("utf-8", errors="replace")):
                    self._registrar_bloqueo(resultado, "requests")
                    self.estado["transporte_actual"] = "navegador"
                    guardar_estado(self.estado, self.estado_path)
                    resultado = self._obtener_navegador(url, tipo, referer)
            else:
                resultado = self._obtener_navegador(url, tipo, referer)
        else:
            resultado = self.requests.obtener(url, tipo, referer)
            texto = resultado.contenido.decode("utf-8", errors="replace")
            if bloqueo(resultado.status, texto):
                self._registrar_bloqueo(resultado, "requests")
                self.estado["transporte_actual"] = "navegador"
                guardar_estado(self.estado, self.estado_path)
                LOGGER.warning("Akamai bloqueó requests; respaldo único con navegador. Referencia: %s", resultado.referencia_bloqueo or "No disponible")
                resultado = self._obtener_navegador(url, tipo, referer)

        if resultado.status >= 200 and resultado.status < 300 and resultado.contenido:
            self.estado["ultimo_exito"] = resultado.ts
            self.estado["bloqueos_consecutivos"] = 0
            self.estado["referencia_bloqueo"] = None
            self.estado["bloqueado_hasta"] = None
            nav["contador"] = int(nav.get("contador", 0)) + 1
            self._gastas_ciclo += 1
            self._navegaciones_lote += 1
            if self._navegaciones_lote >= self._objetivo_lote:
                pausa = self.rng.randint(config.NAV_PAUSA_LOTE_MIN, config.NAV_PAUSA_LOTE_MAX)
                LOGGER.info("Pausa humana por lote: %s segundos", pausa)
                self.sleeper(pausa)
                self._navegaciones_lote = 0
                self._objetivo_lote = self.rng.randint(config.NAV_LOTE_MIN, config.NAV_LOTE_MAX)
            guardar_estado(self.estado, self.estado_path)
            self._guardar_cache(url, tipo, resultado)
        elif bloqueo(resultado.status, resultado.contenido.decode("utf-8", errors="replace")):
            if resultado.transporte == "navegador":
                self._registrar_bloqueo_navegador(resultado)
            else:
                self._registrar_bloqueo(resultado, resultado.transporte)
        return resultado

    def _obtener_navegador(self, url: str, tipo: str, referer: str | None) -> Resultado:
        ok, motivo = self.navegador.disponible()
        if not ok:
            if not self.estado.get("navegador_motivo"):
                LOGGER.warning("Navegador no disponible: %s", motivo)
            self.estado["navegador_motivo"] = motivo
            guardar_estado(self.estado, self.estado_path)
            return Resultado(0, b"", "navegador", self.now().isoformat(timespec="seconds"), None)
        resultado = self.navegador.obtener(url, tipo, referer)
        texto = resultado.contenido.decode("utf-8", errors="replace")
        if not resultado.status and not texto:
            return resultado
        return resultado

    def _sondear_si_toca(self) -> Resultado | None:
        ultimo = self.estado.get("ultimo_sondeo_requests")
        ahora = self.now()
        if ultimo:
            try:
                fecha = datetime.fromisoformat(ultimo)
                if fecha.tzinfo is None:
                    fecha = fecha.replace(tzinfo=timezone.utc)
                if ahora - fecha < timedelta(hours=int(config.SONDEO_REQUESTS_HORAS)):
                    return None
            except ValueError:
                pass
        resultado = self.requests.obtener(ROBOTS_URL, "html")
        self.estado["ultimo_sondeo_requests"] = resultado.ts
        texto = resultado.contenido.decode("utf-8", errors="replace")
        if resultado.status == 200 and "access denied" not in texto.lower() and not bloqueo(resultado.status, texto):
            LOGGER.info("Sondeo diario: robots.txt respondió 200; se vuelve a requests")
        else:
            LOGGER.info("Sondeo diario sin recuperación; se mantiene navegador")
        guardar_estado(self.estado, self.estado_path)
        return resultado

    def _ventana_permitida(self) -> bool:
        hora = self.now().astimezone(ZoneInfo("Europe/Madrid")).hour
        inicio = int(config.NAV_VENTANA_INICIO)
        fin = int(config.NAV_VENTANA_FIN)
        return inicio <= hora < fin

    def _leer_cache(self, url: str, tipo: str) -> Resultado | None:
        if tipo == "html":
            match = re.search(r"targetDate=(\d{2})%2F(\d{2})%2F(\d{4})|targetDate=(\d{2}/\d{2}/\d{4})", url)
            raw = None
            if match:
                raw = match.group(4) or f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
            if raw:
                try:
                    fecha = datetime.strptime(raw, "%d/%m/%Y").date()
                    if (date.today() - fecha).days < 30:
                        return None
                except ValueError:
                    pass
        ruta = self.cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.{tipo}"
        if ruta.is_file():
            LOGGER.debug("Contenido servido desde caché: %s", ruta)
            return Resultado(200, ruta.read_bytes(), "cache", datetime.now(timezone.utc).isoformat(timespec="seconds"), None)
        return None

    def _guardar_cache(self, url: str, tipo: str, resultado: Resultado) -> None:
        if tipo == "html":
            match = re.search(r"targetDate=(\d{2})%2F(\d{2})%2F(\d{4})|targetDate=(\d{2}/\d{2}/\d{4})", url)
            raw = None
            if match:
                raw = match.group(4) or f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
            if raw:
                try:
                    fecha = datetime.strptime(raw, "%d/%m/%Y").date()
                    if (date.today() - fecha).days < 30:
                        return
                except ValueError:
                    pass
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        ruta = self.cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.{tipo}"
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_bytes(resultado.contenido)
        os.replace(tmp, ruta)

    def _registrar_bloqueo(self, resultado: Resultado, transporte: str) -> None:
        referencia_anterior = self.estado.get("referencia_bloqueo")
        self.estado["ultimo_fallo"] = resultado.ts
        self.estado["referencia_bloqueo"] = resultado.referencia_bloqueo
        if referencia_anterior != resultado.referencia_bloqueo:
            LOGGER.warning("Bloqueo Akamai en %s. HTTP %s. Referencia: %s", transporte, resultado.status, resultado.referencia_bloqueo or "No disponible")
        self.estado["bloqueos_consecutivos"] = int(self.estado.get("bloqueos_consecutivos", 0)) + 1
        guardar_estado(self.estado, self.estado_path)

    def _registrar_bloqueo_navegador(self, resultado: Resultado) -> None:
        incidencias = int(self.estado.get("bloqueos_consecutivos", 0))
        horas = (1, 3, 6, 24)[min(max(incidencias, 0), 3)]
        bloqueado_hasta = self.now() + timedelta(hours=horas)
        self.estado["bloqueos_consecutivos"] = incidencias + 1
        self.estado["ultimo_fallo"] = resultado.ts
        self.estado["referencia_bloqueo"] = resultado.referencia_bloqueo
        self.estado["bloqueado_hasta"] = bloqueado_hasta.isoformat(timespec="seconds")
        if incidencias + 1 >= 3:
            self.estado["acceso_bloqueado"] = True
        guardar_estado(self.estado, self.estado_path)
        LOGGER.warning("Bloqueo del navegador. Espera %s h. Referencia: %s", horas, resultado.referencia_bloqueo or "No disponible")
        try:
            self.navegador.cerrar_sesion()
        except Exception:
            pass

    def reanudar_manual(self) -> None:
        self.estado["acceso_bloqueado"] = False
        self.estado["bloqueado_hasta"] = None
        self.estado["bloqueos_consecutivos"] = 0
        guardar_estado(self.estado, self.estado_path)


_GESTOR = GestorAcceso()


def obtener(url: str, tipo: str, referer: str | None = None) -> Resultado:
    return _GESTOR.obtener(url, tipo, referer)


def estado_acceso() -> dict:
    return _GESTOR.estado_publico()
