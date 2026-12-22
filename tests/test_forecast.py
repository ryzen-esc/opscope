"""Next-match forecasts: no peeking at the match being forecast, and settings that recover what the data does."""
import numpy as np
import pandas as pd
import pytest

from opscope.analytics import forecast as F


def _counts(rates: dict[str, list[float]], n: int = 12, cohort: str = "gc-2025") -> pd.DataFrame:
    """One map and side; each team plays once every ten days, at the given rate in each match."""
    return pd.DataFrame([{"cohort": cohort, "map": "m", "side": "defender", "what": "x", "team_id": t,
                          "day": 10.0 * i + j / 10, "k": round(r * n), "n": n}
                         for j, (t, rs) in enumerate(rates.items()) for i, r in enumerate(rs)])


def test_weights_halve_every_half_life():
    assert np.allclose(F.weights([0, 90, 180], 90), [1, .5, .25])
    assert np.allclose(F.weights([0, 500], None), [1, 1])


def test_blend_sits_between_the_record_and_typical_and_trusts_bigger_samples():
    small, large = F.blend(6, 8, .2, 12), F.blend(60, 80, .2, 12)
    assert .2 < small < large < .75


def test_forecast_counts_recent_matches_more(monkeypatch):
    monkeypatch.setattr(F, "forecast_model", lambda: {"params": {"odin": {"half_life_days": 30, "strength": 8, "carry": 1.0}}})
    late = [{"day": 0, "k": 0, "n": 12}, {"day": 100, "k": 10, "n": 12}]
    early = [{"day": 0, "k": 10, "n": 12}, {"day": 100, "k": 0, "n": 12}]
    assert F.forecast("odin", late, .1) > 10 / 24 > F.forecast("odin", early, .1)
    assert F.forecast("odin", late[::-1], .1) == F.forecast("odin", late, .1)  # order of the list doesn't matter
    assert F.forecast("marshal", late, .1) is None and F.forecast("odin", [], .1) is None


def test_walking_forward_never_sees_the_match_it_forecasts_or_later_ones():
    rates = {t: [.25] * 6 for t in "abcde"}
    before = F.walk("x", _counts(rates), 16)
    changed = _counts({**rates, "a": [.25] * 5 + [1.0]})  # only a's last match differs
    after = F.walk("x", changed, 16)
    key = [(r["base"], r["K"], r["N"], r["past"].tolist()) for r in before]
    assert key == [(r["base"], r["K"], r["N"], r["past"].tolist()) for r in after]
    assert sum(b["k"] != a["k"] for b, a in zip(before, after)) == 1  # what happened changed, what was known did not
    assert all((r["past"][:, 0] > 0).all() for r in before)


def test_typical_rate_leaves_the_team_itself_out():
    recs = F.walk("x", _counts({"a": [1.0] * 4, **{t: [.25] * 4 for t in "bcde"}}), 16)
    assert {r["base"] for r in recs if r["K"] == r["N"]} == {.25}


def test_habit_walk_finds_the_spot_from_earlier_matches_only():
    rows, on = [], []
    for j, p in enumerate(["p0", "p1", "p2", "p3"]):
        for i in range(3):
            day = 10.0 * i + j / 10
            on.append({"cohort": "gc-2025", "map": "m", "side": "defender", "player_id": p, "agent": "killjoy", "team_id": p, "day": day, "n": 10})
            for rnd in range(10):
                moved = p == "p3" and i == 2  # the last match: a different spot, 50 m away
                rows.append({"cohort": "gc-2025", "map": "m", "side": "defender", "player_id": p, "agent": "killjoy", "team_id": p,
                             "ability": "turret", "day": day, "round_num": rnd, "x": 5000.0 * moved + rnd, "y": 0.0})
    recs = F.walk_habits(pd.DataFrame(rows), pd.DataFrame(on))
    last = [r for r in recs if r["N"] == 20]
    assert len(last) == 4 and all(r["K"] == 20 and r["base"] == 1.0 for r in last)
    assert sorted(r["k"] for r in last) == [0, 10, 10, 10]  # the player who moved is scored a miss, not re-fitted


def test_settings_come_from_the_tuning_season_and_scores_from_the_others():
    rng = np.random.default_rng(1)

    def season(cohort, drift):
        recs = []
        for _ in range(400):
            true = rng.beta(2, 6)
            k = rng.binomial(20, true)
            now = true if not drift else .25
            recs.append({"kind": "operator", "cohort": cohort, "base": .25, "past": np.array([[10., k, 20.]]), "K": float(k),
                         "N": 20., "k": float(rng.binomial(12, now)), "n": 12.})
        return recs
    tuned, other = season(F.TUNE, False), season("vct-2025", False)
    a = F.fit(tuned + other)
    b = F.fit(tuned + season("vct-2025", True))
    assert a["params"] == b["params"]  # the test season can't influence the settings
    v = a["validation"]
    assert v["tested_on"] == ["vct-2025"] and v["all"]["matches"] == sum(F.flagged(r) for r in other)
    s = v["kinds"]["operator"]
    assert s["miss_forecast"] < min(s["miss_raw"], s["miss_typical"])


def test_a_small_cache_gets_no_forecast():
    assert F.fit(F.walk("operator", _counts({t: [.25] * 3 for t in "abcde"}), 16)) == {"params": {}, "validation": None}
    assert F.fit([]) == {"params": {}, "validation": None}


@pytest.mark.parametrize("kind,K,N,base,listed", [("operator", 0, 40, .2, True), ("plant", 0, 40, .5, False),
                                                  ("habit", 10, 20, .1, False), ("habit", 18, 20, .3, True)])
def test_scored_findings_follow_the_listing_rule(kind, K, N, base, listed):
    assert F.flagged({"kind": kind, "K": K, "N": N, "base": base}) is listed
