---
title: MCP server settings
description: Every semantido-mcp environment variable and flag.
---

# MCP server settings

Every setting is an environment variable (also read from `.env`), and most have a flag. Flags win.

| Variable | Flag | Default | What it does |
|---|---|---|---|
| `SEMANTIDO_MCP_MODELS` | `--models` | required | Module that builds the layer: `module` or `module:attribute` |
| `SEMANTIDO_MCP_APP_DIR` | `--app-dir` | `.` | Directory put on the import path first |
| `SEMANTIDO_MCP_DESCRIPTION` | `--description` | table names | What the data is, for the instructions |
| `SEMANTIDO_MCP_DATABASE_URL` | `--database-url` | unset: context only | SQLAlchemy URL to run queries on |
| `SEMANTIDO_MCP_DIALECT` | `--dialect` | generic SQL | Dialect `check_query` parses without a database |
| `SEMANTIDO_MCP_MAX_ROWS` | `--max-rows` | `200` | Row cap per query |
| `SEMANTIDO_MCP_QUERY_TIMEOUT_SECONDS` | `--query-timeout-seconds` | `5` | Per-query time limit |
| `SEMANTIDO_MCP_MAX_PRIVACY_LEVEL` | `--max-privacy-level` | `internal` | Highest privacy level that can be queried |
| `SEMANTIDO_MCP_BUSINESS_TIMEZONE` | `--business-timezone` | `UTC` | IANA timezone that decides today |
| `SEMANTIDO_MCP_TODAY` | `--today` | unset | Freeze today (demos, tests) |
| `SEMANTIDO_MCP_TRANSPORT` | `--transport` | `stdio` | `stdio` or `http` |
| `SEMANTIDO_MCP_HOST`, `_PORT`, `_PATH` | `--host`, `--port`, `--path` | `127.0.0.1`, `8100`, `/mcp` | Where HTTP listens |
| `SEMANTIDO_MCP_STATELESS` | | `true` | Stateless HTTP, so it can sit behind a load balancer |
| `SEMANTIDO_MCP_LOG_LEVEL` | `--log-level` | `INFO` | Logs go to stderr |
| `SEMANTIDO_MCP_TOKENS_FILE` | `--tokens-file` | unset | Per-client tokens, stored hashed, with scopes |
| `SEMANTIDO_MCP_JWT_JWKS_URI` or `SEMANTIDO_MCP_JWT_PUBLIC_KEY` | environment only | unset | Where JWT signatures are checked: a JWKS URL, or a PEM key (text or file) |
| `SEMANTIDO_MCP_JWT_AUDIENCE` | environment only | required with JWTs | This server's audience; JWTs for anything else are refused |
| `SEMANTIDO_MCP_JWT_ISSUER`, `_JWT_ALGORITHM` | environment only | unset | The issuer and signing algorithm a JWT must have |
| `SEMANTIDO_MCP_TOKEN` | environment only | unset | One shared token, with every scope (development) |
| `SEMANTIDO_MCP_READ_SCOPE`, `_QUERY_SCOPE` | environment only | `semantido:read`, `semantido:query` | Scope names |
| `SEMANTIDO_MCP_AUDIT_LOG` | `--audit-log` | unset | Audit log: a file of JSON lines, or `-` for stderr |
| `SEMANTIDO_MCP_HOOK_DECISION` | environment only | `ask` | What the hook does with SQL it has rewritten: `ask` or `allow` |
| `SEMANTIDO_MCP_HOOK_GUARDED_SERVERS` | environment only | `semantido*` | MCP servers that check their own SQL, which the hook leaves alone |

HTTP on anything but a loopback address needs at least one way of checking callers.
