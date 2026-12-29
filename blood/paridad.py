"""Comprueba que el cálculo de Blood da lo mismo que el de Python con los datos reales de la copia `apuestas_blood`.

Uso (desde la raíz): .venv/bin/python blood/paridad.py <binario de apuestas.paridad>
"""

import os
import random
import subprocess
import sys
import tempfile
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from apuestas.config import get_settings

os.environ["APUESTAS_DATABASE_URL"] = get_settings().database_url.rsplit("/", 1)[0] + "/apuestas_blood"
get_settings.cache_clear()

import numpy as np  # noqa: E402

from apuestas.models import distributions as dist  # noqa: E402
from apuestas.models import fitting, market, ratings  # noqa: E402

# SciPy, con la tolerancia de siempre, para antes del mínimo (hasta 0,013 en un equipo con pocos partidos). Aquí se le
# pide el mínimo exacto: la función es convexa, así que los dos tienen que llegar al mismo sitio.
_minimize = ratings.minimize
ratings.minimize = lambda f, x, **kw: _minimize(
    f, x, **kw | {"options": {"maxiter": 20000, "maxfun": 100000, "ftol": 1e-16, "gtol": 1e-9, "maxcor": 30}})

TOLERANCE = {"goals": 2e-4, "corners": 2e-4, "odds": 1e-6, "lines": 1e-9}
EPOCH = date(1970, 1, 1).toordinal()
AS_OF = datetime(2026, 12, 29, tzinfo=UTC)


def write_obs(path: Path, obs: list) -> None:
    path.write_text("".join(
        f"{o.home}\t{o.away}\t{o.day.toordinal() - EPOCH}\t{o.y_home!r}\t{o.y_away!r}\t{int(o.neutral)}\t{o.weight!r}"
        f"\t{int(o.market)}\t{o.competition or ''}\n" for o in obs))


def model(name: str, r: ratings.RatingModel) -> dict:
    out = {(name, "mu"): r.mu, (name, "home"): r.home_adv, (name, "disp"): r.dispersion}
    if r.strength_coef:
        out[(name, "ba")], out[(name, "bd")] = r.strength_coef
    for t in r.teams:
        out |= {(name, f"att{t}"): r.attack[t], (name, f"def{t}"): r.defence[t], (name, f"n{t}"): r.n_matches[t]}
        if t in r.market_matches:
            out[(name, f"mk{t}")] = r.market_matches[t]
    return out | {(name, f"comp{c}"): v for c, v in r.home_by_comp.items()}


def main() -> int:
    since = AS_OF - timedelta(days=1100)
    with fitting.Session_() as s:
        assert s.bind.url.database == "apuestas_blood"
        rows = fitting.load_matches(s, AS_OF, since)
        implied = fitting.load_market_goals(s, AS_OF, since)
    d = Path(tempfile.mkdtemp())
    gobs, cobs = fitting.goals_obs(rows) + fitting.market_obs(rows, implied), fitting.count_obs(rows, "corners")
    write_obs(d / "goals.tsv", gobs)
    write_obs(d / "corners.tsv", cobs)

    t0 = time.perf_counter()
    goals = ratings.fit(gobs, AS_OF.date(), market_half_life_days=14.0, home_l2=1000.0)
    corners = ratings.fit(cobs, AS_OF.date(), prior_matches=20.0, strength=fitting.count_strength(goals))
    py_seconds = time.perf_counter() - t0
    want = model("goals", goals) | model("corners", corners)

    rnd = random.Random(7)
    odds, lines = [], []
    for i in range(400):
        lh, la = rnd.uniform(0.2, 3.5), rnd.uniform(0.2, 3.5)
        p = market.market_probs(np.array([lh]), np.array([la]))[0] + rnd.uniform(-0.01, 0.01)
        po = float("nan") if i % 5 == 0 else float(p[3])
        odds.append(f"{i}\t{p[0]!r}\t{p[1]!r}\t{p[2]!r}\t{po!r}".replace("np.float64(", "").replace(")", ""))
        lam, e = market.implied_goals(p[:3], np.array([po]))
        want |= {("odds", f"h{i}"): lam[0][0], ("odds", f"a{i}"): lam[0][1], ("odds", f"e{i}"): e[0]}
        line, disp = rnd.randrange(-12, 25) / 4, rnd.choice([0.0, 0.05, 0.3])
        lines.append(f"{i}\t{lh!r}\t{la!r}\t-0.07\t{line!r}\t{disp!r}")
        mat = dist.dixon_coles_matrix(lh, la, -0.07)
        tot = dist.total_pmf_from_matrix(mat)
        cnt = dist.pmf_to_dict(dist.count_total_pmf(lh * 4, la * 4, disp))
        for k, o in enumerate([dist.line_outcome(dist.diff_pmf_from_matrix(mat), line), dist.over(tot, line),
                               dist.under(tot, line), dist.over(cnt, line + 8)]):
            want |= {("lines", f"{i}_{k}win"): o.win, ("lines", f"{i}_{k}hw"): o.half_win,
                     ("lines", f"{i}_{k}push"): o.push, ("lines", f"{i}_{k}hl"): o.half_loss,
                     ("lines", f"{i}_{k}ev"): o.ev(1.9)}
    (d / "odds.tsv").write_text("\n".join(odds))
    (d / "lines.tsv").write_text("\n".join(lines))

    t0 = time.perf_counter()
    subprocess.run([str(Path(sys.argv[1]).resolve()), str(d), str(AS_OF.date().toordinal() - EPOCH)], check=True)
    blood_seconds = time.perf_counter() - t0
    got = {}
    for ln in (d / "blood.tsv").read_text().splitlines():
        name, key, value = ln.split("\t")
        got[(name, key)] = float(value)

    print(f"{len(gobs)} observaciones de goles, {len(cobs)} de córners; "
          f"ajustes en Python {py_seconds:.2f} s; Blood, todo {blood_seconds:.2f} s")
    bad = set(want) != set(got)
    if bad:
        print("Claves distintas:", sorted(set(want) ^ set(got))[:10])
    for name, tol in TOLERANCE.items():
        diffs = {k: abs(want[k] - got[k]) for k in want if k[0] == name and k in got}
        worst = max(diffs, key=diffs.get)
        ok = diffs[worst] <= tol
        bad |= not ok
        print(f"{'bien' if ok else 'MAL '} {name}: {len(diffs)} valores, mayor diferencia {diffs[worst]:.2e} en "
              f"{worst[1]} (Python {want[worst]:.6f}, Blood {got[worst]:.6f})")
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
