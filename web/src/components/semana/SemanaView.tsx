"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Crest } from "@/components/Crest";
import { positionName, Ranking, WeekNumbers, WeekPhrase } from "@/components/semana/Ranking";
import { OnceSemana } from "@/components/semana/OnceSemana";
import { Radar } from "@/components/semana/Radar";
import { Tabs, useHashTab } from "@/components/Tabs";
import { Avanzadas, Empty, ErrorNote, Loading, PageTitle, Section } from "@/components/ui";
import { useApi } from "@/lib/api";
import { competitionName, monthAvailableFrom, rangeLabel, shiftDay, shortDate, weekStart } from "@/lib/format";
import { useToday } from "@/lib/hooks";
import { tr } from "@/lib/i18n";
import type { PeriodRecap, WeekPlayer, WeekRecap, WeekTeam } from "@/lib/types";

const navLink =
  "inline-flex h-10 items-center border border-tinta bg-hoja px-3 text-interfaz font-bold transition-colors hover:bg-tinta hover:text-papel";
const pickerOn = "inline-flex h-10 items-center border border-tinta bg-tinta px-4 text-interfaz font-bold text-papel";
const pickerOff =
  "inline-flex h-10 items-center border border-tinta bg-hoja px-4 text-interfaz font-bold transition-colors hover:bg-tinta hover:text-papel";

/** Sorpresas: quién superó lo que esperaban la casa (equipos) y el modelo (jugadores), por semana o por mes */
export function SemanaView() {
  const params = useSearchParams();
  const today = useToday();
  const month = params.get("periodo") === "mes";
  const current = today ? weekStart(today) : "";
  const asked = params.get("semana");
  const monday = asked ? weekStart(asked) : current;
  const path = month ? (asked ? `/week?period=mes&day=${monday}` : "/week?period=mes") : monday ? `/week?day=${monday}` : null;
  const { data, error, mutate } = useApi<PeriodRecap>(path);
  // El mes se identifica por su última semana; sin ?semana= es la última completa
  const last = data ? weekStart(data.week_end) : monday;
  const lastFull = current ? shiftDay(current, -7) : "";
  const step = month ? 28 : 7;
  const recap = data?.available ? data : null;
  const tabs = [
    { id: "once", label: month ? tr("Once del mes", "Team of the month") : tr("Once de la semana", "Team of the week") },
    { id: "equipos", label: tr("Equipos", "Teams"), count: recap?.teams.length },
    { id: "jugadores", label: tr("Jugadores", "Players"), count: recap?.players.length },
  ];
  const [tab, setTab] = useHashTab(tabs);
  const keep = tab !== tabs[0].id ? `#${tab}` : "";
  const href = (week: string | null) =>
    `/sorpresas?${[month ? "periodo=mes" : null, week ? `semana=${week}` : null].filter(Boolean).join("&")}${keep}`;
  const newest = month ? lastFull : current;

  const nav = last && (
    <>
      <Link href={href(shiftDay(last, -step))} className={navLink}>
        {month ? tr("Mes anterior", "Previous month") : tr("Semana anterior", "Previous week")}
      </Link>
      {last < newest && (
        <Link href={href(shiftDay(last, step))} className={navLink}>
          {month ? tr("Mes siguiente", "Next month") : tr("Semana siguiente", "Next week")}
        </Link>
      )}
      {last !== newest && (
        <Link href={href(null)} className="inline-flex h-10 items-center px-2 text-interfaz font-bold text-boli underline underline-offset-4">
          {month ? tr("Volver al último mes", "Back to the latest month") : tr("Volver a esta semana", "Back to this week")}
        </Link>
      )}
    </>
  );
  const label = data ? rangeLabel(data.week_start, data.week_end) : "";
  const monthFrom = monthAvailableFrom(recap?.history_since);
  const monthLocked = !month && !!today && (!monthFrom || today < monthFrom);

  return (
    <>
      <PageTitle
        title={tr("Sorpresas", "Surprises")}
        sub={
          label
            ? `${label.charAt(0).toUpperCase()}${label.slice(1)}${recap?.status === "en_curso" ? tr(", en curso", ", in progress") : ""}.`
            : null
        }
        actions={nav}
      />
      <div role="group" aria-label={tr("Periodo", "Period")} className="-mt-2 mb-6 flex flex-wrap items-center gap-2">
        {month ? (
          <Link href="/sorpresas" className={pickerOff}>
            {tr("Semana", "Week")}
          </Link>
        ) : (
          <span aria-current="page" className={pickerOn}>
            {tr("Semana", "Week")}
          </span>
        )}
        {month ? (
          <span aria-current="page" className={pickerOn}>
            {tr("Mes", "Month")}
          </span>
        ) : monthLocked ? (
          <span className="inline-flex h-10 items-center border border-regla px-4 text-interfaz font-bold text-grafito">
            {monthFrom
              ? tr(`Mes · desde el ${shortDate(monthFrom)}`, `Month · from ${shortDate(monthFrom)}`)
              : tr("Mes · cuando haya 4 semanas", "Month · once there are 4 weeks")}
          </span>
        ) : (
          <Link href="/sorpresas?periodo=mes" className={pickerOff}>
            {tr("Mes", "Month")}
          </Link>
        )}
        <span className="text-nota text-grafito">
          {tr("El mes son las 4 semanas completas que terminan en la elegida.", "The month is the 4 full weeks ending with the chosen one.")}
        </span>
      </div>
      {error ? (
        <div className="pb-10">
          <ErrorNote error={error} onRetry={() => mutate()} />
        </div>
      ) : !data ? (
        <div className="pb-10">
          <Loading lines={6} label={tr("Calculando las sorpresas", "Working out the surprises")} />
        </div>
      ) : !data.available ? (
        <>
          <p className="mb-8 max-w-[72ch] border-t-[3px] border-tarjeta bg-tarjeta-suave px-3 py-2 text-interfaz">
            {data.available_from
              ? tr(
                  `El mes llega el ${shortDate(data.available_from)}: hacen falta 4 semanas completas con la previa del modelo guardada.`,
                  `The month arrives on ${shortDate(data.available_from)}: it needs 4 full weeks with the model's preview saved.`,
                )
              : tr(
                  "El mes llegará cuando haya 4 semanas completas con la previa del modelo guardada.",
                  "The month will arrive once there are 4 full weeks with the model's preview saved.",
                )}
          </p>
          <Radar />
        </>
      ) : (
        <RecapBody data={data} month={month} tabs={tabs} tab={tab} setTab={setTab} />
      )}
    </>
  );
}

function RecapBody({
  data,
  month,
  tabs,
  tab,
  setTab,
}: {
  data: WeekRecap;
  month: boolean;
  tabs: { id: string; label: string; count?: number }[];
  tab: string;
  setTab: (id: string) => void;
}) {
  return (
        <>
          <p className="mb-3 max-w-[72ch] border-t-[3px] border-tarjeta bg-tarjeta-suave px-3 py-2 text-interfaz">{data.note}</p>
          <Coverage data={data} />
          {data.coverage.played === 0 ? (
            <>
              <div className="pb-8">
                <Empty>
                  {month
                    ? tr("En este mes aún no se jugó ningún partido de las once competiciones.", "No match from the eleven competitions has been played this month yet.")
                    : tr("Esta semana aún no se jugó ningún partido de las once competiciones.", "No match from the eleven competitions has been played this week yet.")}
                </Empty>
              </div>
              {/* El radar mira los últimos 28 días: no depende de que la semana elegida tenga partidos */}
              <Radar />
            </>
          ) : (
            <>
              <div className="grid gap-x-10 gap-y-8 pb-8 lg:grid-cols-2">
                <Destacado kind="equipo" month={month} row={data.team_of_week} />
                <Destacado kind="jugador" month={month} row={data.player_of_week} />
              </div>
              <Radar />
              <Tabs
                tabs={tabs}
                current={tab}
                onSelect={setTab}
                label={month ? tr("Resumen del mes", "Month summary") : tr("Resumen de la semana", "Week summary")}
              >
                {tab === "once" && (
                  <Section
                    title={tabs[0].label}
                    intro={tr(
                      "Los que más superaron lo esperado en cada puesto. A porteros y defensas les cuenta también que su equipo reciba pocos goles.",
                      "Those who beat expectations the most in each position. For goalkeepers and defenders it also counts when their team concedes few goals.",
                    )}
                  >
                    <OnceSemana eleven={data.eleven} />
                  </Section>
                )}
                {tab === "equipos" && (
                  <Section
                    title={tr("Equipos", "Teams")}
                    intro={tr(
                      "Los que más superaron lo que esperaba la casa, contando resultado, goles y córners.",
                      "Those who beat the bookmaker's expectations the most, counting result, goals and corners.",
                    )}
                  >
                    <Ranking rows={data.teams} kind="equipos" />
                  </Section>
                )}
                {tab === "jugadores" && (
                  <Section
                    title={tr("Jugadores", "Players")}
                    intro={tr(
                      "Los que más superaron lo que esperaba el modelo, contando remates, remates a puerta, goles y asistencias.",
                      "Those who beat the model's expectations the most, counting shots, shots on target, goals and assists.",
                    )}
                  >
                    <Ranking rows={data.players} kind="jugadores" />
                  </Section>
                )}
              </Tabs>
              <HowMeasured data={data} month={month} />
            </>
          )}
        </>
  );
}

/** Lo técnico, plegado al final: con qué se compara, cómo sale el porcentaje y cuántos partidos hay detrás */
function HowMeasured({ data, month }: { data: WeekRecap; month: boolean }) {
  const c = data.coverage;
  const since = data.history_since ? shortDate(data.history_since) : null;
  const notes = [
    tr(
      "Porcentaje de un equipo: los puntos que sacó frente a los que esperaba la casa antes de cada partido (si no hay cuota, el modelo). Solo sale con 3 partidos o más y si la diferencia es de 2 puntos o más.",
      "A team's percentage: the points it took against the ones the bookmaker expected before each match (the model, if there are no odds). It only shows with 3 matches or more and a gap of 2 points or more.",
    ),
    tr(
      "Puntuación de sorpresa: cada dato suma de −1 a +1; 0 es lo esperado y cuanto más raro fue por arriba, más cerca de +1. Ordena estas listas.",
      "Surprise score: each item adds from −1 to +1; 0 is as expected and the more unusual on the upside, the closer to +1. It sorts these lists.",
    ) + " " + (month ? tr("El mes es la suma de sus partidos.", "The month is the sum of its matches.") : tr("La semana es la suma de sus partidos.", "The week is the sum of its matches.")),
    tr(
      "Equipos: el 1X2 sin margen y la línea principal de goles y córners antes del partido. Jugadores: la previa del modelo, ajustada a los minutos que jugó (desde 30).",
      "Teams: the margin-free 1X2 and the main goals and corners lines before kick-off. Players: the model's preview, adjusted to the minutes played (from 30).",
    ),
    tr(
      `Equipos medidos en ${c.team_matches} partidos; jugadores, en los ${c.with_prediction} con la previa del modelo guardada${since ? ` (se guarda desde el ${since})` : ""}.`,
      `Teams measured in ${c.team_matches} matches; players, in the ${c.with_prediction} with the model's preview saved${since ? ` (saved since ${since})` : ""}.`,
    ),
  ];
  return (
    <Avanzadas label={tr("Cómo se mide", "How it is measured")} className="pb-7">
      <ul className="max-w-[72ch] space-y-1.5 text-nota text-grafito">
        {notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </Avanzadas>
  );
}

function Coverage({ data }: { data: WeekRecap }) {
  const c = data.coverage;
  return (
    <p className="mb-6 text-nota text-grafito">
      {tr(
        `${c.played} ${c.played === 1 ? "partido jugado" : "partidos jugados"}${c.scheduled ? ` y ${c.scheduled} por jugarse` : ""}.`,
        `${c.played} ${c.played === 1 ? "match played" : "matches played"}${c.scheduled ? ` and ${c.scheduled} still to play` : ""}.`,
      )}
    </p>
  );
}

function Destacado({ kind, month, row }: { kind: "equipo" | "jugador"; month: boolean; row: WeekTeam | WeekPlayer | null }) {
  const title =
    kind === "equipo"
      ? month
        ? tr("Equipo del mes", "Team of the month")
        : tr("Equipo de la semana", "Team of the week")
      : month
        ? tr("Jugador del mes", "Player of the month")
        : tr("Jugador de la semana", "Player of the week");
  const player = row && "player_id" in row ? row : null;
  return (
    <section aria-label={title} className="border-t-[3px] border-tinta pt-3">
      <h2 className="cond text-lateral leading-none font-black uppercase">{title}</h2>
      {!row ? (
        <p className="mt-2 text-nota text-grafito">
          {kind === "equipo"
            ? tr("Aún no hay equipos con partidos jugados y su vara de la casa.", "No teams yet with matches played and the bookmaker's yardstick.")
            : tr(
                "Aún no hay jugadores: hacen falta partidos jugados con la previa del modelo guardada.",
                "No players yet: it needs matches played with the model's preview saved.",
              )}
        </p>
      ) : (
        <>
          <div className="mt-3 flex items-center gap-3">
            <Crest id={player ? player.team_id : (row as WeekTeam).team_id} size={40} />
            <div className="min-w-0">
              <p className="semi truncate text-xl font-bold">{row.name}</p>
              <p className="truncate text-nota text-grafito">
                {player
                  ? [player.team, positionName(player.position)].filter(Boolean).join(" · ")
                  : competitionName((row as WeekTeam).competition)}
              </p>
            </div>
          </div>
          <div className="mt-3 text-base">
            <WeekPhrase row={row} />
          </div>
          <WeekNumbers row={row} />
        </>
      )}
    </section>
  );
}
