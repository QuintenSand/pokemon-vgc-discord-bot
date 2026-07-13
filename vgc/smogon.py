"""Client for Smogon's monthly Pokemon Champions VGC usage stats.

Discovers the newest month and Champions VGC regulation on
www.smogon.com/stats, downloads the chaos dump once and keeps a compact,
pre-formatted summary per pokemon in memory. Also downloads the plain
usage table (tiny) to know the full pool of mons seen in the format,
which doubles as the bot's legality roster.
"""

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from .pokeapi import PokeAPI, display_name, normalize_name

log = logging.getLogger("vgc-bot.smogon")

STATS_URL = "https://www.smogon.com/stats"

MONTH_RE = re.compile(r'href="(\d{4}-\d{2})/"')
FORMAT_RE = re.compile(r'href="gen(\d+)championsvgc(\d{4})(?:reg([a-z]+?))?(bo3)?-(\d+)\.txt"')
ROSTER_ROW_RE = re.compile(r"^\s*\|\s*\d+\s*\|\s*(\S[^|]*?)\s*\|", re.MULTILINE)

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def squash(name: str) -> str:
    """'Urshifu-Rapid-Strike' / 'urshifu-rapid-strike' -> 'urshifurapidstrike'."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


# Names whose real spelling keeps the hyphen (display_name would title-case
# them as 'U Turn', 'Will O Wisp', ...).
DISPLAY_OVERRIDES = {
    "uturn": "U-turn",
    "willowisp": "Will-O-Wisp",
    "xscissor": "X-Scissor",
    "doubleedge": "Double-Edge",
    "selfdestruct": "Self-Destruct",
    "freezedry": "Freeze-Dry",
    "topsyturvy": "Topsy-Turvy",
    "lockon": "Lock-On",
    "vcreate": "V-create",
    "trickortreat": "Trick-or-Treat",
    "wakeupslap": "Wake-Up Slap",
    "softboiled": "Soft-Boiled",
    "multiattack": "Multi-Attack",
}


class SmogonError(Exception):
    pass


class SmogonStats:
    def __init__(self, pokeapi: PokeAPI) -> None:
        self._pokeapi = pokeapi
        self._session: Optional[aiohttp.ClientSession] = None
        self._lock = asyncio.Lock()
        self._entries: Dict[str, Dict[str, Any]] = {}  # squashed name -> summary
        self._names_by_usage: List[str] = []  # smogon display names, best first
        self._roster: List[str] = []  # every mon seen in the format, by rank
        self._roster_keys: set = set()  # squashed roster names
        self.meta: Dict[str, Any] = {}
        self._display_lookup: Dict[str, str] = {}  # squashed id -> display name

    async def start(self) -> None:
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=120),
            headers={"User-Agent": "pokemon-vgc-discord-bot"},
        )

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def loaded(self) -> bool:
        return bool(self._entries)

    @property
    def names_by_usage(self) -> List[str]:
        return self._names_by_usage

    @property
    def roster(self) -> List[str]:
        """Every mon seen in the current Champions format, ordered by usage."""
        return self._roster

    def in_roster(self, raw_name: str) -> bool:
        """Whether a (PokeAPI- or Smogon-style) name is in the current format.
        Returns True when the roster hasn't loaded — never block on missing data."""
        if not self._roster_keys:
            return True
        return self._match(squash(normalize_name(raw_name)), self._roster_keys) is not None

    @staticmethod
    def _match(query: str, keys) -> Optional[str]:
        """Exact squashed match, else the longest prefix-compatible key
        (PokeAPI 'ogerpon-wellspring-mask' vs Smogon 'Ogerpon-Wellspring')."""
        if query in keys:
            return query
        best = None
        for key in keys:
            if query.startswith(key) or key.startswith(query):
                if best is None or len(key) > len(best):
                    best = key
        return best

    async def _get_text(self, url: str) -> str:
        assert self._session is not None, "SmogonStats.start() was not called"
        async with self._session.get(url) as resp:
            if resp.status != 200:
                raise SmogonError(f"HTTP {resp.status} for {url}")
            return await resp.text()

    async def _get_json(self, url: str) -> Any:
        assert self._session is not None, "SmogonStats.start() was not called"
        async with self._session.get(url) as resp:
            if resp.status != 200:
                raise SmogonError(f"HTTP {resp.status} for {url}")
            return await resp.json()

    async def _pick_format(self, month: str) -> Optional[Tuple[str, int]]:
        """Newest VGC format in a month + its highest rating cutoff."""
        index = await self._get_text(f"{STATS_URL}/{month}/")
        best_key: Optional[Tuple[int, int, str]] = None
        candidates: Dict[Tuple[int, int, str], Dict[bool, int]] = {}
        for gen, year, reg, bo3, cutoff in FORMAT_RE.findall(index):
            key = (int(gen), int(year), reg or "")
            per_key = candidates.setdefault(key, {})
            is_bo3 = bool(bo3)
            per_key[is_bo3] = max(per_key.get(is_bo3, 0), int(cutoff))
            if best_key is None or key > best_key:
                best_key = key
        if best_key is None:
            return None
        gen, year, reg = best_key
        # Prefer bo1 (bigger sample); fall back to bo3 if that's all there is.
        per_key = candidates[best_key]
        is_bo3 = False if False in per_key else True
        fmt = (
            f"gen{gen}championsvgc{year}"
            + (f"reg{reg}" if reg else "")
            + ("bo3" if is_bo3 else "")
        )
        return fmt, per_key[is_bo3]

    async def _load_display_lookup(self) -> None:
        """Map squashed PokeAPI ids ('choicescarf') to display names ('Choice Scarf')."""
        lookup: Dict[str, str] = {}
        for endpoint in ("move", "item", "ability"):
            data = await self._pokeapi._get(f"{endpoint}?limit=100000")
            for entry in data["results"]:
                lookup[squash(entry["name"])] = display_name(entry["name"])
        self._display_lookup = lookup

    def _display(self, raw_id: str) -> str:
        key = squash(raw_id)
        if key in DISPLAY_OVERRIDES:
            return DISPLAY_OVERRIDES[key]
        return self._display_lookup.get(key, raw_id.title())

    async def ensure_loaded(self) -> None:
        """Discover and download the latest stats. Safe to call repeatedly."""
        async with self._lock:
            if self._entries:
                return
            index = await self._get_text(f"{STATS_URL}/")
            months = sorted(set(MONTH_RE.findall(index)), reverse=True)
            if not months:
                raise SmogonError("No months found on the stats index")
            await self._load_display_lookup()
            # Newest month first; fall back if it has no VGC chaos file yet.
            for month in months[:3]:
                picked = await self._pick_format(month)
                if picked is None:
                    continue
                fmt, cutoff = picked
                try:
                    chaos = await self._get_json(
                        f"{STATS_URL}/{month}/chaos/{fmt}-{cutoff}.json"
                    )
                except SmogonError:
                    continue
                self._build_entries(month, chaos)
                await self._load_roster(month, fmt)
                log.info(
                    "Loaded Smogon stats: %s %s (cutoff %s, %s battles)",
                    month, fmt, cutoff, self.meta.get("battles"),
                )
                return
            raise SmogonError(
                "No usable Champions VGC chaos file found in recent months"
            )

    async def _load_roster(self, month: str, fmt: str) -> None:
        """The 0-rating usage table lists every mon that appeared in the
        format that month — our best proxy for the legal Champions roster."""
        try:
            table = await self._get_text(f"{STATS_URL}/{month}/{fmt}-0.txt")
        except SmogonError:
            log.warning("Roster table unavailable; legality checks disabled")
            return
        names = ROSTER_ROW_RE.findall(table)
        self._roster = names
        self._roster_keys = {squash(n) for n in names}

    def _build_entries(self, month: str, chaos: Dict[str, Any]) -> None:
        info = chaos["info"]
        year, month_num = month.split("-")
        self.meta = {
            "format": self._format_label(info["metagame"]),
            "month": f"{MONTH_NAMES[int(month_num) - 1]} {year}",
            "cutoff": info["cutoff"],
            "battles": info["number of battles"],
        }

        ranked = sorted(
            chaos["data"].items(), key=lambda kv: kv[1].get("usage", 0), reverse=True
        )
        self._names_by_usage = [name for name, _ in ranked]
        entries: Dict[str, Dict[str, Any]] = {}
        for rank, (name, mon) in enumerate(ranked, start=1):
            total = sum(mon["Abilities"].values()) or 1.0

            def top(category: Dict[str, float], n: int) -> List[Tuple[str, float]]:
                items = sorted(category.items(), key=lambda kv: kv[1], reverse=True)
                return [(k, v / total * 100) for k, v in items[:n] if v / total >= 0.005]

            spreads = [
                (spread.replace(":", " "), pct) for spread, pct in top(mon["Spreads"], 4)
            ]
            teammates = sorted(
                mon.get("Teammates", {}).items(), key=lambda kv: kv[1], reverse=True
            )
            entries[squash(name)] = {
                "name": name,
                "rank": rank,
                "usage": mon.get("usage", 0) * 100,
                "raw_count": mon.get("Raw count", 0),
                "abilities": [(self._display(k), p) for k, p in top(mon["Abilities"], 3)],
                "items": [(self._display(k), p) for k, p in top(mon["Items"], 5)],
                "moves": [(self._display(k), p) for k, p in top(mon["Moves"], 6)],
                # Champions has no Terastal; its data says {'Nothing': 100%}.
                "tera": [
                    (k.title(), p)
                    for k, p in top(mon.get("Tera Types", {}), 4)
                    if k.lower() != "nothing"
                ],
                "spreads": spreads,
                "teammates": [name for name, _ in teammates[:5]],
            }
        self._entries = entries

    @staticmethod
    def _format_label(metagame: str) -> str:
        m = re.match(r"gen(\d+)championsvgc(\d{4})(?:reg([a-z]+?))?(bo3)?$", metagame)
        if not m:
            return metagame
        gen, year, reg, bo3 = m.groups()
        label = f"Champions VGC {year}"
        if reg:
            label += " Reg " + "-".join(reg.upper())
        if bo3:
            label += " (Bo3)"
        return label

    def lookup(self, raw_name: str) -> Optional[Dict[str, Any]]:
        """Find a pokemon's usage summary, tolerant of form-name differences
        (PokeAPI 'ogerpon-wellspring-mask' vs Smogon 'Ogerpon-Wellspring')."""
        key = self._match(squash(normalize_name(raw_name)), self._entries)
        return self._entries[key] if key else None
