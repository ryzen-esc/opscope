"""The JSON API: setup guidance without a cache, input checks, and (where the cache exists) every endpoint."""
import pytest
from starlette.testclient import TestClient

from opscope.api import _clean, create_app


BASE = "http://127.0.0.1"  # the app only answers its own host names (TestClient's default is "testserver")


@pytest.fixture
def client():
    return TestClient(create_app(), base_url=BASE)


def test_missing_cache_returns_setup_steps(tmp_path, monkeypatch, client):
    monkeypatch.setenv("OPSCOPE_CACHE", str(tmp_path))  # empty folder: no cache built yet
    from opscope.load import load
    load.cache_clear()
    try:
        r = client.get("/api/meta")
        assert r.status_code == 503
        body = r.json()
        assert body["error"] == "setup"
        assert any("opscope.ingest.build" in s for s in body["setup"])
    finally:
        load.cache_clear()


def test_clean_makes_numpy_and_nan_json_safe():
    import numpy as np
    import pandas as pd
    out = _clean({"a": np.int64(3), "b": np.float32(0.5), "c": float("nan"), "d": [np.bool_(True), pd.NA], 1: None})
    assert out == {"a": 3, "b": 0.5, "c": None, "d": [True, None], "1": None}


def test_static_front_end_is_served(tmp_path):
    (tmp_path / "index.html").write_text("<p>hi</p>")
    r = TestClient(create_app(tmp_path), base_url=BASE).get("/")
    assert r.status_code == 200 and "hi" in r.text
    assert r.headers["cache-control"] == "no-cache"  # browsers recheck the app's files, so updates show up


def test_foreign_host_is_refused(tmp_path):
    """DNS rebinding: a page whose hostname points at 127.0.0.1 must not be able to read the API or the front end."""
    (tmp_path / "index.html").write_text("<p>hi</p>")
    app = create_app(tmp_path)
    for base in ("http://127.0.0.1:8000", "http://localhost:8123", "http://127.0.0.1"):
        assert TestClient(app, base_url=base).get("/").status_code == 200
    bad = TestClient(app, base_url="http://attacker.example:8000")
    for path in ("/api/meta", "/api/report?team=79", "/api/operator?team=79&maps=haven", "/", "/index.html"):
        r = bad.get(path)
        assert r.status_code == 400, path
        assert "hi" not in r.text and "teams" not in r.text
    assert TestClient(app).get("/api/meta").status_code == 400  # TestClient's default "testserver" host too


def test_events_a_few_ms_apart_share_one_tick():
    import pandas as pd
    from opscope.present import _ticks
    f = pd.DataFrame({"game_id": ["g"] * 5 + ["h"], "round_num": [1, 1, 1, 1, 2, 1],
                      "t": [23.649, 23.65, 23.61, 30.0, 23.65, 23.65]})
    tick = {(g, r, t): k for g, r, t, k in _ticks(f).itertuples(index=False)}
    assert tick[("g", 1, 23.649)] == tick[("g", 1, 23.65)] == 23.6  # damage + kill 1 ms apart, across .x5
    assert tick[("g", 1, 23.61)] == 23.6 and tick[("g", 1, 30.0)] == 30.0
    assert tick[("g", 2, 23.65)] == tick[("h", 1, 23.65)] == 23.6  # other rounds and games start their own run


# ---- against the real local cache (skipped where it hasn't been built) --------------------------------

@pytest.fixture
def real(client):
    from opscope.ingest.build import cache_dir
    if not (cache_dir() / "games.parquet").exists():
        pytest.skip("no local cache (build it with python -m opscope.ingest.build)")
    return client


def test_bad_input_is_rejected(real):
    assert real.get("/api/report?team=nope").status_code == 404
    assert real.get("/api/operator?team=79&weapon=knife").status_code == 400
    assert real.get("/api/operator?team=79&side=middle").status_code == 400
    assert real.get("/api/utility?team=79&classes=bombs").status_code == 400
    assert real.get("/api/map/atlantis").status_code == 404


def test_every_endpoint_answers_with_the_documented_figures(real):
    meta = real.get("/api/meta").json()
    assert any(t["id"] == "79" for t in meta["teams"])
    assert real.get("/api/team/79/filters").json()["maps"]

    g = real.get("/api/map/haven").json()
    assert g["rings"] and len(g["sites"]) == 3 and set(g["spawns"]) == {"attacker", "defender"}
    assert g["spawns"]["attacker"][1] > g["spawns"]["defender"][1]  # turned so attackers start at the bottom

    rep = real.get("/api/report?team=79").json()
    assert rep["self_scout"] and rep["plan"] and rep["insights"]
    for ins in rep["insights"]:  # every finding carries its evidence
        assert ins["n"] >= ins["k"] >= 0 and ins["lo"] <= ins["rate"] <= ins["hi"]
    haven = next(i for i in rep["insights"] if i["category"] == "Operator" and i["map"] == "haven"
                 and i["side"] == "defender")
    assert (haven["k"], haven["n"], round(haven["base"], 2)) == (30, 80, 0.19)  # quoted in README/CLAUDE.md
    lotus_plants = next(p for p in rep["plants"] if p["map"] == "lotus")
    assert lotus_plants["peers"].startswith("typical") and all(s["base"] is not None for s in lotus_plants["sites"])

    op = real.get("/api/operator?team=79&weapon=operator&side=defender").json()
    assert op["maps"]["haven"]["gun_rounds"] == 30
    assert "93 of 96" in op["glance"][0]
    lotus = next(m for m in op["by_map"] if m["map"] == "lotus")
    assert (lotus["k"], lotus["n"]) == (2, 134)
    pos = op["maps"]["haven"]["positions"][0]
    assert {"at", "t", "round", "player", "area", "via", "what"} <= set(pos)
    assert all(p["what"] for p in op["maps"]["haven"]["positions"])  # every dot says what happened
    assert all(k["victim"] for k in op["maps"]["haven"]["kills"])
    info = op["rounds"][pos["round"]]  # every dot can say which round it came from
    assert info["map"] == "haven" and info["opponent"] and info["date"] and info["round_num"] >= 1

    ut = real.get("/api/utility?team=79&side=defender&classes=trap").json()
    lot = ut["maps"]["lotus"]
    assert lot["casts"] and lot["habits"] and lot["who"]
    assert any(c["phase"] == "buy" and c["t"] <= 0 for c in lot["casts"])  # pre-round setups play before 0:00
    assert ut["rounds"][lot["casts"][0]["round"]]["opponent"] and "area" in lot["casts"][0]
    assert len(lot["players"]) >= 5  # the whole roster, including players with no traps


def test_every_finding_carries_its_matches_and_a_forecast(real):
    for team in ("79", "97", "3429"):
        for i in real.get(f"/api/report?team={team}").json()["insights"]:
            assert sum(m["k"] for m in i["matches"]) == i["k"] and sum(m["n"] for m in i["matches"]) == i["n"], i["text"]
            assert [m["date"] for m in i["matches"]] == sorted(m["date"] for m in i["matches"])
            assert 0 <= i["next"] <= 1
    odin = next(i for i in real.get("/api/report?team=97").json()["insights"]
                if i["map"] == "lotus" and i["side"] == "defender" and i["tags"].get("weapon") == "odin")
    spring, late = ([m for m in odin["matches"] if (m["date"] < "2025-08-01") is early] for early in (True, False))
    # Quoted in the README and the demo script: they took it up in August, so the season rate undersells it.
    assert [(sum(m["k"] for m in ms), sum(m["n"] for m in ms)) for ms in (spring, late)] == [(0, 50), (47, 67)]
    assert round(odin["next"], 2) == 0.53 > odin["rate"]


def test_forecasts_beat_both_simple_guesses_on_seasons_they_were_not_tuned_on(real):
    f = real.get("/api/method").json()["forecast"]
    assert f["tuned_on"] not in f["tested_on"] and len(f["tested_on"]) == 2
    for x in [f["all"], *f["kinds"]]:
        assert x["miss_forecast"] < min(x["miss_raw"], x["miss_typical"])
    assert [round(f["all"][k], 2) for k in ("miss_forecast", "miss_raw", "miss_typical")] == [0.20, 0.25, 0.24]


def test_every_finding_is_clear_of_the_typical_team(real):
    # 0 of n vs a typical 0% used to slip through as a "Rarely buy" finding (Wilson rounding at k = 0)
    for team in ("79", "96", "97"):
        for ins in real.get(f"/api/report?team={team}").json()["insights"]:
            assert ins["base"] < ins["lo"] or ins["base"] > ins["hi"], (team, ins["k"], ins["n"], ins["base"])


def test_every_plan_item_links_its_own_finding(real):
    # Findings can share map, side, category, k and n (Operator and Odin both 0 of 44, two abilities of one
    # player); the plan carries the exact position so the PLAN tag and advice land on the right card.
    key = lambda x: (x["map"], x["side"], x["category"], x["k"], x["n"])  # the old, non-unique match
    collisions = 0
    for team in ("79", "96", "97", "1611"):  # 1611: plans 1 and 2 share that key
        rep = real.get(f"/api/report?team={team}").json()
        for p in rep["plan"]:
            assert 0 <= p["index"] < len(rep["insights"]), (team, p["headline"])
            assert rep["insights"][p["index"]] == p["evidence"], (team, p["headline"])
            first = next(i for i, x in enumerate(rep["insights"]) if key(x) == key(p["evidence"]))
            collisions += first != p["index"]
        assert len({p["index"] for p in rep["plan"]}) == len(rep["plan"])
    assert collisions  # the teams above include a case the old key got wrong


def test_operator_counts_distinct_gun_rounds(real):
    # NRG has rounds with two Operator holders: per-map counts and "Survived" must count each round once,
    # so the HUD, the < 8 note and the "seen" panel agree with the rate-by-map rows and the headline k.
    op = real.get("/api/operator?team=97&weapon=operator&side=defender").json()
    for row in op["by_map"]:
        assert op["maps"][row["map"]]["gun_rounds"] == row["k"], row["map"]
    assert op["kept"]["n"] == op["rate"]["k"] and op["kept"]["k"] <= op["kept"]["n"]


def test_zero_gun_sentence_uses_the_right_article(real):
    op = real.get("/api/operator?team=79&weapon=operator&side=attacker&opponents=1079").json()
    assert op["rate"]["k"] == 0
    assert "never had an Operator" in op["glance"][0]


def test_rounds_carry_their_full_start_time(real):
    # "Round k of n here" counts oldest first; with only the date, two games on one map on the same UTC day
    # were ordered by game id. The full start time sorts them (ISO UTC strings sort as text).
    ut = real.get("/api/utility?team=1079&side=defender").json()
    rounds = [r for r in ut["rounds"] if r["map"] == "split"]
    assert rounds and all(r["started"] and r["started"][:10] == r["date"] for r in rounds)
    by_day = {}
    for r in rounds:
        by_day.setdefault(r["date"], set()).add((r["started"], r["game"]))
    assert any(len(g) > 1 for g in by_day.values())  # the case that used to fall back to the game id
    assert all(len({s for s, _ in g}) == len(g) for g in by_day.values())  # and the start time tells them apart


def test_one_dot_per_moment(real):
    # GRID logs some kills 1 ms after their damage (9.499 dmg, 9.500 kill): both show as 0:09.5, so they are one
    # moment, not two stacked dots ("hit X for 150" and "killed X" with no damage).
    op = real.get("/api/operator?team=79&weapon=operator&side=defender").json()
    for name, m in op["maps"].items():
        keys = [(p["round"], p["t"], p["player"]) for p in m["positions"]]
        assert len(keys) == len(set(keys)), name


def test_early_setup_is_sent_per_map(real):
    # The web app never sends `maps` (the map is a view control), so the early-setup summary has to come per map.
    from opscope.analytics.operator import Scope, operator_report
    op = real.get("/api/operator?team=79&weapon=operator&side=defender").json()
    a = op["maps"]["haven"]["aggression"]
    want = operator_report(Scope(team_id="79", weapon="operator", side="defender", maps=("haven",))).aggression_summary()
    assert a["n"] == want["n"] >= 8 and abs(a["percentile"] - want["percentile"]) < 1e-9
    assert all(m["aggression"] is None for m in op["maps"].values() if m["gun_rounds"] < 8)


def test_early_setup_reads_forward_on_both_sides(real):
    # Aggression runs 0 (defender spawn) to 1 (attacker spawn): forward is higher on defense, lower on attack.
    # "Further forward than X% of other teams' setups" must follow that, and both sides together mean nothing.
    seen = 0
    for team, weapon in (("79", "operator"), ("97", "operator"), ("55258", "outlaw")):
        for side in ("attacker", "defender"):
            op = real.get(f"/api/operator?team={team}&weapon={weapon}&side={side}").json()
            for m in op.get("maps", {}).values():
                a = m["aggression"]
                if not a or a["median"] == a["league_median"]:
                    continue
                forward = a["median"] < a["league_median"] if side == "attacker" else a["median"] > a["league_median"]
                assert (a["percentile"] >= 0.5) == forward, (team, side, a)
                seen += side == "attacker"
        both = real.get(f"/api/operator?team={team}&weapon={weapon}&side=both").json()
        assert all(m["aggression"] is None for m in both.get("maps", {}).values())
    assert seen  # at least one attack-side block was checked


def test_filters_that_leave_no_games_return_an_empty_report(real):
    # Pins the payload contract the dashboard's empty branch reads (the crash itself was in dashboard.js, which
    # read rep.pool before rep.empty; that fix was checked by hand in the browser). An empty report carries only
    # team, name, self_scout and empty, and the Filters drawer's options still load so the filters can be cleared.
    rep = real.get("/api/report?team=79&patches=0.01").json()
    assert rep["empty"] is True and rep["team"] == "79" and rep["name"] and rep["self_scout"] is True
    assert "pool" not in rep and "insights" not in rep
    tf = real.get("/api/team/79/filters").json()
    assert tf["opponents"] and tf["events"] and tf["patches"]
    assert real.get("/api/operator?team=79&side=defender&patches=0.01").json()["empty"] is True
    assert real.get("/api/utility?team=79&side=defender&patches=0.01").json()["empty"] is True


def test_base_label_names_a_pooled_comparison():
    # The card and evidence bar said "typical team" even when the rate was pooled over all other rounds
    from opscope.present import base_label
    assert base_label("typical VCT 2025 team") == "typical team"
    assert base_label("typical Game Changers 2026 player") == "typical player"
    assert base_label("all other Game Changers 2026 rounds") == "all other rounds"
    assert base_label("all other VCT 2025 plants") == "all other plants"
    assert base_label("other teams") == "other teams"


def test_every_finding_says_what_its_comparison_is(real):
    pooled = 0
    for team in ("79", "3429"):
        for ins in real.get(f"/api/report?team={team}").json()["insights"]:
            pooled += ins["peers"].startswith("all other")
            assert ins["base_label"].split()[0] == ins["peers"].split()[0], (team, ins["peers"], ins["base_label"])
    assert pooled  # Cloud9 GC has at least one pooled comparison (Operator on attack on Summit)


def test_map_pool_compares_each_side_with_the_typical_team(real):
    rep = real.get("/api/report?team=79").json()
    for m in rep["pool"]:
        assert len(m["history"]) == m["games"] == sum(c["games"] for c in m["comps"])
        assert sum(h["won"] for h in m["history"]) == m["wins"]
        assert all(len(c["agents"]) == 5 for c in m["comps"])
        assert m["pis_n"] <= 2 * m["games"] and 0 <= m["pis_won"] <= m["pis_n"]
        for side, pre in (("attacker", "atk"), ("defender", "def")):
            s = m["sides"][side]
            assert (s["k"], s["n"]) == (m[f"{pre}_won"], m[f"{pre}_n"])  # the same rounds as the record
            assert s["base"] is not None and s["peers"] == "typical VCT 2025 team"
            # called out by the same rule as a tendency: the 95% range clear of the typical rate, 8+ rounds
            clear = s["n"] >= 8 and (s["lo"] > s["base"] or s["hi"] < s["base"])
            assert (s["stands"] is not None) == clear, (m["map"], side, s)
    haven = next(m for m in rep["pool"] if m["map"] == "haven")["sides"]["attacker"]
    assert (haven["k"], haven["n"], haven["stands"]) == (62, 92, "above")
    # an opponent filter narrows the team's games, not the league it is compared with
    nrg = real.get("/api/report?team=79&opponents=97").json()
    lotus = next(m for m in nrg["pool"] if m["map"] == "lotus")
    assert all(h["opp"] == "97" for h in lotus["history"])
    full = next(m for m in rep["pool"] if m["map"] == "lotus")
    assert lotus["sides"]["attacker"]["base"] == full["sides"]["attacker"]["base"]


def test_method_page_carries_the_documented_figures(real):
    m = real.get("/api/method").json()
    assert m["pipeline"]["rollbacks"] == 13255  # quoted in README/CLAUDE.md
    lm = m["landing"]
    assert (lm["median_cast_m"], lm["median_model_m"], lm["test_series"]) == (21.3, 6.9, 171)
    assert len(lm["by_ability"]) == lm["abilities"] and all(a["n"] > 0 for a in lm["by_ability"])
    assert 0 < lm["pairs"] < lm["throws"]  # most throws hurt nobody: that is why the landing is estimated
    ex = m["example"]  # the worked example is a real finding, with everything the evidence bar needs
    assert (ex["map"], ex["side"], ex["k"], ex["n"]) == ("haven", "defender", 30, 80)
    assert ex["lo"] <= ex["rate"] <= ex["hi"] and (ex["base"] < ex["lo"] or ex["base"] > ex["hi"])
    assert m["rules"]["min_sample"] == 8 and m["rules"]["eco_below"] < m["rules"]["full_from"]


def test_recent_form_orders_maps_by_start_time(real):
    # A series' maps share a date: sorting by date alone put Corrode after Lotus on Aug 30 and showed Aug 21's Corrode
    # (11th) instead of its Lotus (10th). Each game carries its full start, which the strip sorts on.
    pool = real.get("/api/report?team=79").json()["pool"]
    games = sorted(((g["started"], p["map"]) for p in pool for g in p["history"]), reverse=True)
    assert [m for _, m in games[:10]] == ["lotus", "corrode", "haven", "icebox", "haven",
                                          "lotus", "icebox", "corrode", "lotus", "haven"]
    for p in pool:
        assert [g["started"] for g in p["history"]] == sorted((g["started"] for g in p["history"]), reverse=True)
        assert all(g["started"].startswith(g["date"]) for g in p["history"])


def test_overlaid_rounds_say_how_many_maps_they_come_from(real):
    # 134 rounds on one map read as one game (Eli's review): every overlay carries its maps and dates.
    ut = real.get("/api/utility?team=79&side=defender&classes=trap").json()["maps"]["lotus"]
    assert ut["rounds"] == 134 and ut["span"] == {"games": 13, "first": "2025-01-18", "last": "2025-08-30"}
    op = real.get("/api/operator?team=79&weapon=operator&side=defender").json()["maps"]["lotus"]
    assert op["span"] == ut["span"]  # same rounds, same maps
    pool = next(p for p in real.get("/api/report?team=79").json()["pool"] if p["map"] == "lotus")
    assert len(pool["history"]) == op["span"]["games"]


def test_rounds_name_who_bought_the_gun(real):
    # Pearl vs FURIA, map round 11: OXY bought the Operator, mitch got both kills with it (Eli's review). The page can
    # only say it changed hands if each round names its buyers and each kill its shooter.
    op = real.get("/api/operator?team=79&weapon=operator&side=defender").json()
    i = next(i for i, r in enumerate(op["rounds"]) if r and r["map"] == "pearl" and r["date"] == "2025-04-12" and r["round_num"] == 11)
    assert op["rounds"][i]["buyers"] == ["OXY"]
    assert [k["player"] for k in op["maps"]["pearl"]["kills"] if k["round"] == i] == ["mitch", "mitch"]
