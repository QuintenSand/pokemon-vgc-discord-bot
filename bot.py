"""Pokemon VGC Discord bot — fast, clean lookups for VGC players.

Commands:
  /dex <pokemon>       overview: types, abilities, base stats
  /speed <pokemon>     level-50 speed tiers (min/max/scarf/tailwind)
  /weak <pokemon>      defensive type matchups
  /bulk <pokemon>      level-50 HP/Def/SpD ranges
  /usage <pokemon>     Smogon VGC usage: items, moves, spreads, Tera, teammates
  /compare <a> <b>     side-by-side level-50 speed comparison
"""

import asyncio
import logging
import os
from typing import List, Optional

import discord
from discord import app_commands
from dotenv import load_dotenv

from vgc import embeds
from vgc.pokeapi import NotFoundError, PokeAPI, PokeAPIError, display_name, normalize_name
from vgc.smogon import SmogonError, SmogonStats, squash
from vgc.typechart import defensive_multipliers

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
    """Fetch a pokemon; on failure send a friendly message and return None."""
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


@bot.tree.command(name="usage", description="Smogon VGC usage: items, moves, spreads, Tera types, teammates")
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


def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token or token == "your-bot-token-here":
        raise SystemExit(
            "No bot token found. Copy .env.example to .env and set DISCORD_TOKEN."
        )
    bot.run(token)


if __name__ == "__main__":
    main()
