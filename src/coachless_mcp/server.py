"""MCP server exposing Coachless.gg League of Legends build, matchup, and tier list tools."""

from __future__ import annotations

import asyncio
import logging
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer

from .client import (
    CoachlessClient,
    CoachlessProRequiredError,
    has_pro_auth,
    parse_rank_tiers,
    parse_role,
)
from .constants import COACHLESS_WEB_BASE, ID_TO_ROLE, TIER_LABELS
from .ddragon import DataDragonCache, normalize_name

# Never log to stdout in a stdio MCP server.
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
logger = logging.getLogger("coachless_mcp")

mcp = MCPServer("coachless")
ddragon = DataDragonCache()
coachless_client = CoachlessClient()


def _format_spell_duos(
    raw_duos: list[dict[str, Any]], cache: DataDragonCache
) -> list[dict[str, Any]]:
    formatted: list[dict[str, Any]] = []
    for sd in raw_duos[:5]:
        spell_ids = sd.get("spellIds")
        if isinstance(spell_ids, list) and spell_ids:
            spells = [cache.spell_name(int(sid)) for sid in spell_ids]
        else:
            s1 = sd.get("spell1Id") or sd.get("summoner1Id")
            s2 = sd.get("spell2Id") or sd.get("summoner2Id")
            spells = [cache.spell_name(s1), cache.spell_name(s2)] if (s1 or s2) else []

        wpa_raw = sd.get("wpa")
        occ_raw = sd.get("occurrence")
        formatted.append(
            {
                "spells": spells,
                "wpa": round(float(wpa_raw), 3) if wpa_raw is not None else None,
                "games": int(occ_raw) if occ_raw is not None else None,
            }
        )
    return formatted


def _format_recommended_build(
    b: dict[str, Any], cache: DataDragonCache
) -> dict[str, Any]:
    runes_obj = b.get("runes") or {}
    rune_stats = sorted(
        runes_obj.get("runeStats") or [],
        key=lambda x: float(x["wpa"]) if x.get("wpa") is not None else -999.0,
        reverse=True,
    )
    top_wpa_runes = [
        {
            "rune": cache.rune_name(int(rs["rune"])),
            "wpa": round(float(rs["wpa"]), 3),
            "games": int(rs.get("occurrence") or 0),
        }
        for rs in rune_stats
        if rs.get("wpa") is not None and int(rs.get("occurrence") or 0) >= 200
    ][:6]

    return {
        "tier": TIER_LABELS.get(int(b.get("tier", 3)), str(b.get("tier"))),
        "mostPopular": bool(b.get("mostPopular", False)),
        "winrate": round(float(b.get("winrate") or 0), 2),
        "games": int(b.get("occurrence") or 0),
        "keystone": cache.rune_name(b.get("keystone")),
        "starters": [cache.item_name(s) for s in (b.get("starterIds") or [])],
        "firstItem": cache.item_name(b.get("firstItemId")),
        "secondItem": cache.item_name(b.get("secondItemId")),
        "primaryTree": cache.tree_name(runes_obj.get("primaryTree")),
        "secondaryTree": cache.tree_name(runes_obj.get("secondaryTree")),
        "selectedRunes": [cache.rune_name(r) for r in (runes_obj.get("selectedRunes") or [])],
        "selectedShards": [cache.rune_name(s) for s in (runes_obj.get("selectedShards") or [])],
        "topWpaRunes": top_wpa_runes,
    }


def _coachless_build_url(champion_name: str, role_name: str) -> str:
    role_param = "adc" if role_name.lower() == "bot" else role_name.lower()
    return f"{COACHLESS_WEB_BASE}/builds/{normalize_name(champion_name)}?role={role_param}"


@mcp.tool()
async def list_patches(limit: int = 10) -> dict[str, Any]:
    """List available League of Legends patches and match counts on Coachless.gg."""
    async with coachless_client.create_http_client() as client:
        patches = await coachless_client.get_patches(client)
        return {
            "latest": patches[0]["label"] if patches else None,
            "proAuthConfigured": has_pro_auth(),
            "patches": patches[: max(1, limit)],
        }


@mcp.tool()
async def get_tier_list(
    role: str = "all",
    rank: str = "emerald_plus",
    patch: str | None = None,
    patch_additions: int = 0,
    min_games: int = 1000,
    max_pick_rate: float | None = None,
    sort_by: str = "winrate",
    limit: int = 20,
) -> dict[str, Any]:
    """Get the Coachless.gg champion tier list with human-readable names and stats.

    Args:
        role: Role filter ('all', 'top', 'jungle', 'mid', 'bot', 'support').
        rank: Rank bracket ('emerald_plus', 'diamond_plus', 'platinum_plus', 'master_plus', 'all').
        patch: Optional patch string like '16.24' (defaults to latest).
        patch_additions: Extra previous patches to include (0 = single patch; >0 requires Pro auth).
        min_games: Minimum games played to filter out tiny sample noise (default 1000).
        max_pick_rate: Optional max pick rate % (e.g. 2.5 to focus on off-meta picks).
        sort_by: Sort key ('winrate', 'pickRate', 'banRate', 'games').
        limit: Max rows to return (default 20).
    """
    role_filter = parse_role(role, allow_all=True)
    tiers = parse_rank_tiers(rank)

    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        patch_obj = await coachless_client.resolve_patch(
            client, patch, patch_additions=patch_additions
        )
        rows = await coachless_client.get_tier_list(
            client,
            tiers=tiers,
            role_id=role_filter if role_filter is not None else 0,
            patch=patch_obj,
        )

    filtered: list[dict[str, Any]] = []
    for row in rows:
        games = int(row.get("occurrence") or 0)
        if games < min_games:
            continue
        rid = int(row["role"])
        if role_filter is not None and rid != role_filter:
            continue
        pr = float(row.get("pickRate") or 0)
        if max_pick_rate is not None and pr > max_pick_rate:
            continue

        cid = int(row["championId"])
        cname = ddragon.champion_name(cid)
        rname = ID_TO_ROLE.get(rid, str(rid))
        filtered.append(
            {
                "champion": cname,
                "championId": cid,
                "role": rname,
                "tier": TIER_LABELS.get(int(row.get("tier", 3)), str(row.get("tier"))),
                "winrate": round(float(row.get("winrate") or 0), 2),
                "pickRate": round(pr, 2),
                "banRate": round(float(row.get("banRate") or 0), 2),
                "games": games,
                "coachlessUrl": _coachless_build_url(cname, rname),
            }
        )

    sort_map = {
        "winrate": "winrate",
        "pickrate": "pickRate",
        "banrate": "banRate",
        "occurrence": "games",
        "games": "games",
    }
    sort_field = sort_map.get(sort_by.strip().lower(), "winrate")
    filtered.sort(key=lambda r: r[sort_field], reverse=True)

    return {
        "patch": f"{patch_obj['major']}.{patch_obj['patch']}",
        "patchAdditions": patch_additions,
        "rank": rank,
        "role": role,
        "totalMatching": len(filtered),
        "champions": filtered[: max(1, limit)],
    }


@mcp.tool()
async def get_champion_builds(
    champion: str,
    role: str = "top",
    rank: str = "emerald_plus",
    patch: str | None = None,
    vs: str | None = None,
    patch_additions: int = 0,
    auto_fallback: bool = True,
) -> dict[str, Any]:
    """Get recommended builds, keystones, full rune pages, and WPA stats for a champion.

    Supports Coachless Pro filters (`vs` matchup champion and `patch_additions` multi-patch)
    when COACHLESS_COOKIE or COACHLESS_AUTH_HEADER is set, and automatically falls back
    to broader rank/public queries when `auto_fallback=True`.

    Args:
        champion: Champion name or shorthand (e.g. 'Cho', 'Jax', 'Ahri', 'VelKoz', 'J4').
        role: Role ('top', 'jungle', 'mid', 'bot', 'support').
        rank: Rank bracket ('emerald_plus', 'diamond_plus', 'platinum_plus', 'master_plus', 'all').
        patch: Optional patch string like '16.24' (defaults to latest).
        vs: Optional enemy matchup champion (e.g. 'Draven', 'Graves'). Requires Coachless Pro auth.
        patch_additions: Extra prior patches to aggregate (e.g. 2 = last 3 patches). Requires Pro.
        auto_fallback: If True, falls back to all-ranks or public single-patch when needed.
    """
    role_id = parse_role(role, allow_all=False)
    assert role_id is not None
    tiers = parse_rank_tiers(rank)

    notes: list[str] = []
    effective_rank = rank
    effective_vs = vs
    effective_patch_additions = patch_additions

    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        cid = ddragon.resolve_champion_id(champion)
        matchup_cid = ddragon.resolve_champion_id(vs) if vs else None
        patch_obj = await coachless_client.resolve_patch(
            client, patch, patch_additions=patch_additions
        )

        try:
            data = await coachless_client.get_recommended_builds(
                client,
                champion_id=cid,
                tiers=tiers,
                role_id=role_id,
                patch=patch_obj,
                matchup_champion_id=matchup_cid,
            )
        except CoachlessProRequiredError as exc:
            if not auto_fallback:
                raise
            notes.append(str(exc))
            notes.append("Fell back to public single-patch query without matchup filter.")
            effective_vs = None
            effective_patch_additions = 0
            patch_obj = await coachless_client.resolve_patch(client, patch, patch_additions=0)
            data = await coachless_client.get_recommended_builds(
                client,
                champion_id=cid,
                tiers=tiers,
                role_id=role_id,
                patch=patch_obj,
            )

        if not (data.get("builds") or []) and auto_fallback and effective_rank != "all":
            all_tiers = parse_rank_tiers("all")
            fallback_data = await coachless_client.get_recommended_builds(
                client,
                champion_id=cid,
                tiers=all_tiers,
                role_id=role_id,
                patch=patch_obj,
                matchup_champion_id=matchup_cid if effective_vs else None,
            )
            if fallback_data.get("builds"):
                data = fallback_data
                effective_rank = "all"
                notes.append(
                    f"No builds found in '{rank}' for this role/patch; fell back to 'all' ranks."
                )

        available_roles: list[dict[str, Any]] | None = None
        if not (data.get("builds") or []):
            # Surface which roles DO have meaningful data for this champion.
            tl_rows = await coachless_client.get_tier_list(
                client,
                tiers=parse_rank_tiers("all"),
                role_id=0,
                patch={"major": patch_obj["major"], "patch": patch_obj["patch"]},
            )
            champ_roles = [
                {
                    "role": ID_TO_ROLE.get(int(r["role"]), str(r["role"])),
                    "winrate": round(float(r.get("winrate") or 0), 2),
                    "games": int(r.get("occurrence") or 0),
                }
                for r in tl_rows
                if int(r["championId"]) == cid and int(r.get("occurrence") or 0) >= 500
            ]
            champ_roles.sort(key=lambda x: x["games"], reverse=True)
            available_roles = champ_roles
            if champ_roles:
                notes.append(
                    f"No recommended builds for {ddragon.champion_name(cid)} {ID_TO_ROLE[role_id]} "
                    f"on single patch {patch_obj['major']}.{patch_obj['patch']}. "
                    "See 'availableRoles' for roles with higher sample size."
                )

    cname = ddragon.champion_name(cid)
    rname = ID_TO_ROLE[role_id]
    builds = [_format_recommended_build(b, ddragon) for b in (data.get("builds") or [])]
    spell_duos = _format_spell_duos(data.get("spellDuos") or [], ddragon)

    result: dict[str, Any] = {
        "champion": cname,
        "role": rname,
        "vs": ddragon.champion_name(matchup_cid) if (matchup_cid and effective_vs) else None,
        "patch": f"{patch_obj['major']}.{patch_obj['patch']}",
        "patchAdditions": effective_patch_additions,
        "rank": effective_rank,
        "coachlessUrl": _coachless_build_url(cname, rname),
        "builds": builds,
        "spellDuos": spell_duos,
    }
    if notes:
        result["notes"] = notes
    if available_roles is not None:
        result["availableRoles"] = available_roles
    return result


@mcp.tool()
async def get_champion_summary(
    champion: str,
    role: str | None = None,
    rank: str = "emerald_plus",
    patch: str | None = None,
    vs: str | None = None,
) -> dict[str, Any]:
    """One-shot champ-select summary: all viable roles + recommended builds for a champion.

    If `role` is omitted, automatically selects the champion's highest-playrate role.
    """
    tiers = parse_rank_tiers(rank)
    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        cid = ddragon.resolve_champion_id(champion)
        patch_obj = await coachless_client.resolve_patch(client, patch)
        tl_rows = await coachless_client.get_tier_list(
            client, tiers=tiers, role_id=0, patch=patch_obj
        )

    cname = ddragon.champion_name(cid)
    role_stats = [
        {
            "role": ID_TO_ROLE.get(int(r["role"]), str(r["role"])),
            "tier": TIER_LABELS.get(int(r.get("tier", 3)), str(r.get("tier"))),
            "winrate": round(float(r.get("winrate") or 0), 2),
            "pickRate": round(float(r.get("pickRate") or 0), 2),
            "banRate": round(float(r.get("banRate") or 0), 2),
            "games": int(r.get("occurrence") or 0),
        }
        for r in tl_rows
        if int(r["championId"]) == cid and int(r.get("occurrence") or 0) >= 300
    ]
    role_stats.sort(key=lambda x: x["games"], reverse=True)

    target_role = role or (role_stats[0]["role"].lower() if role_stats else "top")
    build_data = await get_champion_builds(
        champion=cname,
        role=target_role,
        rank=rank,
        patch=patch,
        vs=vs,
        auto_fallback=True,
    )

    return {
        "champion": cname,
        "patch": build_data["patch"],
        "rank": rank,
        "roles": role_stats,
        "selectedRole": build_data["role"],
        "recommendedBuilds": build_data,
    }


@mcp.tool()
async def get_skill_order(
    champion: str,
    role: str = "top",
    rank: str = "emerald_plus",
    patch: str | None = None,
    vs: str | None = None,
    patch_additions: int = 0,
) -> dict[str, Any]:
    """Get Coachless's WPA-optimal skill level-up order for a champion (requires Pro auth)."""
    role_id = parse_role(role, allow_all=False)
    assert role_id is not None
    tiers = parse_rank_tiers(rank)

    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        cid = ddragon.resolve_champion_id(champion)
        matchup_cid = ddragon.resolve_champion_id(vs) if vs else None
        patch_obj = await coachless_client.resolve_patch(
            client, patch, patch_additions=patch_additions
        )
        data = await coachless_client.get_skill_up_suggestion(
            client,
            champion_id=cid,
            tiers=tiers,
            role_id=role_id,
            patch=patch_obj,
            matchup_champion_id=matchup_cid,
        )

    return {
        "champion": ddragon.champion_name(cid),
        "role": ID_TO_ROLE[role_id],
        "vs": ddragon.champion_name(matchup_cid) if matchup_cid else None,
        "patch": f"{patch_obj['major']}.{patch_obj['patch']}",
        "rank": rank,
        "suggestion": data,
    }


@mcp.tool()
async def find_fun_builds(
    role: str = "all",
    rank: str = "emerald_plus",
    patch: str | None = None,
    min_winrate: float = 51.0,
    max_pick_rate: float = 2.5,
    min_games: int = 3000,
    limit: int = 8,
) -> dict[str, Any]:
    """Discover fun, high-winrate off-meta / low-pickrate builds from Coachless.gg.

    Combines the Coachless Tier List, Popular Builds, and Recommended Builds endpoints
    to surface spicy off-meta picks with keystones, items, and winrates.
    """
    role_filter = parse_role(role, allow_all=True)
    tiers = parse_rank_tiers(rank)

    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        patch_obj = await coachless_client.resolve_patch(client, patch)
        req_role = role_filter if role_filter is not None else 0

        tier_rows, popular_rows = await asyncio.gather(
            coachless_client.get_tier_list(
                client, tiers=tiers, role_id=req_role, patch=patch_obj
            ),
            coachless_client.get_popular_builds(
                client, tiers=tiers, role_id=req_role, patch=patch_obj
            ),
        )

        popular_map: dict[tuple[int, int], dict[str, Any]] = {
            (int(item["championId"]), int(item["role"])): (item.get("build") or {})
            for item in popular_rows
        }

        picks: list[dict[str, Any]] = []
        for row in tier_rows:
            cid = int(row["championId"])
            rid = int(row["role"])
            wr = float(row.get("winrate") or 0)
            pr = float(row.get("pickRate") or 0)
            games = int(row.get("occurrence") or 0)

            if games < min_games or wr < min_winrate or pr > max_pick_rate:
                continue
            if role_filter is not None and rid != role_filter:
                continue

            cname = ddragon.champion_name(cid)
            rname = ID_TO_ROLE.get(rid, str(rid))
            build = popular_map.get((cid, rid), {})
            picks.append(
                {
                    "champion": cname,
                    "championId": cid,
                    "role": rname,
                    "roleId": rid,
                    "winrate": round(wr, 2),
                    "pickRate": round(pr, 2),
                    "games": games,
                    "keystone": ddragon.rune_name(build.get("keystone")),
                    "starter": ddragon.item_name(build.get("starterId")),
                    "firstItem": ddragon.item_name(build.get("firstItemId")),
                    "secondItem": "None",
                    "coachlessUrl": _coachless_build_url(cname, rname),
                }
            )

        picks.sort(key=lambda x: x["winrate"], reverse=True)
        top_picks = picks[: max(1, limit)]

        async def _enrich(pick: dict[str, Any]) -> dict[str, Any]:
            cid = pick.pop("championId")
            rid = pick.pop("roleId")
            try:
                rec = await coachless_client.get_recommended_builds(
                    client,
                    champion_id=cid,
                    tiers=tiers,
                    role_id=rid,
                    patch=patch_obj,
                )
                builds = rec.get("builds") or []
                if not builds and rank != "all":
                    rec = await coachless_client.get_recommended_builds(
                        client,
                        champion_id=cid,
                        tiers=parse_rank_tiers("all"),
                        role_id=rid,
                        patch=patch_obj,
                    )
                    builds = rec.get("builds") or []
                if builds:
                    best = max(builds, key=lambda b: float(b.get("winrate") or 0))
                    pick["keystone"] = ddragon.rune_name(best.get("keystone"))
                    starters = best.get("starterIds") or []
                    if starters:
                        pick["starter"] = ddragon.item_name(starters[0])
                    pick["firstItem"] = ddragon.item_name(best.get("firstItemId"))
                    pick["secondItem"] = ddragon.item_name(best.get("secondItemId"))
                    pick["buildWinrate"] = round(float(best.get("winrate") or 0), 2)
            except Exception as exc:
                logger.debug("Skipping build enrichment for %s: %s", pick["champion"], exc)
            return pick

        enriched = await asyncio.gather(*(_enrich(p) for p in top_picks))

    return {
        "patch": f"{patch_obj['major']}.{patch_obj['patch']}",
        "rank": rank,
        "role": role,
        "filters": {
            "minWinrate": min_winrate,
            "maxPickRate": max_pick_rate,
            "minGames": min_games,
        },
        "funBuilds": list(enriched),
    }


@mcp.tool()
async def get_global_item_stats(
    role: str = "top",
    rank: str = "emerald_plus",
    patch: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Get global item statistics from Coachless.gg with human-readable item names."""
    role_id = parse_role(role, allow_all=False)
    assert role_id is not None
    tiers = parse_rank_tiers(rank)

    async with coachless_client.create_http_client() as client:
        await ddragon.ensure_loaded(client)
        patch_obj = await coachless_client.resolve_patch(client, patch)
        items = await coachless_client.get_global_item_stats(
            client, tiers=tiers, role_id=role_id, patch=patch_obj
        )

    formatted: list[dict[str, Any]] = []
    for it in items:
        iid = it.get("itemId") or it.get("id")
        entry = dict(it)
        if iid is not None:
            entry["itemName"] = ddragon.item_name(int(iid))
        formatted.append(entry)

    return {
        "patch": f"{patch_obj['major']}.{patch_obj['patch']}",
        "role": ID_TO_ROLE[role_id],
        "rank": rank,
        "count": len(formatted),
        "items": formatted[: max(1, limit)],
    }


def main() -> None:
    """Run the Coachless MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
