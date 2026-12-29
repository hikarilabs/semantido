---
title: MCP tools and resources
description: The tools agents call, the resources hosts attach, and how relative periods become exact dates.
---

# MCP tools and resources

## Tools

| Tool | What it returns |
|---|---|
| `list_tables` | Each table's meaning, concept, time axis and default filters |
| `search_schema` | Tables, columns and concepts matching business terms, best first |
| `describe_table` | Everything needed to query one table correctly |
| `resolve_period` | Exact dates, SQL filters and a comparison period for "this month", "last quarter", "2026-11", ... |
| `check_query` | Whether a SELECT is allowed; if so, the SQL to run (default filters added, row cap) and the filters applied; if not, why |
| `run_query` | Rows, row count, whether they were truncated, and the filters applied. Only when a database is set |

All tools are read-only and say so in their MCP annotations.

## Resources and the prompt

Resources carry the same content as the tools, for hosts that attach context themselves. A model can't decide to read a resource: the host or the person does. That's why agents get tools, and both are built on the same functions.

| Resource | Content |
|---|---|
| `semantido://layer` | The whole layer as Markdown (semantido's `to_markdown`) |
| `semantido://layer.json` | The whole layer as semantido JSON |
| `semantido://concepts` | The concept registry: definitions, synonyms, grain, relations |
| `semantido://ossie.yaml` | The layer as an Apache Ossie semantic model, named after the models module |
| `semantido://lint` | The lint report |
| `semantido://tables/<table>` | One table: the same text as `describe_table` |

The prompt `answer_data_question(question)` gives the same workflow as the instructions, followed by the question.

## Periods and comparisons

"This month versus last month" hides three decisions: which day is today, how far the data goes, and what a fair comparison is. `resolve_period` makes them in one place, on the table's semantido time dimension:

- Today comes from `SEMANTIDO_MCP_BUSINESS_TIMEZONE`, or `SEMANTIDO_MCP_TODAY` for demos and tests, never from the database clock.
- With a database, a period that runs past the last day with data stops there and is marked incomplete, and it's compared with the same days of the previous one: 1-16 December against 1-16 November, not the whole of November.
- Periods that start before the data does get a note with the business days missing.

Phrases: today, yesterday, this/last week, month, quarter or year, mtd/qtd/ytd, last N days, `2026`, `2026-Q4`, `2026-11`, `November 2026`, `2026-11-03`, `2026-11-01..2026-11-15`.

See [Modelling time](../guides/modelling-time.md) for declaring the time dimension.
