import asyncio

import database
import main


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, **kwargs):
        self.sent.append(kwargs)


def test_initial_snapshot_suppresses_history_then_notifies_new_records(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "main-test.db")
    database.init_db()
    bot = FakeBot()

    initial = {
        "leyes": [
            {
                "expediente": "json:initial-law",
                "titulo": "Iniciativa inicial",
                "fecha": None,
                "fuente_url": "https://www.congreso.es/ley.pdf",
            }
        ],
        "votaciones": [
            {
                "expediente": "130/000001",
                "sesion": 1,
                "titulo": "Votación inicial",
                "fecha": "2026-12-01",
                "si": 4,
                "no": 1,
                "abstenciones": 0,
                "resultado": "Aprobada",
            }
        ],
        "ok": True,
    }
    monkeypatch.setattr(main.scraper, "obtener_noticias_o_leyes", lambda: initial)

    assert asyncio.run(main.actualizar_datos(bot))
    assert bot.sent == []
    assert database.get_meta(main.BASELINE_META_KEY) == "1"
    assert database.existe_ley("json:initial-law")

    database.anadir_suscriptor(123)
    later = {
        "leyes": [
            {
                "expediente": "json:new-law",
                "titulo": "Nueva iniciativa",
                "fecha": None,
                "fuente_url": "https://www.congreso.es/nueva.pdf",
            }
        ],
        "votaciones": [
            {
                "expediente": "130/000002",
                "sesion": 2,
                "titulo": "Nueva votación",
                "fecha": "2026-12-02",
                "si": 1,
                "no": 2,
                "abstenciones": 0,
                "resultado": "Rechazada",
            }
        ],
        "ok": True,
    }
    monkeypatch.setattr(main.scraper, "obtener_noticias_o_leyes", lambda: later)

    assert asyncio.run(main.actualizar_datos(bot))
    assert len(bot.sent) == 2
    assert all(message["chat_id"] == 123 for message in bot.sent)
    assert any("Nueva iniciativa" in message["text"] for message in bot.sent)
    assert any("Nueva votación" in message["text"] for message in bot.sent)


def test_empty_scrape_preserves_existing_data_and_timestamp(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "empty-scrape.db")
    database.init_db()
    database.guardar_ley({"expediente": "json:existing", "titulo": "Persistente"})
    database.set_meta("ultima_actualizacion", "antes")
    monkeypatch.setattr(
        main.scraper,
        "obtener_noticias_o_leyes",
        lambda: {"leyes": [], "votaciones": [], "ok": False},
    )

    assert not asyncio.run(main.actualizar_datos(FakeBot()))
    assert database.existe_ley("json:existing")
    assert database.get_meta("ultima_actualizacion") == "antes"
