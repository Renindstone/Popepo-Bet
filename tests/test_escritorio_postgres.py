"""El PostgreSQL propio de la app, con un cluster de verdad en una carpeta temporal."""

import shutil
import socket
import subprocess

import psycopg
import pytest

from apuestas.escritorio import postgres
from apuestas.escritorio.errores import ErrorEscritorio
from apuestas.escritorio.postgres import Cluster, puerto_libre

pytestmark = pytest.mark.skipif(shutil.which("initdb") is None, reason="no hay PostgreSQL en esta máquina")


@pytest.fixture
def cluster(tmp_path):
    c = Cluster(tmp_path / "Datos de la señora Peña")
    c.crear()
    c.arrancar()
    yield c
    c.detener()


def sql(c: Cluster, texto: str):
    with psycopg.connect(c.url.replace("+psycopg", "")) as con:
        cur = con.execute(texto)
        return cur.fetchall() if cur.description else None


def test_conserva_los_datos_al_reiniciar(cluster):
    sql(cluster, "create table t (x text)")
    sql(cluster, "insert into t values ('Peña')")
    cluster.detener()
    cluster.crear()  # no pisa lo que hay
    cluster.arrancar()
    assert sql(cluster, "select x from t") == [("Peña",)]


def test_solo_lo_lee_su_dueño_y_solo_escucha_en_esta_pc(cluster):
    assert cluster.pgdata.stat().st_mode & 0o777 == 0o700
    assert cluster.archivo_clave.stat().st_mode & 0o777 == 0o600
    assert sql(cluster, "show listen_addresses") == [("127.0.0.1",)]
    assert sql(cluster, "show unix_socket_directories") == [("",)]
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(cluster.url.replace("+psycopg", "").replace(cluster.clave, "otra"))


def test_arranca_aunque_quedara_uno_huerfano(cluster):
    """La app murió de golpe y su PostgreSQL sigue vivo."""
    sql(cluster, "create table t (x int)")
    otro = Cluster(cluster.datos)
    otro.arrancar()
    assert sql(otro, "select count(*) from t") == [(0,)]


def test_restaura_una_copia_y_quita_lo_que_vino_despues(cluster, tmp_path):
    sql(cluster, "create table t (x int)")
    sql(cluster, "insert into t values (7)")
    copia = tmp_path / "copias" / "a.dump"
    cluster.copiar(copia)
    sql(cluster, "delete from t")
    sql(cluster, "create table nueva (x int)")
    cluster.restaurar(copia)
    assert sql(cluster, "select x from t") == [(7,)]
    assert sql(cluster, "select to_regclass('nueva')") == [(None,)]
    assert copia.stat().st_mode & 0o777 == 0o600


def test_una_copia_rota_no_borra_la_base(cluster, tmp_path):
    sql(cluster, "create table t (x int)")
    rota = tmp_path / "rota.dump"
    rota.write_bytes(b"nada")
    with pytest.raises(ErrorEscritorio):
        cluster.restaurar(rota)
    assert sql(cluster, "select count(*) from t") == [(0,)]


def test_usa_otro_puerto_si_esta_ocupado():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        ocupado = s.getsockname()[1]
        assert puerto_libre(ocupado) > ocupado


def test_base_de_otra_version_de_postgresql(cluster):
    """Fedora sube PostgreSQL de versión mayor: se explica en vez de fallar sin más."""
    cluster.detener()
    version = cluster.pgdata / "PG_VERSION"
    original = version.read_text()
    version.write_text("12\n")
    with pytest.raises(ErrorEscritorio, match="PostgreSQL 12"):
        cluster.arrancar()
    version.write_text(original)


def test_una_creacion_cortada_a_medias_se_repite(tmp_path):
    c = Cluster(tmp_path)
    (tmp_path / "pgdata.nuevo").mkdir()
    (tmp_path / "pgdata.nuevo" / "PG_VERSION").write_text("18\n")
    c.crear()
    assert subprocess.run(["pg_controldata", c.pgdata], capture_output=True).returncode == 0


def test_si_otro_programa_le_quita_el_puerto_prueba_con_el_siguiente(tmp_path, monkeypatch):
    c = Cluster(tmp_path)
    c.crear()
    with socket.socket() as otro:
        otro.bind(("127.0.0.1", 0))
        otro.listen()
        ocupado = otro.getsockname()[1]
        elegidos = iter([ocupado])  # estaba libre al mirar y ocupado al arrancar
        monkeypatch.setattr(postgres, "puerto_libre", lambda p: next(elegidos, None) or puerto_libre(p))
        c.arrancar()
    try:
        assert c.puerto != ocupado
    finally:
        c.detener()
