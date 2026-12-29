"""Sirve el panel compilado como archivos fijos (`POPEPO_ESCRITORIO=1 npm run build` lo deja en web/out)."""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

# La página de un partido se compila una sola vez, con el número 0: el panel lee el de verdad en la dirección
_PARTIDO = re.compile(r"^partidos/\d+(?=$|[/.])")


class _Panel(StaticFiles):
    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        path = _PARTIDO.sub("partidos/0", path.replace(os.sep, "/"))
        # «partidos» es a la vez una página y una carpeta: gana la página
        pagina, stat = super().lookup_path(f"{path}.html")
        return (pagina, stat) if stat else super().lookup_path(path)

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        fijo = scope["path"].startswith("/_next/static/")  # su nombre cambia con el contenido
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if fijo else "no-cache"
        return response


def montar(app: FastAPI, carpeta: Path) -> None:
    """Se llama al final: las rutas de la API, registradas antes, ganan."""
    app.mount("/", _Panel(directory=carpeta, html=True), name="panel")
