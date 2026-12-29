---
title: Claude Code hooks
description: Apply the layer's rules to Bash and to other MCP servers' SQL tools in Claude Code.
---

# Claude Code hooks

The server enforces the layer's rules on its own tools. A Claude Code session can still reach the data other ways: a database client in Bash, or another MCP server's SQL tool. `semantido-mcp-hook` carries the same rules to those, as Claude Code hooks:

| Hook | On | What it does |
|---|---|---|
| PreToolUse | `Bash` | Denies commands that go around the layer: a database client (`sqlite3`, `psql`, ...), driver code (`sqlite3.connect`, `create_engine`, ...), or the database file, tokens file or `.env` |
| PreToolUse | Other servers' SQL tools | Runs semantido's guard on the SQL. Refusals are denied with the reason; allowed SQL is rewritten with the default filters and row cap and shown to you to approve |
| PostToolUse | MCP tools | Redacts secrets in results before Claude sees them, and flags text that reads like instructions, so Claude treats it as data |

semantido-mcp's own tools get no decision: the server checks them. To turn the hooks on in a project:

1. Install semantido-mcp in it: `uv add semantido-mcp`.
2. Copy the hooks and permissions from [`claude-code/settings.example.json`](https://github.com/hikarilabs/semantido-mcp/blob/main/claude-code/settings.example.json) into the project's `.claude/settings.json`.
3. Change `mcp__postgres__.*` to match your own SQL servers' tools.
4. Set `SEMANTIDO_MCP_MODELS` to the module that builds your layer, in the environment or the project's `.env`. Without a layer to check against, the hook denies other servers' SQL.

The hooks read the same `SEMANTIDO_MCP_*` settings as the server, and with `SEMANTIDO_MCP_AUDIT_LOG` set they write their decisions to the same audit log (`"event": "hook"`, caller `claude-code:<user>`).

- **No decision prints nothing.** The hooks never return `defer` for "no opinion": in a non-interactive run, `defer` ends the turn.
- **Rewritten SQL is shown to you** (`ask`). Set `SEMANTIDO_MCP_HOOK_DECISION=allow` to approve it without asking.
- **Bash patterns are a speed bump, not a wall.** A script file that opens the database gets past them. The wall is the `permissions.deny` rules in the same settings file, which keep Claude from reading the database and secrets, plus file permissions.
- **Fails closed.** SQL the hook can't check (no layer configured, say) is denied, and input it can't read exits 2, which blocks the call.
