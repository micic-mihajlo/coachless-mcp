"""Unit tests for coachless_mcp."""

from __future__ import annotations

import httpx
import pytest

from coachless_mcp.client import (
    CoachlessProRequiredError,
    _raise_for_coachless_status,
    build_common_filters,
    parse_patch_string,
    parse_rank_tiers,
    parse_role,
)
from coachless_mcp.ddragon import DataDragonCache, normalize_name
from coachless_mcp.server import _format_recommended_build, _format_spell_duos


def _make_cache() -> DataDragonCache:
    return DataDragonCache(
        version="16.24.1",
        loaded_at=10**9,
        champions_by_id={31: "Cho'Gath", 24: "Jax", 96: "Kog'Maw", 119: "Draven"},
        champions_by_norm={
            "chogath": 31,
            "cho": 31,
            "jax": 24,
            "kogmaw": 96,
            "kog": 96,
            "draven": 119,
        },
        items_by_id={
            1101: "Scorchclaw Pup",
            3084: "Heartsteel",
            2502: "Unending Despair",
        },
        runes_by_id={
            9923: "Hail of Blades",
            8126: "Cheap Shot",
            8304: "Magical Footwear",
            8410: "Approach Velocity",
        },
        trees_by_id={8100: "Domination", 8300: "Inspiration"},
        spells_by_id={4: "Flash", 11: "Smite", 6: "Ghost"},
    )


def test_normalize_and_aliases() -> None:
    assert normalize_name("Cho'Gath") == "chogath"
    assert normalize_name("Lee Sin") == "leesin"
    cache = _make_cache()
    assert cache.resolve_champion_id("Cho") == 31
    assert cache.resolve_champion_id("Cho'Gath") == 31
    with pytest.raises(ValueError, match="not found"):
        cache.resolve_champion_id("NonExistentChamp")


def test_parse_role() -> None:
    assert parse_role("top") == 0
    assert parse_role("jg") == 1
    assert parse_role("ADC") == 3
    assert parse_role("supp") == 4
    assert parse_role("all", allow_all=True) is None
    with pytest.raises(ValueError):
        parse_role("all", allow_all=False)
    with pytest.raises(ValueError):
        parse_role("river_shen")


def test_parse_rank_tiers() -> None:
    assert parse_rank_tiers("emerald_plus") == [5, 6, 7, 8, 9]
    assert parse_rank_tiers("emerald+") == [5, 6, 7, 8, 9]
    assert parse_rank_tiers("all") == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    with pytest.raises(ValueError):
        parse_rank_tiers("wood_division")


def test_parse_patch_string_and_additions() -> None:
    assert parse_patch_string("16.24") == {"major": 16, "patch": 24}
    assert parse_patch_string("16.24", patch_additions=2) == {
        "major": 16,
        "patch": 24,
        "patchAdditions": 2,
    }
    with pytest.raises(ValueError):
        parse_patch_string("latest")
    with pytest.raises(ValueError):
        parse_patch_string("16.24", patch_additions=-1)


def test_build_common_filters_with_matchup() -> None:
    dto = build_common_filters(
        tiers=[5, 6, 7, 8, 9],
        role_id=3,
        patch={"major": 16, "patch": 24, "patchAdditions": 2},
        champion_id=96,
        matchup_champion_id=119,
    )
    assert dto == {
        "leagueTiers": [5, 6, 7, 8, 9],
        "role": 3,
        "patch": {"major": 16, "patch": 24, "patchAdditions": 2},
        "championIds": [96],
        "matchupChampionIds": [119],
    }


def test_pro_required_error_on_403() -> None:
    req = httpx.Request("POST", "https://api.coachless.gg/api/ChampionWinprob/GetSkillUpSuggestion")
    resp = httpx.Response(403, request=req)
    with pytest.raises(CoachlessProRequiredError, match="Coachless Pro"):
        _raise_for_coachless_status(resp, "Skill-up order suggestion")


def test_format_recommended_build_handles_null_wpa() -> None:
    cache = _make_cache()
    raw_build = {
        "tier": 2,
        "mostPopular": True,
        "winrate": 51.59,
        "occurrence": 71676,
        "keystone": 9923,
        "starterIds": [1101],
        "firstItemId": 3084,
        "secondItemId": 2502,
        "runes": {
            "primaryTree": 8100,
            "secondaryTree": 8300,
            "selectedRunes": [9923, 8126, 8304, 8410],
            "selectedShards": [5005, 5010, 5013],
            "runeStats": [
                {"rune": 8304, "wpa": 1.318, "occurrence": 34628},
                {"rune": 8410, "wpa": None, "occurrence": 5000},
                {"rune": 8126, "wpa": 0.511, "occurrence": 50},  # below 200 threshold
            ],
        },
    }
    formatted = _format_recommended_build(raw_build, cache)
    assert formatted["tier"] == "A"
    assert formatted["keystone"] == "Hail of Blades"
    assert formatted["firstItem"] == "Heartsteel"
    assert formatted["secondItem"] == "Unending Despair"
    assert formatted["selectedShards"] == [
        "Attack Speed",
        "Move Speed",
        "Tenacity & Slow Resist",
    ]
    assert formatted["topWpaRunes"] == [
        {"rune": "Magical Footwear", "wpa": 1.318, "games": 34628}
    ]


def test_format_spell_duos_maps_spell_ids() -> None:
    cache = _make_cache()
    raw = [
        {"spellIds": [4, 11], "wpa": 0.019, "occurrence": 110805},
        {"spellIds": [6, 11], "wpa": None, "occurrence": 5213},
    ]
    formatted = _format_spell_duos(raw, cache)
    assert formatted == [
        {"spells": ["Flash", "Smite"], "wpa": 0.019, "games": 110805},
        {"spells": ["Ghost", "Smite"], "wpa": None, "games": 5213},
    ]
