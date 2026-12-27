"""Async HTTP client for the Coachless.gg API."""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from . import __version__
from .constants import (
    CACHE_TTL_SECONDS,
    COACHLESS_API_BASE,
    DEFAULT_TIMEOUT_SECONDS,
    RANK_TO_TIERS,
    ROLE_TO_ID,
)


def build_headers() -> dict[str, str]:
    """Build HTTP headers, attaching optional Pro auth env vars if configured."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": f"coachless-mcp/{__version__}",
    }
    cookie = os.environ.get("COACHLESS_COOKIE", "").strip()
    if cookie:
        headers["Cookie"] = cookie
    auth_header = os.environ.get("COACHLESS_AUTH_HEADER", "").strip()
    if auth_header:
        headers["Authorization"] = auth_header
    return headers


def parse_role(role: str, *, allow_all: bool = False) -> int | None:
    """Parse a role string into a Coachless numeric role ID (or None for 'all')."""
    key = role.strip().lower()
    if allow_all and key == "all":
        return None
    role_id = ROLE_TO_ID.get(key)
    if role_id is None:
        valid = "'all', 'top', 'jungle', 'mid', 'bot', 'support'" if allow_all else (
            "'top', 'jungle', 'mid', 'bot', 'support'"
        )
        raise ValueError(f"Invalid role '{role}'. Use one of: {valid}.")
    return role_id


def parse_rank_tiers(rank: str) -> list[int]:
    """Parse a rank bracket string into a list of Coachless leagueTier IDs."""
    key = rank.strip().lower().replace("+", "_plus").replace(" ", "_")
    tiers = RANK_TO_TIERS.get(key)
    if tiers is None:
        raise ValueError(
            f"Unknown rank '{rank}'. Choose one of: {', '.join(RANK_TO_TIERS.keys())}."
        )
    return tiers


def parse_patch_string(patch: str) -> dict[str, int]:
    """Parse 'major.minor' (e.g. '16.24') into Coachless PatchDataSelectorDTO."""
    parts = patch.strip().split(".")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return {"major": int(parts[0]), "patch": int(parts[1])}
    raise ValueError(f"Invalid patch format '{patch}'. Expected 'major.minor' like '16.24'.")


class CoachlessClient:
    """Async client wrapping Coachless.gg REST endpoints with patch caching."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._timeout = timeout
        self._latest_patch: dict[str, int] | None = None
        self._latest_patch_loaded_at: float = 0.0

    def create_http_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self._timeout, headers=build_headers())

    async def get_patches(self, client: httpx.AsyncClient) -> list[dict[str, Any]]:
        resp = await client.get(f"{COACHLESS_API_BASE}/ChampionWinprob/GetPatches")
        resp.raise_for_status()
        patches: list[dict[str, Any]] = resp.json()
        patches.sort(key=lambda p: (int(p["major"]), int(p["patch"])), reverse=True)
        return patches

    async def resolve_patch(
        self, client: httpx.AsyncClient, patch: str | None
    ) -> dict[str, int]:
        if patch:
            return parse_patch_string(patch)
        now = time.monotonic()
        if self._latest_patch and (now - self._latest_patch_loaded_at) < CACHE_TTL_SECONDS:
            return self._latest_patch
        patches = await self.get_patches(client)
        if not patches:
            raise RuntimeError("Coachless API returned no available patches.")
        latest = patches[0]
        self._latest_patch = {"major": int(latest["major"]), "patch": int(latest["patch"])}
        self._latest_patch_loaded_at = now
        return self._latest_patch

    async def get_tier_list(
        self,
        client: httpx.AsyncClient,
        *,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
    ) -> list[dict[str, Any]]:
        payload = {
            "commonFilters": {
                "leagueTiers": tiers,
                "role": role_id,
                "patch": patch,
            }
        }
        resp = await client.post(f"{COACHLESS_API_BASE}/Champions/GetTierList", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def get_popular_builds(
        self,
        client: httpx.AsyncClient,
        *,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
    ) -> list[dict[str, Any]]:
        payload = {
            "commonFilters": {
                "leagueTiers": tiers,
                "role": role_id,
                "patch": patch,
            }
        }
        resp = await client.post(f"{COACHLESS_API_BASE}/Champions/GetPopularBuilds", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def get_recommended_builds(
        self,
        client: httpx.AsyncClient,
        *,
        champion_id: int,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
    ) -> dict[str, Any]:
        payload = {
            "commonFilters": {
                "championIds": [champion_id],
                "leagueTiers": tiers,
                "role": role_id,
                "patch": patch,
            }
        }
        resp = await client.post(
            f"{COACHLESS_API_BASE}/ChampionWinprob/GetRecommendedBuilds",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    async def get_global_item_stats(
        self,
        client: httpx.AsyncClient,
        *,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
    ) -> list[dict[str, Any]]:
        payload = {
            "commonFilters": {
                "leagueTiers": tiers,
                "role": role_id,
                "patch": patch,
            }
        }
        resp = await client.post(
            f"{COACHLESS_API_BASE}/ChampionWinprob/GetGlobalItemStatistics",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()
