"""Load the parquet cache as pandas DataFrames with names attached.

Build the cache first: `uv run python -m opscope.ingest.build`.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cache, lru_cache

import pandas as pd

from opscope.data import load_meta
from opscope.ingest.build import cache_dir
from opscope.taxonomy import util_class

CLOUD9_TEAMS = {"79": "Cloud9 (VCT 2025)", "3429": "Cloud9 GC (2026)"}
TIER_NAMES = {"vct": "VCT", "gc": "Game Changers"}


def peer_group(cohorts) -> str:
    """How to name the comparison group in a sentence: "VCT 2025", or "same-season Game Changers" when the team
    spans several seasons (each season is then compared separately and weighted by the team's rounds)."""
    cohorts = sorted(set(cohorts))
    if len(cohorts) <= 1:
        return cohort_label(cohorts)
    tiers = sorted({c.split("-")[0] for c in cohorts})
    return "same-season " + " + ".join(TIER_NAMES.get(t, t) for t in tiers)


def cohort_label(cohorts) -> str:
    """('vct-2025',) -> 'VCT 2025'; ('gc-2025', 'gc-2026') -> 'Game Changers 2025–2026'."""
    cohorts = sorted(set(cohorts))
    if not cohorts:
        return "league"
    tiers = sorted({c.split("-")[0] for c in cohorts})
    years = sorted({c.split("-")[1] for c in cohorts})
    tier = " + ".join(TIER_NAMES.get(t, t) for t in tiers)
    return f"{tier} {years[0]}" + (f"–{years[-1]}" if len(years) > 1 else "")


@dataclass(frozen=True)
class Dataset:
    games: pd.DataFrame
    rounds: pd.DataFrame
    loadouts: pd.DataFrame
    engagements: pd.DataFrame
    casts: pd.DataFrame
    snapshots: pd.DataFrame
    teams: pd.DataFrame
    players: pd.DataFrame


# The two big tables (1.4M rows each) load only the columns the app reads: about half the memory of the full tables.
COLUMNS = {
    "engagements": ["game_id", "round_num", "t", "phase", "kind", "actor_id", "actor_team_id", "target_id", "weapon",
                    "damage", "ax", "ay", "tx", "ty"],
    "casts": ["series_id", "event_id", "game_id", "round_num", "t", "phase", "player_id", "team_id", "side", "agent",
              "ability", "x", "y", "view_x", "view_y", "view_z", "pos_source", "quality"],
}
GAME_COLUMNS = {"engagements": ["game_id"], "casts": ["game_id", "map", "cohort", "started_at"],
                "snapshots": ["game_id", "map"]}  # which game facts each table carries; the others get them all


def _read(table: str) -> pd.DataFrame:
    path = cache_dir() / f"{table}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing. Run: uv run python -m opscope.ingest.build")
    return pd.read_parquet(path, columns=COLUMNS.get(table))


@cache
def player_names() -> dict[str, str]:
    """player_id -> the name in their first recorded round."""
    return load().loadouts.drop_duplicates("player_id").set_index("player_id")["player_name"].to_dict()


@lru_cache(maxsize=16)
def team_loadouts(team_id: str) -> pd.DataFrame:
    lo = load().loadouts
    return lo[lo["team_id"] == team_id]


@lru_cache(maxsize=16)
def team_casts(team_id: str) -> pd.DataFrame:
    c = load().casts
    return c[c["team_id"] == team_id]


@lru_cache(maxsize=16)
def team_games_events(team_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(engagements, casts) of both teams in every game this team played. Pages look these up map by map, and
    searching the full tables (1.4M rows each) every time is what used to make them slow."""
    d = load()
    ids = d.games.loc[(d.games["team1_id"] == team_id) | (d.games["team2_id"] == team_id), "game_id"]
    return d.engagements[d.engagements["game_id"].isin(ids)], d.casts[d.casts["game_id"].isin(ids)]


@cache
def load() -> Dataset:
    games = _read("games")
    # A cohort is tier + season (e.g. "vct-2025"): teams are only compared with teams in the same cohort,
    # because tiers and years play on different patches and metas.
    games["season"] = games["started_at"].str[:4].astype("string")
    games["cohort"] = (games["tier"] + "-" + games["season"]).astype("string")
    keep = set(games["game_id"])
    game_cols = games[["game_id", "map", "patch", "tier", "event", "season", "cohort", "started_at"]]

    def scoped(table: str) -> pd.DataFrame:
        df = _read(table)
        df = df[df["game_id"].isin(keep)]
        cols = GAME_COLUMNS.get(table, list(game_cols))
        return df.reset_index(drop=True) if cols == ["game_id"] else df.merge(game_cols[cols], on="game_id", how="left")

    teams = pd.DataFrame(load_meta("teams"))[["team_id", "name", "other_names"]].astype("string")
    players = pd.DataFrame(load_meta("players"))[["player_id", "name", "latest_team_name"]].astype("string")

    casts = scoped("casts")
    casts["util_class"] = casts["ability"].map(util_class).astype("string")
    return Dataset(
        games=games, rounds=scoped("rounds"), loadouts=scoped("loadouts"),
        engagements=scoped("engagements"), casts=casts, snapshots=scoped("snapshots"),
        teams=teams, players=players,
    )
