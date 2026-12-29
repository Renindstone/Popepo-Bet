# App de escritorio (Fedora)

[English](../escritorio.md) · **Español**

Popepo-Bet en una ventana, con un icono junto al reloj y sin terminal. De momento es una prueba del dueño en Fedora Workstation 45: no se publica ningún paquete (el porqué, en el [ADR 0012](adr/0012-app-de-escritorio.md)). Localhost sigue funcionando como dice la [guía de instalación](instalacion.md).

## Usarla

1. Haz doble clic en el `.rpm` y pulsa **Instalar** (pide tu contraseña). Fedora instala también PostgreSQL y Python si faltan.
2. Abre **Popepo-Bet** desde el menú de aplicaciones. La primera vez descarga las últimas temporadas de football-data y entrena el modelo: unos cinco minutos.
3. Opcional: pega tus claves gratuitas de BSD y OddsPapi, en esa misma pantalla o después en **Datos**. Se comprueban antes de guardarlas y no se vuelven a mostrar.

Al cerrar la ventana con la X, la app sigue descargando en segundo plano. Para cerrarla del todo, haz clic en su icono junto al reloj y elige **Salir**. Desde una terminal, `popepo-bet --salir` hace lo mismo. GNOME necesita la extensión AppIndicator para enseñar el icono; sin ella, al abrir otra vez Popepo-Bet vuelve la ventana.

Claude solo se ofrece si está instalado Claude Code, y empieza apagado.

## Dónde está cada cosa

Todo está en `~/.local/share/com.renindstone.popepobet/`, que solo puedes leer tú:

| Qué | Dónde |
|---|---|
| Base de datos | `pgdata/` |
| Claves de las fuentes | `claves.env` |
| Modelos, caché y capturas | `var/` |
| Registros | `var/logs/` |
| Copias de antes de cada cambio de versión (las 3 últimas) | `var/backups/` |

Desinstalar el paquete no borra esa carpeta.

La app usa el puerto 8010 y su base el 5434, o el siguiente libre. Localhost usa 3000, 8000 y 5433, así que pueden estar abiertos los dos.

## Construir el paquete

```bash
escritorio/construir.sh
```

Necesita `podman`; los compiladores se quedan dentro de un contenedor. Empaqueta el **último commit**, nunca archivos sin commit, `.env` ni `var/`, y deja el `.rpm` en `escritorio/dist/`. Después, pruébalo en un Fedora limpio, con una descarga de verdad y una pantalla virtual:

```bash
escritorio/probar.sh
```

Para actualizar a otra versión, instala el `.rpm` nuevo encima del anterior con la app cerrada. Al abrir, copia la base antes de cambiarla y vuelve a la copia si algo falla.

Si el paquete nuevo lleva el **mismo número de versión**, el doble clic no hace nada («ya está instalado»). Sal de la app y reinstálalo; tus datos no se tocan y, si la base no cambia de esquema, no se hace copia:

```bash
sudo dnf reinstall ./escritorio/dist/Popepo-Bet-<versión>-1.x86_64.rpm
```

## Traer los datos de localhost

Una sola vez, con la app cerrada y **antes de abrirla por primera vez**:

```bash
PYTHONPATH=/usr/lib/Popepo-Bet/carga/app/src:/usr/lib/Popepo-Bet/carga/libs python3 -m apuestas.cli escritorio-importar ~/Proyectos/Popepo-Bet
```

Copia la base, el modelo, la caché, las capturas y las claves de BSD y OddsPapi. De localhost solo lee. Si la app ya tiene datos, se niega.

Desde ahí **solo debe descargar una de las dos**, porque ambas gastarían el mismo cupo de BSD y OddsPapi. Apaga las descargas de localhost, dejando su panel:

```bash
scripts/install-services.sh --with-web --sin-worker
```

El servidor MCP del proyecto (`scripts/mcp.mjs`) pasa a usar los datos de la app, que tiene que estar abierta. `APUESTAS_MCP_LOCALHOST=1` vuelve a los de localhost.

**Para volver atrás:** sal de la app y ejecuta `scripts/install-services.sh --with-web`. El worker descarga lo que le faltó. Para que Claude deje de usar la app, desinstálala o pon la variable de arriba.

## Límites conocidos

- Lo que registras en la app no aparece en localhost, ni al revés.
- El paquete es para Fedora 45 (Python 3.15 y PostgreSQL 18). Un Fedora con otra versión de alguno necesita un paquete nuevo y, en el caso de PostgreSQL, también convertir los datos: la app lo dice y no toca nada.
- No se actualiza sola.
