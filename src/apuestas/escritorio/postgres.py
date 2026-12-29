"""PostgreSQL propio de la app: un cluster aparte del de localhost, en su carpeta de datos."""

from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
from pathlib import Path

import psycopg

from apuestas.escritorio.errores import ErrorEscritorio

log = logging.getLogger(__name__)

PUERTO = 5434  # el de localhost es 5433
_USUARIO = _BASE = "apuestas"


def puerto_libre(preferido: int) -> int:
    """El puerto preferido o el siguiente libre de esta PC."""
    for puerto in range(preferido, min(preferido + 100, 65536)):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", puerto))
            except OSError:
                continue
            return puerto
    raise ErrorEscritorio("No hay ningún puerto libre en esta PC. Reiníciala y vuelve a abrir Popepo-Bet.")


class Cluster:
    def __init__(self, datos: Path) -> None:
        self.datos = datos
        self.pgdata = datos / "pgdata"
        self.archivo_clave = datos / "pg.clave"
        self.registro = datos / "postgres.log"
        self.puerto = PUERTO

    @property
    def clave(self) -> str:
        return self.archivo_clave.read_text().strip()

    @property
    def url(self) -> str:
        return f"postgresql+psycopg://{_USUARIO}:{self.clave}@127.0.0.1:{self.puerto}/{_BASE}"

    def _correr(self, *orden: str | Path, falla: str) -> str:
        """Ejecuta un programa de PostgreSQL. La clave va en el entorno, nunca en la orden ni en el error."""
        env = os.environ | {"LC_ALL": "C.UTF-8"}
        if self.archivo_clave.exists():
            env["PGPASSWORD"] = self.clave
        try:
            r = subprocess.run([str(o) for o in orden], env=env, capture_output=True, text=True, errors="replace")
        except FileNotFoundError as exc:
            raise ErrorEscritorio("Falta PostgreSQL en esta PC. Vuelve a instalar Popepo-Bet.") from exc
        if r.returncode:
            log.error("%s terminó con %s: %s", orden[0], r.returncode, (r.stderr or r.stdout).strip()[-2000:])
            raise ErrorEscritorio(falla)
        return r.stdout

    def _conexion(self) -> list[str]:
        return ["-h", "127.0.0.1", "-p", str(self.puerto), "-U", _USUARIO, "-w"]

    def crear(self) -> None:
        """Crea el cluster la primera vez. Se hace en otra carpeta y se renombra: si se corta, se repite entero."""
        if self.pgdata.exists():
            return
        self.datos.mkdir(parents=True, exist_ok=True)
        nuevo = self.datos / "pgdata.nuevo"
        shutil.rmtree(nuevo, ignore_errors=True)
        with open(os.open(self.archivo_clave, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(24))
        self._correr("initdb", "-D", nuevo, "-U", _USUARIO, f"--pwfile={self.archivo_clave}", "--auth=scram-sha-256",
                     "-E", "UTF8", "--locale=C.UTF-8", "-c", "listen_addresses=127.0.0.1",
                     "-c", "unix_socket_directories=", falla="No se pudo crear la base de datos.")
        nuevo.rename(self.pgdata)

    def _en_marcha(self) -> bool:
        return subprocess.run(["pg_ctl", "-D", self.pgdata, "status"], capture_output=True).returncode == 0

    def arrancar(self) -> None:
        version = (self.pgdata / "PG_VERSION").read_text().strip()
        instalada = re.search(r"\d+", self._correr("postgres", "--version", falla="PostgreSQL no responde."))
        if instalada and instalada[0] != version:
            raise ErrorEscritorio(
                f"Tus datos son de PostgreSQL {version} y esta PC tiene ahora PostgreSQL {instalada[0]}. No se ha "
                "tocado nada: hay que convertirlos antes de abrir Popepo-Bet.")
        self.detener()  # uno que quedara vivo si la app murió de golpe
        for intento in range(3):  # entre mirar el puerto y arrancar, otro programa puede quedárselo
            self.puerto = puerto_libre(self.puerto)
            try:
                self._correr("pg_ctl", "-D", self.pgdata, "-l", self.registro, "-w", "-o", f"-p {self.puerto}",
                             "start", falla="La base de datos no arrancó.")
                break
            except ErrorEscritorio:
                if intento == 2:
                    raise
        with psycopg.connect(self._url_de("postgres"), autocommit=True) as con:
            if not con.execute("select 1 from pg_database where datname = %s", (_BASE,)).fetchone():
                con.execute(f"create database {_BASE}")

    def _url_de(self, base: str) -> str:
        return f"postgresql://{_USUARIO}:{self.clave}@127.0.0.1:{self.puerto}/{base}"

    def detener(self) -> None:
        if not self._en_marcha():
            return
        try:
            self._correr("pg_ctl", "-D", self.pgdata, "-m", "fast", "-w", "-t", "15", "stop", falla="")
        except ErrorEscritorio:  # no se cerró a tiempo: PostgreSQL se recupera solo al volver a arrancar
            self._correr("pg_ctl", "-D", self.pgdata, "-m", "immediate", "-w", "stop",
                         falla="La base de datos no se pudo detener.")

    def url_abierta(self) -> str:
        """La base de la app que está abierta en otro proceso, en el puerto que le tocó."""
        if not self.pgdata.exists() or not self._en_marcha():
            raise ErrorEscritorio("Popepo-Bet está cerrado. Abre Popepo-Bet y vuelve a intentarlo.")
        self.puerto = int((self.pgdata / "postmaster.pid").read_text().splitlines()[3])
        return self.url

    def copiar(self, destino: Path) -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        parte = destino.with_suffix(".parte")
        parte.touch(mode=0o600)
        self._correr("pg_dump", "-Fc", *self._conexion(), "-f", parte, _BASE,
                     falla="No se pudo hacer la copia de seguridad.")
        parte.rename(destino)

    def restaurar(self, copia: Path) -> None:
        """Deja la base como en la copia. Se restaura aparte y se cambia al final: si falla, la de antes sigue ahí."""
        aparte = f"{_BASE}_restaurada"
        with psycopg.connect(self._url_de("postgres"), autocommit=True) as con:
            con.execute(f"drop database if exists {aparte} with (force)")
            con.execute(f"create database {aparte}")
            self._correr("pg_restore", "--exit-on-error", "--no-owner", *self._conexion(), "-d", aparte, copia,
                         falla="No se pudo recuperar la copia de seguridad.")
            con.execute(f"drop database if exists {_BASE} with (force)")
            con.execute(f"alter database {aparte} rename to {_BASE}")
