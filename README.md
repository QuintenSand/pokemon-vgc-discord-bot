# Pokémon Champions VGC Discord Bot

A Discord bot for fast, clean Pokémon lookups built for **Pokémon
Champions**, the current competitive game. All stat math uses **level 50**
and Champions' **Stat Point (SP) system**: no IVs, 66 SP total with a 32 SP
cap per stat (1 SP = +1 before the alignment multiplier), and Stat
Alignments in place of natures (×0.9 / ×1.0 / ×1.1).

The bot auto-detects the current Champions VGC regulation from
[Smogon's usage stats](https://www.smogon.com/stats/) and restricts
lookups and autocomplete to mons actually in that format. Pokémon data
comes from [PokéAPI](https://pokeapi.co/) and is cached in memory, so
repeat lookups are instant.

## Commands

| Command | What it shows |
|---|---|
| `/dex <pokemon>` | Types, abilities (incl. hidden) and base stats with bars |
| `/speed <pokemon>` | Level-50 speed tiers: min, neutral, max SP, Choice Scarf, Tailwind |
| `/weak <pokemon>` | Defensive type matchups: 4x/2x weaknesses, resists, immunities |
| `/bulk <pokemon>` | Level-50 HP / Defense / Sp. Def ranges (0 SP → 32 SP) |
| `/usage <pokemon>` | Champions ranked usage: rank, items, abilities, moves, spreads, teammates |
| `/compare <a> <b>` | Side-by-side level-50 speed tiers with a "who outspeeds" verdict |
| `/coverage <t1> [t2-t4]` | Offensive coverage vs the 18-type chart, plus which top meta mons resist all of it |
| `/damage <atk> <move> <def>` | Quick level-50 damage calc: ranges + KO verdicts vs 0 SP and max bulk |
| `/team <p1> <p2> [p3-p6]` | Matchup check of your team vs the top 15 meta mons: SE coverage, switch-ins vs their real movesets, speed — graded by usage-weighted coverage |
| `/threats <p1> <p2> [p3-p6]` | The meta mons your team most needs to respect at team preview, ranked by usage × severity |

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
vgc/smogon.py     Champions usage-stats client (auto-detects latest month/regulation)
vgc/calc.py       level-50 stat math for the Champions SP system
vgc/typechart.py  type-matchup math (defensive and offensive)
vgc/damage.py     simplified level-50 damage formula
vgc/embeds.py     Discord embed builders
```

The bot automatically uses the newest month and the newest Champions VGC
regulation published on [smogon.com/stats](https://www.smogon.com/stats/)
(currently Reg M-B), at the highest rating cutoff available. The download
happens once at startup (in the background) and is cached until the bot
restarts.

## Known limits

- `/damage` ignores items, abilities, weather, screens and crits — it's a
  quick sanity check, not a full calculator.
- Brand-new Champions Mega Evolutions that PokéAPI doesn't know yet can't
  be looked up with `/dex`-style commands, but `/usage` still works for
  them (that data comes straight from Smogon).
