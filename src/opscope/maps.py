"""Spawn centres and the spawn-to-spawn "aggression" score, both derived from the match data itself."""
from __future__ import annotations

from functools import cache

import numpy as np
import pandas as pd

from opscope.load import load


@cache
def spawns(map_name: str) -> dict[str, tuple[float, float]]:
    """Median freeze-start position per side: {'attacker': (x, y), 'defender': (x, y)}."""
    s = load().snapshots
    s = s[(s["map"] == map_name) & (s["moment"] == "fs")].dropna(subset=["x", "y"])
    med = s.groupby("side")[["x", "y"]].median()
    return {side: (float(r.x), float(r.y)) for side, r in med.iterrows()}


def aggression(map_name: str, x: np.ndarray | pd.Series, y: np.ndarray | pd.Series) -> np.ndarray:
    """0 = at defender spawn, 1 = at attacker spawn: d_def / (d_def + d_atk).

    Works on 3-site maps where a single spawn-to-spawn axis would not.
    """
    sp = spawns(map_name)
    (dx, dy), (ax, ay) = sp["defender"], sp["attacker"]
    x, y = np.asarray(x, float), np.asarray(y, float)
    d_def = np.hypot(x - dx, y - dy)
    d_atk = np.hypot(x - ax, y - ay)
    return d_def / (d_def + d_atk)
