"""Sin alineaciones (FotMob apagada desde el 15-12-2026), ¿qué da la apuesta del día con un mínimo de confianza menor?

La confianza se recalcula con `analysis._confidence` como en un partido sin alineación (×0,6). Muestra completa y riesgo
de rotación bajo, que el backtest no guarda: es el máximo posible, así que en vivo pasarán algo menos. Mismos filtros que
`picks.qualifies`: cuotas de 1,50 a 2,60, valor ≥ 3 %, sin líneas de cuarto y sin la Eredivisie (en prueba).

Solo lee la base de datos. Uso: .venv/bin/python experimentos/validacion/corte_confianza.py (unos 5 min)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from corte_60 import row

from apuestas.backtest import engine
from apuestas.core.competitions import COMPETITIONS
from apuestas.services.analysis import _confidence, can_bet

QUALITY = {"lineup_factor": 0.6, "sample_factor": 1.0, "lineup_status": "none"}


def candidates(bets: list[engine.Bet]) -> list[tuple[engine.Bet, float]]:
    """(apuesta, confianza). Con `min_ev` muy bajo el motor guarda cada selección tres veces seguidas: modelo, mezcla y
    mercado afilado. Si la línea no tiene mercado afilado, solo la del modelo, que es la que se enseña en vivo."""
    out = []
    for i, model in enumerate(bets):
        if model.strategy != "solo_modelo":
            continue
        has_sharp = i + 1 < len(bets) and bets[i + 1].strategy == "modelo+mercado"
        b, sharp_p = (bets[i + 1], bets[i + 2].prob) if has_sharp else (model, None)
        if b.ev >= 0.03 and can_bet(b.market, b.line) and COMPETITIONS[b.competition].picks:
            out.append((b, _confidence(b.market, QUALITY, has_sharp, model.prob, sharp_p, "baja")))
    return out


def main() -> None:
    res = engine.run(date(2024, 8, 1), date(2026, 12, 14), odds_range=(1.5, 2.6), min_ev=-10)
    cands = candidates(res.bets)
    print(f"{res.n_matches} partidos, {len({b.day for b in res.bets})} días con partidos, {len(cands)} apuestas con valor ≥ 3 %")
    for min_prob in (0.60, 0.50, 0.42):
        for min_conf in (0.60, 0.55, 0.50, 0.45, 0.40, 0.0):
            ok = [(b, c) for b, c in cands if b.prob >= min_prob and c >= min_conf]
            by_day = defaultdict(list)
            for b, c in ok:
                by_day[b.day].append((b.ev * c, b))
            print(f"probabilidad ≥ {min_prob:.0%}, confianza ≥ {min_conf:.2f}")
            row("las que pasan", [b for b, _ in ok])
            row("del día", [max(v, key=lambda x: x[0])[1] for v in by_day.values()])
    print("Solo las que no tienen mercado afilado (confianza 0,51)")
    for min_prob in (0.60, 0.50, 0.42):
        row(f"≥ {min_prob:.0%}", [b for b, _ in cands if b.strategy == "solo_modelo" and b.prob >= min_prob])


if __name__ == "__main__":
    main()
