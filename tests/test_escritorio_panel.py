"""El panel compilado como archivos fijos, servido por la API de la app de escritorio."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from apuestas.escritorio import panel


@pytest.fixture
def cliente(tmp_path):
    web = tmp_path / "web"
    for ruta, texto in {
        "index.html": "hoy",
        "404.html": "no existe",
        "partidos.html": "lista",
        "partidos.txt": "lista-rsc",
        "partidos/0.html": "un partido",
        "partidos/0.txt": "un partido-rsc",
        "partidos/0/__next._tree.txt": "arbol",
        "partidos/__next._tree.txt": "arbol-lista",
        "_next/static/a.js": "js",
    }.items():
        archivo = web / ruta
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(texto)
    (tmp_path / "secreto").write_text("clave")
    app = FastAPI()

    @app.get("/status")
    def status():
        return {"api": True}

    panel.montar(app, web)
    return TestClient(app, follow_redirects=False)


@pytest.mark.parametrize(
    ("ruta", "texto"),
    [
        ("/", "hoy"),
        ("/partidos", "lista"),  # aunque exista la carpeta partidos/
        ("/partidos.txt", "lista-rsc"),
        ("/partidos/123", "un partido"),
        ("/partidos/123.txt", "un partido-rsc"),
        ("/partidos/123/__next._tree.txt", "arbol"),
        ("/partidos/__next._tree.txt", "arbol-lista"),
    ],
)
def test_sirve_cada_pagina(cliente, ruta, texto):
    r = cliente.get(ruta)
    assert (r.status_code, r.text) == (200, texto)


@pytest.mark.parametrize("ruta", ["/nada", "/partidos/abc", "/%2e%2e/secreto", "/..%2fsecreto"])
def test_lo_que_no_existe_da_404(cliente, ruta):
    r = cliente.get(ruta)
    assert r.status_code == 404
    assert "clave" not in r.text


def test_las_rutas_de_la_api_ganan(cliente):
    assert cliente.get("/status").json() == {"api": True}


def test_cache_solo_para_lo_que_lleva_hash(cliente):
    """Tras instalar una versión nueva, el HTML tiene que pedirse otra vez."""
    assert "immutable" in cliente.get("/_next/static/a.js").headers["cache-control"]
    assert cliente.get("/partidos").headers["cache-control"] == "no-cache"
    assert cliente.get("/").headers["cache-control"] == "no-cache"
