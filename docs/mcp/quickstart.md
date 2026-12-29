---
title: MCP quickstart
description: Run the markets demo in Claude Code or Claude Desktop, then over HTTP.
---

# MCP quickstart

You need [uv](https://docs.astral.sh/uv/) and git. The markets demo is in the repository, not in the PyPI package: four tables of trading data with the traps agents fall into. Run it from a clone:

```bash
git clone https://github.com/hikarilabs/semantido-mcp.git
cd semantido-mcp
uv run python -m examples.markets.data ~/semantido-demo/markets.db
claude mcp add --transport stdio semantido-demo -- \
  uv run --directory "$PWD" semantido-mcp --models examples.markets \
  --database-url "sqlite:///$HOME/semantido-demo/markets.db" --today 2026-12-17
```

For Claude Desktop, add the same command to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "semantido-demo": {
      "command": "uv",
      "args": [
        "run", "--directory", "/path/to/semantido-mcp", "semantido-mcp",
        "--models", "examples.markets",
        "--database-url", "sqlite:////Users/you/semantido-demo/markets.db",
        "--today", "2026-12-17"
      ]
    }
  }
}
```

An absolute SQLite path takes four slashes (`$HOME` supplies the fourth). `--today` freezes the calendar at the end of the demo data; drop it for real data.

In Claude Code, `@semantido-demo:semantido://tables/trades` attaches a table's page, and `/mcp__semantido-demo__answer_data_question` runs the prompt.

## What to ask it

The demo database is deterministic (fixed seed): about 160 trades with 8 counterparties from 2026-11-02 to 2026-12-16, two legs per interest rate swap, daily FX rates, and a few cancelled trades. It has the classic traps:

| Mistake | Wrong answer | Right answer | Handled by |
|---|---|---|---|
| Counting cancelled trades | 160 trades | 153 | enforced default filter |
| Summing trade notional after joining swap legs | 936m | 468m | guard refuses the query |
| Adding notionals across currencies | 2.40bn | 1.94bn USD | application rule in `describe_table` |
| Comparing December so far with all of November | -47.2% | -9.0% (1-16 Dec vs 1-16 Nov) | `resolve_period` |

Its models ([`examples/markets/`](https://github.com/hikarilabs/semantido-mcp/tree/main/examples/markets)) are a template for your own.

## Run the demo over HTTP

From the clone:

```bash
uv sync
cp .env.example .env     # the markets demo over HTTP on 127.0.0.1:8100, two dev clients, audit on
make demo                # builds data/markets.db and serves http://127.0.0.1:8100/mcp
```

The example tokens file has two clients: `my-agent` may read the layer and run queries (token `dev-semantido-token-change-me`), and `analyst-demo` may only read (token `dev-analyst-token-change-me`). Clients send the token as `Authorization: Bearer <token>`; `/health` answers without one. Every call lands in `data/audit.jsonl`. To point Claude Code at the service as the read-only analyst, which sees every tool but `run_query`: `claude mcp add --transport http semantido http://127.0.0.1:8100/mcp --header "Authorization: Bearer dev-analyst-token-change-me"`.

Those tokens are public, so use them only for this local demo. [Deploy](deploy.md) covers issuing your own.
