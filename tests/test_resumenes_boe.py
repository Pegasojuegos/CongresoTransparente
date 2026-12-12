import json
from dataclasses import replace
from datetime import date
from pathlib import Path
import sqlite3

import pytest
import requests

import database
import presentacion
from boe_textos import BOEClient, BOERobotsDisallowed, parse_boe_html
from resumenes_boe import (
    GeneracionDiferida,
    OllamaClient,
    ResultadoOllama,
    ResumenError,
    dividir_en_bloques,
    generar_explicacion,
    seleccionar_base,
    verificar_resumen,
)
from resumen_prompts import PROMPT_VERSION

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = (
    ("BOE-A-2026-24700", "Real Decreto-ley", "2026-11-25", 2),
    ("BOE-A-2026-7967", "Ley", "2026-04-09", 4),
    ("BOE-A-2026-21317", "Ley Orgánica", "2026-10-14", 1),
    ("BOE-A-2026-20528", "Ley", "2026-10-03", 2),
    ("BOE-A-2026-24703", "Real Decreto-ley", "2026-11-25", 25),
)


@pytest.mark.parametrize("boe_id,range_name,published,articles", SAMPLES)
def test_official_html_metadata_and_structure_fixtures(
    boe_id, range_name, published, articles
):
    fixture = ROOT / "tests" / "fixtures" / f"boe-{boe_id}.html"
    document = parse_boe_html(
        fixture.read_bytes(),
        boe_id,
        f"https://www.boe.es/diario_boe/txt.php?id={boe_id}",
    )
    assert document.rango == range_name
    assert document.departamento == "Jefatura del Estado"
    assert document.fecha_publicacion == published
    assert document.tiene_preambulo
    assert document.preambulo
    assert document.n_articulos == articles
    assert document.materias
    assert document.indice
    assert document.texto
    assert all(ref.tipo and ref.grupo.startswith("Referencias") for ref in document.referencias)


def test_html_extracts_reference_types_and_entry_into_force_verbatim():
    rdl = parse_boe_html(
        (ROOT / "tests/fixtures/boe-BOE-A-2026-24700.html").read_bytes(),
        "BOE-A-2026-24700",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24700",
    )
    assert any(
        ref.tipo == "MODIFICA" and ref.boe_id == "BOE-A-2015-11724"
        for ref in rdl.referencias
    )
    assert rdl.entrada_vigor is not None
    assert len(rdl.entrada_vigor.cita) <= 300
    assert rdl.entrada_vigor.fecha_calculada == "2026-11-26"

    non_next_day = parse_boe_html(
        (ROOT / "tests/fixtures/boe-BOE-A-2026-20528.html").read_bytes(),
        "BOE-A-2026-20528",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-20528",
    )
    assert non_next_day.entrada_vigor is not None
    assert "veinte días" in non_next_day.entrada_vigor.cita
    assert non_next_day.entrada_vigor.fecha_calculada is None

    qualified = parse_boe_html(
        (ROOT / "tests/fixtures/boe-BOE-A-2026-7967.html").read_bytes(),
        "BOE-A-2026-7967",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-7967",
    )
    assert qualified.entrada_vigor is not None
    assert "día siguiente" in qualified.entrada_vigor.cita
    assert "al año" in qualified.entrada_vigor.cita
    assert len(qualified.entrada_vigor.cita) <= 300
    assert qualified.entrada_vigor.fecha_calculada is None


def test_object_excerpt_is_from_an_object_article_and_under_300_chars():
    document = parse_boe_html(
        (ROOT / "tests/fixtures/boe-BOE-A-2026-24703.html").read_bytes(),
        "BOE-A-2026-24703",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24703",
    )
    assert document.cita_objeto is not None
    assert "Artículo 6. Objeto de las ayudas." in document.cita_objeto
    assert len(document.cita_objeto) <= 300


def test_minimal_boe_screen_is_escaped_limited_and_includes_official_link():
    document = replace(
        _small_document(),
        departamento="<Departamento>",
        materias=("<materia>",) * 30,
    )
    screen = presentacion.explicacion_minima_boe(
        {
            "referencia": "LO 4/2026",
            "titulo": "<Título>",
            "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21317",
        },
        document,
        preparando=True,
    )
    assert len(screen) <= 1500
    assert "Función experimental" in screen
    assert "se está preparando" in screen
    assert "&lt;Departamento&gt;" in screen
    assert "<Departamento>" not in screen
    assert "None" not in screen
    assert "🔗 BOE (texto oficial)" in screen


@pytest.mark.parametrize(
    "boe_id,old_output",
    [
        (
            "BOE-A-2026-24700",
            {
                "de_que_trata": "Modificación del permiso por duelo en caso de fallecimiento para alinear con estándares europeos y mejorar la protección laboral.",
                "medidas": [
                    "Ampliación del permiso a diez días laborables para cónyuge, pareja de hecho o familiares de primer grado.",
                    "Permiso de tres días laborables para familiares hasta segundo grado, ampliable a cinco en caso de desplazamiento.",
                    "Flexibilidad para disfrutar el permiso en días continuos o discontinuos según negociación colectiva.",
                    "Posibilidad de iniciar el permiso dentro de las cuatro semanas posteriores al fallecimiento.",
                ],
                "entrada_en_vigor": "24 de noviembre de 2026",
            },
        ),
        (
            "BOE-A-2026-7967",
            {
                "de_que_trata": "Modificaciones a leyes de cooperativas, empresas de inserción y economía social.",
                "medidas": [
                    "Actualización de la Ley 27/1999 de Cooperativas para reflejar principios modernos y derechos digitales.",
                    "Modificación de la Ley 44/2007 para empresas de inserción, incluyendo nuevos criterios de inclusión.",
                    "Revisión de la Ley 5/2011 para incluir nuevas formas empresariales en la economía social.",
                    "Ajustes en el régimen fiscal de cooperativas y en normas laborales y de contratación.",
                ],
                "entrada_en_vigor": "2024-01-01",
            },
        ),
        (
            "BOE-A-2026-21317",
            {
                "de_que_trata": "Reforma de la ley orgánica penitenciaria para reconocer a los funcionarios penitenciarios como agentes de la autoridad y garantizar su indemnización en caso de daños.",
                "medidas": [
                    "Reconocimiento de los funcionarios penitenciarios como agentes de la autoridad.",
                    "Los informes de los funcionarios tienen relevancia probatoria en procedimientos disciplinarios.",
                    "La Administración debe indemnizar a los funcionarios por daños materiales o personales sin dolo, culpa o negligencia grave.",
                ],
                "entrada_en_vigor": "2026-10-14",
            },
        ),
        (
            "BOE-A-2026-20528",
            {
                "de_que_trata": "Modificación del Texto Refundido de la Ley General de derechos de las personas con discapacidad y de su inclusión social para reforzar la autonomía, inclusión social y derechos de las personas con discapacidad, especialmente las mujeres y la infancia.",
                "medidas": [
                    "Incorporar medidas de extensión de derechos y refuerzo de apoyos a la participación comunitaria de las personas con discapacidad.",
                    "Crear un Programa Estatal de Promoción de la Accesibilidad Universal.",
                    "Establecer la accesibilidad universal como derecho para garantizar la inclusión social plena.",
                    "Proteger a las personas con discapacidad en la fundación de familias y valorar la contribución social de las familias con personas con discapacidad.",
                ],
                "entrada_en_vigor": "2026-10-01",
            },
        ),
        (
            "BOE-A-2026-24703",
            {
                "de_que_trata": "Bonificación de abonos y títulos multiviaje para fomentar el transporte público.",
                "medidas": [
                    "Bonificación del 20% en abonos y títulos multiviaje para usuarios recurrentes.",
                    "Descuento del 100% en abonos y títulos multiviaje para Canarias y Baleares.",
                    "Mantenimiento de ayudas directas a comunidades autónomas y entidades locales.",
                    "Bonificación específica para población infantil y joven.",
                ],
                "entrada_en_vigor": "2027-01-01",
            },
        ),
    ],
)
def test_delivery_one_dates_are_all_rejected(boe_id, old_output):
    source = (
        ROOT / "tests/fixtures" / f"boe-{boe_id}.html"
    ).read_text(encoding="utf-8")
    result = verificar_resumen(old_output, source)
    assert not result.valido
    assert any("fecha o año" in failure for failure in result.fallos)
    assert any("esquema" in failure for failure in result.fallos)


def test_verification_allows_source_grounded_figures_but_rejects_bad_forms():
    source = "Se aplicará un descuento del 20 % a los abonos."
    valid = verificar_resumen(
        {
            "de_que_trata": "La norma regula el descuento del 20 %.",
            "medidas": ["Se aplica a los abonos multiviaje."],
        },
        source,
    )
    assert valid.valido
    assert verificar_resumen(
        {
            "de_que_trata": "La norma es histórica.",
            "medidas": ["Aumenta el descuento del 20 %."],
        },
        source,
    ).valido is False
    assert verificar_resumen(
        {
            "de_que_trata": "La norma entra en vigor mañana.",
            "medidas": ["Se aplica a las ayudas."],
        },
        "La norma regula ayudas.",
    ).valido is False
    assert verificar_resumen(
        {
            "de_que_trata": "La norma se aplica el 3 de abril.",
            "medidas": ["Regula los abonos.", "Establece sus condiciones."],
        },
        "La norma regula los abonos y sus condiciones.",
    ).valido is False
    assert verificar_resumen(
        {
            "de_que_trata": "La norma se aprobó en dos mil veintiséis.",
            "medidas": ["Regula las ayudas.", "Establece requisitos."],
        },
        "La norma regula ayudas y requisitos.",
    ).valido is False
    assert verificar_resumen(
        {
            "de_que_trata": "La norma describe las ayudas públicas.",
            "medidas": ["Se aplica a 100 personas."],
        },
        source,
    ).valido is False


def test_verification_rejects_english_and_unreferenced_law_names():
    english = verificar_resumen(
        {
            "de_que_trata": "This law establishes rules for workers.",
            "medidas": ["It changes their rights.", "It regulates public services."],
        },
        "La norma regula los derechos de las personas trabajadoras.",
    )
    assert not english.valido
    assert any("español" in failure for failure in english.fallos)

    fabricated_reference = verificar_resumen(
        {
            "de_que_trata": "La norma regula las ayudas públicas.",
            "medidas": ["Modifica la Ley 7/2026.", "Regula su aplicación."],
        },
        "La norma prevé 7 medidas de aplicación en 2026.",
    )
    assert any(
        "referencia normativa sin respaldo" in failure
        for failure in fabricated_reference.fallos
    )


def test_lexicon_term_in_source_is_not_flagged_and_bad_sentence_is_removed():
    source = (
        "La exposición califica la medida como necesaria. "
        "La norma regula ayudas. El texto usa la palabra histórica."
    )
    accepted = verificar_resumen(
        {
            "de_que_trata": "La exposición la califica como necesaria.",
            "medidas": [
                "La medida histórica modifica las ayudas.",
                "La norma regula ayudas públicas.",
                "La norma es esencial para todos.",
            ],
        },
        source,
    )
    assert accepted.valido
    assert accepted.contenido["medidas"] == [
        "La medida histórica modifica las ayudas.",
        "La norma regula ayudas públicas.",
    ]
    assert any("esencial" in failure for failure in accepted.fallos)


def test_base_selection_and_block_count_are_context_bounded():
    fixture = ROOT / "tests/fixtures/boe-BOE-A-2026-21317.html"
    document = parse_boe_html(
        fixture.read_bytes(),
        "BOE-A-2026-21317",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21317",
    )
    assert seleccionar_base(document, 40960)[0] == "completo"
    long_document = replace(
        document,
        texto=("Texto de norma.\n\n" * 10000),
        preambulo="Exposición breve.",
        indice=("Artículo 1. Objeto.",),
        articulos=(("Artículo 1. Objeto.", "La norma regula el objeto."),),
    )
    assert seleccionar_base(long_document, 40960)[0] == "preambulo_indice"
    very_long = replace(
        long_document,
        preambulo="Exposición extensa. " * 10000,
        indice=(),
        articulos=(),
    )
    assert seleccionar_base(very_long, 40960)[0] == "por_bloques"
    blocks = dividir_en_bloques(("A" * 1000) + "\n\n" + ("B" * 1000), 3000, max_blocks=5)
    assert len(blocks) > 1
    with pytest.raises(ResumenError, match="máximo"):
        dividir_en_bloques("Texto. " * 5000, 3000, max_blocks=1)


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status
        self.content = payload if isinstance(payload, bytes) else b""
        self.headers = {}
        self.text = payload.decode() if isinstance(payload, bytes) else ""

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.headers = {}
        self.requests = []

    def post(self, url, *, json, timeout):
        self.requests.append((url, json, timeout))
        response = self.responses.pop(0)
        return response if isinstance(response, FakeResponse) else FakeResponse(response)

    def get(self, url, *, timeout):
        self.requests.append((url, timeout))
        response = self.responses.pop(0)
        return response if isinstance(response, FakeResponse) else FakeResponse(response)


def test_ollama_client_sends_explicit_context_and_think_false_and_strips_reasoning():
    session = FakeSession(
        [
            {
                "message": {
                    "content": '<think>razonamiento privado</think>{"de_que_trata":"Describe","medidas":["Medida"]}'
                },
                "prompt_eval_count": 100,
                "prompt_eval_duration": 1_000_000_000,
                "eval_count": 20,
                "eval_duration": 2_000_000_000,
            }
        ]
    )
    client = OllamaClient(
        session=session,
        model="qwen3:8b",
        think=False,
        num_ctx=40960,
    )
    result = client.generate("Texto oficial")
    request = session.requests[0][1]
    assert request["think"] is False
    assert request["options"]["num_ctx"] == 40960
    assert request["options"]["temperature"] == 0.1
    assert request["options"]["seed"] == 42
    assert "entrada_en_vigor" not in request["format"]["properties"]
    assert "razonamiento privado" not in result.contenido
    assert result.prompt_eval_tps == 100
    assert result.eval_tps == 10


@pytest.mark.parametrize(
    "response,expected",
    [
        (FakeResponse({}, status=500), "Ollama no disponible"),
        (FakeResponse("not-json"), "respuesta JSON no válida"),
    ],
)
def test_ollama_client_reports_server_and_response_errors(response, expected):
    client = OllamaClient(session=FakeSession([response]))
    with pytest.raises(ResumenError, match=expected):
        client.generate("Texto oficial")


def test_ollama_client_reports_timeout_without_suppressing_it():
    class TimeoutSession:
        def post(self, url, *, json, timeout):
            raise requests.Timeout("timeout de prueba")

    client = OllamaClient(session=TimeoutSession())
    with pytest.raises(ResumenError, match="Ollama no disponible"):
        client.generate("Texto oficial")


def test_verifier_rejects_invalid_and_truncated_json():
    assert not verificar_resumen('{"de_que_trata":"Texto"', "Texto oficial.").valido
    assert not verificar_resumen("{", "Texto oficial.").valido


class FakeClock:
    def __init__(self):
        self.value = 0.0
        self.sleeps = []

    def now(self):
        return self.value

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.value += duration


class FakeDBForText:
    def __init__(self):
        self.rows = {}

    def obtener_texto_boe(self, boe_id):
        return self.rows.get(boe_id)

    def guardar_texto_boe(self, row):
        self.rows[row["boe_id"]] = row


def test_boe_client_applies_robots_user_agent_rate_limit_and_cache(tmp_path):
    html = (
        ROOT / "tests/fixtures/boe-BOE-A-2026-24700.html"
    ).read_bytes()
    session = FakeSession(
        [
            b"User-agent: *\nAllow: /diario_boe/txt.php\n",
            html,
        ]
    )
    clock = FakeClock()
    db = FakeDBForText()
    client = BOEClient(
        tmp_path,
        session=session,
        clock=clock.now,
        sleep=clock.sleep,
        database_module=db,
    )
    doc, content, digest, path = client.get_document(
        "BOE-A-2026-24700",
        today=date(2026, 12, 10),
    )
    assert doc.n_articulos == 2
    assert content == html
    assert len(digest) == 64
    assert path.is_file()
    assert len(session.requests) == 2
    assert session.headers["User-Agent"].startswith("CongresoTransparente/")
    assert clock.sleeps == [pytest.approx(1.1)]
    client.get_document("BOE-A-2026-24700", today=date(2026, 12, 10))
    assert len(session.requests) == 2


def test_boe_client_reuses_preexisting_cache_without_database_row(tmp_path):
    boe_id = "BOE-A-2026-24700"
    html = (ROOT / "tests/fixtures" / f"boe-{boe_id}.html").read_bytes()
    cached_path = tmp_path / f"boe-{boe_id}.html"
    cached_path.write_bytes(html)
    session = FakeSession([b"User-agent: *\nAllow: /diario_boe/txt.php\n"])
    db = FakeDBForText()
    client = BOEClient(tmp_path, session=session, database_module=db)

    document, content, digest, path = client.get_document(
        boe_id, today=date(2026, 12, 10)
    )

    assert document.boe_id == boe_id
    assert content == html
    assert path == cached_path
    assert db.rows[boe_id]["hash"] == digest
    assert len(session.requests) == 1


def test_boe_client_does_not_download_disallowed_page(tmp_path):
    session = FakeSession([b"User-agent: *\nDisallow: /diario_boe/txt.php\n"])
    client = BOEClient(tmp_path, session=session, database_module=FakeDBForText())
    with pytest.raises(BOERobotsDisallowed):
        client.get_document(
            "BOE-A-2026-24700",
            today=date(2026, 12, 10),
        )
    assert len(session.requests) == 1


class FakeSummaryDB:
    def __init__(self):
        self.summary = None
        self.saved = []

    def obtener_resumen_boe(self, *args):
        return self.summary

    def perfil_rendimiento_resumen(self, model):
        return {"prompt_tps": None, "generation_tps": None}

    def guardar_resumen_boe(self, record):
        self.saved.append(record)
        self.summary = {
            **record,
            "id": len(self.saved),
        }
        return len(self.saved)


class FakeSourceClient:
    def __init__(self, document):
        self.document = document

    def get_document(self, *args, **kwargs):
        return self.document, b"source", "a" * 64, Path("cached.html")


class FakeOllama:
    model = "qwen3:8b"
    num_ctx = 40960

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def generate(
        self,
        text,
        *,
        system_prompt=None,
        temperature=None,
        num_predict=300,
        timeout=None,
    ):
        self.calls.append(
            {
                "text": text,
                "system_prompt": system_prompt,
                "temperature": temperature,
                "num_predict": num_predict,
                "timeout": timeout,
            }
        )
        return ResultadoOllama(
            contenido=self.outputs.pop(0),
            modelo=self.model,
            num_ctx=self.num_ctx,
            duracion_s=1.5,
            prompt_eval_count=200,
            prompt_eval_duration_s=1.0,
            prompt_eval_tps=200,
            eval_count=25,
            eval_duration_s=2.0,
            eval_tps=12.5,
        )


def _small_document():
    return parse_boe_html(
        (ROOT / "tests/fixtures/boe-BOE-A-2026-21317.html").read_bytes(),
        "BOE-A-2026-21317",
        "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21317",
    )


def test_generation_retries_once_then_caches_accepted_result():
    db = FakeSummaryDB()
    ollama = FakeOllama(
        [
            '{"de_que_trata":"La norma entra en vigor en 2026.","medidas":["Establece reglas para los funcionarios."]}',
            '{"de_que_trata":"La norma regula el régimen de los funcionarios.","medidas":["Establece procedimientos para los centros penitenciarios."]}',
        ]
    )
    result = generar_explicacion(
        {"id": 8, "boe_id": "BOE-A-2026-21317", "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21317"},
        boe_client=FakeSourceClient(_small_document()),
        ollama=ollama,
        db=db,
        clock=lambda: 0.0,
    )
    assert result["estado"] == "ok"
    assert len(ollama.calls) == 2
    assert RETRY_MARKER in (ollama.calls[1]["system_prompt"] or "")
    assert ollama.calls[1]["temperature"] == 0
    stored = db.saved[0]
    assert stored["prompt_version"] == PROMPT_VERSION
    assert stored["num_ctx"] == 40960
    assert stored["duracion_s"] == 0

    cached = dict(db.summary)
    cached["estado"] = "rechazado"
    db.summary = cached
    again = generar_explicacion(
        {"id": 8, "boe_id": "BOE-A-2026-21317", "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-21317"},
        boe_client=FakeSourceClient(_small_document()),
        ollama=ollama,
        db=db,
    )
    assert again["cached"]
    assert len(ollama.calls) == 2


RETRY_MARKER = "Reescribe sin fechas"


def test_request_defers_block_based_summaries_without_calling_model():
    document = replace(
        _small_document(),
        texto=("Párrafo de norma.\n\n" * 12000),
        preambulo="Exposición extensa. " * 12000,
        indice=(),
        articulos=(),
    )
    ollama = FakeOllama([])
    with pytest.raises(GeneracionDiferida):
        generar_explicacion(
            {"id": 8, "boe_id": document.boe_id, "boe_url": document.url},
            boe_client=FakeSourceClient(document),
            ollama=ollama,
            db=FakeSummaryDB(),
            request_mode=True,
        )
    assert ollama.calls == []


def test_block_generation_uses_at_most_five_maps_plus_reduce():
    document = replace(
        _small_document(),
        texto=("Párrafo extenso sobre la norma.\n\n" * 12000),
        preambulo="Exposición extensa. " * 12000,
        indice=(),
        articulos=(),
    )
    map_output = '{"de_que_trata":"La norma regula servicios.","medidas":["Establece procedimientos."]}'
    final_output = '{"de_que_trata":"La norma regula servicios.","medidas":["Establece procedimientos."]}'
    ollama = FakeOllama([map_output] * 5 + [final_output])
    db = FakeSummaryDB()
    result = generar_explicacion(
        {"id": 8, "boe_id": document.boe_id, "boe_url": document.url},
        boe_client=FakeSourceClient(document),
        ollama=ollama,
        db=db,
        max_calls=6,
        max_seconds=300,
        clock=lambda: 0.0,
    )
    assert result["base"] == "por_bloques"
    assert len(ollama.calls) <= 6
    assert result["estado"] in {"ok", "rechazado", "error"}


def test_database_schema_v8_and_summary_cache_persist(tmp_path, monkeypatch):
    path = tmp_path / "schema.db"
    database.init_db(path)
    monkeypatch.setattr(database, "DB_PATH", path)
    database.guardar_ley(
        {
            "expediente": "test:boe-summary",
            "titulo": "Ley de prueba",
            "estado": "Leyes",
            "boe_id": "BOE-A-2026-12345",
            "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-12345",
        }
    )
    norm = database.buscar_normas("Ley de prueba")[0]
    database.guardar_texto_boe(
        {
            "boe_id": "BOE-A-2026-12345",
            "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-12345",
            "hash": "a" * 64,
            "descargado_en": "2026-12-10T00:00:00+00:00",
            "tamano": 123,
            "ruta_cache": "data/cache/boe_textos/test.html",
            "tiene_preambulo": True,
            "n_articulos": 1,
        }
    )
    summary_id = database.guardar_resumen_boe(
        {
            "norma_id": norm["id"],
            "boe_id": "BOE-A-2026-12345",
            "texto_hash": "a" * 64,
            "modelo": "qwen3:8b",
            "prompt_version": PROMPT_VERSION,
            "base": "completo",
            "contenido_json": '{"de_que_trata":"Texto","medidas":["Medida"]}',
            "estado": "ok",
            "generado_en": "2026-12-10T00:00:00+00:00",
            "duracion_s": 12.5,
            "num_ctx": 40960,
            "prompt_eval_count": 250,
            "prompt_eval_duration_s": 2.0,
            "prompt_eval_tps": 125,
            "eval_count": 30,
            "eval_duration_s": 10,
            "eval_tps": 3,
        }
    )
    assert database.obtener_texto_boe("BOE-A-2026-12345")["hash"] == "a" * 64
    cached = database.obtener_resumen_boe(
        norm["id"], "a" * 64, "qwen3:8b", PROMPT_VERSION
    )
    assert cached["id"] == summary_id
    assert cached["num_ctx"] == 40960
    assert database.registrar_aviso_error_resumen(summary_id) == 1
    assert database.estadisticas_resumenes_boe() == {
        "guardados": 1,
        "ok": 1,
        "rechazados": 0,
        "errores": 0,
        "duracion_media_s": 12.5,
        "avisos_error": 1,
    }
    assert database.perfil_rendimiento_resumen("qwen3:8b") == {
        "prompt_tps": 125,
        "generation_tps": 3,
    }
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT valor FROM meta WHERE clave='schema_version'"
        ).fetchone()[0] == "10"
        for table in (
            "boe_textos",
            "resumenes_boe",
            "resumenes_avisos_error",
        ):
            assert connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
        columns = {
            row[1]
            for row in connection.execute(
            "PRAGMA table_info(resumenes_avisos_error)"
            )
        }
        assert "chat_id" not in columns


def test_backup_script_uses_consistent_sqlite_backup_api(tmp_path):
    from scripts.backup_db import backup_database

    source = tmp_path / "source.db"
    with sqlite3.connect(source) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE sample(value TEXT)")
        connection.execute("INSERT INTO sample VALUES('in-wal')")
    backup = backup_database(source, tmp_path / "backups", retention=10)
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT value FROM sample").fetchone()[0] == "in-wal"
