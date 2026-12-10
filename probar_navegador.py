"""Prueba única y lenta de acceso al Congreso con Brave (Flatpak) controlado por CDP."""
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HOME = "https://www.congreso.es/home"
VOTACIONES = (
    "https://www.congreso.es/es/opendata/votaciones?p_p_id=votaciones"
    "&p_p_lifecycle=0&p_p_state=normal&p_p_mode=view"
    "&targetLegislatura=XV&targetDate=10/09/2025"
)
ROBOTS = "https://www.congreso.es/robots.txt"

PUERTO = 9222
# Dentro del sandbox de Flatpak, esta carpeta es accesible para Brave.
PERFIL = Path.home() / ".var/app/com.brave.Browser/config/congreso-bot-profile"


def pausa(minimo=6, maximo=14):
    espera = random.uniform(minimo, maximo)
    print(f"  (pausa de {espera:.0f} s)")
    time.sleep(espera)


def comprobar(respuesta, nombre):
    print(f"{nombre}: HTTP {respuesta.status}")
    if respuesta.status in (403, 429):
        print("Bloqueado. No insistas: anota la referencia que aparezca y escribe al Congreso.")
        raise SystemExit(1)


def esperar_cdp(timeout=40):
    url = f"http://127.0.0.1:{PUERTO}/json/version"
    fin = time.time() + timeout
    while time.time() < fin:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


PERFIL.mkdir(parents=True, exist_ok=True)
print("Abriendo Brave (Flatpak)...")
proceso = subprocess.Popen(
    [
        "flatpak", "run", "com.brave.Browser",
        f"--remote-debugging-port={PUERTO}",
        f"--user-data-dir={PERFIL}",
        "--no-first-run",
        "--no-default-browser-check",
        "about:blank",
    ],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)

try:
    if not esperar_cdp():
        print("Brave no abrió el puerto de depuración. Cierra otras ventanas de Brave y reintenta.")
        sys.exit(2)

    with sync_playwright() as p:
        navegador = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PUERTO}")
        contexto = navegador.contexts[0]
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()

        comprobar(pagina.goto(HOME, wait_until="domcontentloaded"), "Inicio")
        pausa()
        comprobar(pagina.goto(VOTACIONES, wait_until="domcontentloaded", referer=HOME),
                  "Votaciones 10/09/2025")
        print("  Título:", pagina.title())
        print("  Enlaces JSON:", pagina.locator("a", has_text="JSON").count())
        print("  Enlaces XML :", pagina.locator("a", has_text="XML").count())
        pausa()
        comprobar(pagina.goto(ROBOTS, wait_until="domcontentloaded"), "robots.txt")
        print(pagina.inner_text("body")[:600])
        navegador.close()
finally:
    proceso.terminate()
