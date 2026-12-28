# coachless-mcp

A Model Context Protocol (MCP) server for [Coachless.gg](https://coachless.gg) — bringing live League of Legends tier lists, recommended builds, Win Probability Added (WPA) rune stats, matchup filters, skill-up orders, and off-meta build discovery directly to AI assistants (Antigravity, Claude Desktop, Cursor, etc.).

All numeric Riot IDs from the Coachless API are automatically resolved to human-readable champion, item, rune, shard, and summoner spell names using Riot Data Dragon with in-memory TTL caching.

## Features & Tools

| Tool | Description |
| --- | --- |
| `list_patches` | Lists available Coachless.gg patches, match counts, and whether Pro auth is configured. |
| `get_tier_list` | Champion tier list filtered by `role`, `rank`, `patch`, `patch_additions` (Pro), `min_games`, `max_pick_rate`, and `sort_by`. |
| `get_champion_builds` | Recommended builds for any champion + role (supports shorthand aliases like `cho`, `j4`, `mf`, `tk`, `vel`) including keystones, full rune pages, shards, top WPA runes, starter/1st/2nd items, and summoner spell duos. Supports `vs` matchup filtering and `patch_additions` multi-patch aggregation (Pro), with smart automatic fallback to `all` ranks and `availableRoles` hints for rare off-meta picks. |
| `get_champion_summary` | One-shot champ-select summary: lists all viable roles for a champion + fetches recommended builds for the requested (or highest-playrate) role. |
| `get_skill_order` | WPA-optimal skill level-up order via Coachless `GetSkillUpSuggestion` (supports `vs` matchup & `patch_additions`; requires Pro auth). |
| `find_fun_builds` | High-winrate, low-pickrate off-meta build finder that enriches top picks with recommended keystones and core items. |
| `get_global_item_stats` | Global item statistics from Coachless.gg with human-readable item names. |

## Quick Start

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/micic-mihajlo/coachless-mcp.git
cd coachless-mcp
uv sync --extra dev
uv run coachless-mcp
```

## MCP Client Configuration

### Antigravity (`~/.gemini/config/mcp_config.json`)

```json
{
  "mcpServers": {
    "coachless": {
      "command": "uv",
      "args": [
        "--directory",
        "/path/to/coachless-mcp",
        "run",
        "coachless-mcp"
      ]
    }
  }
}
```

### Unlocking Coachless Pro Features (Matchups, Multi-Patch, Skill Orders)

Public Coachless endpoints work out of the box with no credentials. If you have a Coachless Pro subscription and want to unlock **`vs` matchup filtering**, **`patch_additions` multi-patch aggregation**, **Pro (`?-Tier`) builds**, and **`get_skill_order`**, add your own session cookie or auth header under `env` in `mcp_config.json` (never commit secrets to git):

```json
{
  "mcpServers": {
    "coachless": {
      "command": "uv",
      "args": [
        "--directory",
        "/path/to/coachless-mcp",
        "run",
        "coachless-mcp"
      ],
      "env": {
        "COACHLESS_COOKIE": "your_coachless_session_cookie"
      }
    }
  }
}
```

*(You can also pass `COACHLESS_AUTH_HEADER` if using a Bearer token.)*

## Development & Testing

```bash
uv sync --extra dev
uv run pytest
uv run ruff check .
```

## Project Structure

```text
coachless-mcp/
├── pyproject.toml
├── src/coachless_mcp/
│   ├── __init__.py
│   ├── constants.py   # API URLs, role/rank/tier enums, champion aliases
│   ├── ddragon.py     # Riot Data Dragon TTL cache & ID->name resolver
│   ├── client.py      # Async Coachless.gg HTTP client, Pro auth & input parsers
│   └── server.py      # MCPServer tool definitions & stdio entrypoint
└── tests/
    └── test_server.py # Unit tests for parsing, formatting, Pro errors, and edge cases
```

## License

MIT
