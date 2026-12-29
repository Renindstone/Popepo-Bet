"""Lo que la API añade en la app de escritorio: su estado, las claves del usuario y el panel."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from apuestas.api.app import current_user
from apuestas.config import get_settings
from apuestas.core.competitions import COMPETITIONS
from apuestas.escritorio import arranque, panel
from apuestas.escritorio.textos import CLAVE_RARA, CLAVE_RECHAZADA, CLAVE_SIN_COMPROBAR
from apuestas.ingest import bsd, oddspapi
from apuestas.ingest.http import SourceBlocked, client

OTRA_WEB = "Petición de otra web"


class ClaveIn(BaseModel):
    fuente: Literal["bsd", "oddspapi"]
    clave: str


def _probar(fuente: str, clave: str) -> None:
    """Una petición con la clave nueva. La respuesta no se guarda en la caché: la de OddsPapi trae la clave."""
    if fuente == "bsd":
        client().get_json(f"{bsd.BASE}/leagues/{COMPETITIONS['EPL'].bsd_id}/seasons/", ttl=0, store=False,
                          headers={"Authorization": f"Token {clave}"})
    else:
        client().get_json(f"{oddspapi.BASE}/account", ttl=0, store=False, params={"apiKey": clave})


def guardar_clave(datos: Path, fuente: str, clave: str) -> None:
    archivo = datos / "claves.env"
    nombre = f"APUESTAS_{fuente.upper()}_KEY"
    lineas = archivo.read_text().splitlines() if archivo.exists() else []
    lineas = [x for x in lineas if not x.startswith(f"{nombre}=")] + ([f"{nombre}={clave}"] if clave else [])
    tmp = archivo.with_suffix(".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write("".join(f"{x}\n" for x in lineas))
    tmp.replace(archivo)
    get_settings.cache_clear()


def instalar(app: FastAPI, datos: Path, carpeta_panel: Path) -> None:
    def estado() -> dict:
        from apuestas.jobs.scheduler import network_ready
        from apuestas.models.fitting import bundle_path

        st = get_settings()
        listo = bundle_path().exists()
        return {"listo": listo, "internet": listo or network_ready(),
                "claves": {"bsd": bool(st.bsd_key), "oddspapi": bool(st.oddspapi_key)}}

    @app.middleware("http")
    async def solo_su_panel(request: Request, call_next):
        """La API no pide clave en esta PC: aquí se cierra el paso a las webs que el usuario abra en su navegador."""
        host, origen = request.headers.get("host", ""), request.headers.get("origin")
        if host.split(":")[0] not in ("127.0.0.1", "localhost") or origen not in (None, f"http://{host}"):
            return JSONResponse({"detail": OTRA_WEB}, 403)
        return await call_next(request)

    @app.get("/escritorio/estado")
    def ver_estado(_: str = Depends(current_user)) -> dict:
        return estado()

    @app.put("/escritorio/claves")
    def poner_clave(body: ClaveIn, _: str = Depends(current_user)) -> dict:
        clave = body.clave.strip()
        if clave:
            if not re.fullmatch(r"[\w.\-]{16,200}", clave, re.ASCII):
                raise HTTPException(400, CLAVE_RARA)
            try:
                _probar(body.fuente, clave)
            except SourceBlocked as exc:
                raise HTTPException(400, CLAVE_RECHAZADA) from exc
            except Exception as exc:  # noqa: BLE001 - sin el detalle, que podría llevar la clave
                raise HTTPException(503, CLAVE_SIN_COMPROBAR) from exc
        guardar_clave(datos, body.fuente, clave)
        arranque.despertar.set()
        return estado()

    panel.montar(app, carpeta_panel)
