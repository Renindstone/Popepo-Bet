"""Arranque de la app: copia, migraciones, primera descarga y cierre sin dejar nada vivo."""

import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest

from apuestas import __version__
from apuestas.config import PROJECT_DIR, get_settings
from apuestas.db import models as m
from apuestas.db import session
from apuestas.escritorio import arranque
from apuestas.escritorio.errores import ErrorEscritorio
from apuestas.escritorio.postgres import Cluster, puerto_libre
from apuestas.services import sync

con_postgres = pytest.mark.skipif(shutil.which("initdb") is None, reason="no hay PostgreSQL en esta máquina")


def _olvidar():
    for f in (get_settings, session.get_engine, session._factory):
        f.cache_clear()


@pytest.fixture
def datos(tmp_path, monkeypatch):
    """Carpeta de datos de la app, con el entorno del proceso como estaba al terminar."""
    monkeypatch.setattr(os, "environ", os.environ.copy())
    yield tmp_path / "datos"
    _olvidar()


@pytest.fixture
def cluster(datos):
    c = Cluster(datos)
    c.crear()
    c.arrancar()
    arranque.preparar_entorno(datos, c.url)
    _olvidar()
    yield c
    session.get_engine().dispose()
    c.detener()


def sql(c: Cluster, texto: str):
    with psycopg.connect(c.url.replace("+psycopg", "")) as con:
        cur = con.execute(texto)
        return cur.fetchall() if cur.description else None


def copias(datos: Path) -> list[Path]:
    return sorted((datos / "var" / "backups").glob("*.dump"))


# ------------------------------------------------------------------------------------------------ entorno


def test_el_entorno_es_el_de_la_app_y_no_el_de_localhost(datos):
    datos.mkdir()
    (datos / "claves.env").write_text("APUESTAS_BSD_KEY=de-la-app\n")
    arranque.preparar_entorno(datos, "postgresql+psycopg://x@127.0.0.1:1/x")
    _olvidar()
    st = get_settings()
    assert st.escritorio and st.var_dir == datos / "var" and st.bsd_key == "de-la-app"
    assert st.database_url.endswith(":1/x") and st.default_user == "usuario"
    assert st.captures_engine == "claude_code"  # Ollama no se ofrece en la app


def test_localhost_no_es_la_app():
    assert get_settings().escritorio is False


# ------------------------------------------------------------------------------------------------ migraciones


@con_postgres
def test_base_nueva_se_migra_sin_copia_y_no_se_repite(cluster, datos):
    arranque.actualizar_base(cluster, datos)
    assert sql(cluster, "select count(*) from match") == [(0,)]
    assert arranque.marcas(datos)["version"] == __version__
    arranque.actualizar_base(cluster, datos)
    assert copias(datos) == []


@con_postgres
def test_version_nueva_copia_y_migra_y_guarda_solo_tres(cluster, datos):
    arranque.actualizar_base(cluster, datos)
    for i in range(5):
        arranque.marcar(datos, version=f"0.0.{i}")
        arranque.actualizar_base(cluster, datos)
        time.sleep(0.01)
    assert len(copias(datos)) == 3
    assert "0.0.4" in copias(datos)[-1].name


@con_postgres
def test_migracion_que_falla_deja_la_base_como_estaba(cluster, datos, monkeypatch):
    arranque.actualizar_base(cluster, datos)
    sql(cluster, "insert into app_user (username, bankroll, currency) values ('ana', 5, 'PEN')")
    arranque.marcar(datos, version="0.0.1")

    def rota():
        sql(cluster, "delete from app_user")
        raise RuntimeError("columna rara")

    monkeypatch.setattr(arranque, "_migrar", rota)
    with pytest.raises(ErrorEscritorio, match="tus datos están como antes"):
        arranque.actualizar_base(cluster, datos)
    assert sql(cluster, "select username from app_user") == [("ana",)]
    assert arranque.marcas(datos)["version"] == "0.0.1"


@con_postgres
def test_base_de_una_version_mas_nueva_no_se_toca(cluster, datos):
    arranque.actualizar_base(cluster, datos)
    sql(cluster, "update alembic_version set version_num = 'del_futuro'")
    arranque.marcar(datos, version="99.0.0")
    with pytest.raises(ErrorEscritorio, match="más nueva"):
        arranque.actualizar_base(cluster, datos)
    assert sql(cluster, "select version_num from alembic_version") == [("del_futuro",)]
    assert copias(datos) == []


@con_postgres
def test_las_descargas_cortadas_al_cerrar_no_bloquean_sincronizar(cluster, datos):
    arranque.actualizar_base(cluster, datos)
    sql(cluster, "insert into ingestion_run (source, task, status, started_at) values ('bsd', 'x', 'running', now())")
    assert sync.worker_busy()
    arranque.actualizar_base(cluster, datos)
    assert not sync.worker_busy()


# ------------------------------------------------------------------------------------------------ descarga inicial


@pytest.fixture
def descarga(monkeypatch):
    """Las fuentes de mentira: `falla` dice qué tareas de descarga terminan con error."""
    from apuestas.ingest import pipeline

    estado = {"falla": set(), "hecho": []}

    def tarea(nombre, fuente):
        def fn(*a, **k):
            estado["hecho"].append((nombre, a, k))
            with session.session_scope() as s:
                s.add(m.IngestionRun(source=fuente, task=nombre, started_at=datetime.now(UTC),
                                     status="error" if nombre in estado["falla"] else "ok"))
            return 1
        return fn

    monkeypatch.setattr(pipeline, "sync_football_data", tarea("EPL 2026", "fdco"))
    monkeypatch.setattr(pipeline, "sync_upcoming_odds", tarea("fixtures odds", "fdco"))
    monkeypatch.setattr(pipeline, "sync_leagues", tarea("league EPL 2026", "bsd"))
    monkeypatch.setattr(pipeline, "sync_details", tarea("details", "bsd"))
    monkeypatch.setattr(pipeline, "merge_duplicate_teams", lambda: 0)
    monkeypatch.setattr(arranque, "_reentrenar", lambda datos: arranque.marcar(datos, modelo=__version__))
    monkeypatch.setattr(arranque, "_modelo_al_dia", lambda datos: arranque.marcas(datos).get("modelo") == __version__)
    return estado


def correr(plan):
    for _nombre, fn in plan[1]:
        fn()


@con_postgres
def test_primero_football_data_y_se_repite_si_algo_fallo(cluster, datos, descarga):
    arranque.actualizar_base(cluster, datos)
    plan = arranque.plan_pendiente(datos)
    assert plan[0] == "football_data"
    descarga["falla"].add("EPL 2026")
    with pytest.raises(ErrorEscritorio, match="no terminaron"):
        correr(plan)
    assert arranque.marcas(datos).get("modelo")  # con lo que sí bajó ya hay panel
    assert arranque.plan_pendiente(datos)[0] == "football_data"
    descarga["falla"].clear()
    correr(arranque.plan_pendiente(datos))
    assert arranque.plan_pendiente(datos) is None


@con_postgres
def test_con_clave_de_bsd_baja_1500_partidos_sin_pasar_del_tope_diario(cluster, datos, descarga, monkeypatch):
    arranque.actualizar_base(cluster, datos)
    arranque.marcar(datos, football_data=True, modelo=__version__)
    assert arranque.plan_pendiente(datos) is None
    monkeypatch.setattr(get_settings(), "bsd_key", "x")
    plan = arranque.plan_pendiente(datos)
    assert plan[0] == "bsd"
    correr(plan)
    limites = [k["backfill_limit"] for n, _a, k in descarga["hecho"] if n == "details"]
    assert max(limites) == 1500
    assert arranque.plan_pendiente(datos) is None


def test_modelo_de_una_version_anterior_se_reentrena(datos):
    datos.mkdir()
    arranque.preparar_entorno(datos, "postgresql+psycopg://x@127.0.0.1:1/x")
    _olvidar()
    arranque.marcar(datos, football_data=True, modelo="0.0.1")
    assert arranque.plan_pendiente(datos)[0] == "modelo"


# ------------------------------------------------------------------------------------------------ el proceso entero


@con_postgres
@pytest.mark.parametrize("final", ["cerrar", "matar"])
def test_abrir_y_salir_sin_dejar_procesos(tmp_path, final):
    panel = tmp_path / "panel"
    panel.mkdir()
    (panel / "index.html").write_text("hoy")
    datos = tmp_path / "Datos de Peña"
    # Sin salida a internet: ninguna prueba descarga de verdad
    env = os.environ | {"PYTHONPATH": str(PROJECT_DIR / "src"), "HTTPS_PROXY": "http://127.0.0.1:9",
                        "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1"}
    puerto = puerto_libre(8110)

    def abrir():
        p = subprocess.Popen([sys.executable, "-m", "apuestas.cli", "escritorio", "--datos", datos, "--panel", panel,
                              "--puerto", str(puerto)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        reloj = threading.Timer(60, p.kill)
        reloj.start()
        linea = p.stdout.readline().strip()
        reloj.cancel()
        return p, linea

    p, linea = abrir()
    assert linea == f"LISTO http://127.0.0.1:{puerto}/"
    # Otra ventana sobre los mismos datos no puede quitarle la base a la primera
    segundo, aviso = abrir()
    assert aviso.startswith("ERROR ") and "abierto" in aviso and segundo.wait(20) == 1
    if final == "matar":  # murió de golpe: al volver a abrir, todo sigue bien
        p.kill()
        p.wait(5)
        p, linea = abrir()
        assert linea.startswith("LISTO")
    p.stdin.close()
    assert p.wait(25) == 0
    assert subprocess.run(["pg_ctl", "-D", datos / "pgdata", "status"], capture_output=True).returncode == 3
    vivos = subprocess.run(["pgrep", "-f", str(datos)], capture_output=True, text=True).stdout.split()
    assert vivos == []


@con_postgres
def test_si_la_ventana_muere_mientras_abre_no_queda_nada(tmp_path):
    datos = tmp_path / "datos"
    env = os.environ | {"PYTHONPATH": str(PROJECT_DIR / "src"), "HTTPS_PROXY": "http://127.0.0.1:9",
                        "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1"}
    p = subprocess.Popen([sys.executable, "-m", "apuestas.cli", "escritorio", "--datos", datos, "--panel", tmp_path,
                          "--puerto", str(puerto_libre(8110))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
    p.stdout.close()
    p.stdin.close()
    try:
        assert p.wait(40) == 0
        assert subprocess.run(["pg_ctl", "-D", datos / "pgdata", "status"], capture_output=True).returncode == 3
    finally:
        subprocess.run(["pg_ctl", "-D", datos / "pgdata", "-m", "immediate", "stop"], capture_output=True)


@con_postgres
def test_usuario_nuevo_con_la_ia_apagada_y_el_que_ya_estaba_como_la_tenia(cluster, datos):
    arranque.actualizar_base(cluster, datos)
    arranque.crear_usuario()
    assert sql(cluster, "select username, ai_enabled from app_user") == [("usuario", False)]
    sql(cluster, "update app_user set ai_enabled = true")
    arranque.crear_usuario()
    assert sql(cluster, "select ai_enabled from app_user") == [(True,)]


@con_postgres
def test_otro_programa_encuentra_la_base_solo_si_la_app_esta_abierta(cluster, datos):
    assert Cluster(datos).url_abierta() == cluster.url
    cluster.detener()
    with pytest.raises(ErrorEscritorio, match="Abre Popepo-Bet"):
        Cluster(datos).url_abierta()
