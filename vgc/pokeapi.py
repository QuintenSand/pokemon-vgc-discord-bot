"""Small async PokeAPI client with in-memory caching."""

from typing import Any, Dict, List, Optional

import aiohttp

BASE_URL = "https://pokeapi.co/api/v2"

# Common shorthand people type in chat -> PokeAPI pokemon name.
ALIASES = {
    "urshifu": "urshifu-single-strike",
    "urshifu-rapid": "urshifu-rapid-strike",
    "indeedee-f": "indeedee-female",
    "indeedee-m": "indeedee-male",
    "rotom-w": "rotom-wash",
    "rotom-h": "rotom-heat",
    "rotom-c": "rotom-mow",
    "rotom-f": "rotom-frost",
    "rotom-s": "rotom-fan",
    "landorus": "landorus-incarnate",
    "landorus-t": "landorus-therian",
    "tornadus": "tornadus-incarnate",
    "tornadus-t": "tornadus-therian",
    "thundurus": "thundurus-incarnate",
    "thundurus-t": "thundurus-therian",
    "enamorus": "enamorus-incarnate",
    "enamorus-t": "enamorus-therian",
    "giratina": "giratina-altered",
    "giratina-o": "giratina-origin",
    "kyurem-b": "kyurem-black",
    "kyurem-w": "kyurem-white",
    "necrozma-dm": "necrozma-dusk",
    "necrozma-dw": "necrozma-dawn",
    "necrozma-dusk-mane": "necrozma-dusk",
    "necrozma-dawn-wings": "necrozma-dawn",
    "tauros-paldea-combat": "tauros-paldea-combat-breed",
    "tauros-paldea-blaze": "tauros-paldea-blaze-breed",
    "tauros-paldea-aqua": "tauros-paldea-aqua-breed",
    "calyrex-ice": "calyrex-ice",
    "calyrex-shadow": "calyrex-shadow",
    "zacian-c": "zacian-crowned",
    "zamazenta-c": "zamazenta-crowned",
    "ogerpon-hearthflame": "ogerpon-hearthflame-mask",
    "ogerpon-wellspring": "ogerpon-wellspring-mask",
    "ogerpon-cornerstone": "ogerpon-cornerstone-mask",
    "basculegion": "basculegion-male",
    "basculegion-f": "basculegion-female",
    "toxtricity": "toxtricity-amped",
    "lycanroc": "lycanroc-midday",
    "mimikyu": "mimikyu-disguised",
    "keldeo": "keldeo-ordinary",
    "meloetta": "meloetta-aria",
    "shaymin": "shaymin-land",
    "deoxys": "deoxys-normal",
    "wishiwashi": "wishiwashi-solo",
    "eiscue": "eiscue-ice",
    "morpeko": "morpeko-full-belly",
    "zygarde": "zygarde-50",
    "tatsugiri": "tatsugiri-curly",
    "palafin": "palafin-zero",
    "maushold": "maushold-family-of-four",
    "squawkabilly": "squawkabilly-green-plumage",
    "dudunsparce": "dudunsparce-two-segment",
    "oinkologne": "oinkologne-male",
    "meowstic": "meowstic-male",
    "aegislash": "aegislash-shield",
    "minior": "minior-red-meteor",
    "darmanitan": "darmanitan-standard",
    "gimmighoul": "gimmighoul-chest",
    "flabebe": "flabebe",
    "nidoran-f": "nidoran-f",
    "nidoran-m": "nidoran-m",
}


def normalize_name(raw: str) -> str:
    """Turn user input into a PokeAPI-style name."""
    name = raw.strip().lower()
    for ch in ("'", ".", ":", "%"):
        name = name.replace(ch, "")
    name = name.replace("é", "e").replace(" ", "-")
    return ALIASES.get(name, name)


def display_name(api_name: str) -> str:
    """Turn 'urshifu-rapid-strike' into 'Urshifu Rapid Strike'."""
    return api_name.replace("-", " ").title()


class PokeAPIError(Exception):
    pass


class NotFoundError(PokeAPIError):
    pass


class PokeAPI:
    def __init__(self) -> None:
        self._session: Optional[aiohttp.ClientSession] = None
        self._cache: Dict[str, Any] = {}
        self._all_names: List[str] = []
        self._move_names: List[str] = []

    async def start(self) -> None:
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10),
            headers={"User-Agent": "pokemon-vgc-discord-bot"},
        )
        await self._load_name_list()

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def all_names(self) -> List[str]:
        return self._all_names

    @property
    def move_names(self) -> List[str]:
        return self._move_names

    async def _get(self, path: str) -> Any:
        if path in self._cache:
            return self._cache[path]
        assert self._session is not None, "PokeAPI.start() was not called"
        async with self._session.get(f"{BASE_URL}/{path}") as resp:
            if resp.status == 404:
                raise NotFoundError(path)
            if resp.status != 200:
                raise PokeAPIError(f"PokeAPI returned HTTP {resp.status} for {path}")
            data = await resp.json()
        self._cache[path] = data
        return data

    async def _load_name_list(self) -> None:
        try:
            data = await self._get("pokemon?limit=100000")
            self._all_names = [entry["name"] for entry in data["results"]]
            moves = await self._get("move?limit=100000")
            self._move_names = [entry["name"] for entry in moves["results"]]
        except PokeAPIError:
            pass  # autocomplete degrades gracefully

    async def get_pokemon(self, raw_name: str) -> Dict[str, Any]:
        """Fetch a pokemon, falling back to the species' default form."""
        name = normalize_name(raw_name)
        try:
            return await self._get(f"pokemon/{name}")
        except NotFoundError:
            # Maybe the user gave a species name whose default form differs
            # (e.g. 'basculegion' -> 'basculegion-male').
            species = await self._get(f"pokemon-species/{name}")
            for variety in species["varieties"]:
                if variety["is_default"]:
                    default_name = variety["pokemon"]["name"]
                    return await self._get(f"pokemon/{default_name}")
            raise

    async def get_type(self, type_name: str) -> Dict[str, Any]:
        return await self._get(f"type/{type_name}")

    async def get_move(self, raw_name: str) -> Dict[str, Any]:
        return await self._get(f"move/{normalize_name(raw_name)}")

    async def get_ability(self, ability_name: str) -> Dict[str, Any]:
        return await self._get(f"ability/{ability_name}")
