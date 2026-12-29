"""Llevar a la app los datos de localhost, una vez. De localhost solo se lee."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import event, make_url

from apuestas.escritorio import arranque
from apuestas.escritorio.errores import ErrorEscritorio
from apuestas.escritorio.postgres import Cluster

log = logging.getLogger(__name__)

ARCHIVOS = ("models", "cache", "capturas", "worker_state.json")  # de var/
CLAVES = ("APUESTAS_BSD_", "APUESTAS_ODDSPAPI_")  # nunca el token de Telegram ni la clave de la base de localhost


def _volcar(url: str, destino: Path) -> None:
    u = make_url(url)
    r = subprocess.run(["pg_dump", "-Fc", "-w", "-h", u.host or "127.0.0.1", "-p", str(u.port or 5432),
                        "-U", u.username or "", "-f", str(destino), u.database or ""],
                       env=os.environ | {"PGPASSWORD": u.password or ""}, capture_output=True, text=True)
    if r.returncode:
        log.error("pg_dump terminó con %s: %s", r.returncode, r.stderr.strip()[-2000:])
        raise ErrorEscritorio("No se pudo leer la base de localhost. Comprueba que está en marcha.")


def importar(proyecto: Path, datos: Path) -> None:
    """Copia la base, el modelo, la caché, las capturas y las claves de las fuentes. Si se corta, se puede repetir."""
    env = dotenv_values(proyecto / ".env")
    url = env.get("APUESTAS_DATABASE_URL")
    if not url:
        raise ErrorEscritorio(f"En {proyecto} no hay un Popepo-Bet instalado (falta su .env).")
    datos.mkdir(parents=True, exist_ok=True)
    os.chmod(datos, 0o700)
    with arranque.candado(datos):
        if arranque.marcas(datos):  # la app lo escribe al abrirse por primera vez
            raise ErrorEscritorio("La app ya tiene datos y no se han tocado. Para traer los de localhost, cierra "
                                  f"Popepo-Bet, cambia de nombre la carpeta {datos} y repite.")
        with tempfile.TemporaryDirectory(dir=datos) as tmp:
            copia = Path(tmp) / "localhost.dump"
            _volcar(url, copia)
            cluster = Cluster(datos)
            cluster.crear()
            cluster.arrancar()
            try:
                cluster.restaurar(copia)
            finally:
                cluster.detener()
        for nombre in ARCHIVOS:
            origen, destino = proyecto / "var" / nombre, datos / "var" / nombre
            if origen.is_dir():
                shutil.copytree(origen, destino, dirs_exist_ok=True)
            elif origen.exists():
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origen, destino)
        with open(os.open(datos / "claves.env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.writelines(f"{k}={v}\n" for k, v in env.items() if k.startswith(CLAVES) and v)
        # Lo último: desde aquí la app da los datos por suyos. El modelo se reentrena solo al abrirla
        arranque.marcar(datos, usuario=env.get("APUESTAS_DEFAULT_USER") or "usuario", football_data=True, bsd=True)


def conectar_a_la_app(datos: Path) -> None:
    """Para el servidor MCP: usa la base de la app abierta. El puerto se mira en cada conexión, porque cambia."""
    from apuestas.db.session import get_engine

    cluster = Cluster(datos)
    if not cluster.archivo_clave.exists():
        raise ErrorEscritorio("Popepo-Bet aún no tiene datos: ábrelo primero.")
    arranque.preparar_entorno(datos, cluster.url)

    @event.listens_for(get_engine(), "do_connect")
    def _puerto(_dialecto, _registro, _args, params) -> None:
        cluster.url_abierta()
        params["port"] = cluster.puerto
