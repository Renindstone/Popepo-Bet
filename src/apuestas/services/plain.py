"""Del número a la frase: lo que el panel necesita para decir «un 60 % mejor de lo esperado» sin mentir.

El «%» de un equipo compara los puntos que sacó con los que esperaba la casa antes de cada partido (o la previa del
modelo, si no había cuota). No sale de la puntuación de Sorpresas, que mezcla resultado, goles y córners y no es un
porcentaje. Los textos los escribe el panel (`web/src/lib/frases.ts`), en los dos idiomas. Solo describe lo que ya
pasó: no cambia el radar, la probabilidad, la confianza ni el corte.
"""

from __future__ import annotations

UPSET_MAX = 0.25  # batacazo: gana con esta probabilidad o menos
FLOP_MIN = 0.60  # pinchazo: pierde con esta probabilidad o más
MIN_MATCHES = 3  # con menos partidos no hay racha ni porcentaje
CLEAR_POINTS = 2.0  # lo que cambia una sola victoria que acaba en empate: por debajo no se afirma un porcentaje
SAME_POINTS = 0.5
REFEREE_MIN_MATCHES = 10
REFEREE_NORMAL_PCT = 10


def _round5(pct: float) -> int:
    return int(5 * round(pct / 5))


def level(score: float) -> int:
    """De −2 (muy por debajo de lo esperado) a 2 (muy por encima), a partir de la puntuación de un dato."""
    size = 2 if abs(score) >= 0.8 else 1 if abs(score) >= 0.5 else 0
    return size if score > 0 else -size


def result_level(gf: int, ga: int, p_win: float) -> int:
    """2 si dio la sorpresa, −2 si tropezó siendo favorito y 0 en los demás resultados."""
    if gf > ga and p_win <= UPSET_MAX:
        return 2
    if gf < ga and p_win >= FLOP_MIN:
        return -2
    return 0


def points_trend(matches: list[dict]) -> dict:
    """Puntos sacados frente a los esperados. `pct` solo va con «mejor» o «peor»; None ahí es «más del doble»."""
    results = [i for mt in matches for i in mt["items"] if i["item"] == "result"]
    points = 0
    for i in results:
        gf, ga = (int(x) for x in i["actual"].split("-"))
        points += 3 if gf > ga else 1 if gf == ga else 0
    expected = sum(i["expected"] for i in results)
    diff, pct = points - expected, None
    if len(results) < MIN_MATCHES:
        verdict = "pocos"
    elif abs(diff) < SAME_POINTS:
        verdict = "igual"
    elif abs(diff) < CLEAR_POINTS:
        verdict = "algo_mejor" if diff > 0 else "algo_peor"
    else:
        verdict = "mejor" if diff > 0 else "peor"
        if points <= 2 * expected:
            pct = _round5(100 * abs(diff) / expected)
    return {"n": len(results), "points": points, "expected": round(expected, 1), "verdict": verdict, "pct": pct}


def player_summary(matches: list[dict]) -> dict:
    """Nivel medio por partido (−1 a 2) y los dos datos que lo cuentan. Sin porcentaje: un gol con 0,08 esperados
    saldría «un 1.150 % mejor»."""
    mean = sum(mt["score"] for mt in matches) / len(matches)
    totals: dict[str, dict] = {}
    for i in (i for mt in matches for i in mt["items"]):
        t = totals.setdefault(i["item"], {"actual": 0, "expected": 0.0, "score": 0.0, "n": 0})
        t["actual"] += i["actual"]
        t["expected"] += i["expected"]
        t["score"] += i["score"]
        t["n"] += 1

    def tells(key: str) -> bool:
        t = totals.get(key)
        if t is None:
            return False
        if key in ("goals", "assists"):
            return t["actual"] > 0
        if key == "shots" and tells("shots_on_target"):  # los que van a puerta ya son remates
            return False
        return t["score"] / t["n"] >= 0.5

    keys = [k for k in ("goals", "assists", "conceded", "shots_on_target", "shots") if tells(k)][:2]
    return {"level": 2 if mean >= 1.5 else 1 if mean >= 0.5 else -1 if mean <= -0.5 else 0,
            "facts": [{"item": k, "actual": totals[k]["actual"], "expected": round(totals[k]["expected"], 1)} for k in keys]}


def referee_cards_pct(ref: dict) -> int | None:
    """Tarjetas de más (o de menos) frente a las esperadas en sus partidos; 0 si es lo normal, None si hay pocos."""
    if ref.get("matches", 0) < REFEREE_MIN_MATCHES or not ref.get("expected_cards_per_match"):
        return None
    pct = 100 * (ref["cards_per_match"] / ref["expected_cards_per_match"] - 1)
    return 0 if abs(pct) < REFEREE_NORMAL_PCT else _round5(pct)
