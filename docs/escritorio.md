# Desktop app (Fedora)

**English** · [Español](es/escritorio.md)

Popepo-Bet in a window, with an icon next to the clock and no terminal. For now it's a trial for the owner on Fedora Workstation 45: no package is published ([ADR 0012](adr/0012-app-de-escritorio.md) says why). Localhost still works as described in the [installation guide](instalacion.md).

## Use it

1. Double-click the `.rpm` and press **Install** (it asks for your password). Fedora also installs PostgreSQL and Python if they're missing.
2. Open **Popepo-Bet** from the applications menu. The first time it downloads the last seasons from football-data and trains the model: about five minutes.
3. Optional: paste your free BSD and OddsPapi keys, on that same screen or later in **Data**. They're checked before being saved and never shown again.

Closing the window with the X leaves the app downloading in the background. To close it completely, click its icon next to the clock and choose **Salir** (Quit). From a terminal, `popepo-bet --salir` does the same. GNOME needs the AppIndicator extension to show the icon; without it, opening Popepo-Bet again brings the window back.

Claude is only offered if Claude Code is installed, and starts switched off.

## Where things are

Everything is in `~/.local/share/com.renindstone.popepobet/`, readable only by you:

| What | Where |
|---|---|
| Database | `pgdata/` |
| Source keys | `claves.env` |
| Models, cache and screenshots | `var/` |
| Logs | `var/logs/` |
| Copies from before each version change (the last 3) | `var/backups/` |

Uninstalling the package doesn't delete that folder.

The app uses port 8010 and its database 5434, or the next free one. Localhost uses 3000, 8000 and 5433, so both can be open at once.

## Build the package

```bash
escritorio/construir.sh
```

It needs `podman`; the compilers stay inside a container. It packages the **last commit**, never uncommitted files, `.env` or `var/`, and leaves the `.rpm` in `escritorio/dist/`. Then test it in a clean Fedora, with a real download and a virtual screen:

```bash
escritorio/probar.sh
```

To update to another version, install the new `.rpm` over the old one with the app closed. On opening, it copies the database before changing it, and goes back to the copy if that fails.

If the new package has the **same version number**, double-clicking does nothing ("already installed"). Quit the app and reinstall it; your data isn't touched and, if the database schema doesn't change, no copy is made:

```bash
sudo dnf reinstall ./escritorio/dist/Popepo-Bet-<version>-1.x86_64.rpm
```

## Bring over localhost's data

Once, with the app closed and **before opening it for the first time**:

```bash
PYTHONPATH=/usr/lib/Popepo-Bet/carga/app/src:/usr/lib/Popepo-Bet/carga/libs python3 -m apuestas.cli escritorio-importar ~/Proyectos/Popepo-Bet
```

It copies the database, model, cache, screenshots and the BSD and OddsPapi keys. It only reads from localhost. If the app already has data, it refuses.

From then on **only one of them should download**, because both would spend the same BSD and OddsPapi quota. Turn off localhost's downloads, keeping its dashboard:

```bash
scripts/install-services.sh --with-web --sin-worker
```

The project's MCP server (`scripts/mcp.mjs`) then uses the app's data, and the app must be open. `APUESTAS_MCP_LOCALHOST=1` goes back to localhost's.

**To go back:** quit the app and run `scripts/install-services.sh --with-web`. The worker downloads what it missed. To stop Claude from using the app, uninstall it or set the variable above.

## Known limits

- What you record in the app doesn't appear on localhost, nor the other way round.
- The package is for Fedora 45 (Python 3.15 and PostgreSQL 18). A Fedora with another version of either needs a new package, and PostgreSQL also needs the data converted: the app says so and touches nothing.
- It doesn't update itself.
