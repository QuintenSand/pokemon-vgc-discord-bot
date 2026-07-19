"""Pokemon Champions VGC Discord bot — fast, clean lookups for the current
competitive format. Stat math uses Champions' SP system; lookups are
restricted to mons seen in the current ranked regulation.

Commands:
  /dex <pokemon>            overview: types, abilities, base stats
  /speed <pokemon>          level-50 speed tiers (min/max/scarf/tailwind)
  /weak <pokemon>           defensive type matchups
  /bulk <pokemon>           level-50 HP/Def/SpD ranges
  /usage <pokemon>          Smogon usage: items, moves, spreads, teammates
  /compare <a> <b>          side-by-side level-50 speed comparison
  /coverage <t1> [t2-t4]    offensive coverage vs the type chart + meta
  /damage <atk> <move> <def> quick level-50 damage calc with KO verdicts
  /team <p1..p6>            team matchup check vs the top meta mons
  /threats <p1..p6>         which meta mons your team should fear most
"""

import asyncio
import logging
import os
from typing import List, Optional

import discord
from discord import app_commands
from dotenv import load_dotenv

from vgc import embeds, teamcheck
from vgc.calc import MAX_SP_PER_STAT, hp_at_50, stat_at_50
from vgc.damage import SPREAD_TARGETS, damage_range, ko_verdict
from vgc.pokeapi import NotFoundError, PokeAPI, PokeAPIError, display_name, normalize_name
from vgc.smogon import SmogonError, SmogonStats, squash
from vgc.typechart import ALL_TYPES, best_multiplier, defensive_multipliers, offensive_multiplier

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("vgc-bot")


class VGCBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.api = PokeAPI()
        self.smogon = SmogonStats(self.api)

    async def setup_hook(self) -> None:
        await self.api.start()
        await self.smogon.start()
        # Usage stats are a big download; warm them up in the background so
        # the first /usage doesn't have to wait.
        self._smogon_prefetch = asyncio.create_task(self._prefetch_smogon())
        dev_guild_id = os.getenv("DEV_GUILD_ID")
        if dev_guild_id:
            guild = discord.Object(id=int(dev_guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Commands synced to dev guild %s", dev_guild_id)
        else:
            await self.tree.sync()
            log.info("Commands synced globally (may take up to an hour)")

    async def _prefetch_smogon(self) -> None:
        try:
            await self.smogon.ensure_loaded()
        except Exception:
            log.exception("Prefetching Smogon usage stats failed; will retry on demand")

    async def close(self) -> None:
        await self.smogon.close()
        await self.api.close()
        await super().close()


bot = VGCBot()


async def pokemon_autocomplete(
    interaction: discord.Interaction, current: str
) -> List[app_commands.Choice[str]]:
    """Suggest mons from the current Champions format (falls back to the
    full dex before the roster has loaded)."""
    if bot.smogon.roster:
        query = squash(current)
        matches = [n for n in bot.smogon.roster if query in squash(n)][:25]
        return [app_commands.Choice(name=n, value=n) for n in matches]
    query = normalize_name(current) if current else ""
    names = bot.api.all_names
    if query:
        starts = [n for n in names if n.startswith(query)]
        contains = [n for n in names if query in n and not n.startswith(query)]
        matches = (starts + contains)[:25]
    else:
        matches = names[:25]
    return [app_commands.Choice(name=display_name(n), value=n) for n in matches]


async def fetch_or_report(interaction: discord.Interaction, name: str) -> Optional[dict]:
    """Fetch a Champions-legal pokemon; on failure send a friendly message
    and return None."""
    if not bot.smogon.in_roster(name):
        await interaction.followup.send(
            f"**{name}** isn't in the current Pokémon Champions format "
            f"({bot.smogon.meta.get('format', 'current regulation')})."
        )
        return None
    try:
        return await bot.api.get_pokemon(name)
    except NotFoundError:
        await interaction.followup.send(
            f"Couldn't find a Pokémon called **{name}**. "
            "Check the spelling, or pick one from the autocomplete list."
        )
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        log.exception("PokeAPI request failed for %s", name)
        await interaction.followup.send(
            "PokéAPI seems to be having trouble right now — try again in a moment."
        )
    return None


@bot.tree.command(name="dex", description="Quick overview: types, abilities and base stats")
@app_commands.describe(pokemon="Which Pokémon to look up")
@app_commands.autocomplete(pokemon=pokemon_autocomplete)
async def dex(interaction: discord.Interaction, pokemon: str) -> None:
    await interaction.response.defer()
    data = await fetch_or_report(interaction, pokemon)
    if data:
        await interaction.followup.send(embed=embeds.dex_embed(data))


@bot.tree.command(name="speed", description="Level-50 speed tiers (min, max, Scarf, Tailwind)")
@app_commands.describe(pokemon="Which Pokémon to look up")
@app_commands.autocomplete(pokemon=pokemon_autocomplete)
async def speed(interaction: discord.Interaction, pokemon: str) -> None:
    await interaction.response.defer()
    data = await fetch_or_report(interaction, pokemon)
    if data:
        await interaction.followup.send(embed=embeds.speed_embed(data))


@bot.tree.command(name="weak", description="Defensive type matchups (weaknesses, resists, immunities)")
@app_commands.describe(pokemon="Which Pokémon to look up")
@app_commands.autocomplete(pokemon=pokemon_autocomplete)
async def weak(interaction: discord.Interaction, pokemon: str) -> None:
    await interaction.response.defer()
    data = await fetch_or_report(interaction, pokemon)
    if data is None:
        return
    try:
        type_datas = [
            await bot.api.get_type(entry["type"]["name"]) for entry in data["types"]
        ]
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        log.exception("Type lookup failed for %s", pokemon)
        await interaction.followup.send(
            "PokéAPI seems to be having trouble right now — try again in a moment."
        )
        return
    multipliers = defensive_multipliers(type_datas)
    await interaction.followup.send(embed=embeds.weakness_embed(data, multipliers))


@bot.tree.command(name="bulk", description="Level-50 HP / Def / SpD ranges")
@app_commands.describe(pokemon="Which Pokémon to look up")
@app_commands.autocomplete(pokemon=pokemon_autocomplete)
async def bulk(interaction: discord.Interaction, pokemon: str) -> None:
    await interaction.response.defer()
    data = await fetch_or_report(interaction, pokemon)
    if data:
        await interaction.followup.send(embed=embeds.bulk_embed(data))


async def usage_autocomplete(
    interaction: discord.Interaction, current: str
) -> List[app_commands.Choice[str]]:
    """Autocomplete from the mons actually in the current usage stats,
    best-ranked first. Falls back to the full dex list before stats load."""
    if not bot.smogon.loaded:
        return await pokemon_autocomplete(interaction, current)
    query = squash(current)
    matches = [n for n in bot.smogon.names_by_usage if query in squash(n)][:25]
    return [app_commands.Choice(name=n, value=n) for n in matches]


@bot.tree.command(name="usage", description="Champions ranked usage: items, abilities, moves, spreads, teammates")
@app_commands.describe(pokemon="Which Pokémon to look up")
@app_commands.autocomplete(pokemon=usage_autocomplete)
async def usage(interaction: discord.Interaction, pokemon: str) -> None:
    await interaction.response.defer()
    try:
        await bot.smogon.ensure_loaded()
    except (SmogonError, asyncio.TimeoutError, OSError):
        log.exception("Loading Smogon stats failed")
        await interaction.followup.send(
            "Couldn't reach Smogon's usage stats right now — try again in a bit."
        )
        return
    entry = bot.smogon.lookup(pokemon)
    if entry is None:
        await interaction.followup.send(
            f"No usage data for **{pokemon}** in the current format "
            f"({bot.smogon.meta['format']}) — it may not be legal or just unused."
        )
        return
    # Sprite/color are nice-to-have; don't fail the command over them.
    sprite_url, color = "", 0x99AAB5
    try:
        data = await bot.api.get_pokemon(entry["name"])
        sprite_url = embeds._sprite(data)
        color = embeds._color(data)
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        pass
    await interaction.followup.send(
        embed=embeds.usage_embed(entry, bot.smogon.meta, sprite_url, color)
    )


@bot.tree.command(name="compare", description="Side-by-side level-50 speed comparison of two Pokémon")
@app_commands.describe(first="First Pokémon", second="Second Pokémon")
@app_commands.autocomplete(first=pokemon_autocomplete, second=pokemon_autocomplete)
async def compare(interaction: discord.Interaction, first: str, second: str) -> None:
    await interaction.response.defer()
    data_a = await fetch_or_report(interaction, first)
    if data_a is None:
        return
    data_b = await fetch_or_report(interaction, second)
    if data_b is None:
        return
    await interaction.followup.send(embed=embeds.compare_embed(data_a, data_b))


TYPE_CHOICES = [app_commands.Choice(name=t.title(), value=t) for t in ALL_TYPES]
META_CHECK_TOP = 40


async def _meta_types(name: str) -> Optional[List[str]]:
    """Types of a smogon-named meta mon; None if PokeAPI doesn't know it
    (e.g. brand-new Champions megas)."""
    try:
        data = await bot.api.get_pokemon(name)
        return [t["type"]["name"] for t in data["types"]]
    except Exception:
        return None


@bot.tree.command(name="coverage", description="How well 1-4 attacking types cover the type chart and the current meta")
@app_commands.describe(type1="First attacking type", type2="Second attacking type",
                       type3="Third attacking type", type4="Fourth attacking type")
@app_commands.choices(type1=TYPE_CHOICES, type2=TYPE_CHOICES, type3=TYPE_CHOICES, type4=TYPE_CHOICES)
async def coverage(
    interaction: discord.Interaction,
    type1: str,
    type2: Optional[str] = None,
    type3: Optional[str] = None,
    type4: Optional[str] = None,
) -> None:
    await interaction.response.defer()
    attack_types = list(dict.fromkeys(t for t in (type1, type2, type3, type4) if t))
    try:
        type_datas = [await bot.api.get_type(t) for t in attack_types]
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        log.exception("Type lookup failed for coverage")
        await interaction.followup.send(
            "PokéAPI seems to be having trouble right now — try again in a moment."
        )
        return

    single_mults = {t: best_multiplier(type_datas, [t]) for t in ALL_TYPES}

    meta_resists: List = []
    meta_names = bot.smogon.names_by_usage[:META_CHECK_TOP]
    if meta_names:
        types_per_mon = await asyncio.gather(*(_meta_types(n) for n in meta_names))
        for name, mon_types in zip(meta_names, types_per_mon):
            if mon_types is None:
                continue
            mult = best_multiplier(type_datas, mon_types)
            if mult < 1:
                meta_resists.append((name, mult))
    await interaction.followup.send(
        embed=embeds.coverage_embed(
            attack_types, single_mults, meta_resists, len(meta_names),
            bot.smogon.meta.get("format", "the current meta"),
        )
    )


async def move_autocomplete(
    interaction: discord.Interaction, current: str
) -> List[app_commands.Choice[str]]:
    query = normalize_name(current) if current else ""
    names = bot.api.move_names
    starts = [n for n in names if n.startswith(query)]
    contains = [n for n in names if query in n and not n.startswith(query)]
    matches = (starts + contains)[:25]
    return [app_commands.Choice(name=display_name(n), value=n) for n in matches]


@bot.tree.command(name="damage", description="Quick level-50 damage calc (max-SP attacker, no items/abilities)")
@app_commands.describe(attacker="Attacking Pokémon", move="The move used", defender="Defending Pokémon")
@app_commands.autocomplete(attacker=pokemon_autocomplete, defender=pokemon_autocomplete)
@app_commands.autocomplete(move=move_autocomplete)
async def damage(interaction: discord.Interaction, attacker: str, move: str, defender: str) -> None:
    await interaction.response.defer()
    atk_data = await fetch_or_report(interaction, attacker)
    if atk_data is None:
        return
    def_data = await fetch_or_report(interaction, defender)
    if def_data is None:
        return
    try:
        move_data = await bot.api.get_move(move)
    except NotFoundError:
        await interaction.followup.send(f"Couldn't find a move called **{move}**.")
        return
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        log.exception("Move lookup failed for %s", move)
        await interaction.followup.send(
            "PokéAPI seems to be having trouble right now — try again in a moment."
        )
        return

    damage_class = move_data["damage_class"]["name"]
    power = move_data.get("power")
    if damage_class == "status" or not power:
        await interaction.followup.send(
            f"**{display_name(move_data['name'])}** has no base power to calc "
            "(status or fixed-damage move)."
        )
        return

    move_type = move_data["type"]["name"]
    atk_types = [t["type"]["name"] for t in atk_data["types"]]
    def_types = [t["type"]["name"] for t in def_data["types"]]
    type_data = await bot.api.get_type(move_type)
    effectiveness = offensive_multiplier(type_data, def_types)

    atk_stats = {s["stat"]["name"]: s["base_stat"] for s in atk_data["stats"]}
    def_stats = {s["stat"]["name"]: s["base_stat"] for s in def_data["stats"]}
    atk_base = atk_stats["attack" if damage_class == "physical" else "special-attack"]
    def_key = "defense" if damage_class == "physical" else "special-defense"
    attack_stat = stat_at_50(atk_base, MAX_SP_PER_STAT, 1.1)

    meta = move_data.get("meta") or {}
    hits_min = meta.get("min_hits") or 1
    hits_max = meta.get("max_hits") or 1
    spread = move_data["target"]["name"] in SPREAD_TARGETS
    stab = move_type in atk_types

    scenarios = []
    for label, hp, defense in (
        ("vs 0 SP bulk (neutral)", hp_at_50(def_stats["hp"]),
         stat_at_50(def_stats[def_key])),
        (f"vs {MAX_SP_PER_STAT} HP / {MAX_SP_PER_STAT} {'Def' if def_key == 'defense' else 'SpD'} SP (+alignment)",
         hp_at_50(def_stats["hp"], MAX_SP_PER_STAT),
         stat_at_50(def_stats[def_key], MAX_SP_PER_STAT, 1.1)),
    ):
        dmg = damage_range(power, attack_stat, defense, stab, effectiveness,
                           spread, hits_min, hits_max)
        scenarios.append((label, dmg, hp, ko_verdict(dmg[0], dmg[1], hp)))

    move_info = {
        "type": move_type, "power": power, "damage_class": damage_class,
        "stab": stab, "spread": spread, "effectiveness": effectiveness,
        "hits": str(hits_max) if hits_min == hits_max else f"{hits_min}–{hits_max}",
    }
    await interaction.followup.send(
        embed=embeds.damage_embed(atk_data, def_data, display_name(move_data["name"]),
                                  move_info, scenarios)
    )


TEAM_CHECK_THREATS = 15
THREATS_CHECK_THREATS = 25


def _build_threats(count: int) -> List[dict]:
    threats = []
    for threat_name in bot.smogon.names_by_usage[:count]:
        entry = bot.smogon.lookup(threat_name)
        if entry is None:
            continue
        threats.append({
            "name": threat_name,
            # top 4 moves ~ one real set; using all 6 overstates its coverage
            "moves": [m for m, _ in entry["moves"][:4]],
            "usage": entry["usage"],
            "rank": entry["rank"],
        })
    return threats


async def _analyze_user_team(
    interaction: discord.Interaction, raw_names: List[str], threat_count: int
) -> Optional[tuple]:
    """Shared /team + /threats pipeline: load stats, fetch the team,
    analyze the top threats. None if anything was already reported."""
    names = list(dict.fromkeys(n for n in raw_names if n))
    try:
        await bot.smogon.ensure_loaded()
    except (SmogonError, asyncio.TimeoutError, OSError):
        log.exception("Loading Smogon stats failed")
        await interaction.followup.send(
            "Couldn't reach Smogon's usage stats right now — try again in a bit."
        )
        return None

    members = []
    for name in names:
        data = await fetch_or_report(interaction, name)
        if data is None:
            return None
        members.append(data)

    try:
        results = await teamcheck.analyze_team(
            bot.api, members, _build_threats(threat_count)
        )
    except (PokeAPIError, asyncio.TimeoutError, OSError):
        log.exception("Team analysis failed")
        await interaction.followup.send(
            "PokéAPI seems to be having trouble right now — try again in a moment."
        )
        return None
    if not results:
        await interaction.followup.send("Couldn't analyze any meta threats right now.")
        return None
    team_names = [display_name(m["name"]) for m in members]
    return team_names, results


@bot.tree.command(name="team", description="How well does your team match up into the current meta's top mons?")
@app_commands.describe(
    pokemon1="Team member 1", pokemon2="Team member 2", pokemon3="Team member 3",
    pokemon4="Team member 4", pokemon5="Team member 5", pokemon6="Team member 6",
)
@app_commands.autocomplete(
    pokemon1=pokemon_autocomplete, pokemon2=pokemon_autocomplete,
    pokemon3=pokemon_autocomplete, pokemon4=pokemon_autocomplete,
    pokemon5=pokemon_autocomplete, pokemon6=pokemon_autocomplete,
)
async def team(
    interaction: discord.Interaction,
    pokemon1: str,
    pokemon2: str,
    pokemon3: Optional[str] = None,
    pokemon4: Optional[str] = None,
    pokemon5: Optional[str] = None,
    pokemon6: Optional[str] = None,
) -> None:
    await interaction.response.defer()
    analyzed = await _analyze_user_team(
        interaction,
        [pokemon1, pokemon2, pokemon3, pokemon4, pokemon5, pokemon6],
        TEAM_CHECK_THREATS,
    )
    if analyzed is None:
        return
    team_names, results = analyzed
    await interaction.followup.send(
        embed=embeds.team_embed(team_names, results, bot.smogon.meta["format"])
    )


@bot.tree.command(name="threats", description="Which top meta mons does your team most need to watch out for?")
@app_commands.describe(
    pokemon1="Team member 1", pokemon2="Team member 2", pokemon3="Team member 3",
    pokemon4="Team member 4", pokemon5="Team member 5", pokemon6="Team member 6",
)
@app_commands.autocomplete(
    pokemon1=pokemon_autocomplete, pokemon2=pokemon_autocomplete,
    pokemon3=pokemon_autocomplete, pokemon4=pokemon_autocomplete,
    pokemon5=pokemon_autocomplete, pokemon6=pokemon_autocomplete,
)
async def threats(
    interaction: discord.Interaction,
    pokemon1: str,
    pokemon2: str,
    pokemon3: Optional[str] = None,
    pokemon4: Optional[str] = None,
    pokemon5: Optional[str] = None,
    pokemon6: Optional[str] = None,
) -> None:
    await interaction.response.defer()
    analyzed = await _analyze_user_team(
        interaction,
        [pokemon1, pokemon2, pokemon3, pokemon4, pokemon5, pokemon6],
        THREATS_CHECK_THREATS,
    )
    if analyzed is None:
        return
    team_names, results = analyzed
    await interaction.followup.send(
        embed=embeds.threats_embed(team_names, results, bot.smogon.meta["format"])
    )


def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token or token == "your-bot-token-here":
        raise SystemExit(
            "No bot token found. Copy .env.example to .env and set DISCORD_TOKEN."
        )
    bot.run(token)


if __name__ == "__main__":
    main()
