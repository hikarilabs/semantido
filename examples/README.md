# Examples

All ten examples share one environment, defined in `pyproject.toml` here. With
[uv](https://docs.astral.sh/uv/) installed, `uv run` creates it on first use and
installs semantido from this clone:

```bash
git clone https://github.com/hikarilabs/semantido.git
cd semantido/examples/09_streaming_topics
uv run python live_benchmark.py
```

01 is the full walkthrough; 02–05 each show one feature; 06–08 cover grain,
groundings and lint in depth; 09 points the same library at Kafka topics and
is the main benchmark; 10 tests whether raw DDL adds anything and holds the
template for benchmarking your own schema.

|    | Example                   | Demonstrates                                           | Needs                   |
|----|---------------------------|--------------------------------------------------------|-------------------------|
| 01 | `01_getting_started`      | Concepts, grain, exports, lint gate, EMIR/MiFIR schema | `semantido[lint,ossie]` |
| 02 | `02_ossie_time_dimension` | `time_dimension`, time grain, three OSI strategies     | -                       |
| 03 | `03_md_vs_ossie_context`  | Markdown vs Ossie YAML as text-to-SQL context          | `ANTHROPIC_API_KEY`     |
| 04 | `04_federated_agents`     | Concept registry, cross-institution alignment          | -                       |
| 05 | `05_toolchain_drift`      | External mappings, drift across a toolchain            | -                       |
| 06 | `06_groundings_and_lint`  | Groundings, SL007, SL009, SL010                        | `semantido[lint]`       |
| 07 | `07_security_master`      | Grain, fan-out, and the limits of static checks        | `semantido[lint]`       |
| 08 | `08_release_timeline`     | What each release could express and enforce            | git checkout            |
| 09 | `09_streaming_topics`     | Declarative base without a database - reflecting Kafka topics into the same semantic layer, streaming failure modes, the main text-to-SQL benchmark | `semantido[lint,ossie]` |
| 10 | `10_correctness_benchmark`| DDL vs. semantic context as text-to-SQL accuracy, cross-model (Claude + GPT), deterministic scoring, bring-your-own-schema template | `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` |

## Where to start

**New to the library** → `01_getting_started`, then `07_security_master`.

**Evaluating whether a semantic layer is worth it** → `07_security_master`
for the failure mode, then `08_release_timeline` for what it costs in context
tokens (629 → 660 across the whole release history).

**Measuring what it does for accuracy** → `09_streaming_topics`, then
`10_correctness_benchmark` to run the same test on your own schema.

**Setting up a CI gate** → `06_groundings_and_lint`.

## Versions

The examples on `main` match the code on `main`. For the examples as they were
in an earlier release, check out its tag and follow the READMEs there:

```bash
git checkout v0.6.1
```

**Changed in 0.7:** the Apache Ossie export has a new layout, which changes the
saved exports in 01, 02, 03 and 09. If you copied code from an earlier version,
see [Upgrading](https://docs.semantido.ai/guides/upgrading/#06-to-07).

## A note on scope

`07_security_master` and `08_release_timeline` both show a failure the linter
does **not** catch: a join where the same concept keys both sides at the same
grain fans out, and no shipped check has ever caught it. That is deliberate.
Cardinality is a separate axis from grain and needs the column tuple that
makes a row unique, which the linter does not check yet.

Examples that assert what the library catches are only useful if they are
equally clear about what it does not.
