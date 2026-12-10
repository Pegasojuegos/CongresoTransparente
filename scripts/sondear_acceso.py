"""Probes controlados de acceso al Congreso."""

from __future__ import annotations

import sys
from pathlib import Path
import argparse
import time
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
import acceso_congreso


ROBOTS = "https://www.congreso.es/robots.txt"
PAGE = "https://www.congreso.es/es/opendata/votaciones"
HOME = "https://www.congreso.es/home"


def imprimir(url: str, resultado: acceso_congreso.Resultado) -> None:
    print(f"{url} -> HTTP {resultado.status} | transporte={resultado.transporte}")
    if resultado.referencia_bloqueo:
        print(f"Referencia: {resultado.referencia_bloqueo}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--navegador", action="store_true")
    parser.add_argument("--reanudar", action="store_true")
    args = parser.parse_args()
    if args.reanudar:
        confirmacion = input("¿Confirmas que se reanuda manualmente el acceso? [s/N]: ").strip().lower()
        if confirmacion != "s":
            print("Reanudación cancelada.")
            return 1
        acceso_congreso._GESTOR.reanudar_manual()
        print("acceso_bloqueado eliminado tras confirmación.")
        return 0

    transporte = acceso_congreso.TransporteRequests()
    robots = transporte.obtener(ROBOTS, "html")
    imprimir(ROBOTS, robots)
    if args.navegador:
        navegador = acceso_congreso.TransporteNavegador()
        disponible, motivo = navegador.disponible()
        if not disponible:
            print(f"Navegador no disponible: {motivo}")
            return 2
        inicio = navegador.obtener(HOME, "html")
        imprimir(HOME, inicio)
        time.sleep(6)
        pagina = navegador.obtener(PAGE, "html", referer=HOME)
        imprimir(PAGE, pagina)
        texto = pagina.contenido.decode("utf-8", errors="replace")
        soup = BeautifulSoup(texto, "html.parser")
        enlaces = soup.find_all("a", href=True)
        print(f"Título: {navegador._pagina.title() if navegador._pagina else 'No disponible'}")
        print(f"Enlaces JSON: {sum('json' in (a.get_text(' ') + ' ' + a['href']).lower() for a in enlaces)}")
        print(f"Enlaces XML: {sum('xml' in (a.get_text(' ') + ' ' + a['href']).lower() for a in enlaces)}")
        print(f"Enlaces ZIP: {sum('zip' in (a.get_text(' ') + ' ' + a['href']).lower() for a in enlaces)}")
        time.sleep(6)
        robots_navegador = navegador.obtener(ROBOTS, "html", referer=PAGE)
        imprimir(ROBOTS, robots_navegador)
        navegador.cerrar_sesion()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
