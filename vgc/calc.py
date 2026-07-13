"""Level-50 stat math for Pokemon Champions' Stat Point (SP) system.

Champions removes IVs (every mon behaves like a perfect 31-IV, level-50
pokemon) and replaces EVs with Stat Points: 66 SP total, at most 32 per
stat, and 1 SP adds +1 to the stat before the alignment multiplier.
Stat Alignments are Champions' natures: x0.9 / x1.0 / x1.1.

    non-HP: floor((base + 20 + SP) * alignment)
    HP:     base + 75 + SP
"""

import math
from typing import List, Tuple

LEVEL = 50
MAX_SP_PER_STAT = 32
TOTAL_SP = 66


def stat_at_50(base: int, sp: int = 0, alignment: float = 1.0) -> int:
    """Non-HP stat at level 50 under the Champions SP system."""
    return math.floor((base + 20 + sp) * alignment)


def hp_at_50(base: int, sp: int = 0) -> int:
    if base == 1:  # Shedinja
        return 1
    return base + 75 + sp


def speed_tiers(base_speed: int) -> List[Tuple[str, int]]:
    """The speed benchmarks VGC players care about, at level 50.

    With IVs gone, the Trick Room floor is just 0 SP with a minus
    alignment — there is no 0-IV dump anymore.
    """
    min_speed = stat_at_50(base_speed, 0, 0.9)
    neutral_0 = stat_at_50(base_speed, 0, 1.0)
    neutral_max = stat_at_50(base_speed, MAX_SP_PER_STAT, 1.0)
    plus_max = stat_at_50(base_speed, MAX_SP_PER_STAT, 1.1)
    return [
        ("Min (0 SP, -alignment)", min_speed),
        ("Neutral, 0 SP", neutral_0),
        (f"Neutral, {MAX_SP_PER_STAT} SP", neutral_max),
        (f"+Alignment, {MAX_SP_PER_STAT} SP", plus_max),
        (f"+Alignment, {MAX_SP_PER_STAT} SP + Scarf", math.floor(plus_max * 1.5)),
        (f"+Alignment, {MAX_SP_PER_STAT} SP + Tailwind", plus_max * 2),
    ]
