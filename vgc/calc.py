"""Level-50 stat math (the VGC standard)."""

import math
from typing import Dict, List, Tuple

LEVEL = 50


def stat_at_50(base: int, iv: int, ev: int, nature: float) -> int:
    """Non-HP stat at level 50."""
    inner = math.floor((2 * base + iv + ev // 4) * LEVEL / 100) + 5
    return math.floor(inner * nature)


def hp_at_50(base: int, iv: int = 31, ev: int = 0) -> int:
    if base == 1:  # Shedinja
        return 1
    return math.floor((2 * base + iv + ev // 4) * LEVEL / 100) + LEVEL + 10


def speed_tiers(base_speed: int) -> List[Tuple[str, int]]:
    """The speed benchmarks VGC players actually care about, at level 50."""
    min_speed = stat_at_50(base_speed, 0, 0, 0.9)
    neutral_0 = stat_at_50(base_speed, 31, 0, 1.0)
    neutral_252 = stat_at_50(base_speed, 31, 252, 1.0)
    plus_252 = stat_at_50(base_speed, 31, 252, 1.1)
    return [
        ("Min (0 IV, 0 EV, -nature)", min_speed),
        ("Neutral, 0 EV", neutral_0),
        ("Neutral, 252 EV", neutral_252),
        ("+Nature, 252 EV", plus_252),
        ("+Nature, 252 EV + Scarf", math.floor(plus_252 * 1.5)),
        ("+Nature, 252 EV + Tailwind", plus_252 * 2),
    ]


def stat_ranges_at_50(base_stats: Dict[str, int]) -> Dict[str, Tuple[int, int]]:
    """(min, max) for each stat at level 50: min = 0 EV/31 IV neutral-ish floor,
    max = 252 EV, 31 IV with beneficial nature (HP has no nature)."""
    ranges: Dict[str, Tuple[int, int]] = {}
    for stat, base in base_stats.items():
        if stat == "hp":
            ranges[stat] = (hp_at_50(base, 31, 0), hp_at_50(base, 31, 252))
        else:
            ranges[stat] = (
                stat_at_50(base, 31, 0, 1.0),
                stat_at_50(base, 31, 252, 1.1),
            )
    return ranges
