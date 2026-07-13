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


def offensive_multiplier(attack_type_data: dict, defender_types: List[str]) -> float:
    """Damage multiplier of one attacking type into a defender's type combo."""
    relations = attack_type_data["damage_relations"]
    double = {t["name"] for t in relations["double_damage_to"]}
    half = {t["name"] for t in relations["half_damage_to"]}
    zero = {t["name"] for t in relations["no_damage_to"]}
    mult = 1.0
    for def_type in defender_types:
        if def_type in zero:
            return 0.0
        if def_type in double:
            mult *= 2.0
        elif def_type in half:
            mult *= 0.5
    return mult


def best_multiplier(attack_type_datas: List[dict], defender_types: List[str]) -> float:
    """Best a set of attacking types can do into a defender (coverage check)."""
    return max(offensive_multiplier(d, defender_types) for d in attack_type_datas)
