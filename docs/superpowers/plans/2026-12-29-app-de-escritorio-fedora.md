# App de escritorio en Fedora: plan de implementación

> **Para agentes:** sub-skill obligatoria: superpowers:executing-plans. Los pasos usan casillas (`- [ ]`).

**Objetivo:** un `.rpm` para Fedora Workstation 45 que abre Popepo-Bet en su ventana, con icono junto al reloj, datos propios
y un «Salir» que termina todos sus procesos.

**Arquitectura:** Tauri 2 (Rust) pone la ventana y el icono, y lanza un solo proceso de Python (`apuestas escritorio`). Ese
proceso maneja un PostgreSQL propio, sirve la API y el panel (archivos fijos) en el mismo origen y corre el worker en un hilo.

**Tecnologías:** Python 3.15 y PostgreSQL 18 de Fedora, FastAPI, Next.js 16 (`output: "export"`), Tauri 2.13, Podman.

**Diseño:** `docs/superpowers/specs/2026-12-29-app-de-escritorio-design.md` (léelo antes). ADR 0012.

## Restricciones globales

- Se trabaja en el worktree `app-escritorio`; no se cambia de rama en la carpeta de los servicios.
- Pruebas con el Python del proyecto y el código del worktree: `PYTHONPATH=src <repo>/.venv/bin/python -m pytest`.
- Nunca se usa la base real en pruebas: base en una carpeta temporal y puertos libres.
- Puertos de la app: API 8010, PostgreSQL 5434; si están ocupados, el siguiente libre. Localhost: 8000, 3000 y 5433.
- Datos: `~/.local/share/com.renindstone.popepobet/`. Programa: lo que instale el `.rpm` en `/usr`.
- `is_local` no cambia. Ninguna clave en el paquete, en registros, en errores ni en respuestas de la API.
- Localhost se comporta igual: todo lo nuevo se activa solo con `APUESTAS_ESCRITORIO=true` o `POPEPO_ESCRITORIO=1`.
- Nada se publica (ni Releases ni etiquetas) sin el OK del dueño.

## Foco de revisión

1. Python muere de golpe y PostgreSQL se queda vivo: al volver a abrir, la app lo detiene y arranca bien. → tarea 2.
2. Se corta internet en la primera descarga y falta alguna liga: no se da por terminada y se reintenta. → tarea 3.
3. Se instala una versión anterior sobre una base más nueva: no toca la base y lo explica. → tarea 3.
4. Otra web abierta en el navegador intenta usar la API (`Host` u `Origin` ajenos): se rechaza. → tarea 4.
5. Se importa dos veces desde localhost: la segunda se niega si la app ya tiene datos. → tarea 8.

---

### Task 1: el panel como archivos fijos, servido por la API

**Archivos:** modificar `web/next.config.ts`, `web/src/app/partidos/[id]/page.tsx`, `web/src/components/partido/PartidoView.tsx`;
crear `src/apuestas/escritorio/__init__.py`, `src/apuestas/escritorio/panel.py`, `tests/test_escritorio_panel.py`.

**Produce:** `panel.montar(app: FastAPI, carpeta: Path) -> None`. `POPEPO_ESCRITORIO=1 npm run build` deja el panel en
`web/out`, con `NEXT_PUBLIC_ESCRITORIO="1"` y `NEXT_PUBLIC_API_URL=""` (mismo origen).

- [ ] Prueba con una carpeta de mentira: `/` da `index.html`; `/partidos` da `partidos.html` aunque exista la carpeta
  `partidos/`; `/partidos/123` da `partidos/0.html`; `/partidos/123.txt` da `partidos/0.txt`; `/../secreto` y una ruta
  desconocida dan 404; una ruta de la API registrada antes gana; `_next/static` lleva `immutable` y el HTML `no-cache`.
- [ ] Implementar con una subclase de `StaticFiles(html=True)` que cambia `lookup_path`.
- [ ] `PartidoView` toma el número de `usePathname()`, porque `useParams()` daría siempre 0 en el archivo fijo.
- [ ] Compilar en los dos modos y comprobar en el navegador `/partidos/<id>` abierto de golpe y desde un enlace.
- [ ] Commit.

### Task 2: PostgreSQL propio de la app

**Archivos:** crear `src/apuestas/escritorio/postgres.py`, `tests/test_escritorio_postgres.py` (se salta si no hay `initdb`).

**Produce:** `puerto_libre(preferido: int) -> int` y `Cluster(datos: Path)` con `.url: str`, `.crear()`, `.arrancar()`,
`.detener()`, `.copiar(destino: Path)` y `.restaurar(copia: Path)`.

- [ ] Pruebas: crear en una carpeta con espacios, tildes y ñ, arrancar, escribir una fila, detener y volver a arrancar la
  conserva; la carpeta y la contraseña solo las lee el usuario (`0700`, `0600`); arrancar con un servidor huérfano en marcha
  funciona; `copiar`, borrar la fila y `restaurar` la recupera; con el puerto ocupado usa otro.
- [ ] Implementar con `initdb`, `pg_ctl`, `pg_dump -Fc` y `pg_restore`: UTF-8 con la configuración regional `C.UTF-8`,
  `scram-sha-256`, contraseña aleatoria, solo `127.0.0.1` y sin socket Unix.
- [ ] Commit.

### Task 3: arranque, migraciones y primera descarga

**Archivos:** crear `src/apuestas/escritorio/arranque.py`, `tests/test_escritorio_arranque.py`; modificar `src/apuestas/config.py`
(`escritorio: bool = False`; el `.env` se puede cambiar con `APUESTAS_ENV_FILE`), `src/apuestas/cli.py` (orden `escritorio`),
`src/apuestas/services/sync.py` (`start(plan=None, forzar=False)`).

**Consume:** tarea 2. **Produce:** `preparar_entorno(datos: Path, url: str) -> None`,
`actualizar_base(cluster, datos: Path) -> None`, `plan_pendiente(datos: Path) -> tuple[str, list] | None`,
`ejecutar(datos: Path, panel: Path, puerto: int) -> None`. Por la salida estándar: `LISTO <url>` o `ERROR <mensaje>`.

- [ ] Pruebas: versión nueva → copia y luego migra; quedan las 3 copias más recientes; una migración que falla restaura la
  copia y da un error claro; una revisión desconocida no toca la base; misma versión → no copia.
- [ ] Pruebas: sin historial, `plan_pendiente` da el plan de football-data; con una descarga fallida lo vuelve a dar; completo y
  con clave de BSD da el plan de BSD (1.500 partidos); con los dos completos, `None`.
- [ ] Implementar `ejecutar`: base, migraciones, API, `LISTO`, plan pendiente en un hilo (espera a que haya internet) y después
  el worker. Al cerrarse la entrada estándar se detienen la API y PostgreSQL y termina el proceso.
- [ ] Prueba completa con una carpeta temporal: abrir, esperar `LISTO`, cerrar la entrada y comprobar que no queda ningún
  proceso.
- [ ] Commit.

### Task 4: API de la app (estado, claves y Claude)

**Archivos:** crear `src/apuestas/escritorio/api.py`, `tests/test_escritorio_api.py`; modificar `src/apuestas/services/queries.py`
(`me` añade `ai_available`), `src/apuestas/services/capture_engines.py` y `ai_notes.py` (el comando del MCP sale de una sola
función, `mcp_command() -> list[str]`), `src/apuestas/api/i18n.py`.

**Produce:** `instalar(app: FastAPI, datos: Path, panel: Path) -> None`; `GET /escritorio/estado` →
`{"listo": bool, "claves": {"bsd": bool, "oddspapi": bool}}`; `PUT /escritorio/claves` con `{"fuente": "bsd"|"oddspapi",
"clave": str}` (vacía la quita).

- [ ] Pruebas: `Host` u `Origin` ajenos dan 403; las rutas no existen en localhost; guardar una clave crea `claves.env` con
  permisos `0600` y se usa sin reiniciar; una clave rechazada no se guarda; ni la respuesta ni el error la contienen; una con
  salto de línea se rechaza.
- [ ] Implementar. BSD se comprueba con una petición; OddsPapi, con `account_status()`. Guardar la de BSD lanza su plan.
- [ ] Claude se busca también en `~/.local/bin`, porque al abrir desde el menú el `PATH` puede no traerlo. Usuario nuevo: IA
  apagada. Sin Claude, `ai_available` es falso y se esconde el interruptor.
- [ ] Commit.

### Task 5: pantallas de la app en el panel

**Archivos:** crear `web/src/lib/escritorio.ts`, `web/src/components/escritorio/Arranque.tsx`,
`web/src/components/escritorio/Claves.tsx`; modificar `web/src/app/layout.tsx`, `DatosView.tsx`, `web/src/lib/api.ts`,
`web/src/lib/types.ts`. Skill: `disenio-panel`.

- [ ] `Arranque` enseña «Preparando tus datos» con el paso y la barra (de `/sync`), «Sin internet» y `Claves`, hasta que
  `/escritorio/estado` diga `listo`.
- [ ] Datos: bloque «Tus claves»; sin «Conexión»; el interruptor de IA solo si `ai_available`; ningún texto pide la terminal.
- [ ] Todo en español y en inglés. `npm run lint`, los dos builds y capturas en claro, oscuro, escritorio y ventana estrecha.
- [ ] Commit.

### Task 6: ventana e icono con Tauri

**Archivos:** crear `escritorio/` (`Cargo.toml`, `Cargo.lock`, `build.rs`, `tauri.conf.json`, `src/main.rs`,
`inicio/index.html`, `icons/`).

- [ ] Una sola instancia. Pantalla «Abriendo Popepo-Bet»; con `LISTO` abre esa dirección; con `ERROR` enseña el mensaje y el
  botón de la carpeta de registros. El panel no recibe permisos de Tauri.
- [ ] La X esconde la ventana y la primera vez avisa. Menú del icono: «Abrir Popepo-Bet» y «Salir».
- [ ] «Salir» cierra la entrada de Python y espera 20 s; si no termina, lo mata y detiene PostgreSQL con `pg_ctl -m immediate`.
- [ ] Los enlaces a otras webs se abren en el navegador del sistema.
- [ ] Compila sin avisos (`cargo clippy -- -D warnings`). Commit.

### Task 7: el paquete `.rpm`

**Archivos:** crear `escritorio/construir.sh`, `escritorio/Containerfile`; modificar `.gitignore`.

**Produce:** `escritorio/construir.sh` → `escritorio/dist/Popepo-Bet-<versión>-1.x86_64.rpm`, sin instalar nada en el sistema.

- [ ] Construir en un contenedor de Fedora 45 a partir de `git archive HEAD`, así no pueden entrar `.env`, `var/` ni cambios sin
  commit. Dependencias del paquete: `postgresql-server`, `postgresql`, `python(abi) = 3.15`, `webkit2gtk4.1` y
  `libappindicator-gtk3`.
- [ ] La versión sale de `pyproject.toml`; falla si `tauri.conf.json` no coincide.
- [ ] Comprobar el contenido: ni `.env`, ni `var`, ni volcados, ni las claves reales del dueño (se buscan sin imprimirlas).
- [ ] Instalar en un contenedor limpio de Fedora 45, abrir con pantalla virtual, esperar datos reales, guardar una captura,
  salir y comprobar que no queda ningún proceso.
- [ ] Commit.

### Task 8: pasar los datos y dejar a la app como la que descarga

**Archivos:** crear `src/apuestas/escritorio/importar.py`, `tests/test_escritorio_importar.py`; modificar `src/apuestas/cli.py`,
`scripts/mcp.mjs`, `scripts/install-services.sh` (`--sin-worker`).

**Produce:** `apuestas escritorio-importar <carpeta del proyecto>`: copia la base (`pg_dump`, solo lectura), el modelo, la caché,
`worker_state.json`, las capturas y las claves de BSD y OddsPapi.

- [ ] Pruebas: con una base de origen de mentira llegan las filas y el origen no cambia; si la app ya tiene datos, se niega.
- [ ] `scripts/mcp.mjs` usa la app si está instalada y tiene datos; si está cerrada, dice «Abre Popepo-Bet» y no cae en silencio
  a los datos viejos de localhost. `APUESTAS_MCP_LOCALHOST=1` fuerza localhost.
- [ ] **Con el dueño delante:** él instala el `.rpm`; copia de seguridad de la base real; parar el worker de localhost; importar;
  abrir la app; comprobar los mismos partidos en los dos; desactivar el worker y sus dos temporizadores.
- [ ] Commit.

### Task 9: documentación y cierre

- [ ] `docs/` y `README` en inglés y español: uso, arquitectura, instalación y estado. `CHANGELOG.md` en Unreleased.
  `AGENTS.md`: cómo sacar un paquete, qué descarga cada una y cómo volver atrás.
- [ ] `pytest`, `ruff`, `npm run lint` y los dos builds en verde. Revisión del cambio completo.
- [ ] Comprobar en la PC del dueño: abrir, cerrar con la X, volver a abrir, «Salir», y localhost igual que antes.
- [ ] Preguntar al dueño antes de fusionar a `main` y de cortar versión.
