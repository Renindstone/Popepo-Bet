"""Frases sencillas del rendimiento: de los números de Sorpresas a «un 60 % mejor de lo esperado»."""

from datetime import timedelta

import pytest
from test_radar import AS_OF, s  # noqa: F401 - fixture
from test_weekly import KICKOFF, add_played, build_week, make_teams

from apuestas.services import plain, radar, weekly


def match(result: str, expected: float):
    return {"items": [{"item": "result", "actual": result, "expected": expected}, {"item": "goals", "actual": 1, "expected": 1.0}]}


@pytest.mark.parametrize("score, level", [(0.8, 2), (0.79, 1), (0.5, 1), (0.49, 0), (-0.49, 0), (-0.5, -1), (-0.8, -2)])
def test_nivel_de_un_dato(score, level):
    assert plain.level(score) == level


def test_nivel_del_resultado_solo_marca_sorpresas_y_tropiezos():
    assert plain.result_level(1, 0, 0.25) == 2 and plain.result_level(1, 0, 0.26) == 0
    assert plain.result_level(0, 1, 0.60) == -2 and plain.result_level(0, 1, 0.59) == 0
    assert plain.result_level(1, 1, 0.10) == 0


def test_con_menos_de_tres_partidos_no_hay_porcentaje():
    t = plain.points_trend([match("3-0", 0.5), match("2-0", 0.5)])
    assert t["verdict"] == "pocos" and t["pct"] is None and (t["points"], t["n"]) == (6, 2)


def test_porcentaje_de_puntos_frente_a_los_esperados():
    # 13 puntos con 8,3 esperados: +57 %, redondeado de 5 en 5
    t = plain.points_trend([match("1-0", 1.7)] * 4 + [match("1-1", 1.5)])
    assert t == {"n": 5, "points": 13, "expected": 8.3, "verdict": "mejor", "pct": 55}
    t = plain.points_trend([match("1-1", 1.0)] * 2 + [match("0-1", 1.0)] * 3)
    assert t["verdict"] == "peor" and t["pct"] == 60


def test_mas_del_doble_no_lleva_porcentaje():
    t = plain.points_trend([match("1-0", 0.8)] * 3)  # 9 de 2,4: un «275 % mejor» no dice nada
    assert t["verdict"] == "mejor" and t["pct"] is None


def test_diferencia_pequena_no_afirma_un_porcentaje():
    assert plain.points_trend([match("1-0", 0.9), match("1-1", 0.9), match("0-1", 0.9)])["verdict"] == "algo_mejor"
    assert plain.points_trend([match("1-1", 1.0), match("0-1", 1.0), match("0-1", 0.9)])["verdict"] == "algo_peor"
    igual = plain.points_trend([match("1-1", 1.1)] * 3)
    assert igual["verdict"] == "igual" and igual["pct"] is None


def test_sin_vara_del_resultado_no_cuenta_el_partido():
    assert plain.points_trend([{"items": [{"item": "goals", "actual": 3, "expected": 1.0}]}])["n"] == 0


def player_match(score, **items):
    return {"score": score, "items": [{"item": k, "actual": a, "expected": e, "score": sc} for k, (a, e, sc) in items.items()]}


def test_jugador_goles_y_asistencias_primero():
    p = plain.player_summary([player_match(3.8, shots=(5, 1.7, 0.93), shots_on_target=(3, 0.5, 0.98), goals=(2, 0.1, 0.99),
                                           assists=(1, 0.1, 0.9))])
    assert p["level"] == 2 and [(f["item"], f["actual"]) for f in p["facts"]] == [("goals", 2), ("assists", 1)]


def test_jugador_sin_goles_ensena_en_que_destaco():
    p = plain.player_summary([player_match(1.4, shots=(4, 1.5, 0.8), goals=(0, 0.2, -0.2), conceded=(0, 1.9, 0.85))])
    assert p["level"] == 1 and [f["item"] for f in p["facts"]] == ["conceded", "shots"]


def test_los_remates_a_puerta_no_se_repiten_como_remates():
    p = plain.player_summary([player_match(1.6, shots=(1, 0.3, 0.7), shots_on_target=(1, 0.1, 0.9))])
    assert [f["item"] for f in p["facts"]] == ["shots_on_target"]


def test_jugador_suma_sus_partidos_y_mide_la_media():
    p = plain.player_summary([player_match(1.0, goals=(1, 0.3, 0.7)), player_match(-0.4, goals=(1, 0.3, 0.7))])
    assert p["level"] == 0 and p["facts"] == [{"item": "goals", "actual": 2, "expected": 0.6}]


@pytest.mark.parametrize("ref, pct", [
    ({"matches": 47, "cards_per_match": 5.83, "expected_cards_per_match": 4.95}, 20),
    ({"matches": 68, "cards_per_match": 4.04, "expected_cards_per_match": 4.21}, 0),  # menos de un 10 %: lo normal
    ({"matches": 30, "cards_per_match": 3.0, "expected_cards_per_match": 4.0}, -25),
    ({"matches": 9, "cards_per_match": 8.0, "expected_cards_per_match": 4.0}, None),  # pocos partidos
    ({}, None),
])
def test_tarjetas_del_arbitro(ref, pct):
    assert plain.referee_cards_pct(ref) == pct


# --------------------------------------------------------------------------- en la semana y en el radar


def test_la_semana_lleva_nivel_tendencia_y_resumen(s):  # noqa: F811
    build_week(s)
    r = weekly.score_range(s, *weekly.week_bounds(KICKOFF.date() - timedelta(days=1)))
    arsenal = next(t for t in r["teams"] if t["name"] == "Arsenal")
    assert arsenal["trend"]["verdict"] == "pocos" and arsenal["trend"]["points"] == 3
    assert {i["item"]: i["level"] for i in arsenal["matches"][0]["items"]} == {"result": 0, "goals": 0, "corners": 1}
    saka = next(p for p in r["players"] if p["name"] == "Saka")
    assert saka["summary"]["facts"][0] == {"item": "goals", "actual": 2, "expected": 0.4}


def test_el_radar_y_sus_avisos_llevan_la_tendencia(s):  # noqa: F811
    a, b = make_teams(s, 2)
    for d in range(3):
        add_played(s, a, b, KICKOFF - timedelta(days=d), 1, 0, p_home=5.0, p_draw=4.0, p_away=1.6)
    r = radar.build(s, AS_OF)
    trend = next(x for x in r["racha"] if x["name"] == a.name)["trend"]
    assert trend["n"] == 3 and trend["points"] == 9 and trend["verdict"] == "mejor"
