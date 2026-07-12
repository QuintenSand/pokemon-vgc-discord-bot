"""Defensive type-matchup math built from PokeAPI type data."""

from typing import Dict, List

ALL_TYPES = [
    "normal", "fire", "water", "electric", "grass", "ice",
    "fighting", "poison", "ground", "flying", "psychic", "bug",
    "rock", "ghost", "dragon", "dark", "steel", "fairy",
]


def defensive_multipliers(type_datas: List[dict]) -> Dict[str, float]:
    """Combine the damage_relations of a pokemon's types into one
    attacking-type -> multiplier map."""
    multipliers = {t: 1.0 for t in ALL_TYPES}
    for data in type_datas:
        relations = data["damage_relations"]
        for entry in relations["double_damage_from"]:
            multipliers[entry["name"]] *= 2.0
        for entry in relations["half_damage_from"]:
            multipliers[entry["name"]] *= 0.5
        for entry in relations["no_damage_from"]:
            multipliers[entry["name"]] *= 0.0
    return multipliers


def group_by_multiplier(multipliers: Dict[str, float]) -> Dict[float, List[str]]:
    groups: Dict[float, List[str]] = {}
    for type_name, mult in multipliers.items():
        groups.setdefault(mult, []).append(type_name)
    return groups
