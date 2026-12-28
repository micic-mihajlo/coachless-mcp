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


class CoachlessProRequiredError(PermissionError):
    """Raised when a Coachless endpoint or filter requires Coachless Pro authentication."""


def has_pro_auth() -> bool:
    """Return True if COACHLESS_COOKIE or COACHLESS_AUTH_HEADER is configured."""
    return bool(
        os.environ.get("COACHLESS_COOKIE", "").strip()
        or os.environ.get("COACHLESS_AUTH_HEADER", "").strip()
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
        valid = (
            "'all', 'top', 'jungle', 'mid', 'bot', 'support'"
            if allow_all
            else "'top', 'jungle', 'mid', 'bot', 'support'"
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


def parse_patch_string(patch: str, *, patch_additions: int = 0) -> dict[str, int]:
    """Parse 'major.minor' (e.g. '16.24') into Coachless PatchDataSelectorDTO."""
    if patch_additions < 0:
        raise ValueError("patch_additions must be >= 0.")
    parts = patch.strip().split(".")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        dto: dict[str, int] = {"major": int(parts[0]), "patch": int(parts[1])}
        if patch_additions > 0:
            dto["patchAdditions"] = patch_additions
        return dto
    raise ValueError(f"Invalid patch format '{patch}'. Expected 'major.minor' like '16.24'.")


def build_common_filters(
    *,
    tiers: list[int],
    role_id: int,
    patch: dict[str, int],
    champion_id: int | None = None,
    matchup_champion_id: int | None = None,
) -> dict[str, Any]:
    """Construct Coachless CommonFiltersDTO payload."""
    filters: dict[str, Any] = {
        "leagueTiers": tiers,
        "role": role_id,
        "patch": patch,
    }
    if champion_id is not None:
        filters["championIds"] = [champion_id]
    if matchup_champion_id is not None:
        filters["matchupChampionIds"] = [matchup_champion_id]
    return filters


def _raise_for_coachless_status(resp: httpx.Response, feature: str) -> None:
    if resp.status_code in (401, 403):
        raise CoachlessProRequiredError(
            f"{feature} requires Coachless Pro authentication (HTTP {resp.status_code}). "
            "Set COACHLESS_COOKIE or COACHLESS_AUTH_HEADER in your MCP server env to unlock "
            "matchup filters, multi-patch aggregation, and skill-order suggestions."
        )
    resp.raise_for_status()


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
        self,
        client: httpx.AsyncClient,
        patch: str | None,
        *,
        patch_additions: int = 0,
    ) -> dict[str, int]:
        if patch:
            return parse_patch_string(patch, patch_additions=patch_additions)
        if patch_additions < 0:
            raise ValueError("patch_additions must be >= 0.")
        now = time.monotonic()
        if not (self._latest_patch and (now - self._latest_patch_loaded_at) < CACHE_TTL_SECONDS):
            patches = await self.get_patches(client)
            if not patches:
                raise RuntimeError("Coachless API returned no available patches.")
            latest = patches[0]
            self._latest_patch = {"major": int(latest["major"]), "patch": int(latest["patch"])}
            self._latest_patch_loaded_at = now

        assert self._latest_patch is not None
        dto = dict(self._latest_patch)
        if patch_additions > 0:
            dto["patchAdditions"] = patch_additions
        return dto

    async def get_tier_list(
        self,
        client: httpx.AsyncClient,
        *,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
        matchup_champion_id: int | None = None,
    ) -> list[dict[str, Any]]:
        payload = {
            "commonFilters": build_common_filters(
                tiers=tiers,
                role_id=role_id,
                patch=patch,
                matchup_champion_id=matchup_champion_id,
            )
        }
        resp = await client.post(f"{COACHLESS_API_BASE}/Champions/GetTierList", json=payload)
        _raise_for_coachless_status(resp, "Tier list query with Pro filters")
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
            "commonFilters": build_common_filters(tiers=tiers, role_id=role_id, patch=patch)
        }
        resp = await client.post(f"{COACHLESS_API_BASE}/Champions/GetPopularBuilds", json=payload)
        _raise_for_coachless_status(resp, "Popular builds query")
        return resp.json()

    async def get_recommended_builds(
        self,
        client: httpx.AsyncClient,
        *,
        champion_id: int,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
        matchup_champion_id: int | None = None,
    ) -> dict[str, Any]:
        payload = {
            "commonFilters": build_common_filters(
                tiers=tiers,
                role_id=role_id,
                patch=patch,
                champion_id=champion_id,
                matchup_champion_id=matchup_champion_id,
            )
        }
        resp = await client.post(
            f"{COACHLESS_API_BASE}/ChampionWinprob/GetRecommendedBuilds",
            json=payload,
        )
        _raise_for_coachless_status(resp, "Recommended builds with matchup/multi-patch filters")
        return resp.json()

    async def get_skill_up_suggestion(
        self,
        client: httpx.AsyncClient,
        *,
        champion_id: int,
        tiers: list[int],
        role_id: int,
        patch: dict[str, int],
        matchup_champion_id: int | None = None,
    ) -> dict[str, Any]:
        payload = {
            "commonFilters": build_common_filters(
                tiers=tiers,
                role_id=role_id,
                patch=patch,
                champion_id=champion_id,
                matchup_champion_id=matchup_champion_id,
            )
        }
        resp = await client.post(
            f"{COACHLESS_API_BASE}/ChampionWinprob/GetSkillUpSuggestion",
            json=payload,
        )
        _raise_for_coachless_status(resp, "Skill-up order suggestion")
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
            "commonFilters": build_common_filters(tiers=tiers, role_id=role_id, patch=patch)
        }
        resp = await client.post(
            f"{COACHLESS_API_BASE}/ChampionWinprob/GetGlobalItemStatistics",
            json=payload,
        )
        _raise_for_coachless_status(resp, "Global item statistics")
        return resp.json()
