from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import acceso_congreso
import config


class FakeRequests:
    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.calls = 0

    def obtener(self, url, tipo, referer=None):
        self.calls += 1
        if not self.respuestas:
            return acceso_congreso.Resultado(200, b"ok", "requests", "2026-12-10T12:00:00+00:00")
        return self.respuestas.pop(0)


class FakeBrowser:
    def __init__(self, respuestas=None, disponible=(True, "")):
        self.respuestas = list(respuestas or [])
        self.calls = 0
        self.disponible_motivo = disponible

    def disponible(self):
        return self.disponible_motivo

    def obtener(self, url, tipo, referer=None):
        self.calls += 1
        if self.respuestas:
            return self.respuestas.pop(0)
        return acceso_congreso.Resultado(200, b"browser", "navegador", "2026-12-10T12:00:00+00:00")

    def cerrar_sesion(self):
        self.calls += 0


def reloj():
    return datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def gestor(tmp_path, req, browser):
    return acceso_congreso.GestorAcceso(
        requests_transport=req,
        navegador_transport=browser,
        estado_path=tmp_path / "estado.json",
        cache_dir=tmp_path / "cache",
        clock=reloj,
        sleeper=lambda _seconds: None,
        rng=__import__("random").Random(1),
    )


def test_403_requests_fallback_persiste_y_repite(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "auto")
    denied = acceso_congreso.Resultado(403, b"Access Denied Reference #18.1", "requests", "2026-12-10T12:00:00+00:00", "Reference #18.1")
    req = FakeRequests([denied])
    browser = FakeBrowser([acceso_congreso.Resultado(200, b"<html>ok</html>", "navegador", "2026-12-10T12:00:00+00:00")])
    manager = gestor(tmp_path, req, browser)
    result = manager.obtener("https://www.congreso.es/es/opendata/votaciones", "html")
    assert result.status == 200
    assert browser.calls == 1
    assert manager.estado["transporte_actual"] == "navegador"
    assert manager.estado_path.exists()
    reiniciado = acceso_congreso.cargar_estado(manager.estado_path)
    assert reiniciado["transporte_actual"] == "navegador"


def test_navegador_no_llama_requests_sin_sondeo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "auto")
    req = FakeRequests([])
    browser = FakeBrowser([])
    manager = gestor(tmp_path, req, browser)
    manager.estado["transporte_actual"] = "navegador"
    manager.estado["ultimo_sondeo_requests"] = "2026-12-10T12:00:00+00:00"
    manager.obtener("https://www.congreso.es/es/opendata/votaciones", "html")
    assert req.calls == 0
    assert browser.calls == 1


def test_sondeo_200_vuelve_a_requests(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "auto")
    req = FakeRequests([acceso_congreso.Resultado(200, b"User-agent: *", "requests", "2026-12-10T12:00:00+00:00"),
                        acceso_congreso.Resultado(200, b"<html>requests</html>", "requests", "2026-12-10T12:00:01+00:00")])
    browser = FakeBrowser([])
    manager = gestor(tmp_path, req, browser)
    manager.estado["transporte_actual"] = "navegador"
    manager.estado["ultimo_sondeo_requests"] = None
    result = manager.obtener("https://www.congreso.es/es/opendata/votaciones", "html")
    assert req.calls >= 2
    assert result.status == 200
    assert browser.calls == 0
    assert manager.estado["transporte_actual"] == "requests"


def test_access_denied_200_extrae_referencia():
    texto = "Access Denied. Reference #18.4.5"
    assert acceso_congreso.bloqueo(200, texto)
    assert acceso_congreso.extraer_referencia(texto) == "Reference #18.4.5"


@pytest.mark.parametrize("incidencia,horas", [(0, 1), (1, 3), (2, 6)])
def test_backoff_navegador(tmp_path, incidencia, horas, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "navegador")
    req = FakeRequests([])
    denied = acceso_congreso.Resultado(403, b"Access Denied Reference #x", "navegador", "2026-12-10T12:00:00+00:00", "Reference #x")
    browser = FakeBrowser([denied])
    manager = gestor(tmp_path, req, browser)
    manager.estado["bloqueos_consecutivos"] = incidencia
    manager.obtener("https://www.congreso.es/es/opendata/votaciones", "html")
    assert manager.estado["bloqueado_hasta"]
    if incidencia == 2:
        assert manager.estado["acceso_bloqueado"] is True


def test_tope_diario_persistente(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "requests")
    monkeypatch.setattr(config, "NAV_MAX_DIA", 1)
    req = FakeRequests([
        acceso_congreso.Resultado(200, b"one", "requests", "2026-12-10T12:00:00+00:00"),
    ])
    manager = gestor(tmp_path, req, FakeBrowser())
    assert manager.obtener("https://www.congreso.es/a", "html").status == 200
    reiniciado = gestor(tmp_path, req, FakeBrowser())
    result = reiniciado.obtener("https://www.congreso.es/b", "html")
    assert result.status == 425


def test_cache_sin_tocar_red(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "requests")
    req = FakeRequests([acceso_congreso.Resultado(200, b"cacheado", "requests", "2026-12-10T12:00:00+00:00")])
    manager = gestor(tmp_path, req, FakeBrowser())
    first = manager.obtener("https://www.congreso.es/files/datos.json", "json")
    second = manager.obtener("https://www.congreso.es/files/datos.json", "json")
    assert first.status == second.status == 200
    assert req.calls == 1
    assert second.contenido == b"cacheado"


def test_sin_pantalla_degrada_sin_traceback(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ACCESO_CONGRESO", "navegador")
    browser = FakeBrowser(disponible=(False, "No hay pantalla"))
    manager = gestor(tmp_path, FakeRequests([]), browser)
    result = manager.obtener("https://www.congreso.es/es/opendata/votaciones", "html")
    assert result.status == 0
    assert manager.estado["navegador_motivo"] == "No hay pantalla"
