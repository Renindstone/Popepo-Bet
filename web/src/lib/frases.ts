// El rendimiento en palabras. Qué se puede afirmar lo decide la API (`services/plain.py`, con sus pruebas); aquí solo se
// redacta, en los dos idiomas. Describe lo que ya pasó: nunca dice que vaya a seguir.

import { int, pct } from "./format";
import { tr } from "./i18n";
import type { Alert, PlayerSummary, RadarTeam, Trend, WeekItem, WeekMatch } from "./types";

type Reason = RadarTeam["reason"];
type Kind = RadarTeam["kind"];

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const count = (n: number, es: [string, string], en: [string, string]) => `${n} ${tr(n === 1 ? es[0] : es[1], n === 1 ? en[0] : en[1])}`;
const matchesCount = (n: number) => count(n, ["partido", "partidos"], ["match", "matches"]);
const pointsCount = (n: number) => count(n, ["punto", "puntos"], ["point", "points"]);
const bySource = (source: "casa" | "modelo" | undefined) =>
  source === "modelo" ? tr("según el modelo", "according to the model") : tr("según la casa", "according to the bookmaker");

/** «Unos 8.5», de medio en medio para que cuadre con el porcentaje; exacto si pareciera que sacó justo lo esperado */
function about(expected: number, points: number): string {
  const half = Math.round(expected * 2) / 2;
  return half === points && expected !== points ? expected.toFixed(1) : tr(`unos ${half}`, `about ${half}`);
}

/** La racha de un equipo en 3 partidos o más: «En buena racha, un 55 % mejor de lo esperado» */
function trendHeadline(t: Trend): string {
  const p = t.pct == null ? null : pct(t.pct / 100);
  switch (t.verdict) {
    case "mejor":
      return p
        ? tr(`En buena racha, un ${p} mejor de lo esperado`, `On a good run, ${p} better than expected`)
        : tr("En buena racha, más del doble de lo esperado", "On a good run, more than double what was expected");
    case "peor":
      return t.points === 0
        ? tr("En mala racha, sin sumar ni un punto", "On a bad run, without a single point")
        : tr(`En mala racha, un ${p} peor de lo esperado`, `On a bad run, ${p} worse than expected`);
    case "algo_mejor":
      return tr("Algo mejor de lo esperado", "Slightly better than expected");
    case "algo_peor":
      return tr("Algo peor de lo esperado", "Slightly worse than expected");
    default:
      return tr("Con los puntos que se esperaban", "With the points that were expected");
  }
}

const agrees = (t: Trend, kind: Kind) => t.verdict.endsWith(kind === "racha" ? "mejor" : "peor");

function reasonHeadline(kind: Kind, type: Reason["type"]): string {
  if (type === "batacazo") return tr("Dio la sorpresa", "Pulled off a surprise");
  if (type === "pinchazo") return tr("Tropezó siendo favorito", "Slipped up as the favourite");
  return kind === "racha" ? tr("Mejor de lo esperado", "Better than expected") : tr("Peor de lo esperado", "Worse than expected");
}

/** Lo primero que se lee de un equipo del radar. Los puntos pueden no decir lo mismo que los goles y los córners */
export function radarHeadline(r: Pick<RadarTeam, "kind" | "reason"> & { trend?: Trend }): string {
  const t = r.trend;
  if (!t || t.verdict === "pocos") return reasonHeadline(r.kind, r.reason.type);
  if (agrees(t, r.kind)) return trendHeadline(t);
  if (r.reason.type !== "suma") {
    return tr(
      `${reasonHeadline(r.kind, r.reason.type)}, pero en puntos no va ${r.kind === "racha" ? "mejor" : "peor"} de lo esperado`,
      `${reasonHeadline(r.kind, r.reason.type)}, but on points it is no ${r.kind === "racha" ? "better" : "worse"} than expected`,
    );
  }
  return r.kind === "racha"
    ? tr("Mejor de lo esperado en goles y córners, no en puntos", "Better than expected in goals and corners, not in points")
    : tr("Peor de lo esperado en goles y córners, no en puntos", "Worse than expected in goals and corners, not in points");
}

/** «Sacó 13 puntos en 5 partidos; se esperaban unos 8.» Con menos de 3 partidos no compara nada */
export function pointsText(t?: Trend): string | null {
  if (!t || t.verdict === "pocos") return null;
  return tr(
    `Sacó ${pointsCount(t.points)} en ${matchesCount(t.n)}; se esperaban ${about(t.expected, t.points)}.`,
    `${capital(pointsCount(t.points))} in ${matchesCount(t.n)}; ${about(t.expected, t.points)} were expected.`,
  );
}

/** «Milan en mala racha», «Genoa dio la sorpresa»: la etiqueta de un aviso. «Racha» solo con 3 partidos o más */
export function alertLabel(a: Pick<Alert, "name" | "kind" | "reason"> & { trend?: Trend }): string {
  const good = a.kind === "racha";
  if (a.trend?.verdict === (good ? "mejor" : "peor")) {
    return good ? tr(`${a.name} en buena racha`, `${a.name} on a good run`) : tr(`${a.name} en mala racha`, `${a.name} on a bad run`);
  }
  if (a.reason.type === "batacazo") return tr(`${a.name} dio la sorpresa`, `${a.name} pulled off a surprise`);
  if (a.reason.type === "pinchazo") return tr(`${a.name} tropezó`, `${a.name} slipped up`);
  return good ? tr(`${a.name} mejor de lo esperado`, `${a.name} better than expected`) : tr(`${a.name} peor de lo esperado`, `${a.name} worse than expected`);
}

/** El partido por el que está en el radar, con la probabilidad que tenía de ganarlo */
export function reasonText(reason: Reason): string {
  const { type, label, date, p_win, source } = reason;
  const when = date ? tr(` el ${date.slice(8, 10)}/${date.slice(5, 7)}`, ` on ${date.slice(8, 10)}/${date.slice(5, 7)}`) : "";
  const chance = p_win == null ? "" : tr(`, con un ${pct(p_win)} de ganar ${bySource(source)}`, `, with a ${pct(p_win)} chance to win ${bySource(source)}`);
  const what =
    type === "batacazo" ? tr("Batacazo", "Big upset") : type === "pinchazo" ? tr("Pinchazo", "Slip-up") : tr("Lo más llamativo", "Most striking");
  return `${what}: ${label}${when}${chance}.`;
}

const MORE: Record<string, [[string, string], [string, string]]> = {
  goals: [["marcó más goles", "marcó menos goles"], ["scored more goals", "scored fewer goals"]],
  corners: [["sacó más córners", "sacó menos córners"], ["took more corners", "took fewer corners"]],
};

/** Un solo partido: «Ganó y marcó más goles de lo esperado», «Dio la sorpresa: ganó con un 19 % según la casa» */
export function matchHeadline(mt: WeekMatch): string {
  const result = mt.items.find((i) => i.item === "result");
  const extras = mt.items.filter((i) => MORE[i.item] && i.level !== 0);
  const list = extras.map((i) => tr(...pair(MORE[i.item], i.level > 0)));
  const than = tr("de lo esperado", "than expected");
  if (!result) return list.length ? capital(`${list.join(tr(" y ", " and "))} ${than}`) : tr("Dentro de lo esperado", "As expected");

  const [gf, ga] = String(result.actual).split("-").map(Number);
  const p = result.p_over == null ? null : pct(result.p_over);
  let head = gf > ga ? tr("Ganó", "Won") : gf < ga ? tr("Perdió", "Lost") : tr("Empató", "Drew");
  if (result.level > 0) {
    head = tr(`Dio la sorpresa: ganó con un ${p} ${bySource(result.source)}`, `Pulled off a surprise: won with a ${p} chance ${bySource(result.source)}`);
  } else if (result.level < 0) {
    head = tr(`Tropezó: perdió con un ${p} de ganar ${bySource(result.source)}`, `Slipped up: lost with a ${p} chance to win ${bySource(result.source)}`);
  } else if (p && Math.abs(result.score) >= 0.5) {
    head += tr(` con un ${p} de ganar ${bySource(result.source)}`, ` with a ${p} chance to win ${bySource(result.source)}`);
  }
  // Los que dieron la sorpresa o tropezaron ya se explican solos
  if (result.level !== 0) return head;
  if (!list.length) {
    // Los córners pueden no haber llegado: solo se nombra lo que se midió
    const seen = mt.items.filter((i) => MORE[i.item]).map((i) => i.label.toLowerCase());
    return seen.length ? tr(`${head}, con ${seen.join(" y ")} cerca de lo esperado`, `${head}, with ${seen.join(" and ")} close to expected`) : head;
  }
  const against = (gf > ga && extras[0].level < 0) || (gf < ga && extras[0].level > 0);
  const joined = list.join(tr(" y ", " and "));
  return `${head}${against ? tr(", pero ", ", but ") : list.length > 1 ? ", " : tr(" y ", " and ")}${joined} ${than}`;
}

function pair([es, en]: [[string, string], [string, string]], more: boolean): [string, string] {
  return more ? [es[0], en[0]] : [es[1], en[1]];
}

/** Un equipo de la semana o del mes: la racha si hay 3 partidos y, si no, el más llamativo de los que jugó */
export function teamHeadline(row: { trend: Trend; score: number; matches?: WeekMatch[] }): string {
  if (row.trend.verdict !== "pocos") {
    return radarHeadline({ kind: row.score >= 0 ? "racha" : "baja", trend: row.trend, reason: { type: "suma" } as Reason });
  }
  const top = [...(row.matches ?? [])].sort((a, b) => Math.abs(b.score) - Math.abs(a.score))[0];
  return top ? matchHeadline(top) : tr("Dentro de lo esperado", "As expected");
}

/** Los puntos con 3 partidos o más; con menos, los marcadores */
export function teamDetail(row: { trend: Trend; matches?: WeekMatch[] }): string | null {
  return pointsText(row.trend) ?? (row.matches?.length ? `${row.matches.map((mt) => mt.label).join("; ")}.` : null);
}

export function playerHeadline(s: PlayerSummary, n: number): string {
  const above = s.level === 2 ? tr("muy por encima de lo esperado", "far above expectations") : tr("por encima de lo esperado", "above expectations");
  if (s.level < 0) return tr("Por debajo de lo esperado", "Below expectations");
  if (s.level === 0) return tr("Cerca de lo esperado", "Close to expectations");
  if (n >= 3) return tr(`En buena racha, ${above}`, `On a good run, ${above}`);
  if (n === 2) return capital(above);
  return s.level === 2 ? tr(`Gran partido, ${above}`, `Great match, ${above}`) : tr(`Buen partido, ${above}`, `Good match, ${above}`);
}

/** «2 goles y 1 asistencia» */
export function factsText(s: PlayerSummary): string {
  const parts = s.facts.map(({ item, actual, expected }) => {
    if (item === "goals") return count(actual, ["gol", "goles"], ["goal", "goals"]);
    if (item === "assists") return count(actual, ["asistencia", "asistencias"], ["assist", "assists"]);
    if (item === "shots") return count(actual, ["remate", "remates"], ["shot", "shots"]);
    if (item === "shots_on_target") return count(actual, ["remate a puerta", "remates a puerta"], ["shot on target", "shots on target"]);
    if (actual === 0) return tr("su equipo no recibió goles", "their team conceded no goals");
    const goals = count(actual, ["gol", "goles"], ["goal", "goals"]);
    return tr(`su equipo recibió ${goals} (se esperaban ${about(expected, actual)})`, `their team conceded ${goals} (${about(expected, actual)} expected)`);
  });
  return parts.join(tr(" y ", " and "));
}

const FEMININE = new Set(["assists"]);

/** «Córners: 12, muchos más de lo esperado» */
export function itemPhrase(i: WeekItem): string {
  if (i.item === "result") {
    const [gf, ga] = String(i.actual).split("-").map(Number);
    if (i.level > 0) return tr(`${i.label}: ${i.actual}, dio la sorpresa`, `${i.label}: ${i.actual}, pulled off a surprise`);
    if (i.level < 0) return tr(`${i.label}: ${i.actual}, tropezó siendo favorito`, `${i.label}: ${i.actual}, slipped up as the favourite`);
    return `${i.label}: ${i.actual}, ${gf > ga ? tr("ganó", "won") : gf < ga ? tr("perdió", "lost") : tr("empató", "drew")}`;
  }
  // En los goles recibidos la puntuación va al revés: positiva es que recibió menos
  const more = i.item === "conceded" ? -i.level : i.level;
  const many = FEMININE.has(i.item) ? "muchas" : "muchos";
  const than =
    more === 0
      ? tr("cerca de lo esperado", "close to expected")
      : more > 0
        ? tr(`${more > 1 ? `${many} ` : ""}más de lo esperado`, `${more > 1 ? "far " : ""}more than expected`)
        : tr(`${more < -1 ? `${many} ` : ""}menos de lo esperado`, `${more < -1 ? "far " : ""}fewer than expected`);
  return `${i.label}: ${i.actual}, ${than}`;
}

/** Hasta unos cientos de apuestas el resultado es sobre todo suerte (docs/modelos.md, sección 6) */
const FEW_BETS = 100;

export function luckText(n: number): string {
  return n < FEW_BETS
    ? n === 1
      ? tr("Con una sola no se puede saber nada.", "One bet alone says nothing.")
      : tr("Son pocas para saber si es acierto o suerte.", "Too few to tell skill from luck.")
    : tr("La suerte todavía pesa mucho en el resultado.", "Luck still weighs heavily on the result.");
}

/** «Va ganando 4.07 unidades en 10 apuestas» */
export function unitsText(profit: number, bets: number): string {
  const u = Math.abs(profit).toFixed(2);
  const n = count(bets, ["apuesta terminada", "apuestas terminadas"], ["finished bet", "finished bets"]);
  if (profit === 0) return tr(`Ni gana ni pierde en ${n}`, `Breaking even over ${n}`);
  return profit > 0 ? tr(`Va ganando ${u} unidades en ${n}`, `Up ${u} units over ${n}`) : tr(`Va perdiendo ${u} unidades en ${n}`, `Down ${u} units over ${n}`);
}

export function moneyText(profit: number, amount: string, bets: number): string {
  const n = `${int(bets)} ${bets === 1 ? tr("apuesta terminada", "finished bet") : tr("apuestas terminadas", "finished bets")}`;
  if (profit === 0) return tr(`Ni ganas ni pierdes en ${n}`, `You are breaking even over ${n}`);
  return profit > 0 ? tr(`Vas ganando ${amount} en ${n}`, `You are up ${amount} over ${n}`) : tr(`Vas perdiendo ${amount} en ${n}`, `You are down ${amount} over ${n}`);
}

/** Tarjetas del árbitro frente a las que se esperaban en sus partidos (null: muy pocos partidos) */
export function refereeText(cardsPct: number | null): string {
  if (cardsPct == null) return tr("Con tan pocos partidos no se puede decir si saca más o menos tarjetas.", "With so few matches there is no telling whether they show more or fewer cards.");
  if (cardsPct === 0) return tr("Saca más o menos las tarjetas normales en sus partidos.", "Shows roughly the usual number of cards in their matches.");
  const p = pct(Math.abs(cardsPct) / 100);
  return cardsPct > 0
    ? tr(`Saca un ${p} más de tarjetas de lo normal en sus partidos.`, `Shows ${p} more cards than usual in their matches.`)
    : tr(`Saca un ${p} menos de tarjetas de lo normal en sus partidos.`, `Shows ${p} fewer cards than usual in their matches.`);
}
