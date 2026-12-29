"""Un solo proceso para la app: base de datos, API con el panel y tareas programadas.

La ventana (Tauri, `escritorio/`) lanza `apuestas escritorio` y habla con él así: por la salida estándar recibe una
línea, `LISTO <url>` o `ERROR <mensaje>`; para cerrarlo, le cierra la entrada estándar. Como la entrada también se
cierra si la ventana muere, nunca queda nada en marcha sin ella.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from sqlalchemy import func, select, update

from apuestas import __version__
from apuestas.escritorio.errores import ErrorEscritorio
from apuestas.escritorio.postgres import Cluster, puerto_libre

log = logging.getLogger(__name__)

PUERTO = 8010  # localhost usa 8000 y 3000
COPIAS = 3
BSD_INICIAL = 1500  # partidos de la primera bajada de BSD, cerca de una hora; el resto, 200 por hora en el worker
REINTENTO_S = 300.0  # sin panel que enseñar todavía
REINTENTO_CON_PANEL_S = 3600.0

despertar = threading.Event()  # una clave nueva puede dejar algo por descargar: no se espera al reintento

Plan = tuple[str, list[tuple[str, Callable[[], object]]]]


# ------------------------------------------------------------------------------------------------ carpeta de datos


def marcas(datos: Path) -> dict:
    """Lo que la app recuerda entre aperturas: versión de la base y del modelo, y qué historial ya bajó."""
    try:
        return json.loads((datos / "estado.json").read_text())
    except (OSError, ValueError):
        return {}


def marcar(datos: Path, **cambios: object) -> None:
    tmp = datos / "estado.json.tmp"
    tmp.write_text(json.dumps(marcas(datos) | cambios, indent=1))
    tmp.replace(datos / "estado.json")


@contextlib.contextmanager
def candado(datos: Path) -> Iterator[None]:
    """Solo un proceso a la vez puede usar la carpeta de datos."""
    with open(datos / ".en-uso", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ErrorEscritorio("Popepo-Bet ya está abierto: búscalo junto al reloj.") from exc
        yield


def preparar_entorno(datos: Path, url: str) -> None:
    """Todo el código lee la configuración de aquí: hay que llamarlo antes de usar `get_settings()`."""
    os.environ.update(
        APUESTAS_ESCRITORIO="true",
        APUESTAS_ENV_FILE=str(datos / "claves.env"),
        APUESTAS_VAR_DIR=str(datos / "var"),
        APUESTAS_DATABASE_URL=url,
        APUESTAS_DEFAULT_USER=marcas(datos).get("usuario", "usuario"),
        APUESTAS_CAPTURES_ENGINE="claude_code",
    )


# ------------------------------------------------------------------------------------------------ migraciones


def _alembic():
    from alembic.config import Config

    from apuestas.config import PROJECT_DIR

    cfg = Config()
    cfg.set_main_option("script_location", str(PROJECT_DIR / "migrations").replace("%", "%%"))
    return cfg


def _migrar() -> None:
    from alembic import command

    command.upgrade(_alembic(), "head")


def _revision() -> str | None:
    from alembic.migration import MigrationContext

    from apuestas.db.session import get_engine

    with get_engine().connect() as con:
        return MigrationContext.configure(con).get_current_revision()


def actualizar_base(cluster: Cluster, datos: Path) -> None:
    """Pone la base al día. Con una versión nueva se copia antes, y si la migración falla se recupera la copia."""
    from alembic.script import ScriptDirectory

    from apuestas.db import models as m
    from apuestas.db.session import get_engine, session_scope

    conocidas = ScriptDirectory.from_config(_alembic())
    actual = _revision()
    if actual and actual not in {r.revision for r in conocidas.walk_revisions()}:
        raise ErrorEscritorio("Tus datos son de una versión más nueva de Popepo-Bet. No se ha tocado nada: instala "
                              "la versión más reciente.")
    anterior = marcas(datos).get("version")
    if actual != conocidas.get_current_head() or anterior != __version__:
        copia = None
        if actual:
            carpeta = datos / "var" / "backups"
            copia = carpeta / f"{datetime.now():%Y%m%d-%H%M%S-%f}-desde-{anterior or 'antes'}.dump"
            cluster.copiar(copia)
        try:
            _migrar()
        except Exception as exc:
            log.exception("La migración falló")
            get_engine().dispose()
            if copia:
                cluster.restaurar(copia)
            raise ErrorEscritorio("No se pudo preparar la versión nueva; tus datos están como antes. Vuelve a "
                                  "instalar la versión anterior.") from exc
        for vieja in sorted((datos / "var" / "backups").glob("*-desde-*.dump"))[:-COPIAS]:
            vieja.unlink()
        marcar(datos, version=__version__)
    with session_scope() as s:  # «Salir» corta las descargas: sin esto, Sincronizar esperaría dos horas por ellas
        s.execute(update(m.IngestionRun).where(m.IngestionRun.status == "running").values(
            status="error", error="Se cerró la app", finished_at=datetime.now(UTC)))


def crear_usuario() -> None:
    """La primera vez, con la IA apagada: gasta la suscripción de Claude de quien la tenga, y eso se pide antes."""
    from apuestas.config import get_settings
    from apuestas.db import models as m
    from apuestas.db.session import session_scope

    nombre = get_settings().default_user
    with session_scope() as s:
        if s.scalar(select(m.User.id).where(m.User.username == nombre)) is None:
            s.add(m.User(username=nombre, ai_enabled=False))


# ------------------------------------------------------------------------------------------------ primera descarga


def _reentrenar(datos: Path) -> None:
    from apuestas.models.fitting import fit_all, save_bundle, store_team_ratings

    bundle = fit_all()
    save_bundle(bundle)
    store_team_ratings(bundle)
    marcar(datos, modelo=__version__)


def _modelo_al_dia(datos: Path) -> bool:
    from apuestas.models.fitting import bundle_path

    return bundle_path().exists() and marcas(datos).get("modelo") == __version__


def _comprobar(datos: Path, clave: str, fuente: str, desde: datetime) -> None:
    """Da por bajado un historial solo si ninguna de sus descargas falló (la ingesta sigue con las demás)."""
    from apuestas.db import models as m
    from apuestas.db.session import session_scope

    with session_scope() as s:
        fallos = s.scalar(select(func.count()).select_from(m.IngestionRun).where(
            m.IngestionRun.source == fuente, m.IngestionRun.status == "error", m.IngestionRun.started_at >= desde,
            m.IngestionRun.task != "fixtures odds"))
    if fallos:
        raise ErrorEscritorio(f"{fallos} descarga(s) no terminaron; se repiten solas")
    marcar(datos, **{clave: True})


def plan_pendiente(datos: Path) -> Plan | None:
    """Lo que falta para tener los datos completos, en pasos para `sync.start`; None = nada."""
    from apuestas.config import get_settings
    from apuestas.core.competitions import season_label
    from apuestas.ingest import pipeline

    hecho = marcas(datos)
    anios = pipeline.seasons_to_load()
    desde = datetime.now(UTC)
    entrenar = ("Entrenando el modelo", lambda: _reentrenar(datos))
    if not hecho.get("football_data"):
        return "football_data", [
            *((f"Resultados y cuotas de {season_label(a)}", lambda a=a: pipeline.sync_football_data([a]))
              for a in anios),
            ("Próximos partidos", pipeline.sync_upcoming_odds),
            ("Equipos duplicados", pipeline.merge_duplicate_teams),
            entrenar,
            ("Comprobando", lambda: _comprobar(datos, "football_data", "fdco", desde)),
        ]
    if not _modelo_al_dia(datos):
        return "modelo", [entrenar]
    if get_settings().bsd_key and not hecho.get("bsd"):
        return "bsd", [
            ("Calendario y resultados", lambda: pipeline.sync_leagues(anios)),
            ("Equipos duplicados", pipeline.merge_duplicate_teams),
            ("Alineaciones y bajas de los próximos partidos",
             lambda: pipeline.sync_details(days_ahead=4, backfill_limit=0, force_upcoming=True)),
            ("Partidos jugados", lambda: pipeline.sync_details(days_ahead=0, backfill_limit=_cupo_bsd())),
            entrenar,
            ("Comprobando", lambda: _comprobar(datos, "bsd", "bsd", desde)),
        ]
    return None


def _cupo_bsd() -> int:
    from apuestas.db import models as m
    from apuestas.db.session import session_scope
    from apuestas.jobs.scheduler import BACKFILL_PER_DAY

    hoy = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as s:
        hechos = s.scalar(select(func.count()).select_from(m.Match).where(m.Match.details_fetched_at >= hoy))
    return max(0, min(BSD_INICIAL, BACKFILL_PER_DAY - hechos))


def _tareas(datos: Path) -> None:
    """Primero lo que falte para enseñar el panel; después, el worker de siempre y, a la vez, el historial de BSD."""
    from apuestas.jobs import scheduler
    from apuestas.services import sync

    worker = None
    while True:
        plan = plan_pendiente(datos)
        if worker is None and _modelo_al_dia(datos):
            worker = threading.Thread(target=scheduler.run, name="worker", daemon=True)
            worker.start()
        if plan is None:
            despertar.wait()
            despertar.clear()
            continue
        scheduler.wait_for_network(float("inf"))
        with contextlib.suppress(sync.SyncRefused):  # hay una pedida desde el panel: se espera a que acabe
            sync.start(plan[1], forzar=True)
        while sync.status()["running"]:
            time.sleep(1)
        if sync.status()["error"]:
            despertar.wait(REINTENTO_CON_PANEL_S if _modelo_al_dia(datos) else REINTENTO_S)
            despertar.clear()


# ------------------------------------------------------------------------------------------------ el proceso


def _registro(datos: Path) -> None:
    carpeta = datos / "var" / "logs"
    carpeta.mkdir(parents=True, exist_ok=True)
    manejador = RotatingFileHandler(carpeta / "popepo-bet.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[manejador], force=True,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _avisar(texto: str) -> None:
    try:
        print(texto, flush=True)
    except OSError:  # la ventana ya no está; la entrada, también cerrada, termina el proceso
        log.warning("Nadie escucha: %s", texto)


def _servir(datos: Path, panel_dir: Path, puerto: int) -> tuple[object, int]:
    """Arranca la API en un hilo y espera a que responda."""
    import uvicorn

    from apuestas.api.app import app
    from apuestas.escritorio.api import instalar

    instalar(app, datos, panel_dir)
    puerto = puerto_libre(puerto)
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_config=None, access_log=False,
                                             timeout_graceful_shutdown=3))
    hilo = threading.Thread(target=servidor.run, name="api", daemon=True)
    hilo.start()
    while not servidor.started:
        if not hilo.is_alive():
            raise ErrorEscritorio("El panel no arrancó. Vuelve a abrir Popepo-Bet.")
        time.sleep(0.05)
    return servidor, puerto


def _esperar_cierre() -> None:
    fin = threading.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: fin.set())

    def leer() -> None:
        while sys.stdin.buffer.read(1024):
            pass
        fin.set()

    threading.Thread(target=leer, name="entrada", daemon=True).start()
    fin.wait()


def ejecutar(datos: Path, panel: Path, puerto: int = PUERTO) -> None:
    """Abre la app, espera a que la cierren y termina el proceso. No vuelve."""
    datos.mkdir(parents=True, exist_ok=True)
    os.chmod(datos, 0o700)
    _registro(datos)
    codigo, cluster = 0, None
    en_uso = candado(datos)  # no se suelta: dura lo que el proceso
    try:
        en_uso.__enter__()
        cluster = Cluster(datos)
        cluster.crear()
        cluster.arrancar()
        preparar_entorno(datos, cluster.url)
        actualizar_base(cluster, datos)
        crear_usuario()
        servidor, puerto = _servir(datos, panel, puerto)
        threading.Thread(target=_tareas, args=(datos,), name="tareas", daemon=True).start()
        _avisar(f"LISTO http://127.0.0.1:{puerto}/")
        _esperar_cierre()
        log.info("Cerrando")
        servidor.should_exit = True
    except ErrorEscritorio as exc:
        log.error("%s", exc)
        _avisar(f"ERROR {exc}")
        codigo = 1
    except Exception:
        log.exception("Fallo al abrir")
        _avisar("ERROR Popepo-Bet no pudo abrirse. El detalle está en la carpeta de registros.")
        codigo = 1
    if cluster is not None:
        try:
            cluster.detener()
        except ErrorEscritorio:
            codigo = 1
    logging.shutdown()
    # Las tareas a medias no se esperan: cada una guarda en una transacción, y la base ya está cerrada
    os._exit(codigo)
