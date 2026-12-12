import json
from pathlib import Path

import pytest

import database
import explicacion_titulos as et
import scraper
from explicacion_prompts import PROMPT_VERSION


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test-explanations.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    return path


@pytest.fixture
def voting_html():
    fixture = Path(__file__).parent / "fixtures" / "votaciones.html"
    return fixture.read_text(encoding="utf-8")


def test_title_normalization_and_hash_ignore_whitespace():
    first = "  Ley 3/2026,\n de modificación  "
    second = "Ley 3/2026, de modificación"

    assert et.normalizar_titulo(first) == second
    assert et.hash_titulo(first) == et.hash_titulo(second)


def test_extraction_preserves_middle_dot_inside_clean_initiative_title():
    title = "IV. Debate. · Iniciativa con · separador propio"

    assert et.extraer_titulo_iniciativa(title) == "Iniciativa con · separador propio"
    assert et.extraer_titulo_iniciativa("Título con · signo") == "Título con · signo"


def test_point_vote_without_initiative_uses_fallback_without_calling_model():
    class Model:
        model = "qwen3:8b"

        def generate(self, *args, **kwargs):
            pytest.fail("No debe invocarse el modelo para estos votos por puntos.")

    class Cache:
        def obtener_explicacion_titulo(self, *args):
            pytest.fail("No debe consultarse la caché en un punto sin título.")

    glossary_version, glossary = et.cargar_glosario()
    for vote_number in (1, 5):
        result = et.generar_explicacion_votacion(
            {
                "sesion": 130,
                "numero_votacion": vote_number,
                "titulo": f"III. Proposiciones no de Ley. · Punto {vote_number}.",
                "titulo_iniciativa": "Título general desde la fuente auxiliar",
            },
            model_client=Model(),
            glosario_version=glossary_version,
            glosario=glossary,
            database_module=Cache(),
        )

        assert result.estado == "respaldo"
        assert "título de la iniciativa no está disponible" in result.contenido
        assert "PUNTO" not in result.contenido
        assert ".." not in result.contenido


def test_unsafe_popular_group_tramas_title_uses_permanent_fallback_without_model():
    class Model:
        model = "gemma3:4b"

        def generate(self, *args, **kwargs):
            pytest.fail("El título #17 se debe enviar siempre al respaldo.")

    class Cache:
        record = None

        def guardar_explicacion_titulo(self, record):
            self.record = dict(record)

        def obtener_explicacion_titulo(self, *args):
            return self.record

    version, glossary = et.cargar_glosario()
    cache = Cache()
    result = et.generar_explicacion_votacion(
        {
            "titulo": (
                "IV. Mociones consecuencia de interpelaciones urgentes. · "
                "Moción consecuencia de interpelación urgente del Grupo "
                "Parlamentario Popular en el Congreso, sobre las múltiples "
                "tramas corruptas que actuaban en el Gobierno y, especialmente, "
                "en el Ministerio de Hacienda."
            ),
            "titulo_iniciativa": (
                "Moción consecuencia de interpelación urgente del Grupo "
                "Parlamentario Popular en el Congreso, sobre las múltiples "
                "tramas corruptas que actuaban en el Gobierno y, especialmente, "
                "en el Ministerio de Hacienda."
            ),
            "tipo_votacion": "Moción",
        },
        model_client=Model(),
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )

    assert result.estado == "rechazado"
    assert "acusacion_atribuida" in result.motivo
    assert "tramas corruptas" in cache.record["motivo_rechazo"]


def test_ollama_client_rejects_non_local_endpoint():
    with pytest.raises(ValueError, match="servicio local"):
        et.OllamaTituloClient(url="https://example.invalid", model="qwen3:8b")


def test_ollama_client_sends_local_structured_request_and_strips_reasoning():
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": "<think>interno</think>{\"explicacion\":\"ok\"}"}}

    class Session:
        def __init__(self):
            self.payload = None

        def post(self, url, *, json, timeout):
            self.payload = json
            assert url == "http://127.0.0.1:11434/api/chat"
            assert timeout == 60
            return Response()

    session = Session()
    client = et.OllamaTituloClient(
        url="http://127.0.0.1:11434",
        model="qwen3:8b",
        timeout=60,
        session=session,
    )
    raw, _ = client.generate("Título", "votación", ())

    assert raw == '{"explicacion":"ok"}'
    assert session.payload["think"] is False
    assert session.payload["format"] == et.OUTPUT_SCHEMA
    assert session.payload["options"]["num_ctx"] == 2048
    assert session.payload["options"]["num_predict"] == 200
    assert session.payload["options"]["seed"] == 42


def test_vote_model_messages_never_include_agenda_headings():
    class Response:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": self.content}}

    class Session:
        def __init__(self):
            self.payloads = []

        def post(self, url, *, json, timeout):
            self.payloads.append(json)
            title = json["messages"][1]["content"]
            if "Real Decreto-ley 26/2026" in title:
                explanation = (
                    "Según su título, el Real Decreto-ley 26/2026 adopta "
                    "medidas urgentes para la vivienda."
                )
            else:
                explanation = (
                    "Según su título, se tramita como proyecto de ley el "
                    "Real Decreto-ley 20/2026."
                )
            return Response(json_module.dumps({"explicacion": explanation}))

    class Cache:
        def obtener_explicacion_titulo(self, *args):
            return None

        def guardar_explicacion_titulo(self, record):
            return None

    import json as json_module

    session = Session()
    model = et.OllamaTituloClient(model="gemma3:4b", session=session)
    version, glossary = et.cargar_glosario()
    votes = (
        {
            "titulo": (
                "PUNTO UNICO. Convalidación o derogación de Reales "
                "Decretos-leyes. · Real Decreto-ley 26/2026, de 29 de "
                "septiembre, por el que se adoptan medidas urgentes para "
                "la protección de la función social de la vivienda."
            ),
            "titulo_iniciativa": (
                "Real Decreto-ley 26/2026, de 29 de septiembre, por el que "
                "se adoptan medidas urgentes para la protección de la "
                "función social de la vivienda."
            ),
        },
        {
            "titulo": (
                "III. Tramitación como Proyecto de Ley por el procedimiento "
                "de urgencia. · Tramitación como Proyecto de Ley por el "
                "procedimiento de urgencia del Real Decreto-ley 20/2026, "
                "de 29 de julio."
            ),
            "titulo_iniciativa": (
                "Tramitación como Proyecto de Ley por el procedimiento de "
                "urgencia del Real Decreto-ley 20/2026, de 29 de julio."
            ),
        },
    )
    for vote in votes:
        result = et.generar_explicacion_votacion(
            vote,
            model_client=model,
            glosario_version=version,
            glosario=glossary,
            database_module=Cache(),
        )
        assert result.estado == "ok"

    assert len(session.payloads) == 2
    for payload in session.payloads:
        sent = payload["messages"][1]["content"]
        assert "PUNTO UNICO" not in sent
        assert "Convalidación o derogación de Reales Decretos-leyes." not in sent
        assert "III. Tramitación" not in sent
        assert "procedimiento de urgencia." not in sent.split("TITULO:", 1)[0]


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (et.requests.Timeout("timeout"), "tiempo"),
        (et.requests.HTTPError("500"), "no disponible"),
    ],
)
def test_ollama_client_reports_timeout_and_http_failures(failure, message):
    class Session:
        def post(self, *args, **kwargs):
            raise failure

    client = et.OllamaTituloClient(
        url="http://localhost:11434",
        model="qwen3:8b",
        session=Session(),
    )
    with pytest.raises(et.ExplicacionError, match=message):
        client.generate("Título", "norma", ())


def test_ollama_client_reports_invalid_response_json():
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            raise ValueError("invalid")

    class Session:
        def post(self, *args, **kwargs):
            return Response()

    client = et.OllamaTituloClient(session=Session())
    with pytest.raises(et.ExplicacionError, match="JSON inválido"):
        client.generate("Título", "norma", ())


def test_generation_caches_by_normalized_title_and_versions():
    class Model:
        model = "qwen3:8b"

        def __init__(self):
            self.calls = 0

        def generate(self, *args, **kwargs):
            self.calls += 1
            assert args[0] == "Ley 3/2026 sobre cribado neonatal"
            return (
                '{"explicacion":"Según su título, se refiere al cribado neonatal."}',
                1.25,
            )

    class Cache:
        record = None

        def obtener_explicacion_titulo(self, *key):
            if self.record and key == (
                self.record["texto_hash"],
                self.record["modelo"],
                self.record["prompt_version"],
                self.record["glosario_version"],
            ):
                return self.record
            return None

        def guardar_explicacion_titulo(self, record):
            self.record = dict(record)

    version, glossary = et.cargar_glosario()
    model, cache = Model(), Cache()
    first = et.generar_explicacion(
        " Ley 3/2026 sobre cribado neonatal ",
        "norma",
        model_client=model,
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )
    second = et.generar_explicacion(
        "Ley 3/2026\nsobre cribado neonatal",
        "norma",
        model_client=model,
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )

    assert first.estado == "ok"
    assert second.cacheada
    assert model.calls == 1


def test_rejected_generation_retries_once_then_uses_fallback():
    class Model:
        model = "qwen3:8b"

        def __init__(self):
            self.outputs = [
                '{"explicacion":"Según su título, se refiere a dos asuntos."}',
                '{"explicacion":"Según su título, se refiere a dos asuntos."}',
            ]

        def generate(self, *args, **kwargs):
            return self.outputs.pop(0), 0.1

    class Cache:
        record = None

        def obtener_explicacion_titulo(self, *args):
            return self.record

        def guardar_explicacion_titulo(self, record):
            self.record = dict(record)

    version, glossary = et.cargar_glosario()
    model, cache = Model(), Cache()
    result = et.generar_explicacion(
        "Ley sobre cribado neonatal",
        "norma",
        model_client=model,
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )

    assert result.estado == "rechazado"
    assert "Según su título" in result.contenido
    assert cache.record["estado"] == "rechazado"
    assert len(model.outputs) == 0
    cached = et.generar_explicacion(
        "Ley sobre cribado neonatal",
        "norma",
        model_client=Model(),
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )
    assert cached.cacheada
    assert cached.estado == "rechazado"


def test_glossary_loads_reviewed_entries_only_and_limits_to_four():
    version, glossary = et.cargar_glosario()
    title = (
        "Decreto-ley: convalidación o derogación y enmienda a la totalidad; "
        "grupo parlamentario y expediente."
    )

    matched = et.definiciones_aplicables(title, glossary, limite=4)
    assert version == "glosario-titulos-2"
    assert len(glossary) == 55
    assert len(matched) == 4
    assert all(entry.revisado for entry in matched)
    assert et.definiciones_aplicables(title, glossary, limite=0) == ()


def test_glossary_draft_entries_are_not_injected():
    _, glossary = et.cargar_glosario()
    entries = et.definiciones_aplicables(
        "El texto refundido y el Estatuto de los Trabajadores",
        glossary,
    )

    assert entries == ()


def test_verifier_accepts_supported_simple_paraphrase_and_diacritic_fold():
    result = et.verificar_explicacion(
        {
            "explicacion": (
                "Según su título, esta norma se refiere a la protección de "
                "las personas menores."
            )
        },
        "Norma sobre protección de las personas menores",
    )

    assert result.valido
    assert all(result.comprobaciones.values())


def test_format_rejection_names_the_failing_sentence_count():
    verification = et.verificar_explicacion(
        {
            "explicacion": (
                "Según su título, trata sobre una ley. "
                "El texto regula una materia. Otra frase adicional. "
                "Y una cuarta."
            )
        },
        "Ley sobre una materia",
    )

    assert not verification.comprobaciones["forma"]
    assert any("forma:" in failure and "sentence_count=4" in failure for failure in verification.fallos)


def test_number_normalization_is_limited_to_monetary_amounts():
    assert et._number_key("1.234") != et._number_key("1234")
    assert et._number_key("1.234", amount=True) == et._number_key("1234", amount=True)
    assert et._number_key("1.9") != et._number_key("19")


def test_verifier_does_not_normalize_year_separators_and_accepts_ordinal():
    invented_year = et.verificar_explicacion(
        {"explicacion": "Según su título, se refiere al año 2.023."},
        "Ley para el ejercicio 2023",
    )
    matching_ordinal = et.verificar_explicacion(
        {"explicacion": "Según su título, modifica el apartado 1.9.ª."},
        "Ley sobre el apartado 1.9.ª",
    )

    assert not invented_year.comprobaciones["cifras_fechas"]
    assert any("cifras_fechas" in failure and "2.023" in failure for failure in invented_year.fallos)
    assert matching_ordinal.comprobaciones["cifras_fechas"]


def test_verifier_rejects_unsupported_legal_parliamentary_term():
    verification = et.verificar_explicacion(
        {"explicacion": "Según su título, la Propuesta de Ley regula la materia."},
        "Proyecto de Ley sobre una materia",
    )

    assert not verification.comprobaciones["terminologia_juridica"]
    assert any(
        "terminologia_juridica" in failure and "Propuesta de Ley" in failure
        for failure in verification.fallos
    )


@pytest.mark.parametrize(
    ("title", "unsafe", "safe"),
    [
        (
            "Moción del Grupo Parlamentario Popular sobre las tramas corruptas en el Gobierno.",
            "Según su título, las tramas corruptas actuaban en el Gobierno.",
            "Según su título, el Grupo Parlamentario Popular plantea una moción "
            "sobre las tramas que describe como «corruptas» en el Gobierno.",
        ),
        (
            "Proposición no de Ley del Grupo Parlamentario X sobre el fraude en una entidad.",
            "Según su título, hubo fraude en una entidad.",
            "Según su título, el Grupo Parlamentario X plantea una iniciativa "
            "sobre lo que describe como «fraude» en una entidad.",
        ),
        (
            "Moción consecuencia de interpelación urgente del Grupo Parlamentario Y sobre corrupción.",
            "Según su título, la corrupción está extendida.",
            "Según su título, el Grupo Parlamentario Y plantea una moción como "
            "consecuencia de una interpelación urgente sobre lo que describe "
            "como «corrupción».",
        ),
    ],
)
def test_accusation_requires_attribution_or_literal_quote(title, unsafe, safe):
    unsafe_result = et.verificar_explicacion({"explicacion": unsafe}, title)
    safe_result = et.verificar_explicacion({"explicacion": safe}, title)

    assert not unsafe_result.comprobaciones["acusacion_atribuida"]
    assert not unsafe_result.valido
    assert safe_result.comprobaciones["acusacion_atribuida"]
    assert "acusacion_atribuida" in safe_result.comprobaciones


def test_prompt_seven_uses_glossary_parenthetically_and_selects_diverse_sample(
    monkeypatch,
):
    from explicacion_prompts import SYSTEM_PROMPT
    import scripts.evaluar_explicaciones as evaluation
    from explicacion_service import ExplicacionItem
    from scripts.evaluar_explicaciones import (
        REQUIRED_TYPE_COVERAGE,
        _evaluation_type,
        seleccionar_muestra,
    )

    assert PROMPT_VERSION == "explicacion-titulos-7"
    assert "nunca presentes esa acusación como un hecho" in SYSTEM_PROMPT.casefold()
    assert "consecuencia de una interpelación urgente" in SYSTEM_PROMPT
    assert "solo para aclarar el término correspondiente" in SYSTEM_PROMPT.casefold()
    titles = (
        ("norma", "Real Decreto-ley 1/2026 sobre una materia", "decreto-ley"),
        ("norma", "Ley 1/2026 sobre una materia", "ley"),
        ("norma", "Ley Orgánica 1/2026 sobre una materia", "ley orgánica"),
        ("votacion", "Enmienda a la totalidad de un proyecto", "enmienda"),
        ("votacion", "Moción del Grupo Parlamentario", "moción"),
        ("votacion", "Proposición no de Ley del Grupo Parlamentario", "PNL"),
        ("votacion", "Dictamen de la Comisión Mixta", "dictamen"),
    )
    items = [
        ExplicacionItem(kind, index, title, "contexto", "2026-01-01")
        for index, (kind, title, _) in enumerate(titles, start=1)
    ]
    assert [
        _evaluation_type(item) for item in items
    ] == [expected for _, _, expected in titles]
    assert _evaluation_type(
        ExplicacionItem(
            "votacion",
            0,
            "III. Proposiciones no de Ley. · Votación separada por puntos. · Punto 1.",
            "contexto",
            "2026-01-01",
            respaldo_directo=True,
        )
    ) == "PNL"
    items.extend(
        ExplicacionItem(
            "norma",
            index,
            f"Título de prueba {index} " + ("asunto " * 70 if 12 <= index <= 16 else ""),
            "contexto",
            "2025-01-01",
        )
        for index in range(8, 31)
    )
    monkeypatch.setattr(evaluation, "listar_titulos_unicos", lambda: items)
    monkeypatch.setattr(evaluation, "_calibration_hashes", lambda _: set())
    monkeypatch.setattr(
        evaluation,
        "_previously_rejected_hashes",
        lambda: {item.hash for item in items[7:12]},
    )
    sample = seleccionar_muestra()
    assert len(sample) == 30
    assert sum(entry["holdout"] for entry in sample) >= 15
    assert sum(entry["previously_rejected"] for entry in sample) >= 5
    assert sum(entry["long"] for entry in sample) >= 5
    assert sum(entry["item"].tipo == "votacion" for entry in sample) >= 3
    assert set(REQUIRED_TYPE_COVERAGE).issubset(
        {_evaluation_type(entry["item"]) for entry in sample}
    )


def test_verifier_rejects_inferred_element_counts_but_allows_indefinite_article():
    counted = et.verificar_explicacion(
        {"explicacion": "Según su título, se modifican dos leyes."},
        "Proyecto de Ley sobre una materia",
    )
    singular = et.verificar_explicacion(
        {"explicacion": "Según su título, se presenta una enmienda."},
        "Enmienda a la totalidad del Proyecto de Ley",
    )

    assert not counted.comprobaciones["sin_recuento"]
    assert singular.comprobaciones["sin_recuento"]


def test_rejection_persists_check_and_concrete_token():
    class Model:
        model = "gemma3:4b"

        def __init__(self):
            self.outputs = [
                '{"explicacion":"Según su título, la Propuesta de Ley regula la materia."}',
                '{"explicacion":"Según su título, la Propuesta de Ley regula la materia."}',
            ]

        def generate(self, *args, **kwargs):
            return self.outputs.pop(0), 0.1

    class Cache:
        record = None

        def obtener_explicacion_titulo(self, *args):
            return None

        def guardar_explicacion_titulo(self, record):
            self.record = dict(record)

    version, glossary = et.cargar_glosario()
    cache = Cache()
    result = et.generar_explicacion(
        "Proyecto de Ley sobre una materia",
        "Votación",
        model_client=Model(),
        glosario_version=version,
        glosario=glossary,
        database_module=cache,
    )
    failures = json.loads(cache.record["comprobaciones_fallidas"])

    assert result.estado == "rechazado"
    assert any("terminologia_juridica" in failure and "Propuesta de Ley" in failure for failure in failures)
    assert "terminologia_juridica" in cache.record["motivo_rechazo"]
    assert "Propuesta de Ley" in cache.record["motivo_rechazo"]


def test_bigram_overlap_is_informational_and_bounded():
    overlap = et.medir_solapamiento_bigramas(
        "Según su título, modifica la Ley General de Salud.",
        "Ley General de Salud Pública y servicios sanitarios.",
    )

    assert 0 < overlap < 1


@pytest.mark.parametrize(
    ("text", "title", "failed_check"),
    [
        (
            "Segun su título, esta norma modifica la Ley 3/2026.",
            "Ley 3/2026 de modificación",
            "atribucion",
        ),
        (
            "Según su título, esta norma modifica la Ley 3/2025.",
            "Ley 3/2026 de modificación",
            "cifras_fechas",
        ),
        (
            "Según su título, se refiere a dos normas.",
            "Norma de modificación",
            "cifras_fechas",
        ),
        (
            "Según su título, esta norma reducirá los plazos.",
            "Norma sobre los plazos",
            "lexico",
        ),
        (
            "Según su título, el glosario explica este término.",
            "Norma sobre un término",
            "meta_lenguaje",
        ),
        (
            "Según su título, esta norma modifica la Ley 3/2026",
            "Ley 3/2026 de modificación",
            "punto_final",
        ),
        (
            "Según su título, trata de proteger a las personas.",
            "Norma sobre protección de personas",
            "sin_intencion_ambigua",
        ),
        (
            "Según su título, la moción denuncia varias tramas.",
            "Moción sobre varias tramas en la Administración",
            "sin_postura",
        ),
    ],
)
def test_verifier_rejects_required_quality_failures(text, title, failed_check):
    verification = et.verificar_explicacion(
        {"explicacion": text},
        title,
    )

    assert not verification.valido
    assert not verification.comprobaciones[failed_check]


@pytest.mark.parametrize(
    "sentence",
    [
        "Este decreto-ley aprueba medidas.",
        "También modifica la norma.",
        "(decreto-ley) Este Real Decreto aprueba medidas.",
        "(decreto-ley) También modifica la norma.",
    ],
)
def test_verifier_does_not_flag_sentence_initial_capitalization_or_glossary_parenthetical(sentence):
    verification = et.verificar_explicacion(
        {"explicacion": f"Según su título, la norma regula una materia. {sentence}"},
        "Norma de regulación y modificación",
    )

    assert verification.comprobaciones["solo_fuentes"]


def test_json_meta_language_is_not_misclassified_as_an_unsupported_acronym():
    verification = et.verificar_explicacion(
        {"explicacion": "Según su título, la norma regula una materia. JSON inválido."},
        "Norma de regulación",
    )

    assert verification.comprobaciones["solo_fuentes"]
    assert not verification.comprobaciones["meta_lenguaje"]


def test_verifier_allows_plain_language_use_of_matching_glossary_definition():
    _, glossary = et.cargar_glosario()
    definitions = et.definiciones_aplicables("Real Decreto-ley", glossary)
    verification = et.verificar_explicacion(
        {
            "explicacion": (
                "Según su título, el decreto-ley es una norma con rango de ley "
                "dictada por el Gobierno en circunstancias de urgencia."
            )
        },
        "Real Decreto-ley",
        definiciones=definitions,
    )

    assert verification.comprobaciones["definiciones_relevantes"]


def test_no_detail_phrase_only_allowed_for_vague_title():
    ordinary = et.verificar_explicacion(
        {"explicacion": "Según su título, el título no lo detalla."},
        "Ley sobre un asunto concreto",
    )
    vague = et.verificar_explicacion(
        {"explicacion": "Según su título, el título no lo detalla."},
        "Norma sobre determinados aspectos.",
    )

    assert not ordinary.comprobaciones["no_lo_detalla"]
    assert vague.comprobaciones["no_lo_detalla"]


def test_json_vote_parser_persists_text_expediente_with_middle_dot():
    initiative = "Proposición no de Ley · propuesta sobre vivienda"
    payload = {
        "informacion": {
            "sesion": 203,
            "numeroVotacion": 1,
            "fecha": "02/10/2026",
            "titulo": "Votación",
            "textoExpediente": initiative,
        },
        "totales": {
            "presentes": 1,
            "afavor": 1,
            "enContra": 0,
            "abstenciones": 0,
            "noVotan": 0,
        },
        "votaciones": [
            {
                "diputado": "Diputada de Prueba",
                "grupo": "Grupo",
                "voto": "Sí",
                "asiento": "",
            }
        ],
    }

    parsed = scraper.parsear_detalle_votacion_json(payload)
    assert parsed["expediente"] == initiative
    assert parsed["titulo_iniciativa"] == initiative


def test_html_vote_parser_persists_clean_title_without_agenda_header(voting_html):
    votes = scraper.parsear_votaciones_html(voting_html)

    assert votes[0]["titulo_iniciativa"].startswith("Real Decreto-ley 26/2026")
    assert "PUNTO UNICO" not in votes[0]["titulo_iniciativa"]
    assert " · " not in votes[0]["titulo_iniciativa"]


def test_schema_v10_persists_requests_initiative_title_and_explanation_cache(db_path):
    with database._connection() as connection:
        version = connection.execute(
            "SELECT valor FROM meta WHERE clave='schema_version'"
        ).fetchone()[0]
        assert version == "10"
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "explicaciones_solicitudes" in tables
        assert "titulo_iniciativa" in database._column_names(connection, "votaciones")
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 70,
            "titulo": "Votación",
            "titulo_iniciativa": "Iniciativa · con separador",
        }
    )
    with database._connection() as connection:
        saved = connection.execute(
            "SELECT titulo_iniciativa FROM votaciones "
            "WHERE sesion=203 AND numero_votacion=70"
        ).fetchone()
        assert saved["titulo_iniciativa"] == "Iniciativa · con separador"

    database.guardar_explicacion_titulo(
        {
            "texto_hash": "hash",
            "titulo_normalizado": "Título",
            "contexto": "Convalidación",
            "modelo": "qwen3:8b",
            "prompt_version": PROMPT_VERSION,
            "glosario_version": "glosario-titulos-1",
            "contenido": "Según su título, se refiere a un asunto.",
            "estado": "ok",
            "motivo_rechazo": None,
            "comprobaciones_fallidas": json.dumps([]),
            "generado_en": "2026-12-10T00:00:00+00:00",
            "duracion_s": 1.0,
        }
    )
    cached = database.obtener_explicacion_titulo(
        "hash", "qwen3:8b", PROMPT_VERSION, "glosario-titulos-1"
    )

    assert cached is not None
    assert cached["contenido"].startswith("Según")
    database.registrar_error_explicacion(cached["id"])
    assert database.contar_errores_explicaciones() == 1
