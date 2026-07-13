"""Simplified level-50 damage calc for the Champions SP system.

Standard gen-5+ damage formula without items, abilities, weather, screens
or crits — good enough for quick "does this KO?" checks in chat. Spread
reduction (x0.75) is applied automatically for multi-target moves.
"""

import math
from typing import Tuple

# PokeAPI move targets that hit multiple pokemon in doubles.
SPREAD_TARGETS = {"all-other-pokemon", "all-opponents"}


def damage_range(
    power: int,
    attack: int,
    defense: int,
    stab: bool,
    effectiveness: float,
    spread: bool,
    min_hits: int = 1,
    max_hits: int = 1,
) -> Tuple[int, int]:
    """(min, max) damage of one use of the move at level 50."""
    if effectiveness == 0 or power == 0:
        return 0, 0
    base = math.floor(math.floor(22 * power * attack / defense) / 50) + 2
    if spread:
        base = math.floor(base * 0.75)

    def roll(percent: int) -> int:
        dmg = math.floor(base * percent / 100)
        if stab:
            dmg = math.floor(dmg * 1.5)
        dmg = math.floor(dmg * effectiveness)
        return max(1, dmg)

    return roll(85) * min_hits, roll(100) * max_hits


def ko_verdict(min_dmg: int, max_dmg: int, hp: int) -> str:
    if max_dmg == 0:
        return "no effect"
    if min_dmg >= hp:
        return "guaranteed OHKO"
    if max_dmg >= hp:
        chance = _ohko_rolls(min_dmg, max_dmg, hp)
        return f"possible OHKO ({chance})"
    hits = math.ceil(hp / min_dmg)
    return f"guaranteed {hits}HKO"


def _ohko_rolls(min_dmg: int, max_dmg: int, hp: int) -> str:
    """Rough share of the 16 damage rolls that OHKO, assuming rolls are
    evenly spread between min and max."""
    if max_dmg == min_dmg:
        return "16/16 rolls"
    frac = (max_dmg - hp + 1) / (max_dmg - min_dmg + 1)
    rolls = max(1, min(16, round(frac * 16)))
    return f"~{rolls}/16 rolls"
