"use client";

import { useState } from "react";
import { Crest } from "@/components/Crest";
import { NotaClaude } from "@/components/NotaClaude";
import { ScoreItems, scoreClass } from "@/components/semana/Ranking";
import { Avanzadas, Empty, ErrorNote, Loading, Section, Tag } from "@/components/ui";
import { type ApiError, post, useApi } from "@/lib/api";
import { signedNum } from "@/lib/format";
import { alertLabel, factsText, playerHeadline, pointsText, radarHeadline, reasonText } from "@/lib/frases";
import { tr } from "@/lib/i18n";
import { useMe } from "@/lib/me";
import type { AiNote, Alert, NextMatch, RadarPlayer, RadarReport, RadarTeam } from "@/lib/types";

/** «Milan en mala racha» / «Genoa dio la sorpresa»: siempre con palabra, nunca solo color */
export function AlertTag({ alert }: { alert: Pick<Alert, "name" | "kind" | "reason" | "trend"> }) {
  return <Tag tone={alert.kind === "racha" ? "boli" : "rojo"}>{alertLabel(alert)}</Tag>;
}

/** Los números de un equipo del radar: su puntuación, la de cada partido y la de sus figuras */
export function RadarNumbers({ row }: { row: Pick<RadarTeam, "name" | "score" | "matches" | "figures"> }) {
  const line = "flex justify-between gap-4";
  return (
    <Avanzadas of={row.name}>
      <ul className="space-y-0.5 text-nota">
        <li className={`${line} font-semibold`}>
          <span>{tr("Puntuación de sorpresa, 4 semanas", "Surprise score, 4 weeks")}</span>
          <span className={`num shrink-0 ${scoreClass(row.score)}`}>{signedNum(row.score)}</span>
        </li>
        {row.matches?.map((mt) => (
          <li key={mt.match_id} className={line}>
            <span className="text-grafito">{mt.label}</span>
            <span className={`num shrink-0 ${scoreClass(mt.score)}`}>{signedNum(mt.score)}</span>
          </li>
        ))}
        {row.figures.map((f) => (
          <li key={f.player_id} className={line}>
            <span className="text-grafito">{tr(`${f.name}, su mejor partido`, `${f.name}, best match`)}</span>
            <span className={`num shrink-0 ${scoreClass(f.score)}`}>{signedNum(f.score)}</span>
          </li>
        ))}
      </ul>
    </Avanzadas>
  );
}

function nextText(matches: NextMatch[]): string {
  if (!matches.length) return tr("Sin partido en las próximas dos semanas.", "No match in the next two weeks.");
  const list = matches.map((m) => `${m.label}, ${m.kickoff_local}`);
  return tr(`Próximo: ${list.join("; después, ")}.`, `Next: ${list.join("; then, ")}.`);
}

function Investigar({ kind, id, note, onDone }: { kind: "team" | "player"; id: number; note?: AiNote | null; onDone: () => void }) {
  const { me } = useMe();
  const [state, setState] = useState<{ busy: boolean; error?: ApiError }>({ busy: false });
  const shown = note && (
    <div className="basis-full">
      <NotaClaude note={note} />
    </div>
  );
  if (!me?.can_investigate || (note && note.status !== "error")) return shown ?? null;
  async function go() {
    setState({ busy: true });
    try {
      await post("/radar/investigate", { kind, id });
      onDone();
      setState({ busy: false });
    } catch (e) {
      setState({ busy: false, error: e as ApiError });
    }
  }
  return (
    <>
      {shown}
      <button
        type="button"
        onClick={go}
        disabled={state.busy}
        className="inline-flex min-h-10 items-center self-start text-nota font-bold text-boli underline underline-offset-4 disabled:opacity-50"
      >
        {state.busy
          ? tr("Pidiéndoselo a Claude…", "Asking Claude…")
          : note
            ? tr("Volver a intentarlo", "Try again")
            : tr("Investigar con Claude", "Look into it with Claude")}
      </button>
      {state.error && <ErrorNote error={state.error} />}
    </>
  );
}

// En el celular cada lista enseña las 3 primeras: el radar entero medía unos 4.000 px
const MOBILE_ROWS = 3;

function cutClass(i: number, all: boolean): string {
  return !all && i >= MOBILE_ROWS ? "hidden lg:block" : "";
}

function ShowAll({ total, all, onToggle }: { total: number; all: boolean; onToggle: () => void }) {
  if (total <= MOBILE_ROWS) return null;
  return (
    <button
      type="button"
      onClick={onToggle}
      className="mt-1 inline-flex min-h-10 items-center text-interfaz font-bold text-boli underline underline-offset-4 lg:hidden"
    >
      {all ? tr("Mostrar menos", "Show fewer") : tr(`Mostrar los ${total}`, `Show all ${total}`)}
    </button>
  );
}

function TeamRow({ row, onDone, className = "" }: { row: RadarTeam; onDone: () => void; className?: string }) {
  const points = pointsText(row.trend);
  return (
    <li className={`py-3 ${className}`}>
      <p className="semi text-lg leading-tight font-bold">
        <Crest id={row.team_id} size={20} className="mr-1.5 -mt-0.5" />
        {row.name}
      </p>
      <p className={`mt-0.5 font-semibold ${row.kind === "baja" ? "text-rojo" : ""}`}>{radarHeadline(row)}</p>
      {points && <p className="text-interfaz">{points}</p>}
      <p className="mt-0.5 text-nota text-grafito">{reasonText(row.reason)}</p>
      {row.figures.length > 0 && (
        <p className="text-nota text-grafito">
          {tr("Figuras:", "Key players:")} {row.figures.map((f) => f.name).join(", ")}.
        </p>
      )}
      <p className="text-nota text-grafito">{nextText(row.next_matches)}</p>
      <div className="flex flex-wrap gap-x-6">
        <RadarNumbers row={row} />
        <Investigar kind="team" id={row.team_id} note={row.note} onDone={onDone} />
      </div>
    </li>
  );
}

function PlayerRow({ row, onDone, className = "" }: { row: RadarPlayer; onDone: () => void; className?: string }) {
  const facts = factsText(row.summary);
  return (
    <li className={`py-3 ${className}`}>
      <p className="semi text-lg leading-tight font-bold">
        <Crest id={row.team_id} size={20} className="mr-1.5 -mt-0.5" />
        {row.name} <span className="text-nota font-normal text-grafito">{row.team}</span>
      </p>
      <p className="mt-0.5 font-semibold">{playerHeadline(row.summary, row.n_matches)}</p>
      {facts && <p className="text-interfaz">{`${facts.charAt(0).toUpperCase()}${facts.slice(1)}.`}</p>}
      <p className="mt-0.5 text-nota text-grafito">
        {row.n_matches === 1
          ? `${row.best.label}.`
          : tr(`En ${row.n_matches} partidos; el mejor, ${row.best.label}.`, `In ${row.n_matches} matches; the best, ${row.best.label}.`)}
      </p>
      <p className="text-nota text-grafito">{nextText(row.next_matches)}</p>
      <div className="flex flex-wrap gap-x-6">
        <Avanzadas of={row.name}>
          <ScoreItems
            title={tr(`Puntuación de sorpresa, ${row.minutes} min`, `Surprise score, ${row.minutes} min`)}
            score={row.score}
            items={row.n_matches === 1 ? row.best.items : []}
          />
          {row.n_matches > 1 && <ScoreItems title={row.best.label} items={row.best.items} />}
        </Avanzadas>
        <Investigar kind="player" id={row.player_id} note={row.note} onDone={onDone} />
      </div>
    </li>
  );
}

function hasPending(r?: RadarReport): boolean {
  return !!r && [...r.racha, ...r.baja, ...r.jugadores].some((x) => x.note?.status === "pendiente" || x.note?.status === "trabajando");
}

/** «En el radar»: los que más se salieron de lo esperado en las últimas 4 semanas, para seguirlos */
export function Radar() {
  const { data, error, mutate } = useApi<RadarReport>("/radar", {
    refreshInterval: (latest) => (hasPending(latest) ? 15000 : 0),
  });
  const refresh = () => void mutate();
  const [all, setAll] = useState<Record<string, boolean>>({});
  const toggle = (key: string) => setAll({ ...all, [key]: !all[key] });
  const list = (key: string, title: string, rows: RadarTeam[], empty: string) => (
    <div>
      <h3 className="cond border-b border-tinta pb-1 text-destacado leading-none font-black uppercase">{title}</h3>
      {rows.length === 0 ? (
        <Empty>{empty}</Empty>
      ) : (
        <>
          <ul className="divide-y divide-regla-suave">
            {rows.map((r, i) => (
              <TeamRow key={r.team_id} row={r} onDone={refresh} className={cutClass(i, !!all[key])} />
            ))}
          </ul>
          <ShowAll total={rows.length} all={!!all[key]} onToggle={() => toggle(key)} />
        </>
      )}
    </div>
  );
  return (
    <Section
      title={tr("En el radar", "On the radar")}
      intro={tr(
        "Los equipos y jugadores que más se salieron de lo esperado en las últimas 4 semanas. Comparamos los puntos que sacaron con los que esperaba la casa. Es un aviso, no una señal: quien da la sorpresa no la repite más de lo que espera la casa.",
        "The teams and players who strayed furthest from expectations over the last 4 weeks. We compare the points they took with the ones the bookmaker expected. It is a warning, not a signal: whoever pulls off a surprise does not repeat it more than the bookmaker expects.",
      )}
    >
      {error ? (
        <ErrorNote error={error} onRetry={refresh} />
      ) : !data ? (
        <Loading lines={4} label={tr("Calculando el radar", "Working out the radar")} />
      ) : (
        <div className="space-y-8">
          <div className="grid gap-x-10 gap-y-8 lg:grid-cols-2">
            {list("racha", tr("Mejor de lo esperado", "Better than expected"), data.racha, tr("Ningún equipo destaca en las últimas 4 semanas.", "No team stands out in the last 4 weeks."))}
            {list("baja", tr("Peor de lo esperado", "Worse than expected"), data.baja, tr("Ningún equipo decepciona en las últimas 4 semanas.", "No team disappoints in the last 4 weeks."))}
          </div>
          <div>
            <h3 className="cond border-b border-tinta pb-1 text-destacado leading-none font-black uppercase">
              {tr("Jugadores destacados", "Standout players")}
            </h3>
            {data.jugadores.length === 0 ? (
              <Empty>
                {tr(
                  "Aún no hay jugadores destacados: hacen falta partidos con la previa del modelo guardada.",
                  "No standout players yet: it needs matches with the model's preview saved.",
                )}
              </Empty>
            ) : (
              <>
                <ul className="grid gap-x-10 divide-y divide-regla-suave lg:grid-cols-2 lg:divide-y-0">
                  {data.jugadores.map((p, i) => (
                    <PlayerRow key={p.player_id} row={p} onDone={refresh} className={cutClass(i, !!all.jugadores)} />
                  ))}
                </ul>
                <ShowAll total={data.jugadores.length} all={!!all.jugadores} onToggle={() => toggle("jugadores")} />
              </>
            )}
          </div>
        </div>
      )}
    </Section>
  );
}
