"use client";

import type { ReactNode } from "react";
import { ErrorNote, Loading, PageTitle, Section } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ESCRITORIO, useEscritorio } from "@/lib/escritorio";
import { tr } from "@/lib/i18n";
import type { SyncStatus } from "@/lib/types";
import { Claves } from "./Claves";

/** En la app de escritorio, la primera vez aún no hay datos: se enseña cómo va la descarga en lugar de la página */
export function Arranque({ children }: { children: ReactNode }) {
  return ESCRITORIO ? <Espera>{children}</Espera> : children;
}

function Espera({ children }: { children: ReactNode }) {
  const { data, error, mutate } = useEscritorio();
  if (data?.listo) return children;
  if (error && !data) return <ErrorNote error={error} onRetry={() => mutate()} />;
  if (!data) return <Loading lines={5} />;
  return (
    <>
      <PageTitle
        title={tr("Preparando tus datos", "Getting your data ready")}
        sub={tr(
          "Solo la primera vez: se descargan los resultados y las cuotas de las últimas temporadas y se entrena el modelo. Tarda unos minutos y puedes cerrar la ventana mientras tanto.",
          "Only the first time: results and odds from the last few seasons are downloaded and the model is trained. It takes a few minutes and you can close the window meanwhile.",
        )}
      />
      <Progreso internet={data.internet} />
      <Section
        title={tr("Tus claves (opcional)", "Your keys (optional)")}
        intro={tr(
          "Con estas dos cuentas gratuitas la app trae también alineaciones, bajas y cuotas de Betano. Puedes dejarlo para después: están en Datos.",
          "With these two free accounts the app also brings line-ups, absences and Betano odds. You can leave it for later: they are in Data.",
        )}
      >
        <Claves />
      </Section>
    </>
  );
}

function Progreso({ internet }: { internet: boolean }) {
  const { data: s } = useApi<SyncStatus>("/sync", { refreshInterval: 2_000 });
  const total = s?.total_steps ?? 0;
  const hechos = s?.done_steps ?? 0;
  const texto = !internet
    ? tr("Sin internet. La descarga empieza sola cuando vuelva.", "No internet. The download starts by itself when it comes back.")
    : s?.running
      ? tr(`Paso ${hechos + 1} de ${total}: ${s.step ?? ""}`, `Step ${hechos + 1} of ${total}: ${s.step ?? ""}`)
      : s?.error
        ? tr("Algo no se pudo descargar. Se vuelve a intentar en unos minutos.", "Something could not be downloaded. It will try again in a few minutes.")
        : tr("Empezando…", "Starting…");
  return (
    <div className="max-w-xl pb-10">
      <div
        role="progressbar"
        aria-label={tr("Descarga de datos", "Data download")}
        aria-valuemin={0}
        aria-valuemax={total || 1}
        aria-valuenow={hechos}
        className="h-3 border border-tinta bg-hoja"
      >
        <div className="h-full bg-tinta" style={{ width: `${total ? (100 * hechos) / total : 0}%` }} />
      </div>
      <p role="status" aria-live="polite" className="mt-2 text-interfaz">
        {texto}
      </p>
    </div>
  );
}
