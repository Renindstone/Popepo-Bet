"""Orquestación de la ingesta: qué se descarga, en qué orden y con qué frecuencia."""

from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select

from apuestas.config import get_settings
from apuestas.core.competitions import COMPETITIONS, FULL, LIGHT, NATIONAL, fotmob_season, season_start_year
from apuestas.db import models as m
from apuestas.db.session import session_scope
from apuestas.ingest import bsd, dedupe, football_data, fotmob, store
from apuestas.ingest.http import SourceBlocked, SourceUnavailable

log = logging.getLogger(__name__)

_history_lock = threading.Lock()  # dos tareas a la vez guardarían el mismo partido jugado
BACKFILL_PROGRESS_EVERY = 100  # cada cuántos partidos del historial se avisa del avance


def _run(source: str, task: str, fn: Callable[[], int]) -> int:
    """Ejecuta una tarea registrándola en ingestion_run. Un fallo no detiene las demás."""
    with session_scope() as s:
        run = m.IngestionRun(source=source, task=task)
        s.add(run)
        s.flush()
        run_id = run.id
    try:
        rows = fn()
        status, error = "ok", None
    except (SourceBlocked, SourceUnavailable, FileNotFoundError) as exc:
        # Fallos esperados (bloqueo, mantenimiento, caída): una línea, sin la traza que asusta en la instalación
        rows, status, error = 0, "error", str(exc)
        log.warning("%s/%s: %s", source, task, exc)
    except Exception as exc:  # noqa: BLE001 - registramos y seguimos con otras fuentes
        rows, status, error = 0, "error", f"{exc}\n{traceback.format_exc()[-2000:]}"
        log.exception("%s/%s falló", source, task)
    with session_scope() as s:
        run = s.get(m.IngestionRun, run_id)
        run.finished_at, run.status, run.rows, run.error = datetime.now(UTC), status, rows, error
    return rows


def seasons_to_load(today: date | None = None) -> list[int]:
    cur = season_start_year(today or datetime.now(UTC).date())
    return list(range(cur - get_settings().history_seasons, cur + 1))


# --------------------------------------------------------------------------- fuente de detalle (BSD; antes, FotMob)


def detail_source() -> str | None:
    """De dónde salen el calendario completo, las alineaciones, las bajas y los jugadores; None = solo football-data."""
    st = get_settings()
    return "bsd" if st.bsd_key else "fotmob" if st.fotmob_enabled else None


def detail_id():
    """Columna con el id del partido en la fuente de detalle."""
    return getattr(m.Match, f"{detail_source() or 'fotmob'}_id")


def _fixtures(source: str, comp_def, year: int, ttl: float | None) -> list[fotmob.FMMatch] | None:
    """Partidos de esa temporada; None si la competición no la tiene (la Nations League es bienal)."""
    if source == "bsd":
        return bsd.league_matches(comp_def, year, ttl=ttl)
    fm_season = fotmob_season(year, comp_def)
    return fm_season and [fm for lid in (comp_def.fotmob_id, *comp_def.fotmob_more_ids)
                          for fm in fotmob.league_matches(lid, fm_season, ttl=ttl)]


def sync_leagues(start_years: list[int], codes: list[str] | None = None) -> int:
    source = detail_source()
    if source is None:
        return 0
    total = 0
    current = season_start_year(datetime.now(UTC).date())
    for comp_def in COMPETITIONS.values():
        if getattr(comp_def, f"{source}_id") is None or (codes and comp_def.code not in codes):
            continue
        # Sin las que no tienen edición ese año (la Nations League es bienal)
        years = [y for y in start_years if fotmob_season(y, comp_def) is not None]
        learn = source == "bsd" and not comp_def.national
        for year in years:

            def task(comp_def=comp_def, year=year, years=years, learn=learn and year == years[0]) -> int:
                by_year = {y: _fixtures(source, comp_def, y, 3600 if y >= current else None)
                           for y in (years if learn else [year])}
                fixtures = by_year[year]
                with session_scope() as s:
                    comp = store.ensure_competitions(s)[comp_def.code]
                    season = store.get_season(s, comp, year)
                    if learn:
                        # Con todas las temporadas: un club puede salir antes en una eliminatoria que en la liga
                        store.learn_teams(s, comp, [fm for fms in by_year.values() for fm in fms], source)
                    for fm in fixtures:
                        store.upsert_match(s, comp, season, fm, source)
                return len(fixtures)

            total += _run(source, f"league {comp_def.code} {year}", task)
    return total


def sync_details(
    days_ahead: float = 4,
    backfill_limit: int = 300,
    codes: list[str] | None = None,
    force_upcoming: bool = False,
    hours_ahead: float | None = None,
    match_ids: list[int] | None = None,
) -> int:
    """Detalles de partidos: próximos (alineación prevista/confirmada, bajas, árbitro) y jugados sin detalle.

    `hours_ahead` (si se da) sustituye a `days_ahead`: p.ej. 1.7 h para buscar alineaciones confirmadas.
    `match_ids` limita la descarga a esos partidos (sin historial atrasado).
    Las competiciones "light" con `fotmob_stats` (Europa League, Conference) solo bajan los partidos jugados y de
    ellos solo el árbitro y las estadísticas de equipo (`store.apply_details(stats_only=True)`); las de
    selecciones (clasificatorios, Mundial, Eurocopa), también las alineaciones y los jugadores.
    """
    with session_scope() as s:
        store.expire_stale(s)
    source = detail_source()
    if source is None:
        return 0
    full = {c.code for c in FULL}
    codes = codes or [*full, *(c.code for c in LIGHT if c.fotmob_stats)]
    now = datetime.now(UTC)
    horizon = timedelta(hours=hours_ahead) if hours_ahead is not None else timedelta(days=days_ahead)
    with session_scope() as s:
        comps = store.ensure_competitions(s)
        comp_ids = [c.id for c in comps.values() if c.code in codes]
        upcoming = s.scalars(
            select(m.Match.id).where(
                m.Match.competition_id.in_([c.id for c in comps.values() if c.code in codes and c.code in full]),
                detail_id().is_not(None),
                m.Match.status == "scheduled",
                m.Match.kickoff_utc >= now - timedelta(hours=3),
                m.Match.kickoff_utc <= now + horizon,
                *([m.Match.id.in_(match_ids)] if match_ids is not None else []),
            )
        ).all()
        # Jugados sin detalle (o con detalle tomado antes de terminar): más recientes primero
        pending = s.scalars(
            select(m.Match.id)
            .where(
                m.Match.competition_id.in_(comp_ids),
                detail_id().is_not(None),
                m.Match.kickoff_utc < now - timedelta(hours=3),
                m.Match.status.in_(["finished", "scheduled"]),
                or_(m.Match.details_fetched_at.is_(None), m.Match.details_fetched_at < m.Match.kickoff_utc + timedelta(hours=2)),
            )
            .order_by(m.Match.kickoff_utc.desc())
            .limit(0 if match_ids is not None else backfill_limit)
        ).all()

    def fetch(match_id: int, ttl: float | None) -> None:
        with session_scope() as s:
            match = s.get(m.Match, match_id)
            # De las selecciones se guardan también las alineaciones de los torneos de historial: son su once típico
            code = match.competition.code
            stats_only = code not in full and code not in NATIONAL
            if source == "bsd":
                det = bsd.match_details(match.bsd_id, store.played(s, match, source), ttl, stats_only)
            else:
                det = fotmob.match_details(match.fotmob_id, ttl=ttl)
                if ttl is None and not det.finished and not det.cancelled:
                    # La caché guardó la versión previa al partido: hay que volver a descargarla
                    det = fotmob.match_details(match.fotmob_id, ttl=0)
            store.apply_details(s, match, det, stats_only, source)

    def task() -> int:
        done = 0
        for mid in upcoming:
            fetch(mid, 0 if force_upcoming else 600)
            done += 1
        if not pending or not _history_lock.acquire(blocking=False):
            return done
        failed: dict[int, str] = {}
        try:
            for i, mid in enumerate(pending, 1):
                try:
                    fetch(mid, None)  # partido terminado: se cachea para siempre
                    done += 1
                except FileNotFoundError:
                    log.info("Sin detalles en %s para el partido %s", source, mid)
                except (SourceBlocked, SourceUnavailable):
                    raise
                except Exception as exc:  # noqa: BLE001 - si frenara a los demás, el historial no pasaría nunca de él
                    log.exception("Detalle del partido %s", mid)
                    failed[mid] = str(exc)[:300]
                if i % BACKFILL_PROGRESS_EVERY == 0:
                    # La primera instalación pasa horas aquí: que se vea que avanza
                    log.info("Detalles de %s: %d de %d partidos jugados", source, i, len(pending))
        finally:
            _history_lock.release()
        if failed:
            raise RuntimeError(f"{len(failed)} de {len(pending)} partidos fallaron (los demás se guardaron): {failed}")
        return done

    return _run(source, f"details up={len(upcoming)} backfill={len(pending)}", task)


# --------------------------------------------------------------------------- football-data.co.uk


def sync_football_data(start_years: list[int], codes: list[str] | None = None) -> int:
    total = 0
    current = season_start_year(datetime.now(UTC).date())
    for comp_def in [*FULL, *LIGHT]:
        if comp_def.fd_code is None or (codes and comp_def.code not in codes):
            continue
        for year in start_years:

            def task(comp_def=comp_def, year=year) -> int:
                ttl = 6 * 3600 if year >= current else None
                rows = football_data.season_rows(comp_def.fd_code, year, ttl=ttl)
                with session_scope() as s:
                    comp = store.ensure_competitions(s)[comp_def.code]
                    season = store.get_season(s, comp, year)
                    for r in rows:
                        _apply_fd_row(s, comp, season, comp_def.tier, comp_def.country, r)
                return len(rows)

            total += _run("fdco", f"{comp_def.code} {year}", task)
    for comp_def in LIGHT:
        if comp_def.fd_extra is None or (codes and comp_def.code not in codes):
            continue
        years = set(start_years)
        if comp_def.calendar_year:  # la temporada europea 2026-27 abarca los años naturales 2026 y 2027
            years |= {y + 1 for y in start_years}

        def task_extra(comp_def=comp_def, years=years) -> int:
            rows = [r for r in football_data.extra_league_rows(comp_def.fd_extra) if r.season in years]
            with session_scope() as s:
                comp = store.ensure_competitions(s)[comp_def.code]
                seasons: dict[int, m.Season] = {}
                for r in rows:
                    if r.season not in seasons:
                        seasons[r.season] = store.get_season(s, comp, r.season)
                    _apply_fd_row(s, comp, seasons[r.season], comp_def.tier, comp_def.country, r)
            return len(rows)

        total += _run("fdco", f"{comp_def.code} {min(years)}-{max(years)}", task_extra)
    return total


def _create_fd_match(s, comp, season, country: str, r: football_data.FDRow) -> m.Match:
    home = store.resolve_team(s, "fdco", f"{country}:{r.home}", r.home, country)
    away = store.resolve_team(s, "fdco", f"{country}:{r.away}", r.away, country)
    return store.create_light_match(s, comp, season, r.kickoff_utc, home, away, r.home_goals, r.away_goals)


def _apply_fd_row(s, comp, season, tier: str, country: str, r: football_data.FDRow) -> m.Match:
    # Si FotMob ya trajo esta liga (las completas y las ligeras con `fotmob_id`), el partido puede existir: se busca por
    # fecha y nombres parecidos antes de crear otro. Así "Verona" (football-data) no duplica a "Hellas Verona".
    has_fotmob = tier == "full" or COMPETITIONS[comp.code].fotmob_id is not None
    match = store.find_match(s, comp.id, r.kickoff_utc, r.home, r.away) if has_fotmob else None
    if match is not None:
        store.learn_team_alias(s, match.home_team_id, "fdco", f"{country}:{r.home}", r.home)
        store.learn_team_alias(s, match.away_team_id, "fdco", f"{country}:{r.away}", r.away)
    else:
        match = _create_fd_match(s, comp, season, country, r)
    if r.home_goals is not None and match.home_goals is None:
        match.home_goals, match.away_goals, match.status = r.home_goals, r.away_goals, "finished"
        match.home_goals_ht, match.away_goals_ht = r.home_goals_ht, r.away_goals_ht
    if r.referee and match.referee_id is None:
        match.referee_id = store.resolve_referee(s, r.referee, source="fdco").id
    if r.stats.get("home") or r.stats.get("away"):
        store.set_observations(s, match, match.home_team_id, "fdco", r.stats.get("home", {}))
        store.set_observations(s, match, match.away_team_id, "fdco", r.stats.get("away", {}))
        store.reconcile(s, match)
    if r.odds:
        store.store_odds(s, match, r.odds, "fdco", captured_at=match.kickoff_utc)
    return match


def sync_upcoming_odds() -> int:
    """Próximos partidos con sus cuotas de bet365 / Betfair Exchange (fixtures.csv). Los que no existen se crean."""
    by_div = {c.fd_code: c for c in FULL if c.fd_code}

    def task() -> int:
        rows = football_data.upcoming_rows()
        n = 0
        with session_scope() as s:
            comps = store.ensure_competitions(s)
            for r in rows:
                comp_def = by_div.get(r.div)
                if comp_def is None:
                    continue
                comp = comps[comp_def.code]
                match = store.find_match(s, comp.id, r.kickoff_utc, r.home, r.away)
                if match is None:
                    if r.kickoff_utc <= datetime.now(UTC):  # el archivo conserva partidos ya jugados
                        continue
                    season = store.get_season(s, comp, season_start_year(r.kickoff_utc.date()))
                    match = _create_fd_match(s, comp, season, comp_def.country, r)
                elif match.fotmob_id is None and match.status == "scheduled":
                    match.kickoff_utc = r.kickoff_utc  # cambio de hora
                if r.referee and match.referee_id is None:
                    match.referee_id = store.resolve_referee(s, r.referee, source="fdco").id
                opening = [o for o in r.odds if o.kind == "opening"]
                for o in opening:
                    o.kind = "live"
                n += store.store_odds(s, match, opening, "fdco_fixtures")
        return n

    return _run("fdco", "fixtures odds", task)


# --------------------------------------------------------------------------- equipos duplicados


def merge_duplicate_teams() -> int:
    """Fusiona los equipos que entraron dos veces con nombres distintos (solo los pares seguros)."""

    def task() -> int:
        with session_scope() as s:
            done = dedupe.merge_safe(s)
        for d in done:
            log.info("Equipo duplicado fusionado: %s -> %s (%d partidos)", d["fusionado"], d["conservado"],
                     d["partidos_duplicados"])
        return len(done)

    return _run("dedupe", "equipos duplicados", task)


# --------------------------------------------------------------------------- todo junto


def full_sync(start_years: list[int] | None = None, backfill_limit: int = 300) -> None:
    years = start_years or seasons_to_load()
    sync_leagues(years)
    sync_football_data(years)
    merge_duplicate_teams()
    sync_details(backfill_limit=backfill_limit)
    sync_upcoming_odds()
    try:
        from apuestas.ingest import oddspapi

        if get_settings().oddspapi_key:
            _run("oddspapi", "upcoming odds", oddspapi.sync_upcoming)
    except ImportError:
        pass
