from apuestas.models import distributions as dist
from apuestas.services.match_model import MatchModel

BETS = [("1x2", "home", None), ("dnb", "away", None), ("ah", "away", -0.75), ("eh", "draw", -1.0),
        ("ou_goals", "over", 2.25), ("ou_goals_home", "under", 1.5), ("ah_corners", "away", 1.5),
        ("1x2_corners", "home", None), ("ou_corners", "over", 9.5), ("ou_corners_away", "under", 4.5)]


def _model() -> MatchModel:
    return MatchModel(1, 2, 1.6, 1.1, -0.05, {"corners": (5.4, 4.3)}, {"corners": 0.05}, {"corners": 0.02})


def test_shared_distributions_give_the_same_as_a_new_model(monkeypatch):
    fresh = [_model().outcome(*b) for b in BETS]
    calls = []
    real = dist.diff_pmf_from_matrix
    monkeypatch.setattr(dist, "diff_pmf_from_matrix", lambda mat: calls.append(1) or real(mat))
    mm = _model()
    # Dos vueltas y el resumen en medio: si alguien modificara las distribuciones guardadas, la segunda cambiaría
    assert [mm.outcome(*b) for b in BETS] == fresh
    summary = mm.summary()
    assert [mm.outcome(*b) for b in BETS] == fresh
    assert mm.summary() == summary == _model().summary()
    assert len(calls) == 2  # una por modelo: mm y el del último resumen
    assert mm._stat_pmfs("corners") is mm._stat_pmfs("corners")
