---
title: How does semantido keep agents from hallucinating?
description: It doesn't - not alone. Here is what the semantic layer measurably fixes, what it doesn't, and what you still have to build.
---

# How does semantido keep agents from hallucinating?

It doesn't, not on its own, and any library that claims otherwise is selling something.

What semantido does is remove a specific and dominant class of error: the model guessing at meaning it was never given. That class is large - large enough to be worth measuring - but it is not all of them.

## What we measured

Both benchmarks are public, and the answers behind every figure are committed. They were run on 23 December 2026, with five trials per question.

### The main benchmark: running the SQL

[`examples/09_streaming_topics`](https://github.com/hikarilabs/semantido/tree/main/examples/09_streaming_topics) asks eight questions about a synthetic derivatives trade lifecycle, with the bare schema or with semantido's export as context. The generated SQL is executed and its result compared with the ground truth. One question has no single right number: it passes only if the answer names both senses of an ambiguous term.

| Model | Schema only | With semantic context |
|---|---|---|
| Claude Opus 5.6 | 34/40 | 40/40 |
| GPT-6.3 Astra | 30/40 | 40/40 |

Every miss came from two questions: an ambiguous "counterparty", and a notional that both sides of a trade report. The schema shows neither.

GPT ignored the test date in the prompt and used the real one, so its dates are moved back to the test week before scoring. As generated, it scored 20/40 and 31/40.

Run `uv run python live_benchmark.py` in that folder to regrade the saved answers without an API key.

### Does raw DDL help?

[`examples/10_correctness_benchmark`](https://github.com/hikarilabs/semantido/tree/main/examples/10_correctness_benchmark) uses the EMIR/MiFIR model from [example 01](https://github.com/hikarilabs/semantido/tree/main/examples/01_getting_started) and compares three contexts: a bare `CREATE TABLE` dump, semantido's semantic export, and both together. Its six questions are chosen so that each depends on something the export says and DDL cannot, so the gap is wider than on a general question set. Scoring is by pattern matching on the SQL, not by running it.

| Model | DDL only | Semantic | Semantic + DDL |
|---|---|---|---|
| Claude Opus 5.6 | 13/30 | 30/30 | 30/30 |
| Claude Sonnet 5.6 | 11/30 | 30/30 | 30/30 |
| GPT-6.3 Astra | 10/30 | 30/30 | 30/30 |

- **Semantic context lifted accuracy from 38% to 100%**, or +62 percentage points (+57 to +67 across models).
- **Adding a DDL dump on top changed nothing.** The semantic condition is already at its ceiling, so this run cannot show whether DDL actively hurts. It does cost tokens, which is why the `to_markdown` exporter emits none.

On DDL alone, no model applied either default filter or limited the per-counterparty total to a single role. Opus and Sonnet sometimes used the right `BYER`/`SLLR` direction codes; GPT never did. The two questions every model passed have self-describing column names (`valuation_amount` on `trade_valuations`).

To measure the lift on **your** schema, copy [`bring_your_own_schema.py`](https://github.com/hikarilabs/semantido/blob/main/examples/10_correctness_benchmark/bring_your_own_schema.py), annotate your models, write a handful of probes, and run it against the questions your users actually ask.

## The three failure modes

The [trade reporting example](https://github.com/hikarilabs/semantido/tree/main/examples/01_getting_started) is built around the three that recur on every real schema.

Since v0.5 the example does more than annotate against them. Amount ambiguity and identifier grain are now rejected statically by the linter, because the concepts carry declared grains and `DISTINCT_FROM` edges - run `lint_demo.py` in that example to see the findings. Bridge fan-out is **not** caught: both sides of that join carry the same concept at the same grain, which is precisely the case a grain comparison cannot see. Cardinality is a separate axis and needs the column tuple that makes a row unique.

### Bridge fan-out

A many-to-many bridge table joined into an aggregate silently multiplies rows. The model sums `notional` across the join and reports a number that is 3.4× correct. Nothing errors.

The annotation that fixes it:

```python
notional_application_rules = [
    "Do not SUM across the trade_party bridge - it fans out. "
    "Aggregate on trades first, then join."
]
```

### Sign conventions

`amount` is always positive; the direction lives in `direction_code`. A model that sums `amount` gets gross where the user meant net.

```python
amount_description = (
    "Absolute value. Sign is carried by direction_code "
    "('P' = pay, 'R' = receive). Net = SUM(CASE WHEN direction_code = 'R' "
    "THEN amount ELSE -amount END)."
)
```

Note the shape: the description carries the *fix*, not just the warning. A model told "be careful" is not helped. A model given the CASE expression is.

### Amount ambiguity

`notional`, `notional_eur`, `mtm_value`, `collateral_value` - four columns, all plausibly "the amount". This is what `synonyms` and precise `description` exist for, and it is where much of the lift comes from.

The same problem in the time domain - four plausible date columns - is severe enough to get [its own model](../guides/modelling-time.md).

## What semantido does not fix

Being blunt about the boundary:

- **It cannot validate SQL.** No parser, no `EXPLAIN`, no schema check. Bring your own.
- **It cannot detect ambiguity.** If the question is underspecified, semantido has no opinion. Clarification is a pipeline concern.
- **It cannot profile values.** `sample_values` is what *you* typed, not what is in the table. If it drifts from reality, semantido will not know.
- **It cannot retry or repair.** One attempt is all it participates in.
- **It cannot stop a model from ignoring an application rule.** They go in the prompt. The model is free to disregard them, and sometimes will.

## What to build around it

A production text-to-SQL system needs, roughly in order of return:

1. **Eval.** A held-out set of question–SQL pairs with expected results, run in CI. Without this you cannot tell whether an annotation helped, and you will not notice a regression when someone edits a description.
2. **Execution validation.** `EXPLAIN` the generated SQL before running it. Free, catches a lot.
3. **Read-only credentials and a row cap.** Not correctness, but the difference between a bad query and an incident.
4. **Ambiguity detection.** A cheap pre-flight classifier: is this question answerable from this schema?
5. **Retry with the error message.** The single highest-leverage loop, and it costs one extra call.

semantido is step zero. It is the highest-leverage single change, and it is not the system.

## In short

- With semantic context, every model answered every question in both public benchmarks. With the schema alone, they scored 75–85% on the main one and 33–43% on the one built around what DDL cannot say.
- Adding raw DDL on top bought nothing.
- The wins come from naming the three things schemas never say: fan-out, sign, and ambiguity.
- Correctness is a system. semantido is one component of it, and only claims to be.
