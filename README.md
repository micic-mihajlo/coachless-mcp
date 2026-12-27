# coachless-mcp

A Model Context Protocol (MCP) server for [Coachless.gg](https://coachless.gg) — bringing live League of Legends tier lists, recommended builds, Win Probability Added (WPA) rune stats, and off-meta build discovery directly to AI assistants (Antigravity, Claude Desktop, Cursor, etc.).

All numeric Riot IDs from the Coachless API are automatically resolved to human-readable champion, item, rune, shard, and summoner spell names using Riot Data Dragon with in-memory TTL caching.

## Features & Tools

| Tool | Description |
| --- | --- |
| `list_patches` | Lists available Coachless.gg patches and match counts (with latest patch). |
| `get_tier_list` | Champion tier list filtered by `role`, `rank`, `patch`, `min_games`, `max_pick_rate`, and `sort_by`. |
| `get_champion_builds` | Recommended builds for any champion + role (supports shorthand aliases like `cho`, `j4`, `mf`, `tk`, `vel`) including keystones, full rune pages, shards, top WPA runes, starter/1st/2nd items, and summoner spell duos. |
| `find_fun_builds` | High-winrate, low-pickrate off-meta build finder that enriches top picks with recommended keystones and core items (with automatic all-ranks fallback for rare off-meta picks). |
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

### Claude Desktop / Cursor

Add the same `coachless` entry under `mcpServers` in your client's MCP configuration file.

### Optional Coachless Pro Authentication

Public Coachless endpoints work out of the box with no credentials. If you have a Coachless Pro subscription and want to attach your own session header or cookie to API requests, pass it via environment variables in `mcp_config.json` (never commit secrets to git):

```json
"env": {
  "COACHLESS_COOKIE": "your_session_cookie",
  "COACHLESS_AUTH_HEADER": "Bearer your_token"
}
```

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
│   ├── client.py      # Async Coachless.gg HTTP client & input parsers
│   └── server.py      # MCPServer tool definitions & stdio entrypoint
└── tests/
    └── test_server.py # Unit tests for parsing, formatting, and edge cases
```

## License

MIT
