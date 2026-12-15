"""football-data como única fuente (15-12-2026): FotMob cerró su API y el calendario y los resultados salen de aquí."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from itertools import count
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from apuestas.core.competitions import season_start_year
from apuestas.db import models as m
from apuestas.ingest import pipeline
from apuestas.ingest.football_data import FDOdds, FDRow
from apuestas.services import queries

NOW = datetime.now(UTC).replace(microsecond=0)
SOON = NOW + timedelta(days=3)
_ids = count(1)


def _give_id(_mapper, _conn, row) -> None:
    row.id = row.id or next(_ids)  # en SQLite las claves BigInteger no se autoincrementan


def _with_zone(match: m.Match, _ctx) -> None:
    set_committed_value(match, "kickoff_utc", _utc(match.kickoff_utc))


@pytest.fixture
def s(monkeypatch):
    db = create_engine("sqlite://")
    m.Base.metadata.create_all(db)
    with Session(db) as session:

        @contextmanager
        def scope():
            yield session
            session.flush()

        monkeypatch.setattr(pipeline, "session_scope", scope)
        monkeypatch.setattr(queries, "session_scope", scope)
        event.listen(m.Match, "load", _with_zone)  # PostgreSQL sí devuelve la zona
        event.listen(m.OddsSnapshot, "before_insert", _give_id)
        yield session
        event.remove(m.Match, "load", _with_zone)
        event.remove(m.OddsSnapshot, "before_insert", _give_id)


def _row(kickoff=SOON, home="Arsenal", away="Chelsea", div="E0", **kw) -> FDRow:
    return FDRow(div=div, kickoff_utc=kickoff, home=home, away=away, referee=kw.pop("referee", None), **kw)


def _upcoming(monkeypatch, *rows) -> int:
    monkeypatch.setattr(pipeline.football_data, "upcoming_rows", lambda: list(rows))
    return pipeline.sync_upcoming_odds()


def _results(monkeypatch, *rows) -> None:
    monkeypatch.setattr(pipeline.football_data, "season_rows", lambda code, year, ttl=None: list(rows))
    pipeline.sync_football_data([season_start_year(SOON.date())], codes=["EPL"])


def _matches(s) -> list[m.Match]:
    return list(s.scalars(select(m.Match)))


def _utc(d: datetime) -> datetime:
    return d.replace(tzinfo=UTC)  # SQLite no guarda la zona


def test_played_match_of_a_main_league_is_created(s, monkeypatch):
    _results(monkeypatch, _row(NOW - timedelta(days=2), home_goals=2, away_goals=1, stats={"home": {"shots": 12.0}}))
    (match,) = _matches(s)
    assert (match.competition.code, match.status, match.home_goals, match.away_goals) == ("EPL", "finished", 2, 1)
    assert s.scalar(select(m.StatObservation.value)) == 12.0


def test_upcoming_match_is_created_with_its_odds_and_referee(s, monkeypatch):
    odds = [FDOdds("bet365", "1x2", "home", None, 2.1, "opening")]
    assert _upcoming(monkeypatch, _row(odds=odds, referee="M Oliver")) == 1
    (match,) = _matches(s)
    assert (match.home_team.name, match.away_team.name, match.status) == ("Arsenal", "Chelsea", "scheduled")
    assert _utc(match.kickoff_utc) == SOON
    assert match.season.start_year == season_start_year(SOON.date())
    assert match.referee.name == "M Oliver"
    assert s.scalar(select(m.OddsSnapshot.price)) == 2.1


def test_the_result_completes_the_upcoming_match_instead_of_duplicating_it(s, monkeypatch):
    _upcoming(monkeypatch, _row())
    _upcoming(monkeypatch, _row())
    _results(monkeypatch, _row(home_goals=0, away_goals=0))
    (match,) = _matches(s)
    assert (match.status, match.home_goals) == ("finished", 0)


@pytest.mark.parametrize("delay", [timedelta(hours=2), timedelta(days=20)])
def test_a_rescheduled_match_moves_its_date(s, monkeypatch, delay):
    _upcoming(monkeypatch, _row())
    _upcoming(monkeypatch, _row(SOON + delay))
    (match,) = _matches(s)
    assert _utc(match.kickoff_utc) == SOON + delay


def test_a_postponed_match_played_later_is_completed(s, monkeypatch):
    _upcoming(monkeypatch, _row())
    _results(monkeypatch, _row(SOON + timedelta(days=20), home_goals=3, away_goals=0))
    (match,) = _matches(s)
    assert (match.status, _utc(match.kickoff_utc)) == ("finished", SOON + timedelta(days=20))


def test_past_rows_and_other_leagues_of_the_fixtures_file_are_not_created(s, monkeypatch):
    _upcoming(monkeypatch, _row(NOW - timedelta(hours=5)), _row(div="E2", home="Barnsley", away="Wigan"))
    assert _matches(s) == []


def test_fotmob_is_off_by_default_and_gets_no_requests(s, monkeypatch):
    def asked(*a, **k):
        raise AssertionError("no se debe pedir nada a FotMob")

    monkeypatch.setattr(pipeline, "get_settings", lambda: SimpleNamespace(fotmob_enabled=False))
    monkeypatch.setattr(pipeline.fotmob, "league_matches", asked)
    assert pipeline.sync_fotmob_leagues([2026]) == 0
    assert pipeline.sync_fotmob_details() == 0
    assert s.scalar(select(m.IngestionRun.id)) is None
    from apuestas.config import Settings

    assert Settings.model_fields["fotmob_enabled"].default is False


def test_data_status_hides_fotmob_while_it_is_off(s, monkeypatch):
    s.add(m.IngestionRun(source="fotmob", task="league EPL 2026", status="error", error="403"))
    s.add(m.IngestionRun(source="fdco", task="EPL 2026", status="ok", finished_at=NOW))
    s.flush()
    assert set(queries.data_status()["sources"]) == {"fdco"}
