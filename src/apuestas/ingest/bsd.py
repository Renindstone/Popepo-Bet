"""Bzzoiro Sports Data (BSD, https://sports.bzzoiro.com): calendario, alineaciones (probables y confirmadas), bajas,
árbitro, estadísticas de equipo y de jugador. Cubre lo que football-data no trae.

API oficial con clave gratuita (`APUESTAS_BSD_KEY`): 7.500 peticiones al día, que se renuevan a las 00:00 UTC. Un partido
próximo cuesta 2 (partido y alineaciones); uno jugado, 3 (estadísticas, jugadores y alineaciones), porque el resultado ya
vino en el calendario. Su licencia permite guardar los datos y usarlos en modelos, no revenderlos ni redistribuirlos.

Rellena las mismas clases que `ingest/fotmob.py`: en ellas, `fotmob_id` es aquí el id de BSD.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from apuestas.config import get_settings
from apuestas.core import names
from apuestas.core.competitions import Competition, fotmob_season
from apuestas.ingest.fotmob import FMDetails, FMMatch, FMPlayer, FMUnavailable
from apuestas.ingest.http import client

log = logging.getLogger(__name__)

BASE = "https://sports.bzzoiro.com/api/v2"
DAY = 86400.0

STATUS = {"finished": "finished", "aet": "finished", "postponed": "postponed", "cancelled": "cancelled", "canceled": "cancelled",
          "unresolved": "cancelled"}  # sin resultado conocido; lo demás (por jugar o en juego) es "scheduled"
POSITION = {"G": "GK", "D": "DF", "M": "MF", "F": "FW"}
KIND = {"injured": "injury", "suspended": "suspension", "doubtful": "doubtful"}

# clave de BSD -> columna de TeamMatchStats
TEAM_STATS = {"expected_goals": "xg", "total_shots": "shots", "shots_on_target": "shots_on_target", "corner_kicks": "corners",
              "fouls": "fouls", "yellow_cards": "yellow_cards", "red_cards": "red_cards", "offsides": "offsides",
              "ball_possession": "possession", "goalkeeper_saves": "saves", "big_chances": "big_chances"}
# clave de BSD -> columna de PlayerMatchStats
PLAYER_STATS = {"minutes_played": "minutes", "goals": "goals", "goal_assist": "assists", "total_shots": "shots",
                "shots_on_target": "shots_on_target", "expected_goals": "xg", "expected_assists": "xa", "key_pass": "key_passes",
                "fouls": "fouls_committed", "was_fouled": "fouls_won", "yellow_card": "yellow_cards", "red_card": "red_cards",
                "total_tackle": "tackles", "saves": "saves", "rating": "rating"}


def _get(path: str, ttl: float | None, **params: Any) -> dict:
    try:
        return client().get_json(BASE + path, params=params or None, ttl=ttl,
                                 headers={"Authorization": f"Token {get_settings().bsd_key}"}) or {}
    except FileNotFoundError:  # 404: BSD no tiene ese dato
        return {}


# --------------------------------------------------------------------------- calendario


def season_year(comp: Competition, start_year: int) -> int | None:
    """Año con el que BSD identifica nuestra temporada: el de inicio, y en los torneos de selecciones el del final."""
    label = fotmob_season(start_year, comp)
    if label is None:
        return None
    return int(label[-4:] if comp.national and comp.tier == "light" else label[:4])


def _referee(referee_id: int | None) -> tuple[str | None, str | None]:
    if not referee_id:
        return None, None
    ref = _get(f"/referees/{referee_id}/", None)
    return ref.get("name") or None, ref.get("country") or None


def parse_match(e: dict) -> FMMatch:
    status = STATUS.get(e["status"], "scheduled")
    if status == "finished" and (e["home_score"] is None or e["away_score"] is None):
        status = "scheduled"  # terminado sin marcador todavía: se espera
    done = status == "finished"
    referee, country = _referee(e.get("referee_id"))
    return FMMatch(
        fotmob_id=e["id"], kickoff_utc=datetime.fromisoformat(e["event_date"]).astimezone(UTC),
        home_id=e["home_team_id"], home_name=e["home_team"], away_id=e["away_team_id"], away_name=e["away_team"],
        round=(e.get("round_name") or str(e.get("round_number") or ""))[:40] or None, status=status,
        home_goals=e["home_score"] if done else None, away_goals=e["away_score"] if done else None,
        home_goals_ht=e.get("home_score_ht") if done else None, away_goals_ht=e.get("away_score_ht") if done else None,
        referee=referee, referee_country=country,
    )


def league_matches(comp: Competition, start_year: int, ttl: float | None = 3600) -> list[FMMatch]:
    year = season_year(comp, start_year)
    seasons = _get(f"/leagues/{comp.bsd_id}/seasons/", DAY).get("seasons", [])
    out: list[FMMatch] = []
    for season in (x for x in seasons if x["year"] == year):
        offset = 0
        while True:
            page = _get("/events/", ttl, league_id=comp.bsd_id, season_id=season["id"], limit=200, offset=offset)
            for e in page.get("results", []):
                # Los sustituidos por otro y las eliminatorias sin equipos aún no son partidos
                if e.get("replaced_by") or not (e.get("home_team_id") and e.get("away_team_id")):
                    continue
                fm = parse_match(e)
                if comp.national:
                    fm.home_name, fm.away_name = names.national(fm.home_name), names.national(fm.away_name)
                out.append(fm)
            if not page.get("next"):
                break
            offset += 200
    return out


# --------------------------------------------------------------------------- detalle del partido


def _places(positions: list[str | None], formation: str | None) -> list[tuple[float, float]]:
    """Sitio en el campo (0-1: a lo ancho y desde la portería propia) de cada titular, por su línea en la formación.
    BSD no da las posiciones: el orden dentro de cada línea es aproximado."""
    lines = [int(n) for n in (formation or "").split("-") if n.isdigit()]
    if sum(lines) != len(positions) - 1:
        lines = [n for p in ("DF", "MF", "FW") if (n := positions.count(p))]
    if sum(lines) != len(positions) - 1:
        lines = [max(len(positions) - 1, 0)]
    out = [(0.5, 0.06)]
    for i, n in enumerate(lines, 1):
        out += [(1 - (k + 0.5) / n, 0.06 + 0.84 * i / len(lines)) for k in range(n)]
    return out


def match_details(match_id: int, known: FMMatch | None = None, ttl: float | None = 900, stats_only: bool = False) -> FMDetails:
    """`known`: el partido ya jugado, como lo dio el calendario. `stats_only`: sin alineaciones, bajas ni jugadores."""
    event = {} if known else _get(f"/events/{match_id}/", 0)
    fm = known or parse_match(event)
    done = fm.status == "finished"
    det = FMDetails(
        fotmob_id=match_id, finished=done, cancelled=fm.status == "cancelled", kickoff_utc=fm.kickoff_utc,
        home_id=fm.home_id, away_id=fm.away_id, home_goals=fm.home_goals, away_goals=fm.away_goals,
        home_goals_ht=fm.home_goals_ht, away_goals_ht=fm.away_goals_ht, referee=fm.referee,
        referee_country=fm.referee_country, lineup_type=None,
    )
    sides = {"home": fm.home_id, "away": fm.away_id}

    if done:
        stats = _get(f"/events/{match_id}/stats/", ttl).get("stats") or {}
        det.team_stats = {tid: {col: float(v) for key, col in TEAM_STATS.items() if (v := (stats.get(side) or {}).get(key)) is not None}
                          for side, tid in sides.items()}
    if stats_only:
        return det

    data = _get(f"/events/{match_id}/lineups/", ttl)
    if done and data.get("lineup_status") == "predicted":  # la caché guardó la de antes del partido
        data = _get(f"/events/{match_id}/lineups/", 0)
    rows = _get(f"/events/{match_id}/player-stats/", ttl).get("player_stats") or [] if done else []
    rows = [r for r in rows if r["player_id"] is not None]
    values = {r["player_id"]: r.get("market_value_eur") for r in rows}
    people: dict[int, str] = {}
    for side, tid in sides.items():
        team = (data.get("lineups") or {}).get(side) or {}
        if not team:
            continue
        det.lineup_type = data["lineup_status"]
        det.team_info[tid] = {"formation": team.get("formation"), "coach": (event.get(f"{side}_coach") or {}).get("name")}
        starters = team.get("players") or []
        positions = [POSITION.get(p.get("position")) for p in starters]
        places = _places(positions, team.get("formation"))
        for i, p in enumerate([*starters, *(team.get("substitutes") or [])]):
            if p["id"] is None:  # algunos suplentes vienen sin identificar: no se sabe quiénes son
                continue
            people[p["id"]] = p["name"].strip()
            x, y = places[i] if i < len(starters) else (None, None)
            det.players.append(FMPlayer(
                fotmob_id=p["id"], name=p["name"].strip(), team_fotmob_id=tid, position=POSITION.get(p.get("position")),
                is_starter=i < len(starters), market_value=values.get(p["id"]), season_rating=None, shirt=p.get("jersey_number"),
                x=x, y=y))
    for side, tid in sides.items():
        for p in (data.get("unavailable_players") or {}).get(side) or []:
            if p["id"] is None:
                continue
            det.unavailable.append(FMUnavailable(
                fotmob_id=p["id"], name=p["name"].strip(), team_fotmob_id=tid, kind=KIND.get(p.get("status"), "other"),
                reason=(p.get("reason") or "").replace("_", " ")[:160] or None, expected_return=None, market_value=None,
                season_rating=None))
    for r in rows:
        det.player_stats[r["player_id"]] = {
            "team_fotmob_id": r["team_id"], "name": people.get(r["player_id"], ""),
            **{col: float(v) for key, col in PLAYER_STATS.items() if (v := r.get(key)) is not None}}
    return det
