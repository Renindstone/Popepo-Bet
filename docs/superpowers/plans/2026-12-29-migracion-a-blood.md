# Plan: migrar Popepo-Bet a Blood

Pedido del dueño (29-12-2026): pasar todo el código a [Blood](https://github.com/anomalyco/blood) y seguir hasta que la
app sea estable, sin errores ni problemas de compatibilidad.

**Estado:** laboratorio (decisión del dueño, 29-12-2026). La app sigue en Python; esta rama no se fusiona en `main` ni toca
la base real. Hecho: la etapa 0 y, de la 1, distribuciones, goles implícitos y fuerza de los equipos. Las etapas de abajo
solo se retoman si el dueño lo pide.

## Al salir una versión nueva de Blood

Lo pide el dueño; no se actualiza solo. Desde la raíz, en esta rama:

1. Leer las notas de la versión en https://github.com/anomalyco/blood e instalarla. Revisar el instalador antes de
   ejecutarlo.
2. Poner la versión en `toolchain` de `blood/package.blood` y regenerar el lock con `blood pkg lock`.
3. `cd blood && blood check && blood build apuestas.paridad.main -o /tmp/paridad && cd ..`, y arreglar lo que se rompa.
4. `.venv/bin/python blood/paridad.py /tmp/paridad`: tiene que salir «bien» en los cuatro grupos. Usa la base de prueba
   `apuestas_blood`; si no existe, se crea restaurando una copia de `var/backups/`. Nunca contra `apuestas`.
5. Anotar aquí la versión, la fecha, qué se rompió, si los números coinciden y los tiempos.

| Fecha | Versión | Números | Tiempo del ajuste |
|---|---|---|---|
| 29-12-2026 | 0.0.26 | iguales en los cuatro grupos (13.101 valores) | 0,36 s con archivos incluidos; Python, 0,24-0,27 s solo el ajuste |

Pasar una parte a la app pide las tres cosas: Blood declarado estable por sus autores, mismos números y una mejora de
velocidad que el dueño note.

## Lo aprendido de Blood

- Un fallo en ejecución (índice fuera de rango, desbordamiento) cierra el proceso entero: con datos de fuera, usar los
  accesos que devuelven opción o error.
- No tiene equivalente de SciPy: el optimizador (L-BFGS) es nuestro, en `ratings.blood`. Sin una condición de parada
  razonable tardaba 16 s; con ella, 0,36 s.
- `let .Some(x) = … else { … }` para abrir opciones; `Vec.remove` puede fallar y hay que tratarlo.
- `ui.web` dibuja en un lienzo con WebAssembly, no en HTML: el panel habría que rediseñarlo.
- Su criptografía y sus conexiones cifradas no están auditadas: las descargas con clave no deben pasar por ahí.
- `blood profile` necesita `perf` (`sudo dnf install perf`).

## Qué se ganaría en velocidad (medido el 29-12-2026 en la PC del dueño)

| Qué | Python hoy |
|---|---|
| `/picks` (la ruta más lenta de las medidas) | 0,30 s |
| Análisis de un partido, cuotas, semana y estado | 0,02-0,07 s |
| Partidos, alineaciones, radar, rendimiento y contadores | 0,001-0,011 s |
| Ajuste de goles y córners con datos reales | 0,24-0,27 s (Blood: 0,36 s con lectura y escritura de archivos y 800 casos más) |

Las descargas van despacio a propósito, para respetar a las fuentes: otro lenguaje no las acelera.

Hallazgo aparte: SciPy para antes del mínimo exacto en el ajuste de goles (hasta 0,013 de diferencia en la fuerza de un
equipo). Afinarlo en Python tarda unas décimas más; antes de cambiarlo hay que pasar el backtest (regla 5).

## Reglas de la migración

- El código nuevo vive en `blood/`. No se borra ni se cambia nada de Python hasta que su sustituto dé lo mismo.
- Las pruebas usan la base `apuestas_blood` (copia del 29-12), nunca `apuestas`. Copia previa:
  `var/backups/antes-blood-20261229.dump`.
- Cada pieza se da por hecha cuando pasa sus pruebas **y** una comparación con Python sobre datos reales.
- Los servicios solo se cambian cuando todas las etapas del servidor estén hechas, con el OK del dueño.
- Versión fija: Blood 0.0.26 (`toolchain` en `blood/package.blood`). Cada versión puede romper el código.

## Riesgos conocidos

- Blood es pre-alfa: sin compatibilidad entre versiones antes de la 1.0, y su README pide no usarlo en producción.
- Su TLS no está auditado. Las claves de BSD y OddsPapi no deben pasar por él: las descargas se harán con `curl`, con
  la clave por la entrada estándar (en los argumentos la vería cualquier proceso de la PC).
- Un fallo de ejecución (índice fuera de rango, desbordamiento) cierra el proceso entero, no solo la petición. systemd
  lo reinicia, pero los datos de fuera hay que leerlos siempre con funciones que devuelven error.

## Etapas

| # | Pieza | Python que sustituye | Cómo se comprueba |
|---|---|---|---|
| 0 | Conexión a PostgreSQL y servidor HTTP | `db/session.py` | Hecho: lee la copia real y responde |
| 1 | Cálculo (a medias) | `models/distributions.py`, `market.py`, `ratings.py`, `surprise.py`, `betting/` | Mismos números que Python |
| 2 | Entrenamiento | `models/fitting.py` | Mismo paquete de modelos con los mismos datos |
| 3 | Análisis de partidos | `services/match_model.py`, `analysis.py`, `features/`, `core/` | JSON de `/matches/{id}/analysis` |
| 4 | Apuesta del día y seguimiento | `services/picks.py`, `predictions.py`, `tracker.py`, `weekly.py`, `radar.py`… | JSON de cada ruta |
| 5 | API | `api/` | Las mismas respuestas que Python en todas las rutas, y `is_local` (regla 8) |
| 6 | Descargas | `ingest/` | Misma base de datos a partir de la misma caché |
| 7 | Tareas, MCP, bot, CLI, capturas e IA | `jobs/`, `mcp_server/`, `bot/`, `cli.py` | Un día completo en paralelo |
| 8 | Archivo de temporadas y backtest | `archive/`, `backtest/` | Mismas cifras del backtest |
| 9 | Panel | `web/` | Por decidir con el dueño |

**Panel:** la librería web de Blood (`ui.web`) dibuja en WebAssembly sobre un lienzo, no con HTML. Pasarlo supone rehacer
el diseño, los gráficos (ECharts) y la accesibilidad. Se decide al llegar; mientras, el panel actual funciona igual con
la API nueva.
