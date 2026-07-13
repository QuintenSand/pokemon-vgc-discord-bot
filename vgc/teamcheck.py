"""Team matchup analysis against the most-used mons in the current format.

For every top meta threat we check three things:
  offense — can the team hit it super effectively (STAB types as proxy)?
  defense — is there a safe switch-in: someone who never takes
            super-effective damage from the moves the threat actually
            runs on the ladder?
  speed   — does anything on the team outspeed it (base speed)?
"""

import asyncio
from typing import Any, Dict, List, Optional

from .pokeapi import PokeAPI
from .typechart import offensive_multiplier

COVERED = "covered"
SHAKY = "shaky"
PROBLEM = "problem"


def _types(pokemon: dict) -> List[str]:
    return [t["type"]["name"] for t in pokemon["types"]]


def _base_speed(pokemon: dict) -> int:
    return next(
        s["base_stat"] for s in pokemon["stats"] if s["stat"]["name"] == "speed"
    )


async def _damaging_move_types(
    api: PokeAPI, move_names: List[str], fallback: List[str]
) -> List[str]:
    """Types of the damaging moves a threat actually runs; its own types
    when nothing resolves."""
    types: List[str] = []
    for name in move_names:
        try:
            move = await api.get_move(name)
        except Exception:
            continue
        if move["damage_class"]["name"] != "status" and move.get("power"):
            type_name = move["type"]["name"]
            if type_name not in types:
                types.append(type_name)
    return types or list(fallback)


async def analyze_threat(
    api: PokeAPI,
    threat_name: str,
    threat_moves: List[str],
    team: List[dict],
) -> Optional[Dict[str, Any]]:
    """One meta threat vs the whole team. None if PokeAPI can't resolve it
    (brand-new Champions megas)."""
    try:
        threat = await api.get_pokemon(threat_name)
    except Exception:
        return None
    threat_types = _types(threat)
    attack_types = await _damaging_move_types(api, threat_moves, threat_types)

    # offense: best STAB hit the team has into the threat
    best_offense = 0.0
    for member in team:
        for stab in _types(member):
            data = await api.get_type(stab)
            best_offense = max(best_offense, offensive_multiplier(data, threat_types))

    # defense: someone never hit super-effectively by the moves it runs
    has_switch_in = False
    for member in team:
        member_types = _types(member)
        worst = 0.0
        for attack in attack_types:
            data = await api.get_type(attack)
            worst = max(worst, offensive_multiplier(data, member_types))
        if worst <= 1:
            has_switch_in = True
            break

    outspeeds = any(_base_speed(m) > _base_speed(threat) for m in team)

    gaps = []
    if best_offense < 2:
        gaps.append("no SE hit")
    if not has_switch_in:
        gaps.append("no safe switch-in")
    if not outspeeds:
        gaps.append("slower")
    status = COVERED if not gaps else (SHAKY if len(gaps) == 1 else PROBLEM)
    return {"name": threat_name, "status": status, "gaps": gaps}


async def analyze_team(
    api: PokeAPI,
    team: List[dict],
    threats: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """threats: [{'name': smogon_name, 'moves': [move display names]}]."""
    results = await asyncio.gather(
        *(analyze_threat(api, t["name"], t["moves"], team) for t in threats)
    )
    return [r for r in results if r is not None]
