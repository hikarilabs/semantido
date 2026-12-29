---
title: The SQL guard
description: What semantido-mcp refuses, what it rewrites, and what it leaves to your database.
---

# The SQL guard

In the library, `privacy_level` and `sql_filters` are [labels, not controls](../guides/privacy-and-governance.md). semantido-mcp turns them into rules for the SQL that goes through it:

| Rule | Why |
|---|---|
| One read-only SELECT; no DML, DDL, PRAGMA or ATTACH | SQLite files also open read-only (`mode=ro` and `PRAGMA query_only`) |
| Only tables the layer knows | Unknown names get the list of real tables back |
| No `CURRENT_DATE`, `date('now')` and the like | The database's today isn't the business calendar's; use `resolve_period` |
| No columns above `SEMANTIDO_MCP_MAX_PRIVACY_LEVEL` | semantido `privacy_level` becomes policy; `SELECT *` is refused where it would expose one |
| semantido `sql_filters` added to every reference to a table | Default filters can't be forgotten |
| No SUM/AVG/COUNT over one-side columns after a one-to-many join | The fan-out that double counts; checked per scope, so pre-aggregating in a CTE passes |
| A row cap, and a per-query timeout when it runs the query | Bounded cost per call |

Table and column names match without regard to case, as unquoted SQL identifiers do, so a privacy rule on `Owner_Email` also stops `owner_email`. Currency conversion and other application rules are guidance in `describe_table`, not checks.

With no database, `check_query` applies the same rules and returns the SQL to run. The server can't tell whether you ran that SQL or something else.

!!! warning "The guard is the second line of defence"
    Connect as a role that can only SELECT, and keep tenancy isolation in row-level security. The guard sees only the SQL sent through this server.
