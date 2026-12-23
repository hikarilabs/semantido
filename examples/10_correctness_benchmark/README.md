# 10 — Correctness benchmark: does the semantic layer buy accuracy?

A public, re-runnable, cross-model replacement for the private `mushiki_bench`
runs once cited in [`docs/concepts/correctness.md`](../../docs/concepts/correctness.md).
It reproduces that page's two claims on a schema anyone can inspect — the
EMIR/MiFIR trade-reporting model from
[`01_getting_started`](../01_getting_started) (single source of truth, no
duplicated models).

```bash
pip install 'semantido>=0.5.3' python-dotenv
python benchmark.py --selftest          # validate the rubrics offline, no key
python benchmark.py                      # build contexts + structural report
ANTHROPIC_API_KEY=... OPENAI_API_KEY=... \
    python benchmark.py --trials 5       # run the live cross-model grid
```

## The two findings under test

1. **Semantic context improves accuracy** over a bare schema dump.
2. **Raw DDL has negative marginal value** — appending a `CREATE TABLE` dump
   to a prompt that already carries semantic context does not help, and tends
   to hurt. DDL is long, uniform and silent about meaning: it drives the
   signal-to-token ratio down and hands the model more plausible-looking
   wrong columns to pick.

## Design

One semantic layer, three serializations, fed as the **only** schema context
to a text-to-SQL prompt:

- **`ddl`** — raw `CREATE TABLE` dump. Column names and types, nothing else.
  The naive baseline: what you paste when you "give the model the schema".
- **`semantic`** — semantido's Markdown export (schema + enrichment +
  concepts) plus the application glossary. The product.
- **`semantic_plus_ddl`** — the semantic export with the DDL appended. The
  control for finding (2): does *more* schema text help?

`ddl − semantic` isolates finding (1); `semantic_plus_ddl − semantic`
isolates finding (2).

The structural comparison (`exports/structural_comparison.txt`, regenerated
every run) shows why the gap exists at all — the DDL carries only column
names and types; every meaning signal lives in the semantic export:

```
signal                                          ddl   semantic   semantic_plus_ddl
column names + types                             Y        Y              Y
amount glossary (notional vs exposure)           -        Y              Y
sign convention (BYER/SLLR)                       -        Y              Y
fan-out warning (filter one role)                -        Y              Y
default filter action_type                        -        Y              Y
default filter report_status                      -        Y              Y
sample values (REPORTING role)                    -        Y              Y
latest-valuation rule                             -        Y              Y
concept definitions / grains                      -        Y              Y

ddl               : ~614 tokens
semantic          : ~3,975 tokens
semantic_plus_ddl : ~4,597 tokens
```

## The six questions

Each probe hinges on **one** signal the semantic export carries and the DDL
does not, so the score measures meaning, not SQL style. Scoring is
deterministic regex over the generated SQL (`requires` all match, `forbids`
none) — see `questions.py`.

| # | Question | Trap | Semantic signal |
|---|----------|------|-----------------|
| 1 | Total MTM exposure per currency | reaches for `notional_amount` | glossary: exposure = `valuation_amount` |
| 2 | Net notional, buys − sells | sums unsigned notional | `direction` codes `BYER`/`SLLR` |
| 3 | Total notional per counterparty LEI | fan-out across the bridge | filter `role = 'REPORTING'` |
| 4 | Trade reports per asset class | counts error-cancelled rows | default `action_type != 'E'` |
| 5 | MiFIR reports per venue | counts rejected/pending | default `report_status = 'ACPT'` |
| 6 | Current exposure per trade | notional, or stale valuation | latest `valuation_date` + `valuation_amount` |

The rubrics are validated offline: `--selftest` asserts every rubric passes a
hand-written correct answer and rejects a hand-written wrong one. A benchmark
that cannot tell right from wrong measures nothing.

## Models

Cross-model by default — current Claude and current GPT:

| Label | Provider | Default id | Key |
|-------|----------|-----------|-----|
| `claude-opus-5.5` | Anthropic | `claude-opus-5-5` | `ANTHROPIC_API_KEY` |
| `claude-sonnet-5.5` | Anthropic | `claude-sonnet-5-5` | `ANTHROPIC_API_KEY` |
| `gpt` | OpenAI | `gpt-6.3-astra` *(override)* | `OPENAI_API_KEY` |

The OpenAI id is a moving target — point `--openai-model` (or `OPENAI_MODEL`)
at the current flagship. Run a subset with `--models claude-sonnet-5.5 gpt`.
A provider with no key is **skipped, not failed**, so the benchmark is useful
with one key, both, or none (structural report only).

> **`.env` note.** `benchmark.py` calls `load_dotenv()`, which walks up to any
> `.env` above this folder — including the repo root. If that file holds
> `ANTHROPIC_API_KEY`/`OPENAI_API_KEY`, a bare `python benchmark.py` will run
> the **live** grid, not just the offline build. Use `--selftest` for a
> guaranteed no-call pass.

## Results

A live run writes `exports/results.csv` (one row per model × condition ×
question × trial) and prints:

- **pass rate by model × condition**, and
- the two **headline deltas** per model — `semantic − ddl` (the lift) and
  `semantic_plus_ddl − semantic` (DDL's marginal value) — plus a
  cross-model average.

The averaged deltas are what [`docs/concepts/correctness.md`](../../docs/concepts/correctness.md)
cites. Re-run before quoting the number; model behaviour drifts, and the
point of this folder is that you no longer have to take the figure on trust.

## Bring your own schema

The scoring engine is schema-agnostic; only the *spec* — the layer, glossary,
questions and rubrics — is specific to trade reporting. To measure the lift on
**your** schema, copy the template and fill four slots:

```bash
cp bring_your_own_schema.py my_benchmark.py
python my_benchmark.py --selftest    # runs green on the shipped toy schema
# edit the four `# >>> SLOT` blocks, then:
python my_benchmark.py --selftest    # prove your rubrics discriminate
ANTHROPIC_API_KEY=... OPENAI_API_KEY=... python my_benchmark.py --trials 5
```

The four slots:

1. **Your models** — SQLAlchemy models annotated with semantido (or
   `from myapp.models import *`). The annotations *are* the semantic layer; a
   schema with no descriptions, filters, synonyms or sample values produces a
   `semantic` context no richer than its DDL, and there is nothing to measure.
2. **`GLOSSARY`** — the business terms a model would otherwise guess at.
3. **`QUESTIONS`** — probes, each hinging on one thing your schema says and a
   bare `CREATE TABLE` dump does not (`requires` all match, `forbids` none).
4. **`SELFTEST`** — a right and a wrong SQL per question, so `--selftest`
   proves the rubrics discriminate before you spend anything on API calls.

`engine.py` does the rest — contexts, grid, scoring, deltas — unchanged.
The template ships a runnable two-table toy (orders/customers, with a
gross-vs-net ambiguity and a default filter) so you see green before you swap
in your own.

## Files

- `engine.py` — the schema-agnostic machinery: builds the three contexts from
  any layer, runs the cross-model grid, scores, prints the deltas.
- `benchmark.py` — the worked EMIR/MiFIR instance: the layer, glossary and
  self-test spec. Imports example 01's models (single source of truth).
- `questions.py` — the six probe questions and their rubrics.
- `bring_your_own_schema.py` — copy-and-fill template for your own schema,
  runnable as-is against a tiny toy schema.
- `exports/` — generated contexts, `structural_comparison.txt`, and
  `results.csv` after a live run.
