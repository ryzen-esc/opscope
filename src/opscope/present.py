"""What each page shows, as plain JSON-ready dicts (no UI code). The web front end draws these; the API serves them.

Rules every page follows:
- every finding carries its sample (k of n), its 95% range and the typical-team rate it is compared with;
- positions, kills, casts and habit spots are given in the map frame (`geometry.to_view`), with time `t` (seconds
  after the buy phase; negative = before it) and a round index, so the front end can scrub through a round;
- category labels shown to users: Gun choice / Utility habit / Plant site.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from functools import cache, lru_cache

import numpy as np
import pandas as pd

from opscope.analytics.antistrat import game_plan
from opscope.analytics.forecast import KIND_LABELS, forecast_model
from opscope.analytics.insights import Insight, map_pool, map_sides, plant_sites, pretty, team_insights
from opscope.analytics.landing import add_landings, landing_model
from opscope.analytics.operator import (SETUP_WINDOW, Scope, _filter_rounds, league_scope, map_aggression, operator_report,
                                       season_weighted_rate, team_rounds)
from opscope.analytics.roster import latest_roster, lineups_in, short_event
from opscope.analytics.stats import MIN_SAMPLE, of, pct, wilson
from opscope.analytics.utility import SPOT_RADIUS_CM, UtilityScope, utility_report
from opscope.geometry import map_geometry, to_view
from opscope.load import CLOUD9_TEAMS, cohort_label, load, peer_group, player_names, team_games_events, team_loadouts
from opscope.zones import nearest_callout, sites

CATEGORY_LABELS = {"Operator": "Gun choice", "Utility": "Utility habit", "Attack": "Plant site"}
SIDE_WORD = {"attacker": "attack", "defender": "defense"}
# One-click teams for a first look: Cloud9 (self-scout) and its main VCT Americas 2025 rivals. IDs, not names.
QUICK_PICKS = {"79": "Cloud9 · self-scout", "97": "NRG", "1079": "Sentinels", "96": "G2 Esports", "3429": "Cloud9 GC"}
WEAPONS = {"operator": "Operator", "odin": "Odin", "outlaw": "Outlaw", "marshal": "Marshal"}
UTIL_CLASSES = {"trap": "Traps & setups", "recon": "Recon", "smoke": "Smokes", "stall": "Stalls", "flash": "Flashes"}
HABIT_MIN_SHARE = 0.4  # a placement counts as a habit spot on the Utility page at 40%+ of rounds on the agent
AIM_CM = 900           # length of an aim-direction line, in game units


# ---- helpers ---------------------------------------------------------------------------------------

def _r(v, nd: int = 1):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), nd)


def _view(map_name: str, x, y) -> tuple[np.ndarray, np.ndarray]:
    u, v = to_view(map_name, np.asarray(x, float), np.asarray(y, float))
    return np.round(u, 1), np.round(v, 1)


def plain(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html)


@cache
def team_labels() -> dict[str, str]:
    """team_id -> label, Cloud9 eras first, then every other team by name."""
    d = load()
    names = d.teams.set_index("team_id")["name"].to_dict()
    ids = set(d.games["team1_id"]) | set(d.games["team2_id"])
    others = sorted((i for i in ids if i not in CLOUD9_TEAMS), key=lambda i: str(names.get(i, i)).lower())
    return {**CLOUD9_TEAMS, **{i: str(names.get(i, i)) for i in others}}


def team_name(team_id: str) -> str:
    return team_labels().get(team_id, team_id)


def base_label(peers: str) -> str:
    """Short name for the comparison rate on a card or evidence bar: "typical team" or "typical player", or, when the
    rate is pooled (too few teams for a typical one), "all other rounds" / "all other plants"."""
    words = peers.split()
    if len(words) >= 2 and words[0] == "typical":
        return f"typical {words[-1]}"
    if len(words) >= 3 and words[:2] == ["all", "other"]:
        return f"all other {words[-1]}"
    return peers


def insight_json(i: Insight) -> dict:
    lo, hi = wilson(i.k, i.n)
    tags = {k: (v if isinstance(v, (str, int, float, bool)) or v is None else str(v)) for k, v in i.tags.items()}
    at = None
    if "x" in tags and "y" in tags:
        u, v = _view(i.map, [tags.pop("x")], [tags.pop("y")])
        at = [float(u[0]), float(v[0])]
    return {"category": i.category, "label": CATEGORY_LABELS.get(i.category, i.category), "map": i.map,
            "side": i.side, "text": i.text, "k": i.k, "n": i.n, "unit": i.unit, "sample": i.sample,
            "rate": _r(pct(i.k, i.n), 4), "lo": _r(lo, 4), "hi": _r(hi, 4), "base": _r(i.league_rate, 4),
            "peers": i.peers, "base_label": base_label(i.peers), "departed": i.departed, "at": at, "tags": tags,
            "next": _r(i.next_rate, 4),
            "matches": [{"date": m["started"][:10], "opp": team_name(m["opp"]), "k": m["k"], "n": m["n"]}
                        for m in i.matches]}


# ---- meta: teams, filters, data summary --------------------------------------------------------------

def meta() -> dict:
    from opscope.ingest.build import cache_dir
    d = load()
    started = d.games["started_at"].dropna().str[:10]
    rep_path = cache_dir() / "ingest_report.json"
    rep = json.loads(rep_path.read_text()) if rep_path.exists() else {}
    rows, totals = rep.get("table_rows", {}), rep.get("totals", {})
    labels = team_labels()
    val = landing_model()["validation"]
    return {
        "teams": [{"id": k, "name": v, "self_scout": k in CLOUD9_TEAMS} for k, v in labels.items()],
        "quick_picks": [{"id": k, "label": v} for k, v in QUICK_PICKS.items() if k in labels],
        "summary": {"series": int(d.games["series_id"].nunique()), "maps": len(d.games),
                    "rounds": int(d.rounds["played"].sum()), "first": started.min(), "last": started.max()},
        "pipeline": {"series": rep.get("built_series", 0), "events": totals.get("events", 0),
                     "rollbacks": totals.get("rollback_applied", 0),
                     "cancelled_maps": totals.get("rolled_back_games", 0), "rounds": rows.get("rounds", 0),
                     "maps": rows.get("games", 0), "casts": rows.get("casts", 0),
                     "precise_share": _r(totals.get("casts_supplemented", 0) / max(rows.get("casts", 1), 1), 4)},
        "rules": {"min_sample": MIN_SAMPLE, "spot_radius_m": SPOT_RADIUS_CM // 100, "habit_min_share": HABIT_MIN_SHARE,
                  "setup_window_s": SETUP_WINDOW},
        "landing": {"median_model_m": val.get("median_model_m"), "median_cast_m": val.get("median_cast_m"),
                    "test_series": val.get("test_series")},
        "weapons": WEAPONS, "util_classes": UTIL_CLASSES, "categories": CATEGORY_LABELS,
    }


@cache
def method() -> dict:
    """How it works: the pipeline numbers, the rules, the landing check and one real finding to read as an example."""
    from opscope.analytics.operator import ECO_BELOW, FULL_FROM
    from opscope.analytics.stats import TYPICAL_MIN_ROUNDS, TYPICAL_MIN_TEAMS
    from opscope.zones import SITE_RADIUS_CM
    m = meta()
    lm = landing_model()
    val = lm["validation"]
    rep = report(Scope(team_id="79", side=None))
    ins = rep.get("insights", [])
    example = next((i for i in ins if i["category"] == "Operator" and i["map"] == "haven" and i["side"] == "defender"),
                   ins[0] if ins else None)
    return {
        "pipeline": m["pipeline"], "summary": m["summary"],
        "example": example, "example_team": rep.get("name"),
        "rules": {**m["rules"], "typical_min_rounds": TYPICAL_MIN_ROUNDS, "typical_min_teams": TYPICAL_MIN_TEAMS,
                  "site_radius_m": SITE_RADIUS_CM // 100, "eco_below": ECO_BELOW, "full_from": FULL_FROM},
        # How the next-match forecasts did in seasons they weren't tuned on (None on a cache too small to check).
        "forecast": _track_record(),
        "sites": {"plants": len(plant_sites()), "maps": len(sites())},
        # Every throw of an ability with an estimate, against the ones that hurt someone (the only ones whose landing is known).
        "landing": {"pairs": lm["pairs"], "abilities": len(lm["model"]),
                    "throws": int(load().casts["ability"].isin(list(lm["model"])).sum()), "test_series": val["test_series"],
                    "test_casts": val["test_casts"], "median_cast_m": val["median_cast_m"],
                    "median_fixed_m": val["median_fixed_m"], "median_model_m": val["median_model_m"],
                    "by_ability": [{"ability": pretty(a), **v} for a, v in sorted(val["abilities"].items())]},
    }


def _track_record() -> dict | None:
    fm = forecast_model()
    v = fm["validation"]
    if not v:
        return None
    kinds = [{"kind": KIND_LABELS[k], **v["kinds"][k]} for k in KIND_LABELS if k in v["kinds"]]
    return {**v, "tuned_on": cohort_label([v["tuned_on"]]), "tested_on": [cohort_label([c]) for c in v["tested_on"]],
            "kinds": sorted(kinds, key=lambda x: -(x["avg_raw"] or 0))}


def team_filters(team_id: str) -> dict:
    """Options for the filter bar: maps played, opponents, patches and events (with counts)."""
    tr = team_rounds()
    mine = tr[tr["team_id"] == team_id]
    map_counts = mine.drop_duplicates(["game_id"])["map"].value_counts()
    opp = mine["opp_id"].value_counts()
    return {"team": team_id, "name": team_name(team_id), "self_scout": team_id in CLOUD9_TEAMS,
            "maps": [{"map": m, "games": int(n)} for m, n in map_counts.items()],
            "opponents": [{"id": i, "name": team_name(i), "rounds": int(n)} for i, n in opp.items()],
            "patches": sorted(mine["patch"].dropna().unique().tolist()),
            "events": sorted(mine["event"].dropna().unique().tolist()),
            "games": int(mine["game_id"].nunique()), "series": int(mine["series_id"].nunique())}


def geometry(map_name: str) -> dict:
    return map_geometry(map_name)


# ---- scouting report ----------------------------------------------------------------------------------

@lru_cache(maxsize=32)
def _insights(scope: Scope) -> list[Insight]:
    return team_insights(scope)


def _plants(team_id: str, map_name: str, f: Scope, items: list[Insight]) -> dict:
    """Where the team plants on one map, per site, vs other teams in its tier and season."""
    tr = _filter_rounds(team_rounds(), Scope(team_id=team_id, side="attacker", maps=(map_name,),
                                             opponents=f.opponents, patches=f.patches, events=f.events))
    lg_s = league_scope(Scope(team_id=team_id, side="attacker", maps=(map_name,), patches=f.patches,
                              events=f.events), tr)
    lg = _filter_rounds(team_rounds(), lg_s)
    keys = ["game_id", "round_num"]
    pl = plant_sites()[keys + ["site"]]
    team_pl = tr.merge(pl, on=keys)
    lg_pl = lg[lg["team_id"] != team_id].merge(pl, on=keys)
    rows, peers = [], set()
    for s in sites().get(map_name, []):
        k, n = int((team_pl["site"] == s["name"]).sum()), len(team_pl)
        lo, hi = wilson(k, n)
        # Same comparison as the plant-site tendencies: the typical other team in the same tier and season.
        base, method = (season_weighted_rate(team_pl, lg_pl.assign(hit=lg_pl["site"] == s["name"]), "hit",
                                             min_rounds=MIN_SAMPLE) if n and len(lg_pl) else (None, None))
        if method:
            peers.add(f"typical {cohort_label(lg_s.cohorts)} team" if method == "typical team"
                      else f"all other {cohort_label(lg_s.cohorts)} plants")
        rows.append({"site": s["name"], "k": k, "n": n, "rate": _r(pct(k, n), 4), "lo": _r(lo, 4), "hi": _r(hi, 4),
                     "base": _r(base, 4)})
    return {"map": map_name, "attack_rounds": len(tr), "planted": len(team_pl), "sites": rows,
            "peers": " / ".join(sorted(peers)) or f"typical {cohort_label(lg_s.cohorts)} team",
            "tendencies": sum(1 for i in items if i.map == map_name)}


def _pool_entry(row: dict, f: Scope, items: list[Insight]) -> dict:
    """One map of the pool: record, round wins per side vs the typical team, pistols, every game and the comps."""
    tid, m = f.team_id, row["map"]
    out = {k: (int(v) if k != "map" else v) for k, v in row.items()}
    sides = {}
    for side, d in map_sides(f, m).items():
        lo, hi = wilson(d["k"], d["n"])
        rate = pct(d["k"], d["n"])
        # Same rule as a tendency: called out only when the 95% range clears the typical rate, with enough rounds.
        stands = (None if d["base"] is None or d["n"] < MIN_SAMPLE else
                  "above" if lo > d["base"] else "below" if hi < d["base"] else None)
        peers = (f"typical {cohort_label(d['cohorts'])} team" if d["method"] == "typical team"
                 else f"all other {cohort_label(d['cohorts'])} rounds")
        sides[side] = {"k": d["k"], "n": d["n"], "rate": _r(rate, 4), "lo": _r(lo, 4), "hi": _r(hi, 4),
                       "base": _r(d["base"], 4), "peers": peers, "base_label": base_label(peers), "stands": stands}
    out["sides"] = sides
    tr = _filter_rounds(team_rounds(), Scope(team_id=tid, side=None, maps=(m,), opponents=f.opponents,
                                             patches=f.patches, events=f.events))
    ids = tr["game_id"].unique()
    g = load().games
    g = g[g["game_id"].isin(ids)].sort_values("started_at", ascending=False)
    first = g["team1_id"] == tid
    # started: the full UTC start (ISO, sorts as text), so maps played on the same day keep their order across maps.
    out["history"] = [{"date": str(d)[:10], "started": str(d), "opp": str(o), "opp_name": team_name(str(o)), "us": int(u), "them": int(t),
                       "won": w == tid, "event": short_event(str(e))}
                      for d, o, u, t, w, e in zip(g["started_at"], np.where(first, g["team2_id"], g["team1_id"]),
                                                  np.where(first, g["team1_score"], g["team2_score"]),
                                                  np.where(first, g["team2_score"], g["team1_score"]),
                                                  g["winner_team_id"], g["event"])]
    lo_ = team_loadouts(tid)
    lo_ = lo_[lo_["game_id"].isin(ids)]
    # Agents as of each map's first round: a comp is the team's five agents.
    first_round = lo_[lo_["round_num"] == lo_.groupby("game_id")["round_num"].transform("min")]
    comps = first_round.groupby("game_id")["agent"].apply(lambda a: tuple(sorted(a.dropna().str.title()))).value_counts()
    out["comps"] = [{"agents": list(c), "games": int(n)} for c, n in comps.items()]
    out["tendencies"] = sum(1 for i in items if i.map == m)
    return out


def _position(ins: Insight, items: list[Insight]) -> int:
    """Where a plan item's finding sits in the full list, so the front end can link the exact one.

    Different findings can share map, side, category and counts, so match the object itself
    (game_plan hands back the same Insight objects); fall back to equality, then -1 (no link).
    """
    j = next((j for j, x in enumerate(items) if x is ins), None)
    if j is None:
        j = next((j for j, x in enumerate(items) if x == ins), -1)
    return j


@lru_cache(maxsize=32)
def report(scope: Scope) -> dict:
    """The scouting report: dossier header, game plan, every tendency, map pool and per-map plants."""
    tid = scope.team_id
    self_scout = tid in CLOUD9_TEAMS
    pool = map_pool(scope)
    if pool.empty:
        return {"team": tid, "name": team_name(tid), "self_scout": self_scout, "empty": True}
    cohorts = _filter_rounds(team_rounds(), Scope(team_id=tid, side=None))["cohort"].dropna().unique()
    roster = latest_roster(tid)
    notes = []
    if roster:
        notes.append(f"Roster as of their last match in the data ({short_event(roster.event)}, {roster.last_match}).")
        n_lineups = lineups_in(tid, _filter_rounds(team_rounds(), scope)["event"].unique())
        if n_lineups > 1:
            notes.append(f"The data covers {n_lineups} lineups; filter by Event to focus on one. Tendencies about "
                         f"players who left are kept out of the game plan.")
    notes.append(f"Compared with other {peer_group(cohorts)} teams, each season with itself; covers both sides.")
    items = _insights(scope)
    plan = game_plan(items, self_scout=self_scout, limit=8)
    games, wins = int(pool["games"].sum()), int(pool["wins"].sum())
    return {
        "team": tid, "name": team_name(tid), "self_scout": self_scout, "empty": False,
        "peers": peer_group(cohorts), "roster": list(roster.names) if roster else [],
        "notes": notes,
        "record": {"games": games, "wins": wins,
                   "atk_won": int(pool["atk_won"].sum()), "atk_n": int(pool["atk_n"].sum()),
                   "def_won": int(pool["def_won"].sum()), "def_n": int(pool["def_n"].sum()),
                   "most_played": pool.iloc[0]["map"], "most_played_games": int(pool.iloc[0]["games"])},
        "plan_title": "Habits most worth varying" if self_scout else f"Things to know about {team_name(tid)}",
        "plan": [{"headline": s.headline, "detail": s.detail, "phase": s.phase, "evidence": insight_json(s.evidence),
                  "index": _position(s.evidence, items)}
                 for s in plan],
        "insights": [insight_json(i) for i in items],
        "pool": [_pool_entry(row, scope, items) for row in pool.to_dict("records")],
        "plants": [_plants(tid, m, scope, items) for m in pool["map"]],
        "rule": f"Ranked by how far each is from the typical team. A tendency is listed only when its 95% range "
                f"doesn't overlap the comparison rate, with at least {MIN_SAMPLE} rounds.",
    }


# ---- Operator profiler ---------------------------------------------------------------------------------

def _round_index(df: pd.DataFrame, index: dict) -> list[int]:
    out = []
    for g, r in zip(df["game_id"], df["round_num"]):
        out.append(index.setdefault((g, int(r)), len(index)))
    return out


def _weapon(w) -> str:
    return "weapon" if w is None or w != w or w == "unknown" else pretty(w)


TICK_GAP = 0.005  # s: events logged this close together are one moment


def _ticks(*frames: pd.DataFrame) -> pd.DataFrame:
    """Map every raw (game, round, t) to the tick it is shown at: runs of times less than TICK_GAP apart share
    the first one's time, rounded to 0.1 s."""
    k = ["game_id", "round_num", "t"]
    t = pd.concat([f[k] for f in frames]).drop_duplicates().sort_values(k, ignore_index=True)
    new = ((t["t"].diff() > TICK_GAP) | t["game_id"].ne(t["game_id"].shift())
           | t["round_num"].ne(t["round_num"].shift()))
    return t.assign(tick=t["t"].where(new).ffill().round(1))


def _to_tick(f: pd.DataFrame, tick: pd.DataFrame) -> pd.DataFrame:
    return f.merge(tick, on=["game_id", "round_num", "t"], how="left").drop(columns="t").rename(columns={"tick": "t"})


def _moments(pos: pd.DataFrame, team_id: str) -> pd.DataFrame:
    """Merge a holder's recorded positions into moments (same round and shown time) and say what happened in each.

    A trade puts several events on one spot at one time (the holder's kill and the hit they took), so one dot
    carries every line: "killed novaa with the Operator (150 dmg)", "took 40 from novaa's Vandal".
    """
    if pos.empty:
        return pos.assign(via=[], what=[])
    names = player_names()
    keys = ["game_id", "round_num", "t"]
    # Group on the time shown (0.1 s): GRID sometimes logs a kill 1 ms after its damage, and the two belong to
    # one moment ("killed X with the Operator (150 damage)"), not two stacked dots. Times within TICK_GAP of each
    # other share the tick of the first, so a pair straddling a rounding boundary (23.649 / 23.650) stays one
    # moment. The dot sits at the first position logged in that tick (a cast and a hit can be a metre apart).
    games = pos["game_id"].unique()
    e, c = team_games_events(team_id)
    e = e[e["game_id"].isin(games)][keys + ["kind", "actor_id", "target_id", "weapon", "damage"]]
    c = c[c["game_id"].isin(games)][keys + ["player_id", "ability"]]
    tick = _ticks(pos, e, c)
    pos, e, c = (_to_tick(f, tick) for f in (pos.sort_values(keys, kind="stable"), e, c))
    who = pos[keys + ["player_id"]].drop_duplicates()
    lines: dict[tuple, list[str]] = {}

    def add(key, text):
        lines.setdefault(key, []).append(text)

    out = e.merge(who.rename(columns={"player_id": "actor_id"}), on=keys + ["actor_id"])
    for (g, rn, t, a, tgt), x in out.groupby(keys + ["actor_id", "target_id"], dropna=False):
        dmg = x["damage"].dropna().sum()
        w = _weapon(x["weapon"].dropna().iloc[0] if x["weapon"].notna().any() else None)
        name = names.get(tgt, "an enemy")
        add((g, rn, t, a), f"killed {name} with the {w}" + (f" ({dmg:.0f} damage)" if dmg else "")
            if (x["kind"] == "kill").any() else f"hit {name} for {dmg:.0f} with the {w}")
    inc = e.merge(who.rename(columns={"player_id": "target_id"}), on=keys + ["target_id"])
    for (g, rn, t, tgt, a), x in inc.groupby(keys + ["target_id", "actor_id"], dropna=False):
        dmg = x["damage"].dropna().sum()
        w = _weapon(x["weapon"].dropna().iloc[0] if x["weapon"].notna().any() else None)
        name = names.get(a, "an enemy")
        add((g, rn, t, tgt), f"was killed by {name}'s {w}" if (x["kind"] == "kill").any()
            else f"took {dmg:.0f} from {name}'s {w}")
    c = c.merge(who, on=keys + ["player_id"])
    for (g, rn, t, pid), x in c.groupby(keys + ["player_id"]):
        for ab in x["ability"].unique():
            add((g, rn, t, pid), f"used {pretty(ab)}")
    grouped = (pos.groupby(keys + ["player_id"], sort=False)
               .agg(x=("x", "first"), y=("y", "first"), player_name=("player_name", "first"), agent=("agent", "first"),
                    source=("source", lambda v: sorted(set(v))))
               .reset_index())
    grouped["what"] = [lines.get((g, rn, t, pid), []) for g, rn, t, pid in
                       zip(grouped["game_id"], grouped["round_num"], grouped["t"], grouped["player_id"])]
    return grouped


def _map_aggression(report, map_name: str, holder_rounds: int) -> dict | None:
    """Early setup on one map: the holder's median first position in the first 30 s against other teams' setups
    on that map (the report's aggression summary for the map scope), or None below MIN_SAMPLE setups.

    `percentile` is the share of other teams' setups the team's median is further forward than. Aggression runs
    0 (defender spawn) to 1 (attacker spawn), so forward means higher on defense and lower on attack. With both
    sides shown, attack and defense setups would be pooled into one meaningless number, so it is None."""
    scope = report.scope
    if scope.side is None or holder_rounds < MIN_SAMPLE:  # at most one setup per holder-round
        return None
    rep = map_aggression(report, map_name)
    a = rep.aggression_summary()
    if a.get("median") is None or a["n"] < MIN_SAMPLE:
        return None
    if scope.side == "attacker":
        a = {**a, "percentile": float((rep.league_aggression > a["median"]).mean())}
    return a


@lru_cache(maxsize=32)
def operator(scope: Scope) -> dict:
    r = operator_report(scope)
    gun = WEAPONS.get(scope.weapon, scope.weapon.title())
    unit = f"{SIDE_WORD.get(scope.side, '')} rounds".strip()
    if r.n_rounds == 0:
        return {"team": scope.team_id, "name": team_name(scope.team_id), "weapon": scope.weapon, "gun": gun,
                "empty": True}
    rounds_index: dict = {}
    names = {**dict(zip(r.holders["player_id"], r.holders["player_name"])),
             **dict(zip(r.pickups.get("actor_id", []), r.pickups.get("player_name", [])))}
    agents = dict(zip(zip(r.holders["game_id"], r.holders["round_num"], r.holders["player_id"]), r.holders["agent"]))
    per_map = {}
    maps = r.map_table()
    for m in maps["map"]:
        pos = _moments(r.positions[r.positions["map"] == m], scope.team_id)
        sl = r.sightlines[r.sightlines["map"] == m]
        pu, pv = _view(m, pos["x"], pos["y"])
        area = nearest_callout(m, pos["x"], pos["y"]) if len(pos) else []
        au, av = _view(m, sl["ax"], sl["ay"])
        tu, tv = _view(m, sl["tx"], sl["ty"])
        per_map[m] = {
            # Distinct rounds (two holders in one round count once), the same count as by_map and the map chips.
            "gun_rounds": int(maps.loc[maps["map"] == m, "gun_rounds"].iloc[0]),
            "rounds": int(maps.loc[maps["map"] == m, "rounds"].iloc[0]),
            "span": _span(r.rounds, m),
            "aggression": _map_aggression(r, m, int(r.holders["map"].eq(m).sum())),
            # One entry per recorded moment of the holder: via = what GRID logged (shot = dealt damage, hit = took
            # damage, cast = used an ability), what = those events in words.
            "positions": [{"at": [float(a), float(b)], "t": _r(t), "round": ri, "player": p, "agent": ag,
                           "area": ar, "via": src, "what": wh}
                          for a, b, t, ri, p, ag, ar, src, wh in zip(pu, pv, pos["t"], _round_index(pos, rounds_index),
                                                                     pos["player_name"], pos["agent"], area, pos["source"],
                                                                     pos["what"])],
            "kills": [{"from": [float(a), float(b)], "to": [float(c), float(d)], "t": _r(t), "round": ri,
                       "player": names.get(aid, player_names().get(aid, "teammate")), "victim": player_names().get(tid),
                       "agent": agents.get((g, rn, aid))}
                      for a, b, c, d, t, ri, aid, tid, g, rn in zip(au, av, tu, tv, sl["t"], _round_index(sl, rounds_index),
                                                                    sl["actor_id"], sl["target_id"], sl["game_id"],
                                                                    sl["round_num"])],
        }
    holders = r.holder_table()
    glance = []
    if r.n_gun_rounds:
        top = holders.groupby("player_name")["rounds"].sum().sort_values(ascending=False)
        main, main_n = top.index[0], int(top.iloc[0])
        ag = holders[holders["player_name"] == main].sort_values("rounds", ascending=False)
        glance.append(f"<b>{main}</b> is the {gun} player: <b>{of(main_n, r.n_gun_rounds, f'{gun} rounds')}</b> "
                      f"({', '.join(f'{a.title()} {n}' for a, n in zip(ag['agent'], ag['rounds']))}).")
        big = maps[maps["rounds"] >= 2 * MIN_SAMPLE].copy()
        if len(big) >= 2:  # most confidently high (Wilson lower bound) vs most confidently low (upper bound)
            b = [wilson(int(k), int(n)) for k, n in zip(big["gun_rounds"], big["rounds"])]
            big["lo_b"], big["hi_b"] = [x[0] for x in b], [x[1] for x in b]
            hi, lo = big.loc[big["lo_b"].idxmax()], big.loc[big["hi_b"].idxmin()]
            if hi["map"] != lo["map"] and hi["lo_b"] > lo["hi_b"]:
                glance.append(f"{gun} usage depends on the map: <b>{hi['map'].title()}</b> "
                              f"{of(int(hi['gun_rounds']), int(hi['rounds']), unit)} vs <b>{lo['map'].title()}</b> "
                              f"{of(int(lo['gun_rounds']), int(lo['rounds']), unit)}.")
        if len(r.pickups):
            n_pick = r.pickups[["game_id", "round_num"]].drop_duplicates().shape[0]
            glance.append(f"The {gun} changed hands mid-round in <b>{n_pick}</b> rounds (fired by a player who "
                          f"didn't buy it: {', '.join(r.pickups['player_name'].value_counts().index[:3])}).")
    else:
        art = "an" if gun[:1].lower() in "aeiou" else "a"
        glance.append(f"{team_name(scope.team_id)} never had {art} {gun} at the end of the buy phase in these "
                      f"{r.n_rounds} rounds.")
    peer = (f"typical {r.league_label} team" if r.league_method == "typical team" else f"all other {r.league_label}")
    lo, hi = wilson(r.n_gun_rounds, r.n_rounds)
    # Survived with it, per gun round (a holder alive at round end with the gun), so it is out of the headline k.
    # r.kept() counts holder-rounds, which double-counts rounds with two holders.
    kept_by_round = r.holders.groupby(["game_id", "round_num"])["kept"].any()
    kept, kept_n = int(kept_by_round.sum()), len(kept_by_round)
    w = r.win_rates("full")
    fb = r.first_shot_buckets()
    return {
        "team": scope.team_id, "name": team_name(scope.team_id), "weapon": scope.weapon, "gun": gun,
        "side": scope.side, "unit": unit, "empty": False,
        "rate": {"k": r.n_gun_rounds, "n": r.n_rounds, "rate": _r(pct(r.n_gun_rounds, r.n_rounds), 4),
                 "lo": _r(lo, 4), "hi": _r(hi, 4), "base": _r(r.league_rate, 4), "peers": peer},
        "kept": {"k": kept, "n": kept_n},
        "full_buy": {"with": list(w["with"]), "without": list(w["without"])},
        "first_shot": [{"bucket": b, "rounds": int(n)} for b, n in zip(fb.get("bucket", []), fb.get("rounds", []))],
        "fired_rounds": int(fb["rounds"].sum()) if len(fb) else 0,
        "holders": [{"player": p, "agent": a, "rounds": int(n), "won": int(wn), "kept": int(k)}
                    for p, a, n, wn, k in zip(holders["player_name"], holders["agent"], holders["rounds"],
                                              holders["won"], holders["kept"])],
        "by_map": [{"map": m, "k": int(k), "n": int(n)} for m, k, n in zip(maps["map"], maps["gun_rounds"], maps["rounds"])],
        "glance": glance,
        "rounds": _round_info(r, rounds_index),
        "maps": per_map,
    }


def _span(rounds: pd.DataFrame, map_name: str) -> dict:
    """How many maps (games) a map's rounds come from, and the first and last date: every page that overlays rounds
    says so, so 134 rounds never read as one game."""
    x = rounds[rounds["map"] == map_name]
    d = x["started_at"].dropna().astype(str).str[:10]
    return {"games": int(x["game_id"].nunique()), "first": d.min() if len(d) else None, "last": d.max() if len(d) else None}


def _round_info(r, rounds_index: dict) -> list[dict]:
    """Who, against whom, when and how it ended, for every round the payload's dots and kills come from (list
    position = the `round` index used on positions and kills). Holder fields are filled on the Operator page only."""
    tr = r.rounds.set_index(["game_id", "round_num"])
    holders = getattr(r, "holders", None)
    hold = (holders.drop_duplicates(["game_id", "round_num"]).set_index(["game_id", "round_num"]) if holders is not None
            else pd.DataFrame())
    # Everyone who had the gun at the end of the buy phase (two players can both buy one), so the page can tell
    # when someone else fired it.
    buyers = (holders.groupby(["game_id", "round_num"])["player_name"].agg(lambda s: sorted(set(s))).to_dict()
              if holders is not None else {})
    out = [None] * len(rounds_index)
    for (g, rn), i in rounds_index.items():
        row = tr.loc[(g, rn)] if (g, rn) in tr.index else None
        h = hold.loc[(g, rn)] if (g, rn) in hold.index else None
        out[i] = {"game": g, "round_num": int(rn), "map": None if row is None else row["map"],
                  "date": None if row is None else str(row["started_at"])[:10],
                  # full UTC start (ISO, sorts as text): orders two games on one map on the same date
                  "started": None if row is None else str(row["started_at"]),
                  "opponent": None if row is None else team_name(row["opp_id"]),
                  "won": None if row is None else bool(row["won"]),
                  "holder": None if h is None else h["player_name"], "agent": None if h is None else h["agent"],
                  "buyers": buyers.get((g, rn), [])}
    return out


# ---- Utility profiler ----------------------------------------------------------------------------------

def _habits(rep, map_name: str) -> list[dict]:
    h = rep.habits(map_name)
    if h.empty:
        return []
    u, v = _view(map_name, h["x"], h["y"])
    out = []
    for i, row in enumerate(h.itertuples()):
        # Ring radius: at least the 4 m spot size, and wide enough to hold every cast counted in it (rounded up).
        r_m = math.ceil(max(SPOT_RADIUS_CM, row.reach_cm) / 10) / 10
        out.append({"player": row.player_name, "agent": row.agent, "ability": row.ability,
                    "ability_name": pretty(row.ability), "class": row.util_class, "at": [float(u[i]), float(v[i])],
                    "r_m": r_m,
                    "k": int(row.rounds), "n": int(row.rounds_on_agent), "share": _r(row.share, 4),
                    "area": row.area, "strong": bool(row.rounds_on_agent >= MIN_SAMPLE and row.share >= HABIT_MIN_SHARE)})
    out.sort(key=lambda x: (x["strong"], x["share"], x["k"]), reverse=True)
    return out


@lru_cache(maxsize=32)
def utility(scope: UtilityScope) -> dict:
    rep = utility_report(scope)
    unit = f"{SIDE_WORD.get(scope.side, '')} rounds".strip()
    if rep.n_rounds == 0:
        return {"team": scope.team_id, "name": team_name(scope.team_id), "empty": True}
    casts = add_landings(rep.casts)
    landed = replace(rep, casts=casts.assign(x=casts["land_x"].where(casts["land_x"].notna(), casts["x"]),
                                             y=casts["land_y"].where(casts["land_y"].notna(), casts["y"])))
    played = rep.rounds["map"].value_counts()
    per_map = {}
    rounds_index: dict = {}
    for m in played.index:
        c = casts[casts["map"] == m]
        u, v = _view(m, c["x"], c["y"])
        area = nearest_callout(m, c["x"], c["y"]) if len(c) else []
        has_aim = c[["view_x", "view_y"]].notna().all(axis=1).to_numpy()
        norm = np.hypot(c["view_x"].fillna(0), c["view_y"].fillna(0)).replace(0, 1)
        au, av = _view(m, c["x"] + AIM_CM * c["view_x"].fillna(0) / norm, c["y"] + AIM_CM * c["view_y"].fillna(0) / norm)
        has_land = c["land_x"].notna().to_numpy()
        lu, lv = _view(m, c["land_x"].fillna(0), c["land_y"].fillna(0))
        ar = rep.agent_rounds_by_map(m)
        tab = (c.groupby(["player_id", "player_name", "agent", "ability"], observed=True)
               .agg(casts=("event_id", "size"), rounds=("round_key", "nunique")).reset_index())
        per_map[m] = {
            "rounds": int(played[m]),
            "span": _span(rep.rounds, m),
            "rounds_with_casts": int(c["round_key"].nunique()),
            "casts": [{"at": [float(u[i]), float(v[i])], "t": _r(t), "phase": ph, "round": ri, "player": p, "agent": ag,
                       "ability": ab, "ability_name": pretty(ab), "class": cl, "area": area[i],
                       "aim": [float(au[i]), float(av[i])] if has_aim[i] else None,
                       "land": [float(lu[i]), float(lv[i])] if has_land[i] else None}
                      for i, (t, ph, ri, p, ag, ab, cl) in enumerate(zip(
                          c["t"], c["phase"], _round_index(c, rounds_index), c["player_name"], c["agent"],
                          c["ability"], c["util_class"]))],
            "habits": _habits(rep, m),
            "habits_landing": _habits(landed, m),
            "who": [{"player": p, "agent": a, "ability": b, "ability_name": pretty(b), "casts": int(n), "rounds": int(k),
                     "on_agent": int(ar.get((pid, a), k)),
                     "per_round": _r(int(n) / max(int(ar.get((pid, a), k)), 1), 2)}
                    for pid, p, a, b, n, k in zip(tab["player_id"], tab["player_name"], tab["agent"], tab["ability"],
                                                  tab["casts"], tab["rounds"])],
        }
        per_map[m]["who"].sort(key=lambda x: x["casts"], reverse=True)
        # Everyone who played this map in scope (with the agents and rounds), cast or not, so the page can show the
        # full roster and say who had none of this utility.
        names = player_names()
        roster: dict[str, dict] = {}
        for (pid, agent), n in sorted(ar.items(), key=lambda kv: -kv[1]):
            e = roster.setdefault(pid, {"player": names.get(pid, pid), "agents": [], "rounds": 0})
            e["agents"].append({"agent": agent, "rounds": int(n)})
            e["rounds"] += int(n)
        per_map[m]["players"] = sorted(roster.values(), key=lambda e: -e["rounds"])
    val = landing_model()["validation"]
    return {"team": scope.team_id, "name": team_name(scope.team_id), "side": scope.side, "unit": unit, "empty": False,
            "classes": list(scope.classes), "phases": list(scope.phases),
            "landing": {"median_model_m": val.get("median_model_m"), "median_cast_m": val.get("median_cast_m")},
            "maps_order": list(played.index), "rounds": _round_info(rep, rounds_index), "maps": per_map}
