"use client";

import { NotaClaude } from "@/components/NotaClaude";
import { ScoreItems } from "@/components/semana/Ranking";
import { Avanzadas, ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/lib/api";
import { itemPhrase, reasonText } from "@/lib/frases";
import { tr } from "@/lib/i18n";
import type { FailureReport, WeekItem } from "@/lib/types";

function Phrases({ title, items }: { title: string; items: WeekItem[] }) {
  return (
    <div>
      <p className="text-interfaz font-bold">{title}</p>
      <ul className="mt-0.5 space-y-0.5 text-interfaz">
        {items.map((i) => (
          <li key={i.item} className={i.level === 0 ? "text-grafito" : "font-semibold"}>
            {itemPhrase(i)}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Lo que se salió de lo esperado en una apuesta del día perdida y si «Sorpresas» ya lo avisaba */
export function PorQueFallo({ pickId }: { pickId: number }) {
  const { data, error, mutate } = useApi<FailureReport>(`/picks/${pickId}/failure`, {
    refreshInterval: (d) => (d?.note?.status === "pendiente" || d?.note?.status === "trabajando" ? 15000 : 0),
  });
  const rows = data
    ? [...data.teams.map((t) => ({ ...t, title: t.team })), ...data.players.map((p) => ({ ...p, title: `${p.name} (${p.team})` }))]
    : [];
  return (
    <section aria-label={tr("Por qué falló", "Why it lost")} className="mt-6 border-t-[3px] border-tinta pt-3">
      <h3 className="cond text-lateral leading-none font-black uppercase">{tr("Por qué falló", "Why it lost")}</h3>
      {error ? (
        <ErrorNote error={error} onRetry={() => mutate()} />
      ) : !data ? (
        <Loading lines={3} label={tr("Comparando la previa con lo que pasó", "Comparing the preview with what happened")} />
      ) : (
        <>
          <p className="mt-1 mb-4 max-w-[72ch] text-interfaz text-grafito">
            {tr(
              `${data.match} terminó ${data.score}. Esto es lo que pasó frente a lo que se esperaba antes del partido.`,
              `${data.match} ended ${data.score}. This is what happened against what was expected before the match.`,
            )}
          </p>
          {!data.has_preview ? (
            <p className="text-interfaz text-grafito">
              {tr(
                "No hay previa guardada de este partido (se guarda desde el 24-10-2026).",
                "There is no saved preview for this match (saved since 24-10-2026).",
              )}
            </p>
          ) : (
            <>
              <div className="grid gap-x-10 gap-y-5 lg:grid-cols-2">
                {rows.map((r) => (
                  <Phrases key={r.title} title={r.title} items={r.items} />
                ))}
              </div>
              <Avanzadas className="mt-2" of={tr("por qué falló", "why it lost")}>
                <p className="mb-3 text-nota text-grafito">
                  {tr("Cada dato suma de −1 a +1 y 0 es lo esperado.", "Each item adds from −1 to +1 and 0 is as expected.")}
                </p>
                <div className="grid gap-x-10 gap-y-5 lg:grid-cols-2">
                  {rows.map((r) => (
                    <ScoreItems key={r.title} title={r.title} score={r.score} items={r.items} />
                  ))}
                </div>
              </Avanzadas>
            </>
          )}
          <div className="mt-5 max-w-[72ch] text-interfaz">
            <p className="font-bold">{tr("¿Lo avisaba Sorpresas?", "Did Surprises warn about it?")}</p>
            {data.flagged.length === 0 ? (
              <p className="text-grafito">
                {tr(
                  "No: ninguno de los dos equipos estaba en el radar cuando se generó la apuesta.",
                  "No: neither team was on the radar when the bet was generated.",
                )}
              </p>
            ) : (
              data.flagged.map((f) => (
                <p key={f.team}>
                  {f.kind === "racha"
                    ? tr(`Sí: ${f.team} venía mejor de lo esperado.`, `Yes: ${f.team} had been doing better than expected.`)
                    : tr(`Sí: ${f.team} venía peor de lo esperado.`, `Yes: ${f.team} had been doing worse than expected.`)}{" "}
                  {reasonText(f.reason)}
                  {f.figures_played.length > 0 &&
                    tr(` Jugaron sus figuras: ${f.figures_played.join(", ")}.`, ` Its key players played: ${f.figures_played.join(", ")}.`)}
                </p>
              ))
            )}
          </div>
          {data.note && <NotaClaude note={data.note} />}
        </>
      )}
    </section>
  );
}
