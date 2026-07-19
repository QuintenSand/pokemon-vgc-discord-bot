"""Discord embed builders — one embed per command, kept scannable."""

from typing import Dict, List, Tuple

import discord

from .calc import MAX_SP_PER_STAT, TOTAL_SP, hp_at_50, speed_tiers, stat_at_50
from .pokeapi import display_name
from .teamcheck import danger_ranking, weighted_score
from .typechart import group_by_multiplier

TYPE_COLORS = {
    "normal": 0xA8A77A, "fire": 0xEE8130, "water": 0x6390F0,
    "electric": 0xF7D02C, "grass": 0x7AC74C, "ice": 0x96D9D6,
    "fighting": 0xC22E28, "poison": 0xA33EA1, "ground": 0xE2BF65,
    "flying": 0xA98FF3, "psychic": 0xF95587, "bug": 0xA6B91A,
    "rock": 0xB6A136, "ghost": 0x735797, "dragon": 0x6F35FC,
    "dark": 0x705746, "steel": 0xB7B7CE, "fairy": 0xD685AD,
}

STAT_LABELS = {
    "hp": "HP", "attack": "Atk", "defense": "Def",
    "special-attack": "SpA", "special-defense": "SpD", "speed": "Spe",
}

MULTIPLIER_LABELS = [
    (4.0, "Weak (4x)"),
    (2.0, "Weak (2x)"),
    (0.5, "Resists (1/2x)"),
    (0.25, "Resists (1/4x)"),
    (0.0, "Immune (0x)"),
]


def _base_stats(pokemon: dict) -> Dict[str, int]:
    return {entry["stat"]["name"]: entry["base_stat"] for entry in pokemon["stats"]}


def _types(pokemon: dict) -> List[str]:
    return [entry["type"]["name"] for entry in pokemon["types"]]


def _sprite(pokemon: dict) -> str:
    sprites = pokemon["sprites"]
    official = sprites.get("other", {}).get("official-artwork", {}).get("front_default")
    return official or sprites.get("front_default") or ""


def _color(pokemon: dict) -> int:
    return TYPE_COLORS.get(_types(pokemon)[0], 0x99AAB5)


def _stat_bar(value: int, max_value: int = 255, width: int = 10) -> str:
    filled = round(value / max_value * width)
    return "▰" * filled + "▱" * (width - filled)


def dex_embed(pokemon: dict) -> discord.Embed:
    stats = _base_stats(pokemon)
    types = _types(pokemon)

    embed = discord.Embed(
        title=f"{display_name(pokemon['name'])}  #{pokemon['id']}",
        color=_color(pokemon),
    )
    embed.set_thumbnail(url=_sprite(pokemon))

    embed.add_field(
        name="Type",
        value=" / ".join(t.title() for t in types),
        inline=True,
    )

    abilities = []
    for entry in pokemon["abilities"]:
        name = display_name(entry["ability"]["name"])
        abilities.append(f"{name} *(hidden)*" if entry["is_hidden"] else name)
    embed.add_field(name="Abilities", value="\n".join(abilities), inline=True)

    lines = []
    for key, label in STAT_LABELS.items():
        value = stats[key]
        lines.append(f"`{label} {value:>3}` {_stat_bar(value)}")
    lines.append(f"`BST {sum(stats.values()):>3}`")
    embed.add_field(name="Base Stats", value="\n".join(lines), inline=False)

    base_speed = stats["speed"]
    embed.set_footer(
        text=f"Lv. 50 speed: {stat_at_50(base_speed)} neutral / "
        f"{stat_at_50(base_speed, MAX_SP_PER_STAT, 1.1)} max — try /speed for tiers"
    )
    return embed


def speed_embed(pokemon: dict) -> discord.Embed:
    base_speed = _base_stats(pokemon)["speed"]
    embed = discord.Embed(
        title=f"{display_name(pokemon['name'])} — Speed Tiers (Lv. 50)",
        description=f"Base Speed: **{base_speed}**",
        color=_color(pokemon),
    )
    embed.set_thumbnail(url=_sprite(pokemon))
    lines = [f"`{value:>3}` {label}" for label, value in speed_tiers(base_speed)]
    embed.add_field(name="Benchmarks", value="\n".join(lines), inline=False)
    embed.set_footer(text="Champions SP system (no IVs; alignments = natures)")
    return embed


def weakness_embed(pokemon: dict, multipliers: Dict[str, float]) -> discord.Embed:
    types = _types(pokemon)
    embed = discord.Embed(
        title=f"{display_name(pokemon['name'])} — Type Matchups",
        description="Type: " + " / ".join(t.title() for t in types),
        color=_color(pokemon),
    )
    embed.set_thumbnail(url=_sprite(pokemon))

    groups = group_by_multiplier(multipliers)
    for mult, label in MULTIPLIER_LABELS:
        names = groups.get(mult)
        if names:
            embed.add_field(
                name=label,
                value=", ".join(t.title() for t in sorted(names)),
                inline=False,
            )
    if len(embed.fields) == 0:
        embed.add_field(name="Neutral", value="Takes neutral damage from everything.")
    return embed


def usage_embed(entry: Dict, meta: Dict, sprite_url: str = "", color: int = 0x99AAB5) -> discord.Embed:
    """Smogon usage summary for one pokemon."""
    embed = discord.Embed(
        title=f"{entry['name']} — Usage #{entry['rank']}",
        description=f"Used in **{entry['usage']:.1f}%** of teams "
        f"({entry['raw_count']:,} raw entries)",
        color=color,
    )
    if sprite_url:
        embed.set_thumbnail(url=sprite_url)

    def fmt(pairs) -> str:
        return "\n".join(f"{name} — {pct:.1f}%" for name, pct in pairs) or "—"

    embed.add_field(name="Items", value=fmt(entry["items"]), inline=True)
    embed.add_field(name="Abilities", value=fmt(entry["abilities"]), inline=True)
    if entry["tera"]:
        embed.add_field(name="Tera Types", value=fmt(entry["tera"]), inline=True)
    embed.add_field(name="Moves", value=fmt(entry["moves"]), inline=True)
    embed.add_field(
        name="Spreads",
        value="\n".join(f"`{spread}` — {pct:.1f}%" for spread, pct in entry["spreads"]) or "—",
        inline=True,
    )
    if entry["teammates"]:
        embed.add_field(name="Common Teammates", value="\n".join(entry["teammates"]), inline=True)

    embed.set_footer(
        text=f"{meta['format']} · {meta['month']} · {meta['cutoff']}+ rating · "
        f"{meta['battles']:,} battles (Smogon)"
    )
    return embed


def compare_embed(pokemon_a: dict, pokemon_b: dict) -> discord.Embed:
    """Side-by-side level-50 speed comparison."""
    name_a = display_name(pokemon_a["name"])
    name_b = display_name(pokemon_b["name"])
    base_a = _base_stats(pokemon_a)["speed"]
    base_b = _base_stats(pokemon_b)["speed"]

    if base_a == base_b:
        verdict = f"Speed tie at equal investment (base {base_a})."
    else:
        fast, slow = (name_a, name_b) if base_a > base_b else (name_b, name_a)
        fast_max = stat_at_50(max(base_a, base_b), MAX_SP_PER_STAT, 1.1)
        slow_max = stat_at_50(min(base_a, base_b), MAX_SP_PER_STAT, 1.1)
        verdict = f"**{fast}** outspeeds **{slow}** at equal investment ({fast_max} vs {slow_max} at max)."

    embed = discord.Embed(
        title=f"{name_a} vs {name_b} — Speed (Lv. 50)",
        description=verdict,
        color=_color(pokemon_a if base_a >= base_b else pokemon_b),
    )
    embed.set_thumbnail(url=_sprite(pokemon_a if base_a >= base_b else pokemon_b))
    for name, base in ((name_a, base_a), (name_b, base_b)):
        lines = [f"`{value:>3}` {label}" for label, value in speed_tiers(base)]
        embed.add_field(name=f"{name} (base {base})", value="\n".join(lines), inline=True)
    return embed


def coverage_embed(
    attack_types: List[str],
    single_type_mults: Dict[str, float],
    meta_resists: List[Tuple[str, float]],
    meta_checked: int,
    meta_label: str,
) -> discord.Embed:
    """Offensive coverage of a set of attacking types."""
    embed = discord.Embed(
        title="Coverage: " + " + ".join(t.title() for t in attack_types),
        color=TYPE_COLORS.get(attack_types[0], 0x99AAB5),
    )
    groups = group_by_multiplier(single_type_mults)
    buckets = [
        (2.0, "Super effective vs"),
        (1.0, "Neutral vs"),
        (0.5, "Resisted by"),
        (0.0, "No effect on"),
    ]
    for mult, label in buckets:
        names = groups.get(mult)
        if names:
            embed.add_field(
                name=label,
                value=", ".join(t.title() for t in sorted(names)),
                inline=False,
            )

    if meta_resists:
        mult_label = {0.5: "½x", 0.25: "¼x", 0.0: "0x"}
        lines = [
            f"{name} ({mult_label.get(mult, f'{mult:g}x')})"
            for name, mult in meta_resists
        ]
        embed.add_field(
            name=f"Top meta mons that resist all of it",
            value="\n".join(lines),
            inline=False,
        )
    else:
        embed.add_field(
            name="Meta check",
            value=f"Nothing in the top {meta_checked} resists this coverage.",
            inline=False,
        )
    embed.set_footer(
        text=f"Meta check vs top {meta_checked} of {meta_label} · abilities ignored"
    )
    return embed


def damage_embed(
    attacker: dict,
    defender: dict,
    move_display: str,
    move_info: Dict,
    scenarios: List[Tuple[str, Tuple[int, int], int, str]],
) -> discord.Embed:
    """Damage calc result. scenarios: (label, (min,max), defender_hp, verdict)."""
    eff = move_info["effectiveness"]
    eff_note = {4.0: "4x super effective", 2.0: "2x super effective",
                1.0: "neutral", 0.5: "resisted (½x)", 0.25: "resisted (¼x)",
                0.0: "immune (0x)"}.get(eff, f"{eff:g}x")
    parts = [
        move_info["type"].title(),
        f"{move_info['power']} BP",
        move_info["damage_class"].title(),
    ]
    if move_info["stab"]:
        parts.append("STAB")
    if move_info["spread"]:
        parts.append("spread (x0.75)")
    if move_info["hits"] != "1":
        parts.append(f"x{move_info['hits']} hits")

    embed = discord.Embed(
        title=f"{display_name(attacker['name'])} {move_display} vs {display_name(defender['name'])}",
        description=" · ".join(parts) + f" — **{eff_note}**",
        color=TYPE_COLORS.get(move_info["type"], 0x99AAB5),
    )
    embed.set_thumbnail(url=_sprite(defender))
    for label, (dmg_min, dmg_max), hp, verdict in scenarios:
        pct_min, pct_max = dmg_min / hp * 100, dmg_max / hp * 100
        embed.add_field(
            name=label,
            value=f"`{dmg_min}–{dmg_max}` ({pct_min:.1f}–{pct_max:.1f}%) — **{verdict}**",
            inline=False,
        )
    embed.set_footer(
        text=f"Attacker: {MAX_SP_PER_STAT} SP, +alignment · "
        "no items/abilities/weather/crits · Lv. 50"
    )
    return embed


def team_embed(
    team_names: List[str],
    results: List[Dict],
    meta_label: str,
) -> discord.Embed:
    """Matchup report of a team vs the top meta threats.
    results: [{'name', 'status', 'gaps'}] ordered by threat usage."""
    covered = [r for r in results if r["status"] == "covered"]
    shaky = [r for r in results if r["status"] == "shaky"]
    problems = [r for r in results if r["status"] == "problem"]

    score = weighted_score(results)
    total = len(results)
    if score >= 0.75:
        color, grade = 0x57F287, "Solid"
    elif score >= 0.5:
        color, grade = 0xFEE75C, "Decent"
    else:
        color, grade = 0xED4245, "Risky"

    embed = discord.Embed(
        title="Team check: " + " / ".join(team_names),
        description=(
            f"**{grade}** — **{score * 100:.0f}%** usage-weighted coverage of "
            f"the top {total} mons in {meta_label} "
            f"({len(covered)}/{total} fully covered)."
        ),
        color=color,
    )
    if covered:
        embed.add_field(
            name=f"✅ Covered ({len(covered)})",
            value=", ".join(r["name"] for r in covered),
            inline=False,
        )
    for label, group in (("⚠️ Shaky", shaky), ("❌ Problems", problems)):
        if group:
            lines = [f"{r['name']} — {', '.join(r['gaps'])}" for r in group]
            embed.add_field(
                name=f"{label} ({len(group)})", value="\n".join(lines), inline=False
            )
    embed.set_footer(
        text="Covered = SE hit + switch-in never hit SE by its usual moves + "
        "faster mon. Offense from STAB types · abilities/items ignored"
    )
    return embed


def threats_embed(
    team_names: List[str],
    results: List[Dict],
    meta_label: str,
    max_shown: int = 10,
) -> discord.Embed:
    """The meta mons a team most needs to respect at team preview,
    ranked by usage x how badly the team loses to them."""
    dangers = danger_ranking(results)
    embed = discord.Embed(
        title="Biggest threats to: " + " / ".join(team_names),
        color=0xED4245 if dangers else 0x57F287,
    )
    if not dangers:
        embed.description = (
            f"Nothing in the top {len(results)} of {meta_label} is a real "
            "problem — every checked mon is covered. Nice team!"
        )
        return embed

    status_emoji = {"problem": "❌", "shaky": "⚠️"}
    lines = []
    for r in dangers[:max_shown]:
        lines.append(
            f"{status_emoji[r['status']]} **{r['name']}** "
            f"(#{r['rank']}, {r['usage']:.1f}% usage) — {', '.join(r['gaps'])}"
        )
    embed.description = "\n".join(lines)
    if len(dangers) > max_shown:
        embed.description += f"\n… and {len(dangers) - max_shown} more"
    embed.set_footer(
        text=f"Ranked by usage x severity · top {len(results)} of {meta_label} · "
        "abilities/items ignored"
    )
    return embed


def bulk_embed(pokemon: dict) -> discord.Embed:
    """Quick defensive reference: HP/Def/SpD spreads at level 50."""
    stats = _base_stats(pokemon)
    embed = discord.Embed(
        title=f"{display_name(pokemon['name'])} — Bulk (Lv. 50)",
        color=_color(pokemon),
    )
    embed.set_thumbnail(url=_sprite(pokemon))

    max_sp = MAX_SP_PER_STAT
    rows: List[Tuple[str, str]] = [
        ("HP", f"`{hp_at_50(stats['hp'])}` (0 SP) → `{hp_at_50(stats['hp'], max_sp)}` ({max_sp} SP)"),
        ("Defense", f"`{stat_at_50(stats['defense'])}` (0 SP) → `{stat_at_50(stats['defense'], max_sp, 1.1)}` ({max_sp} SP, +alignment)"),
        ("Sp. Def", f"`{stat_at_50(stats['special-defense'])}` (0 SP) → `{stat_at_50(stats['special-defense'], max_sp, 1.1)}` ({max_sp} SP, +alignment)"),
    ]
    for name, value in rows:
        embed.add_field(name=name, value=value, inline=False)
    embed.set_footer(text=f"Champions SP system: {TOTAL_SP} SP total, max {max_sp} per stat")
    return embed
