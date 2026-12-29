# ADR 0012: desktop app with its own data

**English** · [Español](../es/adr/0012-app-de-escritorio.md)

**Status:** accepted (29-12-2026, owner's decision); on trial on the owner's PC

## Context

Using Popepo-Bet takes a terminal, PostgreSQL, Python and Node. The owner wants an installable app that people without technical knowledge could use one day. The first trial is the owner's own, on Fedora Workstation 45. Friends on Windows come later, after asking football-data for permission: its site says the data is for private individuals, not for training products using bots or AI.

## Decision

- **Tauri 2 for the window** and the icon next to the clock. Discarded: a Python window (pywebview), with one language fewer but no self-update for later; and Electron, which ships a whole browser.
- **One Python process** (`apuestas escritorio`) runs PostgreSQL, the API and the worker. It stops when Tauri closes its standard input, even if Tauri dies.
- **The dashboard is exported as static files** and served by the API from the same origin. No Node on the user's PC. `is_local` doesn't change.
- **PostgreSQL stays**, in a separate cluster. SQLite would mean keeping two databases.
- **On Fedora, PostgreSQL and Python come from the system** as package dependencies, so they get its security updates.
- **The app has its own data and is the one that downloads.** It starts from a copy of localhost's data, whose worker is turned off. Both downloading would exceed the quotas of BSD (7,500 requests a day) and OddsPapi (250 a month). Sharing one database was discarded: a half-finished change on localhost could break the app.
- **No package carries downloaded data or keys.**

## Consequences

- Localhost's data stops at the day of the copy, and what is recorded in one doesn't appear in the other.
- The project's MCP server points to the app, which must be open.
- A Fedora upgrade that changes the major version of PostgreSQL or Python needs a new package, and PostgreSQL also needs the data converted.
- There is a small amount of Rust to maintain.
- Clicking the icon always opens the menu: on Linux, Tauri doesn't report clicks on it.
