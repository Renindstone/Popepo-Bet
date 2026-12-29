"""Lo que la API añade solo en la app de escritorio: estado, claves y rechazo de otras webs."""

import os
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apuestas.api import i18n
from apuestas.config import get_settings
from apuestas.escritorio import api, arranque
from apuestas.ingest.http import SourceBlocked, SourceUnavailable
from apuestas.services import capture_engines, tracker

CLAVE = "clave_buena-1234567890"
BASE = "http://127.0.0.1:8010"


@pytest.fixture
def datos(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", os.environ.copy())
    arranque.preparar_entorno(tmp_path, "postgresql+psycopg://x@127.0.0.1:1/x")
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


@pytest.fixture
def fuente(monkeypatch):
    """BSD y OddsPapi de mentira: aceptan `CLAVE`."""
    class Fuente:
        error = None
        vistas: list = []

        def get_json(self, url, params=None, headers=None, ttl=None, store=True, **_):
            assert store is False and ttl == 0  # la respuesta puede traer la clave
            self.vistas.append(url)
            if self.error:
                raise self.error
            if CLAVE not in str(params) + str(headers):
                raise SourceBlocked("respondió 401")
            return {}

    f = Fuente()
    f.vistas = []
    monkeypatch.setattr(api, "client", lambda: f)
    return f


@pytest.fixture
def cliente(datos, tmp_path):
    panel = tmp_path / "panel"
    panel.mkdir()
    (panel / "index.html").write_text("hoy")
    app = FastAPI()
    api.instalar(app, datos, panel)
    return TestClient(app, base_url=BASE, client=("127.0.0.1", 5000))


def test_localhost_no_tiene_estas_rutas():
    from apuestas.api.app import app

    assert TestClient(app).get("/escritorio/estado").status_code == 404


@pytest.mark.parametrize("cabeceras", [
    {"host": "otra-web.com"},  # una web que apunta su nombre a 127.0.0.1
    {"origin": "https://otra-web.com"},
    {"origin": "http://127.0.0.1:3000"},
    {"origin": "null"},
])
def test_rechaza_lo_que_viene_de_otra_web(cliente, cabeceras):
    assert cliente.get("/escritorio/estado", headers=cabeceras).status_code == 403
    assert cliente.put("/escritorio/claves", json={"fuente": "bsd", "clave": ""}, headers=cabeceras).status_code == 403


def test_acepta_lo_de_su_panel(cliente):
    assert cliente.get("/").text == "hoy"
    r = cliente.get("/escritorio/estado", headers={"origin": BASE})
    assert r.status_code == 200
    assert r.json()["listo"] is False and r.json()["claves"] == {"bsd": False, "oddspapi": False}


def test_listo_cuando_hay_modelo(cliente, datos):
    (datos / "var" / "models").mkdir(parents=True)
    (datos / "var" / "models" / "latest.json").write_text("{}")
    assert cliente.get("/escritorio/estado").json()["listo"] is True


@pytest.mark.parametrize("nombre", ["bsd", "oddspapi"])
def test_guarda_la_clave_y_se_usa_sin_reiniciar(cliente, datos, fuente, nombre):
    arranque.despertar.clear()
    r = cliente.put("/escritorio/claves", json={"fuente": nombre, "clave": f"  {CLAVE}\n"})
    assert r.status_code == 200 and r.json()["claves"][nombre] is True
    assert CLAVE not in r.text
    assert getattr(get_settings(), f"{nombre}_key") == CLAVE
    assert (datos / "claves.env").stat().st_mode & 0o777 == 0o600
    assert arranque.despertar.is_set()  # la descarga que faltaba empieza ya
    # La otra no se pierde, y vacía la quita
    assert cliente.put("/escritorio/claves", json={"fuente": nombre, "clave": ""}).json()["claves"][nombre] is False
    assert getattr(get_settings(), f"{nombre}_key") == ""


def test_guardar_una_no_borra_la_otra(cliente, fuente):
    for nombre in ("bsd", "oddspapi"):
        cliente.put("/escritorio/claves", json={"fuente": nombre, "clave": CLAVE})
    assert cliente.get("/escritorio/estado").json()["claves"] == {"bsd": True, "oddspapi": True}


@pytest.mark.parametrize(("clave", "error", "estado"), [
    ("clave_mala-1234567890", None, 400),
    ("con\nAPUESTAS_DATABASE_URL=x", None, 400),
    ("corta", None, 400),
    (CLAVE, SourceUnavailable("sin conexión"), 503),
])
def test_no_guarda_una_clave_sin_comprobar(cliente, datos, fuente, clave, error, estado):
    fuente.error = error
    r = cliente.put("/escritorio/claves", json={"fuente": "bsd", "clave": clave})
    assert r.status_code == estado
    assert clave not in r.text and not (datos / "claves.env").exists()
    assert i18n.text(r.json()["detail"]) != r.json()["detail"]  # también en inglés


def test_no_admite_otras_variables(cliente):
    assert cliente.put("/escritorio/claves", json={"fuente": "database_url", "clave": CLAVE}).status_code == 422


# ------------------------------------------------------------------------------------------------ Claude


def test_encuentra_claude_aunque_el_menu_no_traiga_el_path(datos, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "vacio"))
    assert get_settings().claude_path() is None and get_settings().ai_available is False
    claude = tmp_path / ".local" / "bin" / "claude"
    claude.parent.mkdir(parents=True)
    claude.write_text("#!/bin/sh\n")
    claude.chmod(0o755)
    assert get_settings().claude_path() == str(claude) and get_settings().ai_available is True


def test_sin_claude_la_ia_esta_apagada(datos, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "vacio"))
    assert tracker.ai_enabled(None, "usuario") is False


def test_claude_lee_los_datos_de_la_app_sin_ver_la_clave_de_la_base(datos):
    servidor = capture_engines.mcp_server({"APUESTAS_MCP_USER": "ana"})
    assert servidor["command"] == sys.executable
    assert servidor["args"] == ["-m", "apuestas.cli", "escritorio-mcp", "--datos", str(datos)]
    assert servidor["env"]["APUESTAS_MCP_USER"] == "ana"
    assert "postgresql" not in str(servidor)
