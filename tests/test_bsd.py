"""Bzzoiro Sports Data (BSD, 16-12-2026): calendario, alineaciones, bajas, jugadores y estadísticas sobre la base de
football-data, que sigue sola si BSD falla."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from apuestas.core import names
from apuestas.core.competitions import COMPETITIONS, season_start_year
from apuestas.db import models as m
from apuestas.ingest import bsd, pipeline, store
from apuestas.ingest.http import SourceBlocked
from apuestas.services import queries

NOW = datetime.now(UTC).replace(microsecond=0)
SOON = NOW + timedelta(days=2)
PAST = NOW - timedelta(days=3)
YEAR = season_start_year(NOW.date())


def _event(eid=1, kickoff=SOON, status="notstarted", home=(10, "Manchester United"), away=(20, "Chelsea"), **kw) -> dict:
    return {"id": eid, "event_date": kickoff.isoformat(), "status": status, "replaced_by": None, "round_number": 16,
            "home_team_id": home[0], "home_team": home[1], "away_team_id": away[0], "away_team": away[1],
            "home_score": None, "away_score": None, "home_score_ht": None, "away_score_ht": None, "referee_id": None,
            "home_coach": {"name": "Ana Local"}, "away_coach": None} | kw


def _side(team_id: int, first: int) -> dict:
    pos = "GDDDDMMMMFF"
    return {"team_id": team_id, "formation": "4-4-2",
            "players": [{"id": first + i, "name": f"Jugador {first + i}", "position": p, "jersey_number": i + 1}
                        for i, p in enumerate(pos)],
            "substitutes": [{"id": first + 11, "name": f"Jugador {first + 11}", "position": "M", "jersey_number": 12}]}


def _lineups(status="predicted") -> dict:
    return {"lineup_status": status, "lineups": {"home": _side(10, 100), "away": _side(20, 200)},
            "unavailable_players": {"home": [{"id": 150, "name": "Lesionado", "status": "injured", "reason": "Knee Injury"}],
                                    "away": [{"id": 250, "name": "Sancionado", "status": "suspended",
                                              "reason": "yellow_card_accumulation_suspension"}]}}


def _stats() -> dict:
    side = {"total_shots": 11, "shots_on_target": 5, "corner_kicks": 5, "fouls": 14, "yellow_cards": 4, "red_cards": 0,
            "offsides": 2, "ball_possession": 21, "goalkeeper_saves": 5, "big_chances": 1, "expected_goals": 1.37}
    return {"stats": {"home": side, "away": side | {"total_shots": 21}}}


def _player_stats() -> dict:
    row = {"minutes_played": 90, "goals": 1, "goal_assist": 0, "total_shots": 3, "shots_on_target": 2, "expected_goals": 0.4,
           "expected_assists": 0.1, "key_pass": 1, "fouls": 2, "was_fouled": 1, "yellow_card": 1, "red_card": 0,
           "total_tackle": 2, "saves": 0, "rating": 7.2, "market_value_eur": 16_000_000}
    return {"player_stats": [row | {"player_id": 110, "team_id": 10},
                             row | {"player_id": 211, "team_id": 20, "minutes_played": 0, "rating": None}]}


@pytest.fixture
def api(monkeypatch):
    """Respuestas de BSD por ruta; lo que no está se contesta vacío. Guarda lo pedido en `api.asked`."""
    class Api(dict):
        asked: list[str] = []

    out = Api({"/leagues/1/seasons/": {"seasons": [{"id": 7, "year": YEAR}]}})
    out.asked = []

    def fake(path, ttl, **params):
        out.asked.append(path)
        value = out.get(path, {})
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(bsd, "_get", fake)
    monkeypatch.setattr(pipeline.get_settings(), "bsd_key", "clave")
    return out


@pytest.fixture
def s(monkeypatch):
    db = create_engine("sqlite://")
    m.Base.metadata.create_all(db)

    def with_zone(obj, _ctx):  # PostgreSQL sí devuelve la zona
        for f in ("kickoff_utc", "details_fetched_at"):
            if getattr(obj, f) is not None:
                set_committed_value(obj, f, getattr(obj, f).replace(tzinfo=UTC))

    with Session(db) as session:

        @contextmanager
        def scope():
            yield session
            session.flush()

        monkeypatch.setattr(pipeline, "session_scope", scope)
        monkeypatch.setattr(queries, "session_scope", scope)
        event.listen(m.Match, "load", with_zone)
        yield session
        event.remove(m.Match, "load", with_zone)


def _sync(api, *events) -> None:
    api["/events/"] = {"results": list(events), "next": None}
    pipeline.sync_leagues([YEAR], codes=["EPL"])


def _fd_match(s, home="Man United", away="Chelsea", kickoff=SOON, **kw) -> m.Match:
    comp = store.ensure_competitions(s)["EPL"]
    teams = [store.resolve_team(s, "fdco", f"England:{n}", n, "England") for n in (home, away)]
    return store.create_light_match(s, comp, store.get_season(s, comp, YEAR), kickoff, *teams, kw.get("hg"), kw.get("ag"))


def test_the_match_football_data_created_is_reused_with_the_full_names(s, api):
    old = _fd_match(s)
    _sync(api, _event())
    (match,) = s.scalars(select(m.Match))
    assert (match.id, match.bsd_id, match.home_team.name, match.round) == (old.id, 1, "Manchester United", "16")
    assert s.scalar(select(m.Team.id).where(m.Team.name == "Man United")) is None


@pytest.mark.parametrize("fdco, full", [("Brest", "Stade Brestois"), ("Santander", "Real Racing Club"),
                                        ("Guimaraes", "Vitória SC")])
def test_clubs_with_another_name_are_the_same(fdco, full):
    assert names.similarity(fdco, full) == 100


def test_result_status_and_referee_come_from_the_calendar(s, api):
    api["/referees/5/"] = {"name": "Michael Oliver", "country": "England"}
    _sync(api, _event(kickoff=PAST, status="finished", home_score=2, away_score=1, home_score_ht=1, away_score_ht=0, referee_id=5))
    (match,) = s.scalars(select(m.Match))
    assert (match.status, match.home_goals, match.away_goals, match.home_goals_ht) == ("finished", 2, 1, 1)
    assert match.referee.name == "Michael Oliver"


def test_postponed_and_replaced_matches(s, api):
    _sync(api, _event(), _event(2, replaced_by=3, kickoff=SOON + timedelta(days=1), home=(30, "Everton"), away=(40, "Fulham")))
    _sync(api, _event(status="postponed"))
    (match,) = s.scalars(select(m.Match))
    assert match.status == "postponed"
    _sync(api, _event(kickoff=SOON + timedelta(days=30)))
    assert (match.status, match.kickoff_utc) == ("scheduled", SOON + timedelta(days=30))


def test_football_data_with_another_date_for_a_played_match_does_not_duplicate_it(s, api):
    _sync(api, _event(kickoff=PAST, status="finished", home_score=2, away_score=1))
    _fd_match(s, kickoff=PAST - timedelta(days=3), home="Manchester United", hg=2, ag=1)
    assert len(s.scalars(select(m.Match)).all()) == 1


def test_upcoming_match_gets_predicted_lineup_absences_and_places_on_the_pitch(s, api):
    _sync(api, _event())
    api["/events/1/"], api["/events/1/lineups/"] = _event(), _lineups()
    assert pipeline.sync_details(force_upcoming=True) == 1
    match = s.scalar(select(m.Match))
    rows = s.scalars(select(m.Lineup).where(m.Lineup.team_id == match.home_team_id, m.Lineup.is_starter.is_(True))).all()
    assert match.lineup_status == "predicted" and [r.position for r in rows] == ["GK"] + ["DF"] * 4 + ["MF"] * 4 + ["FW"] * 2
    assert len({(r.pos_x, r.pos_y) for r in rows}) == 11 and rows[0].pos_y < rows[1].pos_y < rows[5].pos_y < rows[9].pos_y
    assert match.lineup_info[str(match.home_team_id)] == {"formation": "4-4-2", "coach": "Ana Local"}
    out = {a.kind: (a.player.name, a.reason, a.source) for a in s.scalars(select(m.Availability))}
    assert out == {"injury": ("Lesionado", "Knee Injury", "bsd"),
                   "suspension": ("Sancionado", "yellow card accumulation suspension", "bsd")}
    assert "/events/1/stats/" not in api.asked


def test_played_match_gets_team_and_player_stats_with_three_requests(s, api):
    _sync(api, _event(kickoff=PAST, status="finished", home_score=2, away_score=1))
    api |= {"/events/1/lineups/": _lineups("confirmed"), "/events/1/stats/": _stats(), "/events/1/player-stats/": _player_stats()}
    api.asked.clear()
    pipeline.sync_details()
    assert sorted(api.asked) == ["/events/1/lineups/", "/events/1/player-stats/", "/events/1/stats/"]
    match = s.scalar(select(m.Match))
    home = s.scalar(select(m.TeamMatchStats).where(m.TeamMatchStats.team_id == match.home_team_id))
    assert (home.goals, home.shots, home.corners, home.offsides, home.xg, home.saves) == (2, 11, 5, 2, 1.37, 5)
    assert (match.home_goals, match.status, match.lineup_status) == (2, "finished", "confirmed")
    (p,) = s.scalars(select(m.PlayerMatchStats))  # el que no jugó no cuenta
    assert (p.minutes, p.goals, p.shots, p.xg, p.fouls_committed, p.yellow_cards, p.is_starter) == (90, 1, 3, 0.4, 2, 1, True)
    assert s.get(m.Player, p.player_id).market_value_eur == 16_000_000
    assert s.scalar(select(m.Availability.id)) is None  # las bajas de un partido jugado ya no valen
    pipeline.sync_details()
    assert len(api.asked) == 3  # ya tiene detalle: no se vuelve a pedir


def test_a_failure_is_recorded_and_football_data_goes_on(s, api, monkeypatch):
    api["/leagues/1/seasons/"] = SourceBlocked("sports.bzzoiro.com respondió 403")
    assert pipeline.sync_leagues([YEAR], codes=["EPL"]) == 0
    run = s.scalar(select(m.IngestionRun))
    assert (run.source, run.status) == ("bsd", "error")
    row = pipeline.football_data.FDRow("E0", PAST, "Man United", "Chelsea", None, home_goals=1, away_goals=1)
    monkeypatch.setattr(pipeline.football_data, "season_rows", lambda *a, **k: [row])
    assert pipeline.sync_football_data([YEAR], codes=["EPL"]) == 1
    assert s.scalar(select(m.Match.status)) == "finished"


def test_old_lineups_and_absences_stop_counting_when_the_source_fails(s, api):
    _sync(api, _event())
    api["/events/1/"], api["/events/1/lineups/"] = _event(), _lineups()
    pipeline.sync_details(force_upcoming=True)
    match = s.scalar(select(m.Match))
    manual = m.Availability(player_id=1, team_id=match.home_team_id, kind="injury", source="manual",
                            last_seen_at=NOW - timedelta(days=30))
    s.add(manual)
    api["/events/1/"] = SourceBlocked("caída")
    pipeline.sync_details(force_upcoming=True)
    assert match.lineup_status == "predicted"  # recién bajada: vale
    match.details_fetched_at = NOW - store.STALE_LINEUP - timedelta(hours=1)
    for a in s.scalars(select(m.Availability).where(m.Availability.source == "bsd")):
        a.last_seen_at = NOW - store.STALE_ABSENCE - timedelta(hours=1)
    s.flush()
    pipeline.sync_details(force_upcoming=True)
    assert match.lineup_status is None and s.scalar(select(m.Lineup.id)) is None
    assert [a.source for a in s.scalars(select(m.Availability).where(m.Availability.active.is_(True)))] == ["manual"]


def test_without_key_nothing_is_requested(s, api, monkeypatch):
    monkeypatch.setattr(pipeline.get_settings(), "bsd_key", "")
    assert pipeline.sync_leagues([YEAR]) == pipeline.sync_details() == 0
    assert api.asked == []


def test_every_competition_has_its_league_and_tournament_years():
    assert all(c.bsd_id for c in COMPETITIONS.values() if c.tier == "full" or c.fotmob_stats)
    assert bsd.season_year(COMPETITIONS["EPL"], 2025) == 2025
    assert bsd.season_year(COMPETITIONS["UNL"], 2025) is None  # bienal
    assert [bsd.season_year(COMPETITIONS[c], y) for c, y in (("WCQ", 2025), ("WC", 2025), ("EURO", 2023))] == [2026, 2026, 2024]


def test_rivalries_are_found_whatever_the_source_calls_the_club(s):
    for n in ("Liverpool FC", "Man United"):
        s.add(m.Team(name=n, country="England"))
    s.flush()
    store.ensure_rivalries(s)
    assert s.scalar(select(m.Rivalry.name)) == "Clásico del noroeste"


def test_crest_comes_from_bsd(s, monkeypatch):
    team = store.resolve_team(s, "bsd", "204", "Hull City", "England")
    got = []
    monkeypatch.setattr("apuestas.ingest.http.client", lambda: type("C", (), {"get_bytes": lambda self, url, ttl: got.append(url) or b"png"})())
    assert queries.team_logo(team.id) == b"png" and got == ["https://sports.bzzoiro.com/img/team/204/"]


def test_clubs_are_recognised_before_creating_matches_football_data_does_not_have(s, api):
    """El 15-12-2026 la eliminatoria de ascenso (que football-data no trae) llegaba antes que la liga y creaba otro club."""
    old = _fd_match(s, home="Bochum", away="Chelsea", kickoff=PAST, hg=1, ag=0)
    club = (10, "VfL Bochum 1848")
    _sync(api, _event(9, kickoff=SOON, home=(77, "Fortuna Düsseldorf"), away=club),
          _event(1, kickoff=PAST, home=club, status="finished", home_score=1, away_score=0))
    assert s.scalars(select(m.Team.name).where(m.Team.name.like("%Bochum%"))).all() == ["VfL Bochum 1848"]
    assert old.bsd_id == 1 and len(s.scalars(select(m.Match)).all()) == 2


def test_a_club_seen_first_in_a_playoff_is_recognised_by_a_later_season(s, api):
    """Elversberg: en la eliminatoria de 2025 solo está en BSD; en 2026 sube y football-data la llama de otra forma."""
    api["/leagues/1/seasons/"] = {"seasons": [{"id": 7, "year": YEAR}, {"id": 6, "year": YEAR - 1}]}
    _fd_match(s, home="Elversberg", away="Chelsea", kickoff=PAST, hg=1, ag=0)
    club = (10, "SV 07 Elversberg")
    pages = {6: _event(9, kickoff=PAST - timedelta(days=300), home=(77, "Heidenheim"), away=club),
             7: _event(1, kickoff=PAST, home=club, status="finished", home_score=1, away_score=0)}
    fake = bsd._get
    bsd._get = lambda path, ttl, **p: {"results": [pages[p["season_id"]]]} if path == "/events/" else fake(path, ttl, **p)
    pipeline.sync_leagues([YEAR - 1, YEAR], codes=["EPL"])
    assert s.scalars(select(m.Team.name).where(m.Team.name.like("%Elversberg%"))).all() == ["SV 07 Elversberg"]


@pytest.mark.parametrize("fdco, full", [
    ("Salzburg", "Red Bull Salzburg"), ("Austria Vienna", "FK Austria Wien"), ("Tromso", "Tromsø IL"),
    ("St. Gallen", "FC St. Gallen 1879"), ("Lausanne", "FC Lausanne-Sport"), ("Wisla", "Wisła Kraków"), ("Kalmar", "Kalmar FF"),
    ("Goteborg", "IFK Göteborg"), ("Mjallby", "Mjällby AIF"), ("Sepsi Sf. Gheorghe", "Sepsi OSK Sfântu Gheorghe"),
    ("Farul Constanta", "FCV Farul Constanța"), ("CFR Cluj", "CFR 1907 Cluj"), ("Corvinul", "FC Corvinul Hunedoara"),
    ("KuPS", "Kuopion Palloseura"), ("U. Cluj", "FC Universitatea Cluj"), ("Aris", "Aris Thessaloniki")])
def test_european_cup_clubs_of_small_leagues_are_the_same(fdco, full):
    assert names.similarity(fdco, full) == 100


def test_clubs_that_only_look_alike_stay_apart():
    for a, b in (("Aris", "Aris Limassol"), ("Wisla Plock", "Wisła Kraków"), ("Lausanne Ouchy", "FC Lausanne-Sport"),
                 ("CFR Cluj", "FC Universitatea Cluj"), ("Dundee", "Dundee United"), ("Hibernian", "Hibernians")):
        assert names.team_key(a) != names.team_key(b)


def test_a_match_played_two_months_later_is_the_same_where_each_pair_meets_once(s, api):
    """Rayo-Athletic de 2026-27: football-data dejó la fecha original (10-10) y BSD la de verdad (9-12)."""
    old = _fd_match(s, kickoff=PAST - timedelta(days=60), hg=1, ag=0)
    _sync(api, _event(kickoff=PAST, status="finished", home_score=1, away_score=0))
    _fd_match(s, kickoff=PAST - timedelta(days=60), hg=1, ag=0)  # football-data lo repite cada día
    (match,) = s.scalars(select(m.Match))
    assert (match.id, match.bsd_id, match.kickoff_utc) == (old.id, 1, PAST)


def test_two_tasks_do_not_download_the_history_at_once(s, api):
    """La de las 05:30 y la de cada hora pueden coincidir: la segunda solo mira los próximos partidos."""
    _sync(api, _event(kickoff=PAST, status="finished", home_score=2, away_score=1))
    api.asked.clear()
    with pipeline._history_lock:
        assert pipeline.sync_details() == 0
    assert api.asked == []
    assert pipeline.sync_details() == 1


def test_players_without_id_are_left_out_instead_of_merged(s, api):
    """BSD manda suplentes sin identificador (17-12-2026): no se sabe quiénes son, y no son todos la misma persona."""
    _sync(api, _event(kickoff=PAST, status="finished", home_score=2, away_score=1))
    data, nobody = _lineups("confirmed"), {"id": None, "position": "M", "jersey_number": 70}
    for side, name in (("home", "R. Lima"), ("away", "R. Dias")):
        data["lineups"][side]["substitutes"].append(nobody | {"name": name})
        data["unavailable_players"][side].append(nobody | {"name": name, "status": "injured"})
    stats = _player_stats()
    stats["player_stats"].append(stats["player_stats"][0] | {"player_id": None})
    api |= {"/events/1/lineups/": data, "/events/1/stats/": _stats(), "/events/1/player-stats/": stats}
    assert pipeline.sync_details() == 1
    assert len(s.scalars(select(m.Lineup)).all()) == 24 and len(s.scalars(select(m.PlayerMatchStats)).all()) == 1
    assert s.scalar(select(m.EntityAlias.id).where(m.EntityAlias.source_key == "None")) is None
    api["/events/1/"] = _event()
    det = bsd.match_details(1)
    assert None not in [u.fotmob_id for u in det.unavailable] and None not in det.player_stats


def test_a_match_that_fails_does_not_stop_the_history(s, api):
    """Los atrasados van del más reciente al más antiguo: si uno fallara siempre, los de detrás no bajarían nunca."""
    done = {"status": "finished", "home_score": 2, "away_score": 1}
    _sync(api, _event(1, kickoff=PAST, **done), _event(2, kickoff=PAST - timedelta(days=7), home=(30, "Arsenal"), away=(40, "Everton"), **done))
    api |= {"/events/1/lineups/": RuntimeError("datos raros"), "/events/2/lineups/": _lineups("confirmed")}
    pipeline.sync_details()
    assert s.scalar(select(m.Match.details_fetched_at).where(m.Match.bsd_id == 2)) is not None
    run = s.scalars(select(m.IngestionRun).order_by(m.IngestionRun.id.desc())).first()
    assert run.status == "error" and "1 de 2" in run.error and "datos raros" in run.error
    # Si la fuente bloquea o se cae sí se para: insistir con los demás solo gastaría cupo
    api["/events/1/lineups/"] = SourceBlocked("403")
    api.asked.clear()
    pipeline.sync_details()
    assert "/events/1/lineups/" in api.asked and "403" in s.scalars(select(m.IngestionRun).order_by(m.IngestionRun.id.desc())).first().error
