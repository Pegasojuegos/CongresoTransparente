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
    assert votes[0]["no_votan"] is None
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


def test_failed_network_request_returns_empty(monkeypatch, tmp_path):
    def fail_get(*args, **kwargs):
        raise requests.ConnectionError("network unavailable")

    monkeypatch.setattr(scraper, "_SESSION", None)
    monkeypatch.setattr(scraper, "_ROBOTS_BY_HOST", {})
    monkeypatch.setattr(scraper, "_LAST_REQUEST_BY_HOST", {})
    monkeypatch.setattr(requests.Session, "get", fail_get)
    scraper.acceso_congreso._GESTOR.cache_dir = tmp_path

    assert scraper.obtener_votaciones() == []


def test_json_parser_rejects_unexpected_structure(caplog):
    with caplog.at_level(logging.WARNING):
        assert scraper.parsear_json_iniciativas('{"items": []}') == []
    assert "No se pudo analizar el JSON de iniciativas" in caplog.text


@pytest.fixture
def boe_summary():
    return json.loads(
        (FIXTURES / "boe-sumario-2026-11-25.json").read_text(encoding="utf-8")
    )


def _cache_boe_summary(monkeypatch, tmp_path, summary_date, payload):
    cache_dir = tmp_path / "boe-cache"
    monkeypatch.setattr(scraper, "BOE_CACHE_DIR", cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / f"{summary_date}.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def test_boe_match_uses_real_section_one_sumario_and_exact_date(
    boe_summary, monkeypatch, tmp_path
):
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", boe_summary)
    (scraper.BOE_CACHE_DIR / "20261124.no-summary").write_text("2026-11-24\n")
    monkeypatch.setattr(scraper.config, "BOE_VENTANA_DIAS_RDL", 1)

    match, requests_used = scraper.buscar_datos_publicacion_boe(
        "Real Decreto-ley 42/2026, de 24 de noviembre, medidas",
        "2026-11-24",
    )

    assert requests_used == 0
    assert match is not None
    assert match["boe_url"] == (
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24700"
    )
    assert match["boe_id"] == "BOE-A-2026-24700"
    assert match["boe_fecha"] == "2026-11-25"
    assert match["boe_detectado_en"].endswith("+00:00")


def test_boe_match_rejects_missing_exact_reference(boe_summary, monkeypatch, tmp_path):
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", boe_summary)
    (scraper.BOE_CACHE_DIR / "20261124.no-summary").write_text("2026-11-24\n")
    monkeypatch.setattr(scraper.config, "BOE_VENTANA_DIAS_RDL", 1)

    match, requests_used = scraper.buscar_datos_publicacion_boe(
        "Real Decreto-ley 99/2026, de 24 de noviembre, medidas",
        "2026-11-24",
    )

    assert match is None
    assert requests_used == 0


def test_boe_match_rejects_same_reference_with_different_disposition_date(
    boe_summary, monkeypatch, tmp_path
):
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", boe_summary)
    (scraper.BOE_CACHE_DIR / "20261123.no-summary").write_text("2026-11-23\n")
    (scraper.BOE_CACHE_DIR / "20261124.no-summary").write_text("2026-11-24\n")
    monkeypatch.setattr(scraper.config, "BOE_VENTANA_DIAS_RDL", 2)

    match, requests_used = scraper.buscar_datos_publicacion_boe(
        "Real Decreto-ley 42/2026, de 23 de noviembre, medidas",
        "2026-11-23",
    )

    assert match is None
    assert requests_used == 0


def test_boe_match_rejects_ambiguous_real_sumario(boe_summary, monkeypatch, tmp_path):
    payload = json.loads(json.dumps(boe_summary))
    section = payload["data"]["sumario"]["diario"][0]["seccion"][0]
    epigrafe = section["departamento"]["texto"]["epigrafe"][0]
    original = epigrafe["item"][0]
    epigrafe["item"].append(
        {**original, "identificador": "BOE-A-2026-99999"}
    )
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", payload)
    (scraper.BOE_CACHE_DIR / "20261124.no-summary").write_text("2026-11-24\n")
    monkeypatch.setattr(scraper.config, "BOE_VENTANA_DIAS_RDL", 1)

    match, _ = scraper.buscar_datos_publicacion_boe(
        "Real Decreto-ley 42/2026, de 24 de noviembre, medidas",
        "2026-11-24",
    )

    assert match is None


def test_boe_match_uses_cached_match_when_network_budget_is_exhausted(
    boe_summary, monkeypatch, tmp_path
):
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", boe_summary)
    (scraper.BOE_CACHE_DIR / "20261124.no-summary").write_text("2026-11-24\n")
    monkeypatch.setattr(scraper.config, "BOE_VENTANA_DIAS_RDL", 2)

    match, requests_used = scraper.buscar_datos_publicacion_boe(
        "Real Decreto-ley 42/2026, de 24 de noviembre, medidas",
        "2026-11-24",
        max_peticiones=0,
    )

    assert match is not None
    assert match["boe_id"] == "BOE-A-2026-24700"
    assert requests_used == 0


def test_boe_day_without_summary_is_cached(monkeypatch, tmp_path):
    monkeypatch.setattr(scraper, "BOE_CACHE_DIR", tmp_path / "boe-cache")
    requests_seen = []

    def missing_summary(url, **kwargs):
        requests_seen.append(url)
        assert url.endswith("/20261124")
        assert kwargs == {"accept": "application/json", "allow_not_found": True}
        return SimpleNamespace(status_code=404)

    monkeypatch.setattr(scraper, "_request", missing_summary)
    day = scraper.date(2026, 11, 24)

    assert scraper._obtener_sumario_boe(day) == (None, True)
    assert scraper._obtener_sumario_boe(day) == (None, False)
    assert len(requests_seen) == 1
    assert (tmp_path / "boe-cache" / "20261124.no-summary").exists()


def test_boe_cache_read_does_not_modify_cached_sumario(
    boe_summary, monkeypatch, tmp_path
):
    _cache_boe_summary(monkeypatch, tmp_path, "20261125", boe_summary)
    cached = scraper.BOE_CACHE_DIR / "20261125.json"
    original = cached.read_text(encoding="utf-8")
    monkeypatch.setattr(
        scraper,
        "_request",
        lambda *args, **kwargs: pytest.fail("No network request expected for cached data"),
    )

    assert scraper._obtener_sumario_boe(scraper.date(2026, 11, 25)) == (
        boe_summary,
        False,
    )
    assert cached.read_text(encoding="utf-8") == original


def test_boe_network_failure_is_not_cached(monkeypatch, tmp_path):
    cache_dir = tmp_path / "boe-cache"
    monkeypatch.setattr(scraper, "BOE_CACHE_DIR", cache_dir)
    monkeypatch.setattr(scraper, "_request", lambda *args, **kwargs: None)

    assert scraper._obtener_sumario_boe(scraper.date(2026, 11, 25)) == (None, True)
    assert not cache_dir.exists()


def test_boe_match_requires_title_disposition_date():
    assert scraper.buscar_publicacion_boe(
        "Resolución por la que se publica el acuerdo sobre el Real Decreto-ley "
        "42/2026, de 24 de noviembre",
        "2026-11-24",
    ) is None


def test_real_2025_voting_fixture_has_hierarchy_and_unique_votes():
    html = (FIXTURES / "votaciones-2025-09-10.html").read_text(encoding="utf-8")
    records = scraper.parsear_votaciones_html(html)

    assert len(records) == 11
    assert [record["numero_votacion"] for record in records] == [
        1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
    ]
    point_one = next(record for record in records if record["numero_votacion"] == 1)
    assert point_one["expediente"] == "162/000566"
    assert "Punto 1." in point_one["titulo"]
    assert point_one["fecha"] == "2025-09-10"
    assert point_one["legislatura"] == "XV"
    assert point_one["json_url"].endswith("/Votacion001/VOT_20250910213532.json")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.congreso.es/webpublica/opendata/votaciones/L15/Votacion001/detalle.pdf", "detalle_pdf_url"),
        ("https://www.congreso.es/webpublica/opendata/votaciones/L15/Votacion001/datos.xml", "xml_url"),
        ("https://www.congreso.es/webpublica/opendata/votaciones/L15/Votacion001/datos.json", "json_url"),
        ("https://www.congreso.es/public_oficiales/L15/CONG/DS/PL/diario.pdf", "diario_url"),
    ],
)
def test_voting_sources_are_classified_by_official_route(url, expected):
    assert scraper.clasificar_url_votacion(url) == expected


def test_requested_date_discards_records_for_another_date(monkeypatch):
    html = (FIXTURES / "votaciones-2025-09-10.html").read_text(encoding="utf-8")
    monkeypatch.setattr(
        scraper,
        "_request",
        lambda *args, **kwargs: SimpleNamespace(text=html),
    )

    assert scraper.obtener_votaciones_fecha("2025-09-11", "XV") == []


@pytest.mark.parametrize("html", [
    "<html><body><div id='portlet_votaciones'><div class='cuerpo-votaciones'>No hay votaciones</div></div></body></html>",
    "<html><body><div id='portlet_votaciones'><div class='cuerpo-votaciones'>"
    "<h3>Sesión Plenaria número 130</h3><div>Fecha : 11/09/2025</div></div></div></body></html>",
])
def test_no_voting_or_wrong_date_markup_returns_empty(html):
    assert scraper.parsear_votaciones_html(html) == []


def test_real_json_and_pdf_detail_match_totals_and_sense():
    json_detail = scraper.parsear_detalle_votacion_json(
        (FIXTURES / "detalleVotacion9-9-2026.json").read_text(encoding="utf-8")
    )
    pdf_detail = scraper.parsear_detalle_votacion_pdf(
        str(FIXTURES / "detalleVotacion9-9-2026.pdf")
    )

    assert json_detail["sesion"] == pdf_detail["sesion"] == 195
    assert json_detail["numero_votacion"] == pdf_detail["numero_votacion"] == 1
    assert json_detail["fecha"] == pdf_detail["fecha"] == "2026-09-09"
    assert json_detail["totales"] == pdf_detail["totales"]
    assert len(json_detail["diputados"]) == len(pdf_detail["diputados"]) == 350

    json_by_sense = {}
    pdf_by_sense = {}
    for detail, target in ((json_detail, json_by_sense), (pdf_detail, pdf_by_sense)):
        totals = {"si": 0, "no": 0, "abstencion": 0, "no_vota": 0}
        for row in detail["diputados"]:
            totals[row["sentido"]] += 1
        target.update(totals)
    assert json_by_sense == pdf_by_sense


def test_real_active_deputies_json_has_137_records():
    records = scraper.parsear_diputados_json(
        (FIXTURES / "diputados-activos.json").read_text(encoding="utf-8")
    )
    assert len(records) == 137
    assert records[0]["legislatura"] == "XV"
    assert records[0]["nombre"] == "Abascal Conde, Santiago"
    assert "abascal conde santiago" == records[0]["nombre_normalizado"]


def test_deputies_index_resolves_active_and_baja_links():
    html = """
    <a href="/webpublica/opendata/diputados/DiputadosActivos__20261209050006.json">Activos</a>
    <a href="/webpublica/opendata/diputados/DiputadosDeBaja__20261209050008.json">Baja</a>
    """
    active, ceased = scraper.resolver_enlaces_diputados(html)
    assert active and active.endswith("DiputadosActivos__20261209050006.json")
    assert ceased and ceased.endswith("DiputadosDeBaja__20261209050008.json")


def test_failed_nominal_validation_is_reported():
    detail = scraper.parsear_detalle_votacion_json(
        (FIXTURES / "detalleVotacion9-9-2026.json").read_text(encoding="utf-8")
    )
    detail["totales"]["si"] = 311
    reason = scraper.validar_detalle_con_html(
        detail,
        {"si": 312, "no": 30, "abstenciones": 1, "no_votan": 7},
    )
    assert reason is not None
    assert "si" in reason


def test_nominal_validation_checks_presentes_against_sense_totals():
    detail = scraper.parsear_detalle_votacion_json(
        (FIXTURES / "detalleVotacion9-9-2026.json").read_text(encoding="utf-8")
    )
    detail["totales"]["presentes"] += 1

    reason = scraper.validar_detalle_con_html(
        detail,
        {"si": 312, "no": 30, "abstenciones": 1, "no_votan": 7},
    )
    assert reason is not None
    assert "presentes" in reason


def test_11_simulado_403_padron_no_reintenta_y_usa_cache(monkeypatch):
    class Denied:
        def __init__(self):
            self.status_code = 403
            self.ok = False
            self.text = ""

        def raise_for_status(self):
            raise scraper.requests.HTTPError("403")

    class Session:
        def get(self, *args, **kwargs):
            return Denied()

    monkeypatch.setattr(scraper, "_session", lambda: Session())
    monkeypatch.setattr(scraper, "_ROBOTS_BY_HOST", {})
    monkeypatch.setattr(scraper, "_LAST_REQUEST_BY_HOST", {})
    assert scraper._request("https://www.congreso.es/es/opendata/diputados") is None


def test_403_en_robots_registra_bloqueo_sin_cambiar_identidad(monkeypatch):
    class Response:
        status_code = 403
        ok = False
        text = "Access Denied. Reference #18.1.1"
        headers = {"X-Akamai-Reference": "18.1.1"}

    class Session:
        def get(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(scraper, "_session", lambda: Session())
    monkeypatch.setattr(scraper, "_ROBOTS_BY_HOST", {})
    monkeypatch.setattr(scraper, "_LAST_REQUEST_BY_HOST", {})
    scraper.reset_congreso_status()
    assert scraper._request("https://www.congreso.es/es/opendata/votaciones") is None
    status = scraper.obtener_estado_acceso_congreso()
    assert status["bloqueado"] is True
    assert status["codigo"] == 403
    assert status["referencia"]


def test_403_en_pagina_registra_referencia(monkeypatch):
    class RobotsResponse:
        status_code = 200
        ok = True
        text = "User-agent: *\nAllow: /"
        headers = {}

    class PageResponse:
        status_code = 403
        ok = False
        text = "Access Denied. Reference #18.2.2"
        headers = {}

        def raise_for_status(self):
            raise scraper.requests.HTTPError("403")

    class Session:
        def __init__(self):
            self.calls = 0

        def get(self, *args, **kwargs):
            self.calls += 1
            return RobotsResponse() if self.calls == 1 else PageResponse()

    session = Session()
    monkeypatch.setattr(scraper, "_session", lambda: session)
    monkeypatch.setattr(scraper, "_ROBOTS_BY_HOST", {})
    monkeypatch.setattr(scraper, "_LAST_REQUEST_BY_HOST", {})
    scraper.reset_congreso_status()
    assert scraper._request("https://www.congreso.es/es/opendata/votaciones") is None
    status = scraper.obtener_estado_acceso_congreso()
    assert status["codigo"] == 403
    assert "Reference #" in (status["referencia"] or "")
