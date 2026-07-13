# Pokémon VGC Discord Bot

A Discord bot for fast, clean Pokémon lookups aimed at VGC players. All stat
math uses **level 50** and **Pokémon Champions' Stat Point (SP) system**:
no IVs, 66 SP total with a 32 SP cap per stat (1 SP = +1 before the
alignment multiplier), and Stat Alignments in place of natures
(×0.9 / ×1.0 / ×1.1). Data comes from [PokéAPI](https://pokeapi.co/) and is
cached in memory, so repeat lookups are instant.

## Commands

| Command | What it shows |
|---|---|
| `/dex <pokemon>` | Types, abilities (incl. hidden) and base stats with bars |
| `/speed <pokemon>` | Level-50 speed tiers: min, neutral, max SP, Choice Scarf, Tailwind |
| `/weak <pokemon>` | Defensive type matchups: 4x/2x weaknesses, resists, immunities |
| `/bulk <pokemon>` | Level-50 HP / Defense / Sp. Def ranges (0 SP → 32 SP) |
| `/usage <pokemon>` | Smogon VGC usage: rank, items, abilities, moves, spreads, Tera types, teammates |
| `/compare <a> <b>` | Side-by-side level-50 speed tiers with an "who outspeeds" verdict |

Every command has **autocomplete** — start typing and pick from the list.
Common shorthand also works (`landorus-t`, `rotom-w`, `urshifu-rapid`, ...).

## Setup

1. **Create a Discord application** at the
   [Developer Portal](https://discord.com/developers/applications):
   - *New Application* → give it a name.
   - Under **Bot**, click *Reset Token* and copy the token.

2. **Install and configure:**

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # then paste your token into .env
   ```

   Optionally set `DEV_GUILD_ID` in `.env` to your server's ID so slash
   commands appear instantly while developing (global sync can take up to an
   hour).

3. **Invite the bot** to your server. In the Developer Portal under
   **OAuth2 → URL Generator**, select the scopes `bot` and
   `applications.commands` (no extra bot permissions needed — the bot only
   sends embeds), open the generated URL and pick your server.

4. **Run it:**

   ```sh
   python bot.py
   ```

## Project layout

```
bot.py            entry point + slash commands
vgc/pokeapi.py    async PokéAPI client, caching, name aliases
vgc/smogon.py     Smogon usage-stats client (auto-detects latest month/format)
vgc/calc.py       level-50 stat math for the Champions SP system
vgc/typechart.py  defensive type-matchup math
vgc/embeds.py     Discord embed builders
```

`/usage` automatically uses the newest month and the newest VGC regulation
published on [smogon.com/stats](https://www.smogon.com/stats/), at the highest
rating cutoff available. The download happens once at startup (in the
background) and is cached until the bot restarts.

## Ideas for later

- Damage calc shortcuts
- `/coverage <type> ...` — offensive coverage checker
