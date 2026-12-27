"""Riot Data Dragon metadata cache for mapping numeric League IDs to human-readable names."""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

import httpx

from .constants import CACHE_TTL_SECONDS, CHAMPION_ALIASES, DDRAGON_BASE, SHARD_NAMES


def normalize_name(name: str) -> str:
    """Normalize a champion/role name by lowercasing and stripping non-alphanumeric chars."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


@dataclass
class DataDragonCache:
    """In-memory TTL cache for Riot Data Dragon champion, item, rune, and spell mappings."""

    version: str | None = None
    loaded_at: float = 0.0
    champions_by_id: dict[int, str] = field(default_factory=dict)
    champions_by_norm: dict[str, int] = field(default_factory=dict)
    items_by_id: dict[int, str] = field(default_factory=dict)
    runes_by_id: dict[int, str] = field(default_factory=dict)
    trees_by_id: dict[int, str] = field(default_factory=dict)
    spells_by_id: dict[int, str] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def is_fresh(self) -> bool:
        return bool(self.version) and (time.monotonic() - self.loaded_at) < CACHE_TTL_SECONDS

    async def ensure_loaded(self, client: httpx.AsyncClient) -> None:
        if self.is_fresh():
            return
        async with self._lock:
            if self.is_fresh():
                return

            versions_resp = await client.get(f"{DDRAGON_BASE}/api/versions.json")
            versions_resp.raise_for_status()
            version = versions_resp.json()[0]

            base = f"{DDRAGON_BASE}/cdn/{version}/data/en_US"
            champ_resp, item_resp, rune_resp, spell_resp = await asyncio.gather(
                client.get(f"{base}/champion.json"),
                client.get(f"{base}/item.json"),
                client.get(f"{base}/runesReforged.json"),
                client.get(f"{base}/summoner.json"),
            )
            for resp in (champ_resp, item_resp, rune_resp, spell_resp):
                resp.raise_for_status()

            champions_by_id: dict[int, str] = {}
            champions_by_norm: dict[str, int] = {}
            for champ_key, info in champ_resp.json()["data"].items():
                cid = int(info["key"])
                cname = info["name"]
                champions_by_id[cid] = cname
                champions_by_norm[normalize_name(cname)] = cid
                champions_by_norm[normalize_name(champ_key)] = cid

            for alias, target in CHAMPION_ALIASES.items():
                if target in champions_by_norm:
                    champions_by_norm[alias] = champions_by_norm[target]

            items_by_id = {
                int(item_id): info["name"]
                for item_id, info in item_resp.json()["data"].items()
            }

            runes_by_id: dict[int, str] = {}
            trees_by_id: dict[int, str] = {}
            for tree in rune_resp.json():
                trees_by_id[int(tree["id"])] = tree["name"]
                for slot in tree.get("slots", []):
                    for rune in slot.get("runes", []):
                        runes_by_id[int(rune["id"])] = rune["name"]

            spells_by_id = {
                int(info["key"]): info["name"]
                for info in spell_resp.json()["data"].values()
            }

            self.version = version
            self.champions_by_id = champions_by_id
            self.champions_by_norm = champions_by_norm
            self.items_by_id = items_by_id
            self.runes_by_id = runes_by_id
            self.trees_by_id = trees_by_id
            self.spells_by_id = spells_by_id
            self.loaded_at = time.monotonic()

    def resolve_champion_id(self, champion: str) -> int:
        norm = normalize_name(champion)
        cid = self.champions_by_norm.get(norm)
        if cid is None:
            raise ValueError(
                f"Champion '{champion}' not found. Try a full name like 'Cho'Gath' or 'Jax'."
            )
        return cid

    def champion_name(self, cid: int) -> str:
        return self.champions_by_id.get(cid, f"Champion#{cid}")

    def item_name(self, iid: int | None) -> str:
        if not iid:
            return "None"
        return self.items_by_id.get(int(iid), f"Item#{iid}")

    def rune_name(self, rid: int | None) -> str:
        if not rid:
            return "None"
        rid_int = int(rid)
        return self.runes_by_id.get(rid_int, SHARD_NAMES.get(rid_int, f"Rune#{rid_int}"))

    def tree_name(self, tid: int | None) -> str:
        if not tid:
            return "None"
        return self.trees_by_id.get(int(tid), f"Tree#{tid}")

    def spell_name(self, sid: int | None) -> str:
        if not sid:
            return "None"
        return self.spells_by_id.get(int(sid), f"Spell#{sid}")
