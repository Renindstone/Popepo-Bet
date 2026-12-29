"""Pasar los datos de localhost a la app, y que Claude lea los de la app."""

import os
import shutil

import psycopg
import pytest

from apuestas.config import get_settings
from apuestas.db import session
from apuestas.escritorio import arranque, importar
from apuestas.escritorio.errores import ErrorEscritorio
from apuestas.escritorio.postgres import Cluster
from apuestas.mcp_server import server
from apuestas.services import queries

pytestmark = pytest.mark.skipif(shutil.which("initdb") is None, reason="no hay PostgreSQL en esta máquina")


def _olvidar():
    for f in (get_settings, session._factory, session.get_engine):
        f.cache_clear()


def sql(c: Cluster, texto: str):
    with psycopg.connect(c.url.replace("+psycopg", "")) as con:
        cur = con.execute(texto)
        return cur.fetchall() if cur.description else None


@pytest.fixture
def localhost(tmp_path, monkeypatch):
    """Un proyecto de localhost de mentira, con su base en marcha."""
    monkeypatch.setattr(os, "environ", os.environ.copy())
    base = Cluster(tmp_path / "base-localhost")
    base.crear()
    base.arrancar()
    arranque.preparar_entorno(base.datos, base.url)
    _olvidar()
    arranque.actualizar_base(base, base.datos)
    sql(base, "insert into app_user (username, bankroll, currency) values ('renzo', 77, 'PEN')")
    proyecto = tmp_path / "Proyecto"
    for ruta, texto in {"var/models/latest.json": "{}", "var/cache/http/a/b.gz": "x", "var/worker_state.json": "{}",
                        "var/backups/viejo.dump": "no", "var/worker.log": "no"}.items():
        (proyecto / ruta).parent.mkdir(parents=True, exist_ok=True)
        (proyecto / ruta).write_text(texto)
    (proyecto / ".env").write_text(
        f"APUESTAS_DATABASE_URL={base.url}\nAPUESTAS_BSD_KEY=clave-bsd\nAPUESTAS_ODDSPAPI_KEY=clave-odds\n"
        "APUESTAS_ODDSPAPI_BOOKMAKERS=betano.pe\nAPUESTAS_TELEGRAM_TOKEN=clave-telegram\nAPUESTAS_DEFAULT_USER=renzo\n")
    for k in [k for k in os.environ if k.startswith("APUESTAS_")]:
        del os.environ[k]
    _olvidar()
    yield proyecto, base
    base.detener()
    _olvidar()


def test_trae_los_datos_y_no_toca_localhost(localhost, tmp_path):
    proyecto, base = localhost
    datos = tmp_path / "app"
    antes = {p: p.stat().st_mtime_ns for p in proyecto.rglob("*") if p.is_file()}
    importar.importar(proyecto, datos)
    app = Cluster(datos)
    app.arrancar()
    try:
        assert sql(app, "select username, bankroll::int from app_user") == [("renzo", 77)]
    finally:
        app.detener()
    assert (datos / "var/models/latest.json").exists() and (datos / "var/cache/http/a/b.gz").exists()
    assert (datos / "var/worker_state.json").exists() and not (datos / "var/worker.log").exists()
    claves = (datos / "claves.env").read_text()
    assert "clave-bsd" in claves and "clave-odds" in claves and "BOOKMAKERS=betano.pe" in claves
    assert "telegram" not in claves.lower() and "DATABASE" not in claves
    assert (datos / "claves.env").stat().st_mode & 0o777 == 0o600
    assert arranque.marcas(datos) == {"usuario": "renzo", "football_data": True, "bsd": True}
    assert {p: p.stat().st_mtime_ns for p in proyecto.rglob("*") if p.is_file()} == antes
    assert sql(base, "select count(*) from app_user") == [(1,)]


def test_no_pisa_una_app_con_datos(localhost, tmp_path):
    proyecto, _base = localhost
    importar.importar(proyecto, tmp_path / "app")
    with pytest.raises(ErrorEscritorio, match="ya tiene datos"):
        importar.importar(proyecto, tmp_path / "app")


def test_si_localhost_no_responde_se_puede_repetir(localhost, tmp_path):
    proyecto, base = localhost
    base.detener()
    with pytest.raises(ErrorEscritorio):
        importar.importar(proyecto, tmp_path / "app")
    base.puerto = int(base.url.rsplit(":", 1)[1].split("/")[0])
    base.arrancar()
    importar.importar(proyecto, tmp_path / "app")


def test_claude_lee_la_app_y_avisa_si_esta_cerrada(localhost, tmp_path):
    proyecto, _base = localhost
    datos = tmp_path / "app"
    importar.importar(proyecto, datos)
    importar.conectar_a_la_app(datos)
    assert "Abre Popepo-Bet" in server._safe(queries.me, "renzo")
    app = Cluster(datos)
    for _ in range(2):  # al reabrirla puede tener otro puerto
        app.arrancar()
        app.puerto += 1
        assert queries.me("renzo")["username"] == "renzo"
        app.detener()
