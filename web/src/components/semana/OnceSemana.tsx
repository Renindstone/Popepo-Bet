"use client";

import { Crest } from "@/components/Crest";
import { PitchDisc, PitchFrame, PitchName } from "@/components/Pitch";
import { scoreClass } from "@/components/semana/Ranking";
import { Avanzadas } from "@/components/ui";
import { shortName, signedNum } from "@/lib/format";
import { factsText } from "@/lib/frases";
import { tr } from "@/lib/i18n";
import type { WeekRecap } from "@/lib/types";

// 4-3-3 en vertical, con el portero abajo (posición en % del campo)
const COORDS: Record<string, { left: number; top: number }[]> = {
  GK: [{ left: 50, top: 89 }],
  DF: [
    { left: 14, top: 69 },
    { left: 38, top: 72 },
    { left: 62, top: 72 },
    { left: 86, top: 69 },
  ],
  MF: [
    { left: 25, top: 47 },
    { left: 50, top: 50 },
    { left: 75, top: 47 },
  ],
  FW: [
    { left: 18, top: 23 },
    { left: 50, top: 18 },
    { left: 82, top: 23 },
  ],
};
const LINES = ["GK", "DF", "MF", "FW"];
const lineName = (line: string) =>
  ({
    GK: tr("Portero", "Goalkeeper"),
    DF: tr("Defensas", "Defenders"),
    MF: tr("Mediocampistas", "Midfielders"),
    FW: tr("Delanteros", "Forwards"),
  })[line] ?? line;

/** Once de la semana: los que más superaron lo esperado en cada línea */
export function OnceSemana({ eleven }: { eleven: WeekRecap["eleven"] }) {
  const used: Record<string, number> = {};
  const placed = eleven.slots.map((sl) => {
    const i = used[sl.line] ?? 0;
    used[sl.line] = i + 1;
    return { ...sl, pos: COORDS[sl.line][i] ?? { left: 50, top: 50 } };
  });
  const byLine = LINES.map((line) => ({
    line,
    players: placed.filter((sl) => sl.line === line && sl.player).map((sl) => sl.player!),
  }));
  const label = byLine
    .map((l) => `${lineName(l.line)}: ${l.players.length ? l.players.map((p) => p.name).join(", ") : tr("sin jugador", "no player")}`)
    .join(". ");

  return (
    <div className="grid gap-6 md:grid-cols-[minmax(0,460px)_minmax(0,1fr)]">
      <PitchFrame orientation="vertical" label={tr(`Once de la semana (${eleven.formation}). ${label}`, `Team of the week (${eleven.formation}). ${label}`)}>
        {placed.map((sl, i) => (
          <div
            key={i}
            className="absolute flex w-[5.5rem] -translate-x-1/2 -translate-y-1/2 flex-col items-center"
            style={{ left: `${sl.pos.left}%`, top: `${sl.pos.top}%` }}
          >
            {sl.player ? (
              <>
                <PitchDisc>
                  <Crest id={sl.player.team_id} size={22} />
                </PitchDisc>
                <PitchName>{shortName(sl.player.name)}</PitchName>
              </>
            ) : (
              <>
                <span className="size-9 rounded-full border-2 border-dashed border-white/60" aria-hidden="true" />
                <PitchName>—</PitchName>
              </>
            )}
          </div>
        ))}
      </PitchFrame>
      <div className="space-y-3 text-interfaz">
        {byLine.map((l) => (
          <div key={l.line}>
            <h3 className="text-nota font-semibold text-grafito">{lineName(l.line)}</h3>
            <div>
              {l.players.length === 0 ? (
                <span className="text-nota text-grafito">{tr("Aún nadie con datos suficientes.", "Nobody with enough data yet.")}</span>
              ) : (
                <ul>
                  {l.players.map((p) => (
                    <li key={p.player_id} className="py-0.5">
                      <span className="font-semibold">{p.name}</span> <span className="text-grafito">({p.team})</span>
                      {p.summary.facts.length > 0 && `: ${factsText(p.summary)}`}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ))}
        {placed.some((sl) => sl.player) && (
          <Avanzadas of={tr("once", "team")}>
            <ul className="space-y-0.5 text-nota">
              {byLine.flatMap((l) => l.players).map((p) => (
                <li key={p.player_id} className="flex justify-between gap-4">
                  <span className="text-grafito">{p.name}</span>
                  <span className={`num shrink-0 font-semibold ${scoreClass(p.score)}`}>{signedNum(p.score)}</span>
                </li>
              ))}
            </ul>
          </Avanzadas>
        )}
      </div>
    </div>
  );
}
