import sqlite3

import pytest

import database


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test-transparencia.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    return path


def test_init_seeds_three_marked_demo_records(db_path):
    laws = database.obtener_ultimas_leyes()
    votes = database.obtener_ultimas_votaciones()

    assert len(laws) + len(votes) == 3
    assert all(record["es_demo"] == 1 for record in laws + votes)
    assert len(laws) == 1
    assert len(votes) == 2
    assert all("demostración" in record["titulo"].lower() for record in laws + votes)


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
        "resultado": "Aprobada",
        "es_demo": 0,
    }
    database.guardar_votacion(vote)
    database.guardar_votacion({**vote, "si": 2, "no": 4, "resultado": "Rechazada"})

    matches = [
        row for row in database.obtener_ultimas_votaciones(20)
        if row["expediente"] == "130/000001"
    ]
    assert len(matches) == 1
    assert matches[0]["si"] == 2
    assert matches[0]["no"] == 4
    assert matches[0]["abstenciones"] == 1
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
    assert {"leyes", "votaciones", "suscriptores", "meta"} <= table_names
