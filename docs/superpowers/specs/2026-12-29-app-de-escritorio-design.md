# App de escritorio de Popepo-Bet (diseño)

Fecha: 29-12-2026. Estado: **pendiente de la aprobación del dueño**.

## Para qué

Que alguien que no sabe de tecnología use Popepo-Bet: descarga un instalador, hace doble clic y ve el panel en su
propia ventana, sin terminal. La versión de localhost sigue siendo donde se hacen los cambios pequeños; cuando se junten
suficientes, sale otra versión en paquete.

**Quién la usa primero:** amigos del dueño con Windows.

## Lo que decidió el dueño (29-12-2026)

- Primero Windows y sus amigos. Linux y Mac, después.
- La ventana se hace con Tauri.
- Al cerrar la ventana, la app sigue en segundo plano con un icono junto al reloj (como Steam o Bitwarden). Con clic
  derecho → «Salir» se cierra y terminan todos sus procesos.
- Nada se publica ni se gasta dinero sin preguntarle.

## Objetivos

1. Instalar y usar la app sin terminal y sin permisos de administrador.
2. Ver el panel con datos en unos minutos, aun sin ninguna clave.
3. Actualizar de una versión a otra sin perder los datos.
4. Que localhost siga exactamente igual.

**Fuera de esta versión:** Linux y Mac, firma de pago, tiendas, Telegram, lectura de capturas con Ollama, servidor MCP
para otros programas, entrar desde otra PC y arrancar sola al encender Windows.

**Sería un fracaso aunque funcione** si: el paquete lleva claves o datos del dueño, si «Salir» deja procesos vivos, si
una actualización pierde las apuestas guardadas, si gasta la suscripción de Claude de alguien sin avisarle o si hace
creer que el modelo le gana a las casas.

## Formas consideradas

| | Descarga estimada | A favor | En contra |
|---|---|---|---|
| Ventana ligera con Python (pywebview) | ~185 MB | Sin otro lenguaje | No se actualiza sola |
| **Tauri (elegida)** | ~190 MB | Se actualiza sola, icono junto al reloj e instalador incluidos | Suma Rust, aunque poco código |
| Electron | ~320 MB | Muy usado | Lleva un navegador entero; versión grande cada 8 semanas |

Los tamaños suman lo que pesa cada pieza; no salen de un paquete construido. Se usa Tauri 2 (2.13.1 el 12-12-2026), no la
3, que sigue en alfa.

**Base de datos:** se incluye PostgreSQL 18, la misma versión mayor que usa el dueño. Cambiar a SQLite ahorraría unos
50 MB, pero obligaría a mantener dos bases distintas (JSONB, cerrojos por día y 16 migraciones escritas para PostgreSQL).

**Panel:** se compila como archivos fijos y lo sirve la API, así que no hace falta Node en la PC del usuario. Ninguna
página usa funciones de servidor. Hay un punto por comprobar antes que nada: `/partidos/[id]` recibe su número al
abrirse, y una exportación fija no conoce todos los números. **Plan B** si no va bien: incluir Node con la salida
`standalone` de Next, a cambio de más descarga (por medir).

## Cómo es para el usuario

### Instalar

- Descarga `Popepo-Bet_X.Y.Z_x64-setup.exe` de GitHub Releases. Se instala solo para su usuario, sin administrador.
- Windows mostrará «Windows protegió su PC»; hay que pulsar «Más información» → «Ejecutar de todas formas». Si la PC
  tiene activado el Control inteligente de aplicaciones de Windows 11, puede bloquearla sin opción de continuar. **La
  guía no pedirá a nadie que desactive esa protección**: en esa PC no se podrá usar hasta que el paquete esté firmado.
- Si falta WebView2 (raro: viene con Windows 11 y con casi todos los Windows 10), el instalador lo descarga.

### Primera vez

1. Una pantalla «Abriendo Popepo-Bet» mientras se crea la base de datos.
2. «Preparando tus datos», con el paso en curso y una barra. Medido el 29-12-2026 en la PC del dueño con una base vacía y
   sin claves: 193 s de descarga de football-data y 3 s de entrenamiento, con 24.270 partidos jugados y 13 próximos. En una
   PC más lenta será más.
3. En esa misma pantalla se pueden pegar las claves de BSD y OddsPapi, con un enlace a cada registro, o pulsar «Ahora no».
4. Al terminar abre Hoy.

Al poner la clave de BSD, entonces o más tarde, bajan por detrás los 1.500 partidos más recientes (unos 1,9 s cada uno:
cerca de una hora). El resto del historial baja a 200 por hora mientras la app esté abierta.

Sin internet, la pantalla lo dice y vuelve a probar sola. Si se corta o se cierra a mitad, al volver a abrir sigue por
donde iba: lo descargado queda en la caché.

### Cada día

- La X esconde la ventana. La primera vez, un aviso explica que sigue junto al reloj y cómo cerrarla del todo.
- Icono junto al reloj: clic izquierdo abre la ventana; clic derecho muestra **Abrir Popepo-Bet**, **Buscar
  actualizaciones** y **Salir**.
- **Salir** detiene las tareas, la API y PostgreSQL, espera a que terminen y, si algo no responde en 20 s, lo fuerza.
- Abrir la app dos veces enseña la ventana que ya existe.
- Si la PC estuvo apagada o suspendida, se pone al día con la recuperación de tareas que ya tiene el worker. En la app no
  hay horario de 05:00 a 20:00: trabaja mientras esté abierta.

### Claves (en Datos)

- Bloque «Tus claves», solo en la app de escritorio. Cada clave se comprueba antes de guardarla. El panel nunca vuelve a
  mostrarla: solo dice si está puesta, y permite cambiarla o quitarla.
- Se guardan en un archivo del usuario, en su PC. No aparecen en registros ni en errores.
- Cada persona usa sus propias claves: BSD pide una cuenta por persona y prohíbe compartir la clave; en OddsPapi es personal.

### Lo que otra persona no tendrá

| Función | Cómo queda |
|---|---|
| Sin Claude instalado | No aparecen Capturas, «Investigar con Claude», explicaciones ni la mesa |
| Con Claude instalado | El interruptor de IA de Datos aparece **apagado**: lo enciende quien quiera gastar su suscripción |
| Sin clave de BSD | Sin alineaciones, jugadores, bajas ni copas; Datos explica cómo conseguirla |
| Sin clave de OddsPapi | Sin cuotas automáticas de Betano; se usan las de bet365 y Evaluar cuota |
| Ollama y Telegram | No se ofrecen |

Los textos que hoy piden usar la terminal («Ejecuta .venv/bin/apuestas train») cambian en la app por algo que el usuario
pueda hacer: esperar, reintentar o abrir la carpeta de registros.

## Cómo está hecha

```
Popepo-Bet.exe (Tauri: ventana, icono junto al reloj, actualizador)
   └─ python.exe -m apuestas.cli escritorio      un solo proceso de Python
         ├─ PostgreSQL 18 incluido  (127.0.0.1, puerto propio)
         ├─ API + panel en archivos fijos  (127.0.0.1, puerto propio, mismo origen)
         └─ tareas programadas (el worker de siempre, en un hilo)
```

- **Python:** el paquete «embeddable» oficial de Python 3.14, con las dependencias instaladas al construir. No se usa
  PyInstaller: así el programa queda en archivos normales y Alembic encuentra sus migraciones.
- **`apuestas escritorio`** (`src/apuestas/escritorio.py`) hace, en orden: crear o arrancar PostgreSQL, copiar la base si
  cambió la versión, migrar, abrir la API, preparar los datos si faltan y arrancar las tareas. Se detiene cuando Tauri
  cierra su entrada estándar, también si Tauri muere: así no quedan procesos huérfanos.
- **Tauri** muestra una pantalla fija hasta que la API responde y luego abre `http://127.0.0.1:<puerto>/`. El panel no
  recibe permisos de Tauri: la ventana, el icono y el actualizador viven en Rust.
- **Puertos:** 8010 para la API y 5434 para PostgreSQL; si están ocupados, el siguiente libre. Localhost usa 8000, 3000 y
  5433.

### Dónde viven los datos

- Programa: `%LOCALAPPDATA%\Popepo-Bet` (se sustituye al actualizar).
- Datos: `%LOCALAPPDATA%\com.renindstone.popepobet`, con `pgdata`, `var` (caché, modelos, registros, `backups`) y el
  archivo de configuración con las claves y la contraseña aleatoria de la base.
- Desinstalar pregunta si se borran también los datos; por defecto se conservan.

### Seguridad

- `is_local` no cambia. La API solo escucha en 127.0.0.1.
- En modo escritorio la API rechaza peticiones cuyo `Host` no sea 127.0.0.1 o localhost, o cuyo `Origin` sea otra web,
  para que una página abierta en el navegador no pueda usarla. Las rutas de claves solo existen en ese modo, son locales
  y nunca devuelven la clave.
- El paquete se construye desde el repositorio público en máquinas de GitHub, donde no están `.env`, `var/` ni la base del
  dueño. La construcción falla si encuentra esos archivos dentro del paquete.
- Las descargas que se incluyen (Python, PostgreSQL) van con versión y huella SHA-256 fijas. El paquete lleva las licencias
  de todo lo que incluye.

### Actualizar

1. Al abrir, y una vez al día, la app mira en GitHub Releases si hay versión nueva y pregunta. Nada se instala sin aceptar.
2. Tauri comprueba la firma del paquete con su clave de actualización (gratis, distinta de la firma de Windows), detiene la
   app e instala.
3. Al abrir la versión nueva se hace `pg_dump` a `var/backups/` y después las migraciones. Se guardan las 3 últimas copias.
4. Si la migración falla, se restaura la copia y se muestra un error claro, con la carpeta de registros y el enlace a la
   versión anterior. Si la base es de una versión más nueva que el programa, no la toca y pide actualizar.
5. Tras actualizar se vuelve a entrenar (unos segundos).

La clave de actualización se guarda como secreto en GitHub y el dueño conserva una copia fuera del repositorio. Si se
pierde, los usuarios tendrán que instalar a mano la versión siguiente.

Pasar a PostgreSQL 19 cambia el formato de los datos: necesita su propio diseño y no se hace por accidente (versión fija).

### Sacar una versión

1. Se corta versión como ya dice `AGENTS.md` (número, `CHANGELOG`, etiqueta `vX.Y.Z`). Tauri toma el mismo número.
2. GitHub Actions construye en Windows, prueba el paquete y crea la versión como **borrador**. Es gratis en un repositorio
   público.
3. El dueño la prueba o da su OK, y solo entonces se publica. Hasta que no se publica, a nadie le llega el aviso.

Los cambios pequeños siguen yendo a `main` sin etiqueta y no generan paquete.

## Datos y licencias

- **Ningún paquete lleva datos descargados.** BSD y OddsPapi prohíben repartir sus datos en bruto. football-data no da
  permiso para hacerlo.
- **football-data, sin resolver:** su página dice que sus datos son «for private individuals only» y no para productos
  comerciales o de entrenamiento con programas automáticos o IA. Popepo-Bet es gratis y cada persona baja los suyos, pero
  los descarga solo y ajusta un modelo. Hay que pedirles permiso **antes de repartir la app, también a los amigos**. Si
  dicen que no, la app no puede salir con esta fuente y habría que rediseñar de dónde salen los datos.
- Cupos: football-data, unas 65 descargas la primera vez y pocas al día; BSD, 7.500 peticiones al día por persona; OddsPapi,
  250 al mes por persona.

## Convivir con localhost

Carpeta, base, puertos y tareas son otros, así que pueden correr a la vez. Lo único común sería el cupo si se usa la misma
clave en las dos. La PC del dueño es Fedora y este paquete es para Windows, así que hoy no coinciden. Cuando haya paquete de
Linux, en su PC la app irá sin claves o con localhost parado; no se crearán cuentas extra para saltarse el cupo.

## Cómo se comprueba

1. **En GitHub (Windows), en cada versión:** instalar en silencio, abrir, esperar los datos reales, comprobar que Hoy y
   Partidos muestran partidos, guardar una captura de la ventana, salir y comprobar que no queda ningún proceso.
2. **Actualización:** instalar una versión anterior, registrar una apuesta, actualizar y ver que sigue ahí; y repetirlo con
   una migración que falla a propósito.
3. **Carpetas raras:** usuario de Windows con espacios, tildes y ñ.
4. **Sistema limpio:** las máquinas de GitHub traen muchos programas instalados y pueden ocultar que falta algo. Antes de
   repartirla se prueba en un Windows 11 recién instalado (máquina virtual en la PC del dueño, con su permiso para
   descargar Windows) o en la PC del primer amigo.
5. **Localhost:** pruebas, `ruff`, lint y build del panel en verde, y los servicios iguales que antes.

## Lo que decidió la IA (el dueño puede corregirlo)

- La hora es la de Lima, como en el panel actual.
- El usuario interno se llama `usuario`; el valor por defecto de hoy sigue solo en localhost.
- Arrancar sola con Windows queda fuera; si los amigos la echan de menos, se añade después.
- El borrado de datos al desinstalar no va marcado.

## Riesgos, de mayor a menor

1. Respuesta de football-data.
2. Paquete sin firmar: el aviso asusta y algunas PC lo bloquean. SignPath firma gratis proyectos libres que cumplan sus
   condiciones y ya tengan una versión publicada; se estudia tras la primera.
3. La página de un partido en la exportación fija (hay plan B).
4. PostgreSQL en carpetas con tildes o en PC a las que les falta alguna pieza de Visual C++.
