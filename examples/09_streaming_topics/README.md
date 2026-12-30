# 09 · Tables Without a Database - pointing the semantic layer at Kafka

Companion code for the article *"Tables Without a Database. Pointing a Semantic
Layer at Kafka."* It shows that a semantido model is not really "a SQLAlchemy
model with semantics attached" - it is a **schema descriptor** that happens to
be executable against a database when you want it to be. Decouple it from an
engine and it describes anything with fields and types. A Kafka topic has
fields and types, so the same library runs on streams with **zero changes**.

The commands below don't connect to Kafka or Lenses. Every artifact is produced
by reflection, synchronization, linting and export - no engine, no `create_all()`,
no query execution. The live stack (Lenses SQL + its MCP server) is the
production target the article describes; it is not needed to run this example.
To try it anyway, see [Run it against a live Lenses](#run-it-against-a-live-lenses).

```bash
cd examples/09_streaming_topics
uv run python reflect.py            # Tier 3 + Tier 1 -> generated_models.py
uv run python reflect.py --check    # CI gate: fail if the generated models are stale
uv run python build_semantic.py     # sync -> lint gate -> export MD/JSON/Ossie/groundings
uv run python lint_demo.py          # the homonym warning + the naive-join rejection
uv run python scorer.py             # ground truth + each failure-mode distractor
uv run python benchmark.py          # score two conditions with the failure-aware validator
uv run python live_benchmark.py     # grade the committed model answers, no API key
```

## The three tiers, three owners, three rates of change

The article's central diagram, reached here through the production *reflection*
path rather than by hand-authoring models:

| Tier | What | Owner | Lives in |
|------|------|-------|----------|
| **3 - physical** | fields, types, nullability, key schema (the primary key), Avro docstrings, nested dot-paths | the Schema Registry | `schema_registry/*.avsc` |
| **1 - semantics** | concepts, grains, sign conventions, stream-shape rules, the business time axis | humans | `concepts.py` + `overlay.yaml` |
| **2 - context** | the agent-facing Markdown / JSON / Ossie / groundings | *derived* | `exports/` |

`reflect.py` is the streaming analogue of SQLAlchemy's `metadata.reflect(engine)`:
instead of interrogating a database it interrogates a Schema Registry (here, the
local `.avsc` files). It regenerates **Tier 3** on every schema evolution and
merges the human **Tier 1** overlay - so evolving an Avro schema can never
silently rewrite meaning. Because generation is deterministic, `--check` is a CI
gate: evolve a schema upstream without reconciling the overlay and the committed
`generated_models.py` goes stale, and the gate fails loudly before prod.

## The topics

A synthetic ETD (exchange-traded derivative) trade lifecycle built on the same
EMIR/MiFIR domain as `examples/01_getting_started`:

- **`exchange.executions`** - fills. An *event* stream: aggregate freely.
- **`etd.clearing-events`** - C7-style lifecycle events. Here "counterparty"
  means the **clearing member**.
- **`etd.positions`** - a **COMPACTED** state topic: one live record per
  `(member, account, contract)` key; history carries superseded snapshots.
- **`emir.trade-reports`** - dual-sided EMIR reports. Here "counterparty" means
  the **EMIR-reporting legal entity**, identified by LEI.

## Four failure modes that do not exist in Postgres

| # | Failure mode | Where the meaning lives |
|---|--------------|-------------------------|
| 1 | **Compacted topic** - `SUM(net_quantity)` sums every superseded snapshot; the only valid read is latest-per-key (max `_meta.offset`) first | `Positions.application_context` |
| 2 | **Counterparty homonym** - clearing member (member code) vs EMIR counterparty (LEI); the naive member→LEI join is nonsense | concept registry: `DISTINCT_FROM` + different grains |
| 3 | **Side vs. direction** - a BUY fill can reduce a short; direction is the signed `net_quantity`, not execution side | `net_quantity_description` |
| 4 | **Event vs. ingestion time** - trade logic on `_meta.timestamp` is wrong; the business clock is `exec_time` | `time_dimension` + column notes |

## What the linter catches - and what it doesn't

`lint_demo.py` shows, statically and with no Kafka:

- **SL005** - the synonym `counterparty` is claimed by two columns bound to two
  concepts. The `DISTINCT_FROM` edge keeps it a warning (not an **SL006** error)
  and renders a disambiguation section in the export.
- **SL008 + SL009** - the naive `counterparty_member = reporting_counterparty_lei`
  join is rejected: different grains (SL008) and concepts asserted
  `DISTINCT_FROM` (SL009). A topic name is not a bare SQL identifier, so it is
  double-quoted - exactly as Lenses SQL requires - for the linter to resolve it.

What it does **not** catch: an agent silently resolving the *ambiguous question*
"which counterparties were most active?" to one sense. The registry describes the
ambiguity; it does not say which sense a business question defaults to. That gap
is `benchmark.py`'s residual miss (**Q5**) and the article's central finding - a
candidate for a future preferred-sense annotation.

## The failure-aware benchmark

`datagen.py` is a pure function (no Kafka) producing a fixed, legible scenario.
The scorer replays it to compute, per question, both the correct answer and the
exact value each distractor returns - so a wrong result is diagnosed as
"matched the history-sum over the compacted topic", not merely "wrong".

`benchmark.py` scores two conditions over the eight questions in `questions.py`.
The candidate SQL there is **illustrative** - authored to exercise the scorer,
not a transcript of a live run. The article's measured figures (schema-only 5/8
→ +semantic 7/8, +25pp, replicated across a manual run and a Lenses-MCP run)
came from a real agent over the live stack. What this example reproduces
faithfully is the *shape*: the semantic layer flips the schema-only traps, and
its own residual miss is Q5, the counterparty homonym.

## Model-generated SQL

`live_benchmark.py` grades SQL that models wrote. It still needs no Kafka: each
query runs in an in-memory DuckDB over the `datagen.py` records, and the result
is compared with the truth and with each distractor. The 180 answers behind this
table, generated on 2026-12-23, are in `results/live_answers.jsonl`.

| Model | schema-only | + semantic | Questions passed by majority | Q5, structure only |
|-------|-------------|------------|------------------------------|--------------------|
| Claude Opus 5.6 | 34/40 | 40/40 | 6/8 → 8/8 | 10/10 |
| GPT-6.3 Astra | 30/40 | 40/40 | 6/8 → 8/8 | 10/10 |

The Q5 miss did not recur on these models. "Structure only" is the semantic
context with the prose counterparty warnings removed: the concepts, synonyms,
grain and `DISTINCT_FROM` edges were enough for both models to name both senses.

Read the numbers with these limits in mind:

- They are not comparable with the article's 5/8 → 7/8. The models, prompt and SQL
  engine all differ, and no agent queried live topics.
- The prompt mentions `_meta.offset` and allows assumptions in SQL comments. Both
  probably help.
- GPT ignored the test date in the prompt and used the real one. The scorer moves
  those dates back to the test week; as generated, GPT scored 20/40 and 31/40.
- Q5 is graded by pattern matching on the SQL and its comments.

To ask the models again (180 paid calls, and it overwrites the saved answers
unless you pass `--answers`):

```bash
ANTHROPIC_API_KEY=... OPENAI_API_KEY=... uv run python live_benchmark.py --run
```

## Run it against a live Lenses

`load_kafka.py` puts the scenario into a real Kafka, so you can query it with
Lenses SQL or let an agent do it over MCP. You need Docker with about 6 GB of
memory. The first start downloads about 1.7 GB of images.

Start the free Lenses Community Edition, in a folder outside this repository.
`ACCEPT_EULA=true` accepts the [Lenses licence](https://lenses.io/legals/eula):

```bash
curl -L https://lenses.io/preview -o docker-compose.yml
ACCEPT_EULA=true docker compose up -d
```

Then load the topics from this folder:

```bash
uv run --group kafka python load_kafka.py
uv run --group kafka python load_kafka.py --reset   # delete the topics, load again
```

For another cluster, pass `--bootstrap` and `--registry`. `--reset` deletes the
topics named above, so don't point it at a cluster that has real ones.

Open http://localhost:9991 (user `admin`, password `admin`), choose the `demo`
environment and try these in its SQL Studio. It can take a minute before the
topics appear.

```sql
-- Net FDAX position over the whole topic: 55, because old snapshots count too
SELECT SUM(net_quantity) AS net FROM "etd.positions" WHERE contract = 'FDAX';

-- Latest snapshot per key: -5, the right answer
SELECT SUM(p.net_quantity) AS net
FROM "etd.positions" AS p
INNER JOIN (
  SELECT _value.position_key AS k, MAX(_meta.offset) AS o
  FROM "etd.positions" GROUP BY _value.position_key
) AS l ON p._meta.offset = l.o
WHERE p.contract = 'FDAX';

-- EMIR trades: 6 reports, but 3 trades
SELECT COUNT(*) AS n FROM "emir.trade-reports";
SELECT COUNT(*) AS n FROM (
  SELECT _value.uti AS uti, COUNT(*) AS sides
  FROM "emir.trade-reports" GROUP BY _value.uti
);

-- Fills on 2026-06-03: 3 by arrival time, 2 by execution time
SELECT COUNT(*) AS n FROM "exchange.executions" WHERE _meta.timestamp >= '2026-06-03';
SELECT COUNT(*) AS n FROM "exchange.executions" WHERE exec_time >= '2026-06-03T00:00:00Z';
```

Things to know about Lenses SQL here (tested with Lenses 6.3):

- Group by `_value.position_key`, not `position_key`. The key has a field of the
  same name, and the short form puts every record in one group.
- `ROW_NUMBER()` and `COUNT(DISTINCT ...)` fail. `SELECT DISTINCT` runs but returned
  wrong rows, so group in a subquery instead, as above. The queries in
  `benchmark.py` all run in Lenses.
- `etd.positions` is compacted, so Kafka may remove the old snapshots at some
  point. `--reset` brings them back.

To let an agent query the topics, add the Lenses MCP server. In Claude Code, run
the command below and sign in through `/mcp`:

```bash
claude mcp add --transport http lenses http://localhost:8000/mcp
```

Give the agent `exports/etd_streaming.semantic.md` as context for one run and
leave it out of the other, and compare the answers with `scorer.py`.

Stop Lenses with `docker compose down -v`. This also deletes the topics.

## Files

```
schema_registry/   Tier 3 - Avro -value / -key schemas (the "registry")
overlay.yaml       Tier 1 - human semantics sidecar
concepts.py        Tier 1 - concept registry (homonym, grains, DISTINCT_FROM)
reflect.py         registry + overlay -> generated_models.py  (--check CI gate)
generated_models.py  GENERATED TopicBase models (do not hand-edit)
build_semantic.py  sync -> lint gate -> export (Tier 2)
lint_demo.py       the homonym warning + the naive-join rejection
datagen.py         pure-function synthetic lifecycle + truth + distractors
questions.py       the eight benchmark questions and rubrics
scorer.py          failure-aware validator (value scoring + static SQL diagnosis)
benchmark.py       score two conditions; print the content effect
live_benchmark.py  run model-generated SQL in DuckDB and grade it
results/           the saved model answers live_benchmark.py grades
load_kafka.py      optional: loads the topics into a live Kafka for Lenses
exports/           Tier 2 - generated agent context (MD, JSON, Ossie, groundings)
```

> **Since 0.7:** `exports/etd_streaming.ossie.yaml` has a new layout. See
> [Upgrading](https://docs.semantido.ai/guides/upgrading/#06-to-07).
