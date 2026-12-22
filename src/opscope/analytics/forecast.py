"""Next-match forecasts: what a tendency is likely to look like the next time the team plays that map.

A scouted rate describes matches that already happened. Teams that stand out drift back toward the typical team, so
the raw rate is a poor guess for the next match. The forecast blends the two:

    forecast = (k + strength x typical) / (n + strength)

where k of n is the team's record with older matches counted less (`half_life_days`). `strength` (how many rounds of
typical behaviour to mix in), the half-life and, for habits, `carry` are learned per kind of finding.

They are learned and checked by walking forward through each season: before every match, forecast it from earlier
matches only, then compare with what happened. The settings are chosen on one season (TUNE) and scored on the others,
which play no part in choosing them.
"""
from __future__ import annotations

import json
from collections import defaultdict
from functools import cache

import numpy as np
import pandas as pd

from opscope.analytics.stats import MIN_SAMPLE, TYPICAL_MIN_ROUNDS, TYPICAL_MIN_TEAMS, wilson
from opscope.analytics.utility import SPOT_RADIUS_CM, usual_spot
from opscope.ingest.build import cache_dir

FORECAST_VERSION = 1
TUNE = "gc-2025"  # the season the settings are chosen on (the most matches); every other season is the test
STRENGTHS = (2, 4, 8, 12, 20, 30, 45, 70, 110)
HALF_LIVES = (30, 60, 90, 180, None)  # days; None = every match counts the same
CARRY = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
POOLED_MIN_ROUNDS = 50  # other teams' rounds needed before their pooled rate is used as the comparison
KIND_LABELS = {"operator": "Operator", "odin": "Odin", "plant": "Plant site", "habit": "Utility habit"}


# ---- the forecast ------------------------------------------------------------------------------------

def weights(age_days, half_life: float | None) -> np.ndarray:
    """How much each past match counts: halves every `half_life` days."""
    age = np.asarray(age_days, float)
    return np.ones(len(age)) if half_life is None else 0.5 ** (np.maximum(age, 0) / half_life)


def blend(k: float, n: float, base: float, strength: float, carry: float = 1.0) -> float:
    return (k + strength * carry * base) / (n + strength)


def forecast(kind: str, matches: list[dict], base: float) -> float | None:
    """Expected rate next time, from the per-match counts behind a finding ([{day, k, n}], any order).

    Ages count back from the team's most recent of these matches, so the forecast is for the match after it.
    """
    p = forecast_model()["params"].get(kind)
    if p is None or not matches:
        return None
    day = np.array([m["day"] for m in matches], float)
    w = weights(day.max() - day, p["half_life_days"])
    k = float((w * [m["k"] for m in matches]).sum())
    n = float((w * [m["n"] for m in matches]).sum())
    return blend(k, n, base, p["strength"], p["carry"])


def day_number(started_at: pd.Series) -> pd.Series:
    """Days since 1970 (fractional) from the ISO start time."""
    return (pd.to_datetime(started_at, utc=True, format="ISO8601") - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(days=1)


# ---- walking forward ---------------------------------------------------------------------------------

def _record(kind, cohort, base, past, k, n) -> dict:
    """One forecast to score: `past` = [(age in days, k, n)] before the match, k of n = what then happened."""
    past = np.asarray(past, float).reshape(-1, 3)
    return {"kind": kind, "cohort": cohort, "base": float(base), "past": past,
            "K": float(past[:, 1].sum()), "N": float(past[:, 2].sum()), "k": float(k), "n": float(n)}


def walk(kind: str, counts: pd.DataFrame, min_rounds: int) -> list[dict]:
    """Every forecast that could have been made for a team rate, in time order.

    counts: one row per (cohort, map, side, what, team_id, match) with `day`, `k`, `n`. The comparison rate is the
    typical other team *up to that day*. Matches at the same moment never see each other.
    """
    out = []
    for (cohort, *_), x in counts.groupby(["cohort", "map", "side", "what"], sort=False):
        x = x.sort_values("day")
        day, k, n = (x[c].to_numpy(float) for c in ("day", "k", "n"))
        team = pd.factorize(x["team_id"])[0]
        K, N = np.zeros(team.max() + 1), np.zeros(team.max() + 1)
        past = defaultdict(list)
        starts = np.flatnonzero(np.r_[True, np.diff(day) > 0])
        for a, b in zip(starts, np.r_[starts[1:], len(x)]):
            for i in range(a, b):
                me = team[i]
                if N[me] < min_rounds or not n[i]:
                    continue
                others = np.arange(len(N)) != me
                big = others & (N >= min_rounds)
                if big.sum() >= TYPICAL_MIN_TEAMS:
                    base = np.median(K[big] / N[big])
                elif N[others].sum() >= POOLED_MIN_ROUNDS:
                    base = K[others].sum() / N[others].sum()
                else:
                    continue  # too early in the season to know what is typical
                out.append(_record(kind, cohort, base, [(day[i] - d, kk, nn) for d, kk, nn in past[me]], k[i], n[i]))
            for i in range(a, b):
                K[team[i]] += k[i]
                N[team[i]] += n[i]
                past[team[i]].append((day[i], k[i], n[i]))
    return out


def _split(df: pd.DataFrame, keys: list[str], values: list[str]):
    """(key tuple, value array) per group: a plain-array groupby, since there are tens of thousands of groups."""
    if df.empty:
        return
    codes = df.groupby(keys, sort=False, observed=True).ngroup().to_numpy()
    order = np.argsort(codes, kind="stable")
    vals = df[values].to_numpy(float)[order]
    starts = np.flatnonzero(np.r_[True, np.diff(codes[order]) > 0])
    names = df[keys].iloc[order[starts]].itertuples(index=False, name=None)
    for key, a, b in zip(names, starts, np.r_[starts[1:], len(df)]):
        yield key, vals[a:b]


def walk_habits(casts: pd.DataFrame, on_agent: pd.DataFrame) -> list[dict]:
    """The same for habits. Before each match, find the player's usual spot from earlier matches; then count the rounds
    in which they used it again: inside the ring the app draws (4 m, or as far as the spot's own casts reach).

    casts: cohort, map, side, player_id, agent, team_id, ability, day, round_num, x, y.
    on_agent: rounds per (cohort, map, side, player_id, agent, team_id, day) as `n`.
    """
    who = ["cohort", "map", "side", "player_id", "agent", "team_id"]
    played = {key: g[np.argsort(g[:, 0])] for key, g in _split(on_agent, who, ["day", "n"])}
    steps = defaultdict(list)  # (cohort, map, side, ability) -> steps of every player
    for key, g in _split(casts, who + ["ability"], ["day", "round_num", "x", "y"]):
        days = played.get(key[:6])
        if days is None or days[:, 1].sum() <= MIN_SAMPLE:
            continue
        g = g[np.argsort(g[:, 0], kind="stable")]
        cday, xy = g[:, 0], g[:, 2:]
        round_id = np.unique(g[:, :2], axis=0, return_inverse=True)[1].ravel()
        near = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1]) < SPOT_RADIUS_CM
        for i in range(1, len(days)):
            day, n = days[i]
            N = days[:i, 1].sum()
            m = int(np.searchsorted(cday, day))  # casts before this match
            if N < MIN_SAMPLE or not m:
                continue
            members, centre, reach = usual_spot(xy[:m], near[:m, :m])
            shown = len(np.unique(round_id[:m][members]))
            if shown < 2:
                continue
            inside = np.hypot(*(xy - centre).T) <= max(SPOT_RADIUS_CM, reach)
            hit_days = np.unique(g[inside, :2], axis=0)[:, 0]  # one entry per round with a cast in the ring
            hits = np.searchsorted(hit_days, days[:i + 1, 0], "right") - np.searchsorted(hit_days, days[:i + 1, 0], "left")
            steps[(key[0], key[1], key[2], key[6])].append(
                {"day": day, "player": key[3], "team": key[5], "share": shown / N, "K": shown, "N": N,
                 "past": np.column_stack([day - days[:i, 0], hits[:i], days[:i, 1]]), "k": hits[i], "n": n})
    out = []
    for (cohort, *_), group in steps.items():
        group.sort(key=lambda s: s["day"])
        latest: dict[str, tuple] = {}  # player -> (team, share) known before the current match
        i = 0
        while i < len(group):
            j = i
            while j < len(group) and group[j]["day"] == group[i]["day"]:
                j += 1
            for s in group[i:j]:
                others = [share for team, share in latest.values() if team != s["team"]]
                if len(others) >= 3:
                    r = _record("habit", cohort, np.median(others), s["past"], s["k"], s["n"])
                    out.append({**r, "K": s["K"], "N": s["N"]})  # the share as the finding would have shown it
            for s in group[i:j]:
                latest[s["player"]] = (s["team"], s["share"])
            i = j
    return out


# ---- choosing and scoring ----------------------------------------------------------------------------

def flagged(r: dict) -> bool:
    """Would this have been listed as a finding that day? Same rule as `insights`: the 95% range clears the typical."""
    lo, hi = wilson(int(r["K"]), int(r["N"]))
    rate = r["K"] / r["N"]
    if r["kind"] == "habit":
        return rate >= 0.6 and lo > r["base"]
    if r["kind"] == "plant":
        return lo > r["base"]
    return lo > r["base"] or hi < r["base"]


def _blended(records: list[dict], half_life) -> tuple[np.ndarray, np.ndarray]:
    ks, ns = [], []
    for r in records:
        w = weights(r["past"][:, 0], half_life)
        ks.append((w * r["past"][:, 1]).sum())
        ns.append((w * r["past"][:, 2]).sum())
    return np.array(ks), np.array(ns)


def _arrays(records):
    return tuple(np.array([r[c] for r in records], float) for c in ("base", "K", "N", "k", "n"))


def log_loss(p, k, n) -> float:
    """Average surprise per round of what happened, given forecast p (lower is better)."""
    p = np.clip(p, 0.005, 0.995)
    return float(-(k * np.log(p) + (n - k) * np.log(1 - p)).sum() / n.sum())


def miss(p, k, n) -> float:
    """Typical distance between the forecast and the match's rate (root mean square, weighted by rounds)."""
    return float(np.sqrt((n * (k / n - p) ** 2).sum() / n.sum()))


def tune(records: list[dict], carries=(1.0,)) -> dict:
    """The settings that forecast these matches best."""
    base, _, _, k, n = _arrays(records)
    best = None
    for h in HALF_LIVES:
        a, b = _blended(records, h)
        for s in STRENGTHS:
            for c in carries:
                loss = log_loss(blend(a, b, base, s, c), k, n)
                if best is None or loss < best[0] - 1e-9:
                    best = (loss, h, s, c)
    return {"half_life_days": best[1], "strength": best[2], "carry": best[3]}


def predict(records: list[dict], p: dict) -> np.ndarray:
    a, b = _blended(records, p["half_life_days"])
    return blend(a, b, _arrays(records)[0], p["strength"], p["carry"])


def score(records: list[dict], pred: np.ndarray) -> dict:
    """Forecast vs the two simpler guesses: the raw scouted rate and the typical team."""
    base, K, N, k, n = _arrays(records)
    raw, act = K / N, k / n
    side = np.sign(raw - base)
    return {"matches": len(records), "rounds": int(n.sum()),
            "miss_typical": round(miss(base, k, n), 4), "miss_raw": round(miss(raw, k, n), 4),
            "miss_forecast": round(miss(pred, k, n), 4),
            "loss_typical": round(log_loss(base, k, n), 4), "loss_raw": round(log_loss(raw, k, n), 4),
            "loss_forecast": round(log_loss(pred, k, n), 4),
            # Average rates over rounds, for "scouted 48%, then 37%": high-side findings only, so signs don't cancel.
            **{f"avg_{name}": round(float(np.average(v[side > 0], weights=n[side > 0])), 4) if (side > 0).any() else None
               for name, v in (("raw", raw), ("forecast", pred), ("actual", act), ("typical", base))}}


def calibration(pred, k, n, edges=(0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001), min_rounds: int = 200) -> list[dict]:
    """When the forecast says 30%, how often does it happen? One point per band with enough rounds."""
    out = []
    for lo, hi in zip(edges, edges[1:]):
        m = (pred >= lo) & (pred < hi)
        if n[m].sum() >= min_rounds:
            out.append({"forecast": round(float(np.average(pred[m], weights=n[m])), 4),
                        "actual": round(float(k[m].sum() / n[m].sum()), 4), "rounds": int(n[m].sum())})
    return out


def fit(records: list[dict]) -> dict:
    """Settings per kind from the TUNE season's flagged findings, and scores on every other season's."""
    params, kinds, held, preds = {}, {}, [], []
    flag = [r for r in records if flagged(r)]
    for kind in dict.fromkeys(r["kind"] for r in flag):
        mine = [r for r in flag if r["kind"] == kind]
        train, test = [r for r in mine if r["cohort"] == TUNE], [r for r in mine if r["cohort"] != TUNE]
        if len(train) < 30 or len(test) < 30:
            continue  # a small local cache: no honest settings, so no forecast
        params[kind] = tune(train, CARRY if kind == "habit" else (1.0,))
        p = predict(test, params[kind])
        kinds[kind] = score(test, p)
        held += test
        preds.append(p)
    if not held:
        return {"params": {}, "validation": None}
    p = np.concatenate(preds)
    _, _, _, k, n = _arrays(held)
    return {"params": params, "validation": {
        "tuned_on": TUNE, "tested_on": sorted({r["cohort"] for r in held}), "kinds": kinds, "all": score(held, p),
        "calibration": calibration(p, k, n)}}


# ---- the real records --------------------------------------------------------------------------------

def gun_counts(weapon: str) -> pd.DataFrame:
    """Rounds with the gun per team, map, side and match."""
    from opscope.analytics.operator import team_rounds
    from opscope.load import load
    lo = load().loadouts
    has = lo.loc[lo["primary_fe"] == weapon, ["game_id", "round_num", "team_id"]].drop_duplicates().assign(hit=1)
    x = team_rounds().merge(has, on=["game_id", "round_num", "team_id"], how="left")
    return _per_match(x.assign(hit=x["hit"].fillna(0).astype(int), what=weapon))


def plant_counts() -> pd.DataFrame:
    """Plants on each site per team, map and match, out of the rounds they planted in."""
    from opscope.analytics.insights import plant_sites
    from opscope.analytics.operator import team_rounds
    tr = team_rounds()
    x = (tr[tr["side"] == "attacker"].merge(plant_sites()[["game_id", "round_num", "site"]], on=["game_id", "round_num"])
         .dropna(subset=["site"]))
    sites = x[["map", "site"]].drop_duplicates().rename(columns={"site": "what"})
    x = x.merge(sites, on="map")
    return _per_match(x.assign(hit=(x["site"] == x["what"]).astype(int)))


def _per_match(x: pd.DataFrame) -> pd.DataFrame:
    out = (x.groupby(["cohort", "map", "side", "what", "team_id", "started_at"], observed=True)["hit"]
           .agg(k="sum", n="size").reset_index())
    return out.assign(day=day_number(out["started_at"]).to_numpy())


def habit_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    from opscope.analytics.operator import team_rounds
    from opscope.load import load
    d = load()
    keys = ["game_id", "round_num", "team_id"]
    rounds = team_rounds()[keys]
    c = d.casts[d.casts["phase"].isin(["buy", "live"])
                & d.casts["util_class"].isin(["trap", "recon", "smoke", "flash", "stall"])]
    cols = ["cohort", "map", "side", "player_id", "agent", "started_at"]
    c = c[keys + cols + ["ability", "x", "y"]].dropna(subset=["x", "y"]).merge(rounds, on=keys)
    lo = d.loadouts[keys + cols].merge(rounds, on=keys)
    starts = pd.Series(d.games["started_at"].unique())
    day = dict(zip(starts, day_number(starts)))
    on = lo.groupby(cols + ["team_id"], observed=True).size().reset_index(name="n")
    return c.assign(day=c["started_at"].map(day).astype(float)), on.assign(day=on["started_at"].map(day).astype(float))


@cache
def forecast_model() -> dict:
    """The learned settings with their scores on held-out seasons, saved beside the other baselines."""
    path = cache_dir() / "baselines" / f"forecast_v{FORECAST_VERSION}.json"
    if path.exists():
        return json.loads(path.read_text())
    records = walk("plant", plant_counts(), MIN_SAMPLE)
    for weapon in ("operator", "odin"):
        records += walk(weapon, gun_counts(weapon), TYPICAL_MIN_ROUNDS)
    records += walk_habits(*habit_frames())
    out = fit(records)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out))
    return out
