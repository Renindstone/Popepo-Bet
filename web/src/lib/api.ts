"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { lang, tr } from "./i18n";

/**
 * El panel compilado para la app de escritorio (next.config.ts); en localhost, siempre falso. Los avisos de localhost
 * dicen qué orden ejecutar; quien usa la app no tiene terminal.
 */
export const ESCRITORIO = process.env.NEXT_PUBLIC_ESCRITORIO === "1";

// Desde la propia máquina la API no pide clave. Con clave (otra máquina) se envía X-API-Key.
export const DIRECT_API_URL = "http://127.0.0.1:8000";

/** Dirección de la API: la de NEXT_PUBLIC_API_URL si se configura, si no la de esta máquina. */
export function apiUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? DIRECT_API_URL).replace(/\/$/, "");
}

const KEY_STORAGE = "apuestas.apiKey";

export function getApiKey(): string {
  try {
    const stored = window.localStorage.getItem(KEY_STORAGE);
    if (stored) return stored;
  } catch {
    // Sin acceso a localStorage (modo privado): se usa la variable de entorno
  }
  return process.env.NEXT_PUBLIC_API_KEY ?? "";
}

export function setApiKey(key: string): void {
  try {
    if (key) window.localStorage.setItem(KEY_STORAGE, key);
    else window.localStorage.removeItem(KEY_STORAGE);
  } catch {
    // Ignorado: la clave solo dura la sesión
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detailText(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // Errores de validación de FastAPI (422)
    return detail
      .map((d) => (typeof d === "object" && d && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join("; ");
  }
  return null;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const key = getApiKey();
  if (key) headers.set("X-API-Key", key);
  // La API traduce sus textos al inglés si se le pide; siempre se dice, para no usar el idioma del navegador
  headers.set("Accept-Language", lang());
  // Los formularios con archivos (FormData) llevan su propio Content-Type con el separador
  if (typeof init?.body === "string") headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${apiUrl()}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(
      0,
      ESCRITORIO
        ? tr(
            "Popepo-Bet no responde. Ciérralo con «Salir», en su icono junto al reloj, y vuelve a abrirlo.",
            "Popepo-Bet is not responding. Close it with “Salir”, on its icon next to the clock, and open it again.",
          )
        : tr(
            `No hay conexión con la API en ${apiUrl()}. Arráncala con .venv/bin/apuestas api y vuelve a intentarlo.`,
            `No connection to the API at ${apiUrl()}. Start it with .venv/bin/apuestas api and try again.`,
          ),
    );
  }
  if (!res.ok) {
    let detail: string | null = null;
    try {
      detail = detailText((await res.json()).detail);
    } catch {
      // Respuesta sin JSON
    }
    if (res.status === 401) {
      throw new ApiError(
        401,
        detail === "Clave inválida" || detail === "Invalid key"
          ? tr("La clave guardada no es válida. Revisa que la copiaste completa.", "The saved key is not valid. Check that you copied all of it.")
          : tr("Para usar el panel desde aquí hace falta una clave de acceso.", "You need an access key to use the panel from here."),
      );
    }
    if (res.status === 503) {
      if (ESCRITORIO && detail?.includes("apuestas train")) {
        detail = tr("Aún se están preparando los datos.", "The data is still being prepared.");
      }
      throw new ApiError(
        503,
        detail ?? tr("Los modelos aún no están entrenados. Ejecuta .venv/bin/apuestas train.", "The models are not trained yet. Run .venv/bin/apuestas train."),
      );
    }
    throw new ApiError(res.status, detail ?? tr(`La API respondió con un error ${res.status}.`, `The API answered with error ${res.status}.`));
  }
  return res.json() as Promise<T>;
}

export function post<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function put<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "PUT", body: JSON.stringify(body) });
}

export function del<T>(path: string): Promise<T> {
  return api<T>(path, { method: "DELETE" });
}

/** Sube un formulario con archivos (multipart). */
export function upload<T>(path: string, form: FormData): Promise<T> {
  return api<T>(path, { method: "POST", body: form });
}

/** Descarga un archivo protegido por la clave y lo deja como URL local (para <img>). */
export async function blobUrl(path: string): Promise<string> {
  const headers = new Headers();
  const key = getApiKey();
  if (key) headers.set("X-API-Key", key);
  const res = await fetch(`${apiUrl()}${path}`, { headers });
  if (!res.ok) throw new ApiError(res.status, tr(`No se pudo cargar la imagen (${res.status}).`, `Could not load the image (${res.status}).`));
  return URL.createObjectURL(await res.blob());
}

export function useApi<T>(path: string | null, config?: SWRConfiguration<T, ApiError>) {
  // El idioma va en la clave: cada idioma guarda sus respuestas
  return useSWR<T, ApiError>(path ? [path, lang()] : null, ([p]: [string]) => api<T>(p), {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
    ...config,
  });
}
