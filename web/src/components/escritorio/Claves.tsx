"use client";

import { type FormEvent, useState } from "react";
import { Button, Tag } from "@/components/ui";
import { type ApiError, put } from "@/lib/api";
import { type EstadoEscritorio, type FuenteConClave, useEscritorio } from "@/lib/escritorio";
import { tr } from "@/lib/i18n";

/** Claves de las fuentes gratuitas de quien usa la app. La API las comprueba antes de guardarlas y no las devuelve. */
export function Claves() {
  return (
    <div className="max-w-xl divide-y divide-regla-suave">
      <Clave
        fuente="bsd"
        nombre="Bzzoiro Sports Data (BSD)"
        para={tr("Calendario, alineaciones, bajas y jugadores.", "Fixtures, line-ups, absences and players.")}
        web="https://sports.bzzoiro.com/register/"
      />
      <Clave
        fuente="oddspapi"
        nombre="OddsPapi"
        para={tr("Cuotas de Betano, hasta 250 consultas al mes.", "Betano odds, up to 250 requests a month.")}
        web="https://oddspapi.io"
      />
    </div>
  );
}

function Clave({ fuente, nombre, para, web }: { fuente: FuenteConClave; nombre: string; para: string; web: string }) {
  const { data, mutate } = useEscritorio();
  const [clave, setClave] = useState("");
  const [estado, setEstado] = useState<{ ocupado?: boolean; error?: string; hecho?: string }>({});
  const puesta = !!data?.claves[fuente];
  const id = `clave-${fuente}`;

  async function guardar(valor: string) {
    setEstado({ ocupado: true });
    try {
      await mutate(await put<EstadoEscritorio>("/escritorio/claves", { fuente, clave: valor }), { revalidate: false });
      setClave("");
      setEstado({
        hecho: valor
          ? tr("Clave guardada. La descarga empieza ahora.", "Key saved. The download starts now.")
          : tr("Clave quitada.", "Key removed."),
      });
    } catch (e) {
      setEstado({ error: (e as ApiError).message });
    }
  }

  return (
    <form
      className="py-4 first:pt-0"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        void guardar(clave.trim());
      }}
    >
      <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-1">
        <label htmlFor={id} className="font-semibold">
          {nombre}
        </label>
        {puesta && <Tag tone="confirmada">{tr("Clave puesta", "Key set")}</Tag>}
      </div>
      <p className="mb-2 text-nota text-grafito">
        {para}{" "}
        <a href={web} target="_blank" rel="noreferrer" className="font-semibold text-boli underline underline-offset-4">
          {tr("Crear cuenta gratis", "Create a free account")}
        </a>
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <input
          id={id}
          type="password"
          autoComplete="off"
          value={clave}
          onChange={(e) => {
            setClave(e.target.value);
            setEstado({});
          }}
          placeholder={puesta ? tr("Pega otra para cambiarla", "Paste another one to change it") : tr("Pega aquí tu clave", "Paste your key here")}
          aria-invalid={!!estado.error}
          aria-describedby={`${id}-aviso`}
          className="h-10 min-w-0 flex-1 border border-regla bg-hoja px-3 text-tinta focus:border-boli"
        />
        <Button type="submit" disabled={estado.ocupado || !clave.trim()}>
          {estado.ocupado ? tr("Comprobando…", "Checking…") : tr("Guardar", "Save")}
        </Button>
        {puesta && (
          <Button onClick={() => void guardar("")} disabled={estado.ocupado}>
            {tr("Quitar", "Remove")}
          </Button>
        )}
      </div>
      <p id={`${id}-aviso`} role="status" aria-live="polite" className={`text-nota ${estado.error ? "mt-2 text-rojo" : estado.hecho ? "mt-2 text-grafito" : ""}`}>
        {estado.error ?? estado.hecho}
      </p>
    </form>
  );
}
