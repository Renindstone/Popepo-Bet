// Servidor MCP `apuestas` para Claude Code (.mcp.json) en Linux, Mac y Windows: el comando del entorno de
// Python está en .venv/bin y, en Windows, en .venv/Scripts con .exe. Pasa la entrada y la salida tal cual.
// Si la app de escritorio está instalada y tiene datos, son los que se usan: los de localhost ya no se descargan
// (ADR 0012). APUESTAS_MCP_LOCALHOST=1 fuerza los de localhost.
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";

const APP = "/usr/lib/Popepo-Bet/carga";
const DATOS = `${homedir()}/.local/share/com.renindstone.popepobet`;

function appConDatos() {
  if (process.env.APUESTAS_MCP_LOCALHOST === "1" || !existsSync(APP)) return false;
  try {
    return JSON.parse(readFileSync(`${DATOS}/estado.json`, "utf8")).football_data === true;
  } catch {
    return false; // aún no se ha abierto
  }
}

const bin = process.platform === "win32" ? "../.venv/Scripts/apuestas.exe" : "../.venv/bin/apuestas";
// Con el código del paquete, no el de este checkout: así siempre es el de la versión de su base
const child = appConDatos()
  ? spawn("python3", ["-m", "apuestas.cli", "escritorio-mcp", "--datos", DATOS], {
      stdio: "inherit",
      env: { ...process.env, PYTHONPATH: `${APP}/app/src:${APP}/libs`, PYTHONNOUSERSITE: "1" },
    })
  : spawn(fileURLToPath(new URL(bin, import.meta.url)), ["mcp"], { stdio: "inherit" });
child.on("error", (err) => {
  console.error(`No se pudo arrancar el servidor MCP (${err.message}). ¿Ejecutaste scripts/instalar.sh?`);
  process.exit(1);
});
child.on("exit", (code) => process.exit(code ?? 1));
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => child.kill());
