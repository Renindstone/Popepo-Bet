# App de escritorio de Popepo-Bet (diseño)

Fecha: 29-12-2026. Estado: **adaptado a Fedora, pendiente de la aprobación del dueño**. Plan:
`docs/superpowers/plans/2026-12-29-app-de-escritorio-fedora.md`. ADR 0012.

## Para qué

Que algún día alguien que no sabe de tecnología use Popepo-Bet: la instala con doble clic y ve el panel en su propia ventana,
sin terminal. Localhost sigue siendo donde se hacen los cambios pequeños; cuando se junten suficientes, sale otro paquete.

**Primera etapa: solo el dueño, en su Fedora Workstation 45.** Si le convence, pide permiso a football-data y se retoma la
versión de Windows para sus amigos.

## Lo que decidió el dueño (29-12-2026)

- La ventana se hace con Tauri.
- Al cerrar la ventana sigue en segundo plano, con un icono junto al reloj como Steam o Bitwarden; clic derecho → «Salir» la
  cierra y termina todos sus procesos.
- Primero Fedora y uso personal; Windows y sus amigos, en pausa.
- Descarga la app. Localhost queda para probar cambios, con sus tareas automáticas apagadas.
- Nada se publica ni se gasta dinero sin preguntarle.

## Objetivos

1. Instalar y usar la app sin terminal.
2. Que tenga los datos que hoy hay en localhost y siga descargando.
3. Instalar un paquete nuevo encima sin perder datos.
4. Que localhost siga funcionando para probar cambios.
5. Poder volver atrás: si la app no convence, localhost vuelve a descargar.

**Fuera de esta etapa:** Windows y Mac, publicar en GitHub, actualizarse sola, firma, Telegram, Ollama, y arrancar sola al
encender la PC.

**Sería un fracaso aunque funcione** si el paquete lleva claves o datos, si «Salir» deja procesos vivos, si se pierden datos, si
las dos descargan a la vez o si hace creer que el modelo le gana a las casas.

## Formas consideradas

| | A favor | En contra |
|---|---|---|
| Ventana ligera con Python (pywebview) | Sin otro lenguaje | No se actualiza sola más adelante |
| **Tauri (elegida)** | Icono, paquete y, para Windows, actualizador incluidos | Suma un poco de Rust |
| Electron | Muy usado | Lleva un navegador entero (unos 125-160 MB más) |

| Datos | A favor | En contra |
|---|---|---|
| **La app descarga (elegida)** | Un cambio a medias en localhost no la daña; se prueba la app de verdad | Lo registrado en una no sale en la otra |
| Compartir la base | Lo mismo en los dos sitios | Localhost puede romperla y «Salir» no acabaría con todo |
| Descargar las dos | Independientes del todo | Se pasan los cupos de BSD y OddsPapi |

## Cómo es para el usuario

### Instalar y abrir

- Doble clic en el `.rpm`, «Instalar» y la contraseña de la PC. Aparece Popepo-Bet entre las aplicaciones. Fedora instala solo
  lo que falte. Avisará de que el paquete no viene de un repositorio conocido: es normal, está hecho en esta PC.
- Al abrir: «Abriendo Popepo-Bet» unos segundos y luego Hoy.

### Si no hay datos (una persona nueva)

- «Preparando tus datos», con el paso y una barra. Medido el 29-12-2026 en la PC del dueño, sin claves: 193 s de descarga y 3 s
  de entrenamiento, con 24.270 partidos jugados.
- En esa pantalla se pueden pegar las claves gratuitas de BSD y OddsPapi, o pulsar «Ahora no». Se cambian después en Datos.
- Con clave de BSD bajan por detrás los 1.500 partidos más recientes (cerca de una hora) y el resto a 200 por hora mientras la
  app esté abierta. Sin internet lo dice y reintenta sola.

El dueño no verá esta pantalla, porque empieza con sus datos; se le enseña con capturas.

### Cada día

- La X esconde la ventana. La primera vez, un aviso explica que sigue junto al reloj y cómo cerrarla.
- El icono abre un menú con **Abrir Popepo-Bet** y **Salir**. En Linux el clic izquierdo también abre el menú: Tauri no recibe
  ese clic.
- **Salir** detiene las tareas, la API y PostgreSQL. Si algo no responde en 20 s, lo fuerza.
- Abrirla dos veces enseña la ventana que ya existe.
- Descarga mientras esté abierta, también de noche, y se pone al día al volver a abrirla. **Cerrada no descarga nada**, y ya no lo
  hará localhost.

### Claude, Ollama y Telegram

- Claude funciona como en localhost para el dueño: capturas, explicaciones y mesa, con su interruptor como lo tenga.
- Para una persona nueva, la IA viene apagada aunque tenga Claude, para no gastar su suscripción sin avisar. Sin Claude
  instalado no aparece nada de IA.
- Ollama y Telegram no se ofrecen.

## Cómo está hecha

```
popepo-bet (Tauri: ventana e icono)
   └─ python3 -m apuestas.cli escritorio      un solo proceso de Python
         ├─ PostgreSQL 18 de Fedora, con datos propios  (127.0.0.1:5434)
         ├─ API + panel en archivos fijos  (127.0.0.1:8010, mismo origen)
         └─ tareas programadas (el worker de siempre, en un hilo)
```

- **Panel:** compilado como archivos fijos; ocupa 2,4 MB y no necesita Node (compilado el 29-12-2026; falta comprobar en el
  navegador la página de cada partido).
- **Python y PostgreSQL** son los de Fedora, como dependencias del paquete. Las librerías de Python van dentro.
- **Se detiene** cuando Tauri cierra su entrada estándar, también si Tauri muere: así no quedan procesos huérfanos.
- **Puertos:** si 8010 o 5434 están ocupados, el siguiente libre.
- **Datos:** `~/.local/share/com.renindstone.popepobet/`, con la base, `var` (caché, modelo, registros, copias) y las claves.
  Desinstalar no los borra.

### Seguridad

- `is_local` no cambia y la API solo escucha en 127.0.0.1. En la app rechaza además peticiones con `Host` u `Origin` de otra web.
- Las claves se guardan en un archivo que solo lee el usuario. El panel dice si están puestas, pero nunca las muestra.
- El paquete se construye en un contenedor con lo que hay en git, donde no están `.env` ni `var/`, y se revisa su contenido.

### Instalar una versión nueva encima

Al abrirla se copia la base a `var/backups/` (quedan las 3 últimas) y después se migra. Si falla, restaura la copia y lo explica.
Si la base es de una versión más nueva, no la toca. La versión nueva empieza a usarse tras «Salir» y volver a abrir.

## Convivir con localhost

1. Copia de seguridad de la base real y se para el worker de localhost.
2. La app importa la base, el modelo, la caché, las capturas y las claves de BSD y OddsPapi que ya están en `.env`. Es una copia
   de archivo a archivo dentro de la PC: no se muestran ni salen de ella, y lo de localhost no se toca.
3. Se desactivan el worker y sus dos temporizadores. La base, la API y el panel de localhost siguen.

- Localhost queda con los datos de ese día. Su botón «Sincronizar» sigue descargando de BSD y football-data si se pulsa.
- **Las herramientas `apuestas` de Claude** pasan a leer los datos de la app, que tiene que estar abierta. Si está cerrada lo dicen,
  en vez de dar datos viejos.
- **Volver atrás:** desinstalar la app, copiar su base a localhost y volver a activar el worker. Lo hace la IA.

## Datos y licencias

- Ningún paquete lleva datos descargados: BSD y OddsPapi prohíben repartirlos en bruto y football-data no da permiso.
- **football-data:** su página dice que los datos son «for private individuals only» y no para productos comerciales o de
  entrenamiento con programas automáticos o IA. Que la use solo el dueño encaja con lo primero; lo segundo queda igual de
  dudoso que hoy en localhost. Hay que pedir permiso antes de dársela a nadie.

## Sacar una versión (en esta etapa)

Se corta versión como dice `AGENTS.md` y `escritorio/construir.sh` deja el `.rpm` en la PC del dueño, que lo instala encima. No se
sube a ningún sitio.

## Cómo se comprueba

1. Pruebas automáticas, `ruff`, lint y los dos builds del panel.
2. En un contenedor limpio de Fedora 45: instalar, abrir, esperar los datos reales de una persona nueva, guardar una captura,
   salir y ver que no queda ningún proceso.
3. En la PC del dueño: datos importados, X, volver a abrir, «Salir», y localhost funcionando.
4. Instalar un paquete encima de otro sin perder una apuesta de prueba.

## Lo que decidió la IA (el dueño puede corregirlo)

- Usar el PostgreSQL y el Python de Fedora en vez de incluirlos.
- No arrancar sola al encender la PC.
- La hora es la de Lima, como hoy.

## Riesgos

1. Fedora 46 puede traer otra versión mayor de Python o de PostgreSQL: hará falta un paquete nuevo y, para PostgreSQL, convertir
   los datos. Localhost ya tiene ese mismo riesgo.
2. La ventana usa WebKitGTK, que a veces da fallos con la gráfica; se prueba en la PC del dueño, que es AMD.
3. Mientras la app esté cerrada no se descarga nada: las alineaciones y las cuotas de ese rato se pierden.

## Windows (en pausa)

El diseño para Windows se aprobó antes de cambiar el orden y está en el commit `7203ee4`: instalador sin administrador,
PostgreSQL y Python incluidos, construcción en GitHub Actions, borrador de Release que aprueba el dueño y actualizador firmado.
Se retoma con el permiso de football-data. El panel, el arranque, las claves y la ventana de esta etapa sirven también allí.
