"""Pokemon VGC Discord bot — fast, clean lookups for VGC players.

Commands:
  /dex <pokemon>    overview: types, abilities, base stats
  /speed <pokemon>  level-50 speed tiers (min/max/scarf/tailwind)
  /weak <pokemon>   defensive type matchups
  /bulk <pokemon>   level-50 HP/Def/SpD ranges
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
from vgc.typechart import defensive_multipliers

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("vgc-bot")


class VGCBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.api = PokeAPI()

    async def setup_hook(self) -> None:
        await self.api.start()
        dev_guild_id = os.getenv("DEV_GUILD_ID")
        if dev_guild_id:
            guild = discord.Object(id=int(dev_guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Commands synced to dev guild %s", dev_guild_id)
        else:
            await self.tree.sync()
            log.info("Commands synced globally (may take up to an hour)")

    async def close(self) -> None:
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


def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token or token == "your-bot-token-here":
        raise SystemExit(
            "No bot token found. Copy .env.example to .env and set DISCORD_TOKEN."
        )
    bot.run(token)


if __name__ == "__main__":
    main()
