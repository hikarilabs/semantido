---
title: MCP server
description: semantido-mcp serves your semantic layer to agents over MCP, with optional guarded, read-only SQL.
---

# MCP server

[semantido-mcp](https://github.com/hikarilabs/semantido-mcp) is an MCP server for semantido layers, installed separately. Agents get your layer through tools: search it, describe a table, resolve a period, check SQL. Hosts get the same content as resources. Give it a database and it also runs guarded, read-only SQL, enforcing the privacy levels and default filters you wrote in the layer.

```bash
pip install semantido-mcp
```

```
your semantido models ──► semantido-mcp ──MCP──► agents: tools       (LangGraph, Claude, ...)
  SQLAlchemy classes      lint gate              hosts: resources    (Claude Code @-mentions, ...)
  + annotations           caller checks
  + concept registry      SQL guard ──read-only──► database          (optional)
                          audit log
```

It needs Python 3.11 or later and semantido 0.7.1 or a later 0.7 release.

!!! note "Status: early"
    Version 0.2. The tools and settings may still change between minor versions; see the [changelog](https://github.com/hikarilabs/semantido-mcp/blob/main/CHANGELOG.md).

## What it reads, what it serves

- **It reads your models, and nothing else, for meaning.** At start-up it imports the module that builds your `SemanticLayer` and refuses to start if semantido's linter reports errors. The models carry the physical mapping (tables, columns, keys) and everything you wrote: meanings, synonyms, example values, application rules, privacy levels, default filters, joins with cardinality, concepts, time dimensions.
- **Agents pull context when they need it.** `search_schema` matches a question's words against names, synonyms, example values, concepts and descriptions; `describe_table` returns semantido's own Markdown for one table plus what the server enforces. There are no embeddings: past roughly 30 to 50 tables, put a retrieval step in front.
- **The agent writes the SQL; the server checks it and, with a database, runs it.** The model has the question and the context, and its reasoning stays visible. The server is where your annotations become rules: default filters are added, restricted columns are refused, and so is a sum that would double count across a one-to-many join.
- **The database is optional.** Without one the server is *context only*: it never connects, `check_query` returns the SQL to run, and you run it with your own database tool. With one, `run_query` and a start-up check that the database still matches the models switch on.

## How an agent answers a data question

1. `search_schema("client exposure")` maps business words to the schema through synonyms, concepts and example values: `counterparties`, `trades.notional`, ...
2. `describe_table("trades")` returns the table's columns and rules (such as "convert with fx_rates before adding up currencies"), its joins with cardinality, its time axis, the concepts involved, and what the server enforces.
3. `resolve_period("trades", "this month")` turns a relative period into exact dates and SQL filters on the table's time axis, with the period to compare it with.
4. `run_query(sql)` runs one SELECT through the guard, or `check_query(sql)` returns the SQL to run elsewhere. A refusal says what to fix.

The server sends these steps as its MCP instructions when a client connects, so an agent that puts server instructions in its system prompt follows them.

## Where to go next

- [Quickstart](quickstart.md): the markets demo in Claude Code or Claude Desktop
- [Serve your own layer](your-own-layer.md): point the server at your models
- [Deploy](deploy.md): HTTP, Docker, callers and the audit log
- [Tools and resources](tools-and-resources.md): what agents and hosts get
- [The SQL guard](sql-guard.md): what it refuses and what it rewrites
- [Claude Code hooks](claude-code-hooks.md): the same rules for Bash and other SQL tools
- [Settings](settings.md): every variable and flag
