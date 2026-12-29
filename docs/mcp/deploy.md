---
title: Deploy the MCP server
description: Run semantido-mcp over HTTP or in Docker, decide who may call it, and audit every call.
---

# Deploy the MCP server

Desktop clients start the server themselves and talk to it over stdio. For services and shared use, run it over HTTP:

```bash
semantido-mcp --transport http --port 8100 --models myapp.semantic --tokens-file tokens.json
```

Clients connect to `/mcp`; `/health` answers without a token. HTTP on anything but a loopback address refuses to start without a way of checking callers.

## Docker

There is no published image yet: build it from a [clone](https://github.com/hikarilabs/semantido-mcp). `make docker` builds `semantido-mcp`, the server with no models in it. `make docker-demo` builds the markets demo on top. The images listen on all interfaces, so they won't start without a way of checking callers. The demo, with the example tokens, on this machine only:

```bash
make docker-demo
docker run --rm -p 127.0.0.1:8100:8100 \
  -v "$PWD/tokens.example.json:/run/tokens.json:ro" \
  -e SEMANTIDO_MCP_TOKENS_FILE=/run/tokens.json \
  semantido-mcp-demo
```

For your own layer, start from the server image, as [`examples/markets/Dockerfile`](https://github.com/hikarilabs/semantido-mcp/blob/main/examples/markets/Dockerfile) does:

```dockerfile
FROM semantido-mcp
USER root
COPY myapp ./myapp
# What your models or database need, such as a driver:
RUN uv pip install --python /app/.venv "psycopg[binary]"
USER app
ENV SEMANTIDO_MCP_MODELS=myapp.semantic
```

Pass `SEMANTIDO_MCP_DATABASE_URL` and your own tokens file when you run it, so no credentials end up in the image. The audit log goes to stderr.

## Who may call

Over HTTP the server checks a bearer token on every request and names the caller. There are three ways to check, and any mix can be on at once:

| Setting | Callers | For |
|---|---|---|
| `SEMANTIDO_MCP_TOKENS_FILE` | One entry per client: its token's SHA-256 hash, its scopes, an optional expiry | Services and agents, one token each |
| `SEMANTIDO_MCP_JWT_*` | Users and apps of your identity provider, named by the token's subject | People, through single sign-on |
| `SEMANTIDO_MCP_TOKEN` | One shared token: every caller is `shared`, with every scope | Development |

Scopes decide what a caller can use, and a caller only sees what it can use:

| Scope | Default name | Covers |
|---|---|---|
| Read (`SEMANTIDO_MCP_READ_SCOPE`) | `semantido:read` | The discovery tools, `resolve_period`, `check_query`, the resources and the prompt |
| Query (`SEMANTIDO_MCP_QUERY_SCOPE`) | `semantido:query` | `run_query` |

Rename them to match what your identity provider issues, such as `Query.Run`.

Issue a token per client. It's printed once, and only its hash is stored:

```bash
semantido-mcp new-token my-agent --tokens-file tokens.json
semantido-mcp new-token analyst --scope semantido:read --expires 2027-06-30 --tokens-file tokens.json
```

Keep `tokens.json` out of git. `tokens.example.json` in the repository is only for the local demo: its tokens are public, so never use it for a real deployment.

The server reads the tokens file at start-up, so restart it to add or revoke a client; `semantido-mcp check` validates the file. With JWTs, `SEMANTIDO_MCP_JWT_AUDIENCE` is required: a token issued for another service is refused, so tokens are never passed through. Over stdio nothing is checked, because the client is the process that started the server.

## The audit log

Set `SEMANTIDO_MCP_AUDIT_LOG` (or `--audit-log`) to a file, or `-` for stderr, and every tool call, resource read, prompt and refused token is recorded as one JSON line. This is `my-agent` running a query, spread over several lines here:

```json
{"ts": "2026-12-18T22:41:28.943Z", "event": "tool", "name": "run_query", "outcome": "ok",
 "caller": "my-agent", "client_id": "my-agent", "scopes": ["semantido:query", "semantido:read"],
 "transport": "streamable-http", "client_ip": "127.0.0.1", "request_id": "2",
 "arguments": {"sql": "SELECT currency, SUM(notional) AS notional FROM trades GROUP BY currency"},
 "sql": "SELECT currency, SUM(notional) AS notional FROM (SELECT * FROM trades WHERE (status <> 'CANCELLED')) AS trades GROUP BY currency LIMIT 101",
 "tables": ["trades"], "applied_filters": {"trades": ["status <> 'CANCELLED'"]},
 "rows": 4, "truncated": false, "duration_ms": 6.1, "layer": "markets", "version": "0.1.0"}
```

- **Outcomes:** `ok`; `refused` when the guard turns SQL down (with the reason); `denied` when the caller lacks the scope, or a token is refused; `error` for anything else that failed.
- **`sql`** is what ran after the guard: default filters added, row cap applied.
- **Callers:** over HTTP, the client and its scopes; over stdio, `local:<user>`.
- **Never logged:** result rows (only how many), and tokens. A refused token is recorded by a 12-character fingerprint of its hash. A request with no token at all gets a 401 before it reaches the server's checks, so it's in the HTTP access log, not the audit log.
- **Files** are reopened when they're moved, so logrotate works. The log never goes to stdout, which carries the protocol over stdio.
