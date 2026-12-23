---
title: Examples
description: Ten runnable semantido examples, from a first annotated schema to a text-to-SQL benchmark you can point at your own models.
---

# Examples

Ten runnable examples live in the repository. They share one environment, so with [uv](https://docs.astral.sh/uv/) installed each script starts with `uv run`:

```console
git clone https://github.com/hikarilabs/semantido.git
cd semantido/examples/09_streaming_topics
uv run python live_benchmark.py
```

That one regrades saved model answers, so it needs no API key.

| Example | What it shows |
|---|---|
| [`01_getting_started`](https://github.com/hikarilabs/semantido/tree/main/examples/01_getting_started) | A regulatory reporting schema annotated end to end, exported to four formats and gated on the linter. |
| [`02_ossie_time_dimension`](https://github.com/hikarilabs/semantido/tree/main/examples/02_ossie_time_dimension) | Five date columns, one right answer: what a consumer sees under three time-dimension strategies. |
| [`03_md_vs_ossie_context`](https://github.com/hikarilabs/semantido/tree/main/examples/03_md_vs_ossie_context) | Markdown or Ossie YAML: which makes better prompt context for text-to-SQL? |
| [`04_federated_agents`](https://github.com/hikarilabs/semantido/tree/main/examples/04_federated_agents) | Two institutions' agents ask each other questions, and must refuse when the same word means different things. |
| [`05_toolchain_drift`](https://github.com/hikarilabs/semantido/tree/main/examples/05_toolchain_drift) | One glossary, two derivation stacks, and how to tell when they drift apart. |
| [`06_groundings_and_lint`](https://github.com/hikarilabs/semantido/tree/main/examples/06_groundings_and_lint) | Portable meaning kept apart from deployment bindings, with a static checker that enforces both. |
| [`07_security_master`](https://github.com/hikarilabs/semantido/tree/main/examples/07_security_master) | Identifiers at different grains, joins that fan out, and what static checks can't catch. |
| [`08_release_timeline`](https://github.com/hikarilabs/semantido/tree/main/examples/08_release_timeline) | One fixed schema run through every release: what each could express, and what it would have caught. |
| [`09_streaming_topics`](https://github.com/hikarilabs/semantido/tree/main/examples/09_streaming_topics) | The same library pointed at Kafka topics with no database, and the main text-to-SQL benchmark. |
| [`10_correctness_benchmark`](https://github.com/hikarilabs/semantido/tree/main/examples/10_correctness_benchmark) | Whether raw DDL adds anything to semantic context, and a template for benchmarking your own schema. |

## Where to start

- **New to the library:** [`01_getting_started`](https://github.com/hikarilabs/semantido/tree/main/examples/01_getting_started), then [`07_security_master`](https://github.com/hikarilabs/semantido/tree/main/examples/07_security_master).
- **Setting up a CI gate:** [`06_groundings_and_lint`](https://github.com/hikarilabs/semantido/tree/main/examples/06_groundings_and_lint).
- **Measuring accuracy:** [`09_streaming_topics`](https://github.com/hikarilabs/semantido/tree/main/examples/09_streaming_topics), then [`10_correctness_benchmark`](https://github.com/hikarilabs/semantido/tree/main/examples/10_correctness_benchmark) for your own schema.
