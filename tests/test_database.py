import sqlite3

import pytest

import database

import json
import hashlib
import subprocess
import sys
from pathlib import Path
import time


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test-transparencia.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    return path


def test_init_does_not_seed_demo_records(db_path):
    laws = database.obtener_ultimas_leyes()
    votes = database.obtener_ultimas_votaciones()

    assert laws == []
    assert votes == []


def test_calendar_contains_only_real_dates_with_saved_votes(db_path):
    for index, (day, demo) in enumerate(
        (("2026-10-02", 0), ("2026-10-05", 0), ("2026-10-06", 1)),
        start=1,
    ):
        database.guardar_votacion(
            {
                "legislatura": "XV",
                "sesion": 200 + index,
                "numero_votacion": 1,
                "fecha": day,
                "si": 1,
                "no": 0,
                "abstenciones": 0,
                "es_demo": demo,
            }
        )
    days = database.obtener_calendario("202610")
    months = database.obtener_meses_calendario()

    assert [row["fecha"] for row in days] == ["2026-10-02", "2026-10-05"]
    assert months == [{"mes": "2026-10", "cantidad": 2}]


def test_guardar_ley_updates_existing_expediente_and_normalizes_date(db_path):
    first = {
        "expediente": "json:ley-1",
        "titulo": "Título inicial",
        "fecha": "04/12/2026",
        "estado": "Leyes",
        "fuente_url": "https://congreso.es/ley.pdf",
    }
    database.guardar_ley(first)
    database.guardar_ley(
        {
            **first,
            "titulo": "Título actualizado",
            "fecha": "2026-12-03",
            "boe_url": "https://boe.es/boe-a",
        }
    )

    matches = [
        law for law in database.obtener_ultimas_leyes(20)
        if law["expediente"] == "json:ley-1"
    ]
    assert len(matches) == 1
    assert matches[0]["titulo"] == "Título actualizado"
    assert matches[0]["fecha"] == "2026-12-03"
    assert matches[0]["boe_url"] == "https://boe.es/boe-a"
    assert database.existe_ley("json:ley-1")


def test_guardar_votacion_upserts_and_preserves_demo_flag(db_path):
    vote = {
        "expediente": "130/000001",
        "sesion": 4,
        "fecha": "01/12/2026",
        "titulo": "Votación de ejemplo",
        "si": 3,
        "no": 2,
        "abstenciones": 1,
        "no_votan": 4,
        "presentes": 10,
        "resultado": "Aprobada",
        "es_demo": 0,
    }
    database.guardar_votacion(vote)
    database.guardar_votacion(
        {
            **vote,
            "si": 2,
            "no": 4,
            "no_votan": None,
            "presentes": None,
            "resultado": "Rechazada",
        }
    )

    matches = [
        row for row in database.obtener_ultimas_votaciones(20)
        if row["expediente"] == "130/000001"
    ]
    assert len(matches) == 1
    assert matches[0]["si"] == 2
    assert matches[0]["no"] == 4
    assert matches[0]["abstenciones"] == 1
    assert matches[0]["no_votan"] == 4
    assert matches[0]["presentes"] == 10
    assert matches[0]["resultado"] == "Rechazada"
    assert matches[0]["es_demo"] == 0


def test_subscribers_and_metadata(db_path):
    database.anadir_suscriptor(12345)
    database.anadir_suscriptor(12345)
    assert database.listar_suscriptores() == [12345]

    database.set_meta("ultima_actualizacion", "2026-12-04T20:00:00+00:00")
    assert database.get_meta("ultima_actualizacion") == "2026-12-04T20:00:00+00:00"
    assert database.get_meta("inexistente") is None

    assert database.quitar_suscriptor(12345)
    assert not database.quitar_suscriptor(12345)
    assert database.listar_suscriptores() == []


def test_follow_limits_deduplicates_and_user_data_can_be_deleted(db_path):
    laws = []
    for number in range(3):
        database.guardar_ley(
            {
                "expediente": f"follow-{number}",
                "titulo": f"Ley {number + 1}/2026, de prueba",
                "estado": "Leyes",
            }
        )
        laws.append(database.obtener_ultimas_leyes(10)[0]["id"])
        laws[-1] = database.obtener_norma_por_id(laws[-1])["id"]

    assert database.agregar_seguimiento(77, laws[0], 2) == "added"
    assert database.agregar_seguimiento(77, laws[0], 2) == "existing"
    assert database.agregar_seguimiento(77, laws[1], 2) == "added"
    assert database.agregar_seguimiento(77, laws[2], 2) == "limit"
    assert database.contar_seguimientos(77) == 2
    assert [row["id"] for row in database.listar_seguimientos(77)] == laws[:2]
    assert database.quitar_seguimiento(77, laws[0])
    assert not database.quitar_seguimiento(77, laws[0])
    assert database.agregar_seguimiento(77, laws[2], 2) == "added"

    assert database.alternar_suscripcion_global(77)
    assert database.suscripcion_activa(77)
    assert database.reservar_aviso(77, "votacion:1")
    assert not database.reservar_aviso(77, "votacion:1")
    database.borrar_datos_usuario(77)

    assert not database.suscripcion_activa(77)
    assert database.contar_seguimientos(77) == 0
    assert database.reservar_aviso(77, "votacion:1")


def test_explanation_requests_are_idempotent_shared_by_title_and_temporary(db_path):
    title_hash = "a" * 64
    first_id, created = database.crear_solicitud_explicacion(
        77, title_hash, "l:1"
    )
    repeated_id, repeated = database.crear_solicitud_explicacion(
        77, title_hash, "l:1"
    )
    second_chat_id, second_chat_created = database.crear_solicitud_explicacion(
        88, title_hash, "l:1"
    )
    group_id, group_created = database.crear_solicitud_explicacion(
        -10012345, "c" * 64, "v:2"
    )

    assert created
    assert not repeated
    assert first_id == repeated_id
    assert second_chat_created
    assert group_created
    assert group_id != first_id
    assert second_chat_id != first_id
    assert database.contar_solicitudes_pendientes_chat(77) == 1
    assert len(database.listar_solicitudes_explicacion(title_hash)) == 2

    database.borrar_datos_usuario(77)
    assert database.solicitud_explicacion_de_chat(77, title_hash) is None
    assert database.solicitud_explicacion_de_chat(88, title_hash) is not None


def test_invalid_date_is_rejected(db_path):
    with pytest.raises(ValueError, match="Fecha no válida"):
        database.guardar_ley(expediente="bad-date", fecha="31/02/2026")


def test_all_queries_use_configured_database(db_path):
    with sqlite3.connect(db_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = ?", ("table",)
            )
        }
        law_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(leyes)")
        }
    assert {"leyes", "votaciones", "suscriptores", "meta"} <= table_names
    assert {"boe_url", "boe_id", "boe_fecha", "boe_detectado_en"} <= law_columns


def test_migration_is_idempotent_and_preserves_laws_subscribers_meta(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE leyes (
                id INTEGER PRIMARY KEY,
                expediente TEXT UNIQUE NOT NULL,
                titulo TEXT,
                fecha TEXT,
                estado TEXT,
                resultado TEXT,
                fuente_url TEXT,
                boe_url TEXT,
                es_demo INTEGER DEFAULT 0,
                actualizado_en TEXT
            );
            CREATE TABLE votaciones (
                id INTEGER PRIMARY KEY,
                expediente TEXT,
                sesion INTEGER,
                fecha TEXT,
                titulo TEXT,
                si INTEGER,
                no INTEGER,
                abstenciones INTEGER,
                resultado TEXT,
                detalle_url TEXT,
                zip_url TEXT,
                es_demo INTEGER DEFAULT 0,
                UNIQUE (expediente, sesion, titulo)
            );
            CREATE TABLE suscriptores (
                chat_id INTEGER PRIMARY KEY,
                creado_en TEXT
            );
            CREATE TABLE meta (
                clave TEXT PRIMARY KEY,
                valor TEXT
            );
            INSERT INTO leyes VALUES (
                1, 'ley-real', 'Ley real', '2026-01-01', 'Leyes', NULL,
                NULL, NULL, 0, '2026-01-01T00:00:00+00:00'
            );
            INSERT INTO leyes VALUES (
                2, 'demo:old', 'Demo', NULL, 'Demostración', NULL,
                NULL, NULL, 1, NULL
            );
            INSERT INTO votaciones VALUES (
                1, 'demo:voto', 1, '2026-01-01', 'Voto demo', 1, 0, 0,
                'Aprobada', NULL, NULL, 1
            );
            INSERT INTO suscriptores VALUES (12345, '2026-01-01T00:00:00+00:00');
            INSERT INTO meta VALUES ('ultima_actualizacion', '2026-01-01');
            """
        )

    monkeypatch.setattr(database, "DB_PATH", path)
    database.migrar_db()
    database.migrar_db()

    backups = list(tmp_path.glob("legacy.db.*.bak"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as backup:
        assert backup.execute(
            "SELECT COUNT(*) FROM suscriptores WHERE chat_id=12345"
        ).fetchone()[0] == 1
        assert backup.execute("SELECT COUNT(*) FROM leyes").fetchone()[0] == 2

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE expediente='ley-real'"
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT COUNT(*) FROM leyes WHERE es_demo=1"
        ).fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM votaciones").fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM suscriptores WHERE chat_id=12345"
        ).fetchone()[0] == 1
        assert connection.execute(
            "SELECT valor FROM meta WHERE clave='ultima_actualizacion'"
        ).fetchone()[0] == "2026-01-01"
        assert connection.execute(
            "SELECT valor FROM meta WHERE clave='schema_version'"
        ).fetchone()[0] == "10"
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"seguimientos", "avisos_enviados", "suscriptores"} <= tables


def test_active_deputies_and_nominal_detail_are_saved(db_path):
    diputados = [
        {
            "legislatura": "XV",
            "nombre": "Abascal Conde, Santiago",
            "nombre_normalizado": "abascal conde santiago",
            "circunscripcion": "Madrid",
            "grupo": "Grupo Parlamentario VOX",
        }
    ]
    assert database.cargar_diputados(diputados) == 1

    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 195,
            "numero_votacion": 1,
            "fecha": "2026-09-09",
            "expediente": "130/000555",
            "titulo": "Votación real",
            "si": 0,
            "no": 1,
            "abstenciones": 0,
            "no_votan": 0,
            "presentes": 1,
            "resultado": "Aprobada",
        }
    )
    vote = database.obtener_votacion("XV", 195, 1)
    assert vote is not None
    assert database.obtener_votacion_oficial(195, 1)["id"] == vote["id"]
    deputy = database.buscar_diputados("Santiago Abascal")[0]
    assert database.obtener_votos_diputado(deputy["id"]) == []
    assert database.obtener_cobertura_nominal() == {
        "primera_fecha": None,
        "total": 0,
    }
    database.guardar_detalle_votacion(
        vote["id"],
        {
            "totales": {
                "presentes": 1,
                "si": 0,
                "no": 1,
                "abstenciones": 0,
                "no_votan": 0,
            },
            "grupos": [
                {
                    "grupo": "GP",
                    "si": 0,
                    "no": 1,
                    "abstenciones": 0,
                    "no_votan": 0,
                    "total": 1,
                }
            ],
            "diputados": [
                {
                    "diputado_nombre": "Abascal Conde, Santiago",
                    "grupo": "GP",
                    "sentido": "no",
                    "telematico": False,
                }
            ],
        },
    )
    saved_group = database.obtener_grupos_votacion(vote["id"])[0]
    assert saved_group["grupo"] == "GP"
    assert saved_group["nombre_oficial"] == "Grupo Parlamentario VOX"
    assert database.obtener_diputados_votacion(
        vote["id"], "GP", "no"
    )[0]["diputado_nombre"] == "Abascal Conde, Santiago"
    assert database.obtener_votos_diputado(deputy["id"])[0]["sentido"] == "no"
    assert database.obtener_cobertura_nominal() == {
        "primera_fecha": "2026-09-09",
        "total": 1,
    }


def test_inconsistent_nominal_detail_is_rejected_without_saving(db_path):
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 1,
            "fecha": "2026-10-02",
            "si": 1,
            "no": 0,
            "abstenciones": 0,
            "no_votan": 0,
        }
    )
    vote = database.obtener_votacion("XV", 203, 1)
    assert vote is not None
    with pytest.raises(ValueError, match="sentidos nominales"):
        database.guardar_detalle_votacion(
            vote["id"],
            {
                "totales": {
                    "presentes": 1,
                    "si": 1,
                    "no": 0,
                    "abstenciones": 0,
                    "no_votan": 0,
                },
                "grupos": [
                    {
                        "grupo": "GP",
                        "si": 1,
                        "no": 0,
                        "abstenciones": 0,
                        "no_votan": 0,
                        "total": 1,
                    }
                ],
                "diputados": [
                    {
                        "diputado_nombre": "Diputado de prueba",
                        "grupo": "GP",
                        "sentido": "no",
                    }
                ],
            },
        )

    with sqlite3.connect(db_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM votos_diputado WHERE votacion_id = ?",
            (vote["id"],),
        ).fetchone()[0] == 0


def test_obtener_cobertura_counts_dates_and_detail_states(db_path):
    for vote_number, day, status in (
        (1, "2026-10-01", "ok"),
        (2, "2026-10-02", "sin_detalle"),
        (3, "2026-10-03", "error_red"),
    ):
        database.guardar_votacion(
            {
                "legislatura": "XV",
                "sesion": 203,
                "numero_votacion": vote_number,
                "fecha": day,
                "si": 0,
                "no": 0,
                "abstenciones": 0,
                "no_votan": 0,
                "detalle_estado": status,
            }
        )

    assert database.obtener_cobertura() == {
        "primera_fecha": "2026-10-01",
        "ultima_fecha": "2026-10-03",
        "total": 3,
        "con_detalle": 1,
        "sin_detalle": 1,
        "con_error": 1,
    }


def test_migration_classifies_legacy_diario_url_idempotently(db_path):
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 210,
            "numero_votacion": 1,
            "fecha": "2026-12-01",
            "si": 1,
            "no": 0,
            "abstenciones": 0,
            "detalle_url": "https://www.congreso.es/public_oficiales/L15/diario.pdf",
        }
    )
    vote = database.obtener_votacion("XV", 210, 1)
    assert vote is not None
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE votaciones SET pdf_url = ?, detalle_pdf_url = NULL, "
            "diario_url = NULL WHERE id = ?",
            ("https://www.congreso.es/public_oficiales/L15/diario.pdf", vote["id"]),
        )
        connection.execute(
            "UPDATE meta SET valor = '2' WHERE clave = 'schema_version'"
        )

    database.migrar_db()
    database.migrar_db()
    migrated = database.obtener_votacion("XV", 210, 1)
    assert migrated is not None
    assert migrated["diario_url"].endswith("/diario.pdf")
    assert migrated["detalle_pdf_url"] is None
    assert migrated["pdf_url"] is None


def test_reference_migration_search_and_vote_crosslinks(db_path):
    database.guardar_ley(
        {
            "expediente": "json:rdl-original",
            "titulo": "Real Decreto-ley 42/2026, de medidas urgentes",
            "fecha": "2026-11-24",
            "estado": "Reales decretos",
        }
    )
    database.guardar_ley(
        {
            "expediente": "json:rdl-resolution",
            "titulo": (
                "Resolución del Congreso sobre el Real Decreto-ley 42/2026"
            ),
            "fecha": "2026-11-25",
            "estado": "Reales decretos",
        }
    )
    for vote_number, title in (
        (
            1,
            "IV. Convalidación o derogación de Reales Decretos-leyes. · "
            "Real Decreto-ley 42/2026",
        ),
        (
            2,
            "IV. Convalidación o derogación de Reales Decretos-leyes. · "
            "Tramitación como Proyecto de Ley del Real Decreto-ley 42/2026",
        ),
    ):
        database.guardar_votacion(
            {
                "legislatura": "XV",
                "sesion": 220,
                "numero_votacion": vote_number,
                "fecha": "2026-11-25",
                "expediente": f"130/00042{vote_number}",
                "titulo": title,
                "resultado": "Aprobada",
            }
        )

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE votaciones SET detalle_estado='ok' "
            "WHERE legislatura='XV' AND sesion=220"
        )

    norms = database.buscar_normas("rdl42/2026")
    assert len(norms) == 2
    assert {norm["referencia"] for norm in norms} == {"RDL 42/2026"}
    assert {norm["categoria"] for norm in norms} == {"Decreto-ley"}
    vote_matches = database.buscar_votaciones("42/2026")
    assert [vote["tipo_votacion"] for vote in vote_matches] == [
        "Tramitar como proyecto de ley",
        "Convalidación",
    ]
    assert len(database.votaciones_de_norma(norms[0]["id"])) == 2
    assert database.norma_de_votacion(vote_matches[0]["id"])["expediente"] == (
        "json:rdl-original"
    )
    assert database.obtener_norma_por_id(norms[0]["id"])["id"] == norms[0]["id"]


@pytest.mark.parametrize(
    "query",
    (
        "42/2026",
        "RDL 42/2026",
        "rdl42/2026",
        "R.D.L. 42 / 2026",
        "Real Decreto-ley 42/2026",
    ),
)
def test_reference_search_accepts_normalized_variants(db_path, query):
    database.guardar_ley(
        {
            "expediente": "json:reference-variants",
            "titulo": "Real Decreto-ley 42/2026, de medidas",
            "fecha": "2026-11-24",
            "estado": "Reales decretos",
        }
    )
    assert [
        row["referencia"] for row in database.buscar_normas(query)
    ] == ["RDL 42/2026"]


def test_text_search_normalizes_accents_case_and_spaces(db_path):
    database.guardar_ley(
        {
            "expediente": "json:accented-law",
            "titulo": "Ley de protección pública",
            "fecha": "2026-11-24",
            "estado": "Leyes",
        }
    )
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 220,
            "numero_votacion": 1,
            "fecha": "2026-11-25",
            "titulo": "Debate sobre protección pública",
        }
    )
    database.cargar_diputados(
        [
            {
                "legislatura": "XV",
                "nombre": "López, Ana",
                "nombre_normalizado": "lopez ana",
                "circunscripcion": "Madrid",
                "grupo": "Grupo Parlamentario",
            }
        ]
    )

    assert len(database.buscar_normas("PROTECCION    PUBLICA")) == 1
    assert len(database.buscar_votaciones("proteccion publica")) == 1
    assert database.buscar_diputados("ANA LOPEZ")[0]["nombre"] == "López, Ana"


def test_voting_search_resolves_public_session_and_number(db_path):
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 203,
            "numero_votacion": 2,
            "fecha": "2026-10-02",
            "titulo": "Votación oficial",
        }
    )
    results = database.buscar_votaciones("203/2")
    assert len(results) == 1
    assert (results[0]["sesion"], results[0]["numero_votacion"]) == (203, 2)


def test_search_rejects_normalized_empty_text_and_oversized_public_key(db_path):
    assert database.buscar_normas("\u0301") == []
    assert database.buscar_votaciones("\u0301") == []
    assert database.buscar_votaciones(f"{'9' * 30}/2") == []


def test_validated_boe_link_and_metadata_survive_upsert(db_path):
    law = {
        "expediente": "json:boe-linked",
        "titulo": "Ley 7/2026, de 10 de diciembre, disposición",
        "fecha": "2026-12-10",
        "estado": "Leyes",
    }
    database.guardar_ley(law)
    publication = {
        "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-99999",
        "boe_id": "BOE-A-2026-99999",
        "boe_fecha": "2026-12-11",
        "boe_detectado_en": "2026-12-11T00:00:00+00:00",
    }
    assert database.guardar_enlace_boe(law["expediente"], publication)

    database.guardar_ley(
        {
            **law,
            "boe_url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-11111",
            "boe_id": "BOE-A-2026-11111",
            "boe_fecha": "2026-12-12",
            "boe_detectado_en": "2026-12-12T00:00:00+00:00",
        }
    )

    saved = next(
        row
        for row in database.obtener_ultimas_leyes(20)
        if row["expediente"] == law["expediente"]
    )
    assert saved["boe_url"] == publication["boe_url"]
    assert saved["boe_id"] == publication["boe_id"]
    assert saved["boe_fecha"] == publication["boe_fecha"]
    assert saved["boe_detectado_en"] == publication["boe_detectado_en"]
    assert not database.guardar_enlace_boe(law["expediente"], {
        **publication,
        "boe_id": "BOE-A-2026-11111",
    })


def test_crosslink_falls_back_to_exact_expediente(db_path):
    database.guardar_ley(
        {"expediente": "EXP-42", "titulo": "Iniciativa sin referencia", "estado": "Otro"}
    )
    database.guardar_votacion(
        {
            "legislatura": "XV",
            "sesion": 1,
            "numero_votacion": 1,
            "expediente": "EXP-42",
            "titulo": "Votación sin referencia",
        }
    )
    norm = database.buscar_normas("Iniciativa sin referencia")[0]
    vote = database.buscar_votaciones("Votación sin referencia")[0]
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "UPDATE votaciones SET detalle_estado='ok' WHERE id=?",
            (vote["id"],),
        )
    assert norm["referencia"] is None
    assert vote["referencia"] is None
    assert [row["id"] for row in database.votaciones_de_norma(norm["id"])] == [
        vote["id"]
    ]
    assert database.norma_de_votacion(vote["id"])["id"] == norm["id"]


@pytest.mark.parametrize("search", [database.buscar_normas, database.buscar_votaciones])
def test_reference_search_rejects_invalid_limit(db_path, search):
    with pytest.raises(ValueError, match="limit debe ser un entero"):
        search("42/2026", limit=-1)


def test_11_migracion_desde_copia_v6_de_prueba(tmp_path, monkeypatch):
    path = tmp_path / "v6-copy.db"
    import shutil
    root = Path(__file__).resolve().parent.parent
    backups = sorted(root.glob("transparencia.db.*.v6-before-v7.bak"))
    real = backups[-1] if backups else root / "transparencia.db"
    if real.exists():
        shutil.copy2(real, path)
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT valor FROM meta WHERE clave='schema_version'"
        ).fetchone()[0] == "10"
        assert connection.execute(
            "SELECT COUNT(*) FROM sqlite_master "
            "WHERE type='table' AND name='diputados_alias'"
        ).fetchone()[0] == 1


def test_11_idempotencia_repetida_y_alias_alias_cuesta(db_path):
    database.init_db(db_path)
    database.init_db(db_path)
    diputado_id = database.resolver_diputado(
        "Cuesta Rodríguez, María del Socorro", "GP", "XV"
    )
    assert diputado_id > 0
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "SELECT COUNT(*) FROM diputados WHERE nombre_normalizado=?",
            ("cuesta rodriguez maria del socorro",),
        ).fetchone()[0]
        assert rows == 1


def test_11_reenlace_retroactivo_de_bajas(db_path):
    database.cargar_diputados([{
        "legislatura": "XV",
        "nombre": "Diputada de Baja, Ana",
        "nombre_normalizado": "diputada de baja ana",
        "estado": "baja",
        "fecha_baja": "06/10/2026",
    }])
    database.guardar_votacion({
        "legislatura": "XV", "sesion": 195, "numero_votacion": 1,
        "fecha": "2026-09-09", "si": 1, "no": 0,
        "abstenciones": 0, "no_votan": 0,
    })
    vote = database.obtener_votacion("XV", 195, 1)
    database.guardar_detalle_votacion(vote["id"], {
        "totales": {"presentes": 1, "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0},
        "grupos": [{"grupo": "GP", "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0, "total": 1}],
        "diputados": [{"diputado_nombre": "Diputada de Baja, Ana", "grupo": "GP", "sentido": "si"}],
    })
    deputy = database.buscar_diputados("Diputada de Baja", 20, "XV")[0]
    assert database.voto_de_diputado_en_votacion(deputy["id"], vote["id"])["sentido"] == "si"


def test_11_cuesta_no_se_fusiona(db_path):
    long_id = database.resolver_diputado("Cuesta Rodríguez, María del Socorro", "GP", "XV")
    short_id = database.resolver_diputado("Cuesta Rodríguez, María", "GP", "XV")
    assert long_id != short_id
    with sqlite3.connect(db_path) as connection:
        assert connection.execute(
            "SELECT revision FROM diputados WHERE id=?", (long_id,)
        ).fetchone()[0] == "por_revisar"


def test_11_telematico_asiento_menos_uno_y_pdf(db_path):
    database.guardar_votacion({
        "legislatura": "XV", "sesion": 195, "numero_votacion": 1,
        "fecha": "2026-09-09", "si": 1, "no": 0,
        "abstenciones": 0, "no_votan": 0,
    })
    vote = database.obtener_votacion("XV", 195, 1)
    database.guardar_detalle_votacion(vote["id"], {
        "totales": {"presentes": 1, "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0},
        "grupos": [{"grupo": "GP", "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0, "total": 1}],
        "diputados": [{"diputado_nombre": "Diputado Telemático", "grupo": "GP", "sentido": "si", "telematico": True, "asiento": "-1"}],
    })
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT telematico,telematico_origen,asiento_fuente FROM votos_diputado WHERE votacion_id=?",
            (vote["id"],),
        ).fetchone()
        assert row == (1, "pdf", "-1")


def test_11_telematico_sin_pdf_no_muestra_origen_pdf(db_path):
    database.guardar_votacion({
        "legislatura": "XV", "sesion": 196, "numero_votacion": 1,
        "fecha": "2026-09-10", "si": 1, "no": 0,
        "abstenciones": 0, "no_votan": 0,
    })
    vote = database.obtener_votacion("XV", 196, 1)
    database.guardar_detalle_votacion(vote["id"], {
        "totales": {"presentes": 1, "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0},
        "grupos": [{"grupo": "GP", "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0, "total": 1}],
        "diputados": [{"diputado_nombre": "Diputado Sin PDF", "grupo": "GP", "sentido": "si", "asiento": "-1"}],
    })
    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT telematico,telematico_origen,asiento_fuente FROM votos_diputado WHERE votacion_id=?",
            (vote["id"],),
        ).fetchone()
        assert row == (1, "asiento_-1", "-1")


def test_11_consultas_navegacion_sin_detalle_sin_votos(db_path):
    database.guardar_votacion({
        "legislatura": "XV", "sesion": 203, "numero_votacion": 2,
        "fecha": "2026-10-02", "titulo": "Votación sin detalle",
    })
    vote = database.obtener_votacion("XV", 203, 2)
    assert database.votos_de_diputado(999999) == []
    assert database.contar_votos_de_diputado(999999) == 0
    assert database.resumen_votos_diputado(999999) == {}
    assert database.voto_de_diputado_en_votacion(999999, vote["id"]) is None
    assert database.obtener_grupos_votacion(vote["id"]) == []
    assert database.votaciones_de_sesion("XV", 203)[0]["id"] == vote["id"]
    assert database.normas_de_votacion(vote["id"]) == []


def test_11_consultas_navegacion_todas_y_paginacion(db_path):
    database.guardar_votacion({
        "legislatura": "XV", "sesion": 195, "numero_votacion": 1,
        "fecha": "2026-09-09", "si": 1, "no": 0,
        "abstenciones": 0, "no_votan": 0,
    })
    vote = database.obtener_votacion("XV", 195, 1)
    database.guardar_detalle_votacion(vote["id"], {
        "totales": {"presentes": 1, "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0},
        "grupos": [{"grupo": "GP", "si": 1, "no": 0, "abstenciones": 0, "no_votan": 0, "total": 1}],
        "diputados": [{"diputado_nombre": "Diputado Navegable", "grupo": "GP", "sentido": "si"}],
    })
    deputy = database.buscar_diputados("Diputado Navegable", 20, "XV")[0]
    group = database.obtener_grupos_votacion(vote["id"])[0]
    assert database.votos_de_diputado(deputy["id"], limit=1, offset=0)
    assert database.contar_votos_de_diputado(deputy["id"]) == 1
    assert database.resumen_votos_diputado(deputy["id"])["si"] == 1
    assert database.voto_de_diputado_en_votacion(deputy["id"], vote["id"])
    assert database.diputados_de_grupo_en_votacion(vote["id"], group["grupo_id"], limit=1, offset=0)
    assert database.contar_diputados_de_grupo_en_votacion(vote["id"], group["grupo_id"]) == 1
    assert database.votaciones_de_sesion("XV", 195)
    assert database.votacion_anterior_siguiente(vote["id"])["anterior"] is None
    assert database.buscar_diputados("Diputado", 1, "XV", 0)


def test_11_rendimiento_sintetico_500k_explain_bajo_50ms(tmp_path):
    path = tmp_path / "perf.db"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE votos_diputado (
            votacion_id INTEGER, diputado_id INTEGER, grupo_id INTEGER,
            sentido TEXT, PRIMARY KEY(votacion_id,diputado_id)
        );
        CREATE INDEX idx_vd_dip_vot ON votos_diputado(diputado_id,votacion_id);
        CREATE INDEX idx_vd_vot_grp_sen ON votos_diputado(votacion_id,grupo_id,sentido);
    """)
    connection.executemany(
        "INSERT INTO votos_diputado VALUES(?,?,?,?)",
        ((index % 130, index, index % 9, ("si", "no", "abstencion", "no_vota")[index % 4])
         for index in range(500_000)),
    )
    connection.commit()
    plan = connection.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM votos_diputado "
        "WHERE diputado_id=? ORDER BY votacion_id LIMIT 20",
        (42,),
    ).fetchall()
    assert any("idx_vd_dip_vot" in str(row) for row in plan)
    started = time.perf_counter()
    connection.execute(
        "SELECT * FROM votos_diputado WHERE diputado_id=? "
        "ORDER BY votacion_id LIMIT 20", (42,)
    ).fetchall()
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert elapsed_ms < 50
    connection.close()
