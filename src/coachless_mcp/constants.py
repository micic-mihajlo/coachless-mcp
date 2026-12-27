"""Constants, enums, and lookup tables for Coachless.gg and Riot Data Dragon."""

from __future__ import annotations

COACHLESS_API_BASE = "https://api.coachless.gg/api"
COACHLESS_WEB_BASE = "https://coachless.gg"
DDRAGON_BASE = "https://ddragon.leagueoflegends.com"

DEFAULT_TIMEOUT_SECONDS = 25.0
CACHE_TTL_SECONDS = 6 * 60 * 60  # 6 hours

ROLE_TO_ID: dict[str, int] = {
    "top": 0,
    "jungle": 1,
    "jg": 1,
    "jng": 1,
    "mid": 2,
    "middle": 2,
    "bot": 3,
    "adc": 3,
    "bottom": 3,
    "support": 4,
    "sup": 4,
    "supp": 4,
}

ID_TO_ROLE: dict[int, str] = {
    0: "Top",
    1: "Jungle",
    2: "Mid",
    3: "Bot",
    4: "Support",
}

RANK_TO_TIERS: dict[str, list[int]] = {
    "all": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    "iron_plus": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    "bronze_plus": [1, 2, 3, 4, 5, 6, 7, 8, 9],
    "silver_plus": [2, 3, 4, 5, 6, 7, 8, 9],
    "gold_plus": [3, 4, 5, 6, 7, 8, 9],
    "platinum_plus": [4, 5, 6, 7, 8, 9],
    "plat_plus": [4, 5, 6, 7, 8, 9],
    "emerald_plus": [5, 6, 7, 8, 9],
    "diamond_plus": [6, 7, 8, 9],
    "master_plus": [7, 8, 9],
}

TIER_LABELS: dict[int, str] = {
    0: "S+",
    1: "S",
    2: "A",
    3: "B",
    4: "C",
    5: "D",
}

SHARD_NAMES: dict[int, str] = {
    5001: "Health Scaling",
    5002: "Armor",
    5003: "Magic Resist",
    5005: "Attack Speed",
    5007: "Ability Haste",
    5008: "Adaptive Force",
    5010: "Move Speed",
    5011: "Health",
    5013: "Tenacity & Slow Resist",
}

CHAMPION_ALIASES: dict[str, str] = {
    "asol": "aurelionsol",
    "bel": "belveth",
    "blitz": "blitzcrank",
    "cait": "caitlyn",
    "cass": "cassiopeia",
    "cho": "chogath",
    "ez": "ezreal",
    "fiddle": "fiddlesticks",
    "gp": "gangplank",
    "heca": "hecarim",
    "heimer": "heimerdinger",
    "j4": "jarvaniv",
    "kass": "kassadin",
    "kat": "katarina",
    "kata": "katarina",
    "kha": "khazix",
    "kog": "kogmaw",
    "lb": "leblanc",
    "lee": "leesin",
    "malph": "malphite",
    "malz": "malzahar",
    "mf": "missfortune",
    "morde": "mordekaiser",
    "morg": "morgana",
    "mundo": "drmundo",
    "naut": "nautilus",
    "nid": "nidalee",
    "noc": "nocturne",
    "panth": "pantheon",
    "rek": "reksai",
    "ren": "renekton",
    "sej": "sejuani",
    "sera": "seraphine",
    "shyv": "shyvana",
    "tahm": "tahmkench",
    "tk": "tahmkench",
    "tf": "twistedfate",
    "trist": "tristana",
    "trynd": "tryndamere",
    "vel": "velkoz",
    "vlad": "vladimir",
    "voli": "volibear",
    "ww": "warwick",
    "xin": "xinzhao",
    "yi": "masteryi",
    "zil": "zilean",
}
