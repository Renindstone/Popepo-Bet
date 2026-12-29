"use client";

import type { ReactNode } from "react";
import { Crest } from "@/components/Crest";
import { Avanzadas } from "@/components/ui";
import { tr } from "@/lib/i18n";
import { bookmakerName } from "@/lib/markets";
import { competitionName, signedNum } from "@/lib/format";
import { factsText, playerHeadline, teamDetail, teamHeadline } from "@/lib/frases";
import type { WeekItem, WeekPlayer, WeekTeam } from "@/lib/types";

const POSITIONS: Record<string, [string, string]> = {
  GK: ["Portero", "Goalkeeper"],
  DF: ["Defensa", "Defender"],
  MF: ["Mediocampista", "Midfielder"],
  FW: ["Delantero", "Forward"],
};

/** "MF" → "Mediocampista" ("Midfielder") */
export function positionName(pos: string | null | undefined): string | null {
  return pos && POSITIONS[pos] ? tr(...POSITIONS[pos]) : null;
}

export function scoreClass(n: number): string {
  return n > 0 ? "text-boli" : n < 0 ? "text-rojo" : "text-grafito";
}

/** "Córners 8 · la casa esperaba 4.8 (línea 4.5, Pinnacle)" */
export function itemText(i: WeekItem): string {
  const who = i.source === "casa" ? tr("la casa", "the bookmaker") : tr("el modelo", "the model");
  const expected = i.expected.toFixed(1);
  if (i.item === "result") {
    const book = i.book ? ` (${bookmakerName(i.book)})` : "";
    return tr(`${i.label} ${i.actual} · ${who} esperaba ${expected} puntos${book}`, `${i.label} ${i.actual} · ${who} expected ${expected} points${book}`);
  }
  const extra = [i.line != null ? tr(`línea ${i.line}`, `line ${i.line}`) : null, i.source === "casa" && i.book ? bookmakerName(i.book) : null]
    .filter(Boolean)
    .join(", ");
  const more = extra ? ` (${extra})` : "";
  return tr(`${i.label} ${i.actual} · ${who} esperaba ${expected}${more}`, `${i.label} ${i.actual} · ${who} expected ${expected}${more}`);
}

/** Datos con lo que sumó cada uno, bajo el total de su partido, equipo o jugador */
export function ScoreItems({ title, score, items }: { title: ReactNode; score?: number; items: WeekItem[] }) {
  return (
    <div className="mb-3 last:mb-0">
      <p className="text-nota font-semibold">
        {title}
        {score != null && <span className={`num ml-2 ${scoreClass(score)}`}>{signedNum(score)}</span>}
      </p>
      <ul className="mt-1 space-y-0.5 text-nota">
        {items.map((i) => (
          <li key={i.item} className="flex justify-between gap-4">
            <span className="text-grafito">{itemText(i)}</span>
            <span className={`num shrink-0 font-semibold ${scoreClass(i.score)}`}>{signedNum(i.score)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Los números de un equipo o jugador de la semana: su puntuación y lo que sumó cada partido */
export function WeekNumbers({ row }: { row: WeekTeam | WeekPlayer }) {
  return (
    <Avanzadas of={row.name}>
      <ScoreItems title={tr("Puntuación de sorpresa", "Surprise score")} score={row.score} items={[]} />
      {row.matches?.map((mt) => (
        <ScoreItems
          key={mt.match_id}
          title={mt.minutes != null ? `${mt.label} · ${mt.minutes} min` : mt.label}
          score={mt.score}
          items={mt.items}
        />
      ))}
    </Avanzadas>
  );
}

/** La frase de un equipo o jugador y, debajo, con qué datos se dice */
export function WeekPhrase({ row }: { row: WeekTeam | WeekPlayer }) {
  const player = "player_id" in row ? row : null;
  const facts = player ? factsText(player.summary) : "";
  const labels = row.matches?.map((mt) => mt.label).join("; ");
  const detail = player ? [facts, labels].filter(Boolean).join(". ") : teamDetail(row as WeekTeam);
  return (
    <>
      <p className="font-semibold">{player ? playerHeadline(player.summary, player.n_matches) : teamHeadline(row as WeekTeam)}</p>
      {detail && <p className="text-interfaz text-grafito">{`${detail.charAt(0).toUpperCase()}${detail.slice(1)}${detail.endsWith(".") ? "" : "."}`}</p>}
    </>
  );
}

/** Los 10 primeros, cada uno con su frase y sus números plegados */
export function Ranking({ rows, kind }: { rows: (WeekTeam | WeekPlayer)[]; kind: "equipos" | "jugadores" }) {
  return (
    <ol className="divide-y divide-regla-suave border-y border-regla-suave">
      {rows.map((r, i) => {
        const player = "player_id" in r ? r : null;
        const teamId = player ? player.team_id : (r as WeekTeam).team_id;
        const sub = player
          ? [player.team, positionName(player.position)].filter(Boolean).join(" · ")
          : competitionName((r as WeekTeam).competition);
        return (
          <li key={player ? player.player_id : teamId} className="flex gap-3 pt-3">
            <span className="num w-6 shrink-0 text-right text-nota leading-6 text-grafito">{i + 1}</span>
            <Crest id={teamId} size={24} className="shrink-0" />
            <div className="min-w-0 flex-1">
              <p>
                <span className="semi text-lg leading-tight font-bold">{r.name}</span>{" "}
                <span className="text-nota text-grafito">{sub}</span>
              </p>
              <WeekPhrase row={r} />
              <WeekNumbers row={r} />
            </div>
          </li>
        );
      })}
      {rows.length === 0 && (
        <li className="py-4 text-nota text-grafito">
          {kind === "equipos"
            ? tr(
                "Aún no hay equipos con partidos jugados y su vara de la casa esta semana.",
                "No teams yet with matches played and the bookmaker's yardstick this week.",
              )
            : tr(
                "Aún no hay jugadores: hacen falta partidos jugados con la previa del modelo guardada.",
                "No players yet: it needs matches played with the model's preview saved.",
              )}
        </li>
      )}
    </ol>
  );
}
