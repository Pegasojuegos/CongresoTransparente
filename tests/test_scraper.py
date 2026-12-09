import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import scraper

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def initiatives_json():
    return (FIXTURES / "IniciativasLegislativasAprobadas__20261204050013.json").read_text(
        encoding="utf-8"
    )


@pytest.fixture
def voting_html():
    return (FIXTURES / "votaciones.html").read_text(encoding="utf-8")


def test_json_parser_normalizes_all_fixture_records(initiatives_json):
    source = json.loads(initiatives_json)
    records = scraper.parsear_json_iniciativas(initiatives_json)

    assert len(records) == len(source) == 194
    assert records[0]["expediente"].startswith("json:")
    assert records[0]["titulo"] == source[0]["TITULO_LEY"]
    assert records[0]["fecha"] == "2026-10-01"
    assert records[0]["estado"] == "Leyes"
    assert records[0]["fuente_url"] == source[0]["PDF"]
    assert records[0]["boe_url"] is None
    assert records[0]["es_demo"] == 0
    assert len({record["expediente"] for record in records}) == len(source)


def test_index_link_resolver_handles_synthetic_index():
    synthetic_html = """
    <html><body>
      <a href="/files/other.json">Otro JSON</a>
      <a href="/files/IniciativasLegislativasAprobadas__20261204050013.json">JSON oficial</a>
    </body></html>
    """
    assert scraper.resolver_enlace_json_indice(
        synthetic_html, "https://www.congreso.es/es/opendata/iniciativas"
    ) == (
        "https://www.congreso.es/files/"
        "IniciativasLegislativasAprobadas__20261204050013.json"
    )
    assert scraper.resolver_enlace_json_indice("<html></html>") is None


def test_vote_parser_extracts_fixture_session_counts_and_urls(voting_html):
    votes = scraper.parsear_votaciones_html(voting_html)

    assert len(votes) == 2
    assert votes[0]["sesion"] == 203
    assert votes[0]["fecha"] == "2026-10-02"
    assert votes[0]["expediente"] == "130/000055"
    assert "Real Decreto-ley 26/2026" in votes[0]["titulo"]
    assert (votes[0]["si"], votes[0]["no"], votes[0]["abstenciones"]) == (172, 178, 0)
    assert votes[0]["resultado"] == "Rechazada"
    assert votes[0]["detalle_url"] == (
        "https://www.congreso.es/public_oficiales/L15/CONG/DS/PL/"
        "DSCD-15-PL-210.PDF#page=56"
    )
    assert votes[0]["zip_url"] == (
        "https://www.congreso.es/webpublica/opendata/votaciones/Leg15/"
        "Sesion203/20261002/VOT_20261002180000.zip"
    )
    assert votes[1]["expediente"] == "130/000056"
    assert (votes[1]["si"], votes[1]["no"], votes[1]["abstenciones"]) == (166, 184, 0)
    assert votes[1]["resultado"] == "Rechazada"


@pytest.mark.parametrize(
    ("si", "no", "expected"),
    [(3, 2, "Aprobada"), (2, 3, "Rechazada"), (2, 2, "Empate")],
)
def test_calcular_resultado(si, no, expected):
    assert scraper.calcular_resultado(si, no) == expected


def test_unrecognized_voting_markup_warns_and_returns_empty(caplog):
    with caplog.at_level(logging.WARNING):
        assert scraper.parsear_votaciones_html("<html><body>estructura nueva</body></html>") == []
    assert "Estructura HTML de votaciones no reconocida" in caplog.text


def test_failed_network_request_returns_empty(monkeypatch):
    def fail_get(*args, **kwargs):
        raise requests.ConnectionError("network unavailable")

    monkeypatch.setattr(scraper, "_SESSION", None)
    monkeypatch.setattr(scraper, "_ROBOTS_BY_HOST", {})
    monkeypatch.setattr(scraper, "_LAST_REQUEST_BY_HOST", {})
    monkeypatch.setattr(requests.Session, "get", fail_get)

    assert scraper.obtener_votaciones() == []


def test_json_parser_rejects_unexpected_structure(caplog):
    with caplog.at_level(logging.WARNING):
        assert scraper.parsear_json_iniciativas('{"items": []}') == []
    assert "No se pudo analizar el JSON de iniciativas" in caplog.text


def test_boe_search_only_matches_section_one_and_resolves_relative_url(monkeypatch):
        payload = {
            "data": {
                "sumario": {
                    "diario": {
                        "seccion": [
                            {
                                "codigo": "II",
                                "nombre": "Autoridades y personal",
                                "item": [
                                    {
                                        "identificador": "BOE-A-2026-1234",
                                        "titulo": "Ley de prueba",
                                        "urlHtml": "/buscar/doc.php?id=II",
                                    }
                                ],
                            },
                            {
                                "codigo": "I",
                                "nombre": "Disposiciones generales",
                                "item": [
                                    {
                                        "identificador": "BOE-A-2026-5678",
                                        "titulo": "Ley de prueba",
                                        "urlHtml": "/buscar/doc.php?id=I",
                                    }
                                ],
                            },
                        ]
                    }
                }
            }
        }
        monkeypatch.setattr(
            scraper,
            "_request",
            lambda url, accept="text/html,application/json": SimpleNamespace(
                json=lambda: payload
            ),
        )

        assert scraper.buscar_publicacion_boe("Ley de prueba", "2026-12-04") == (
            "https://www.boe.es/buscar/doc.php?id=I"
        )
