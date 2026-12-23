---
title: Overview
description: semantido is code-native semantic layer authoring for SQLAlchemy - annotate your models where they live, export LLM-ready context wherever your stack needs it.
---

# semantido

<p class="home-lead" markdown>**Code-native semantic layer authoring for SQLAlchemy.** A database schema tells an LLM what your tables are called, not what they mean. semantido puts the meaning next to your SQLAlchemy models and exports it as context for text-to-SQL agents, RAG pipelines and BI tools.</p>

```console
pip install semantido
```

[Quickstart](get-started/quickstart.md){ .md-button .md-button--primary }
[Examples](examples.md){ .md-button }
[GitHub](https://github.com/hikarilabs/semantido){ .md-button }

To see an agent answer the same question with and without it, watch the demo on [semantido.ai](https://semantido.ai).

## The shape of it

Semantic metadata is declared next to the SQLAlchemy models it describes:

```python
from semantido import semantic_table, SemanticDeclarativeBase

@semantic_table(
    description="Customer orders - one row per order.",
    synonyms=["orders", "purchases"],
    business_context="total_amount is gross, including tax and shipping.",
    time_dimension="ordered_at",
)
class Order(SemanticDeclarativeBase):
    __tablename__ = "orders"

    order_id = Column(Integer, primary_key=True)
    total_amount = Column(Numeric(12, 2), nullable=False)

    total_amount_description = "Gross order total, including tax and shipping."
    total_amount_synonyms = ["order value", "revenue"]
```

One call extracts models, columns, and relationships - with join conditions and cardinality - into a semantic layer you can export anywhere:

```python
from semantido.exporters import to_json, to_markdown, to_ossie_yaml

layer = SemanticDeclarativeBase.sync_semantic_layer()

to_markdown(layer)                          # LLM prompt context
to_json(layer)                              # structured, machine-readable
to_ossie_yaml(layer, model_name="commerce")   # vendor-neutral interchange
```

## What you get

<div class="grid cards" markdown>

-   **Meaning next to the model**

    Descriptions, synonyms, business rules and privacy levels live on your models and are reviewed in the same pull request.

    [Annotating your models](guides/annotating-models.md)

-   **Deterministic exports**

    Markdown for prompts, JSON for your own code, Apache Ossie YAML for BI tools and catalogs. The same models always give byte-identical output.

    [Why is the output deterministic?](concepts/determinism.md)

-   **A concept registry**

    Concepts declare a grain and `DISTINCT_FROM` edges, so the linter rejects a join between a UTI and a transaction reference.

    [The concept registry](guides/concept-registry.md)

-   **A linter that can fail the build**

    Ten static checks, SL001 to SL010: broken filters, unresolvable joins, grain mismatches, stale definitions.

    [Linting the layer](guides/lint.md)

-   **Streaming topics**

    Kafka topic schemas reflected into the same semantic layer as your tables, with no database behind them.

    [Streaming topics example](https://github.com/hikarilabs/semantido/tree/main/examples/09_streaming_topics)

-   **Apache Ossie in both directions**

    Export to Ossie YAML, and convert back with the semantido converter in apache/ossie-converters.

    [Apache Ossie guide](guides/ossie.md)

</div>

## Measure it on your schema

In two public text-to-SQL benchmarks, every model answered every question once it had the semantic context. With the schema alone, they got 75 to 85% right on the main one, and 33 to 43% on the one built around what DDL cannot say.

Rerun them, then point `bring_your_own_schema.py` at your own models. [How the benchmarks work, and their limits](concepts/correctness.md).

## Why this and not a YAML repo

Because a YAML file describing a schema is a *copy* of the truth, and copies drift. There is no compiler and no code review that catches the moment a semantic definition stops describing the table it claims to describe.

Annotations attached to the model are reviewed in the same pull request, versioned in the same git history, and refactored by the same tools. Delete the column, and its description goes with it.

## Status

`semantido` is **alpha** (`Development Status :: 3 - Alpha`). The authoring surface - `@semantic_table` and the `<column>_*` conventions - is stable in practice and used in production. Exporter output, particularly Apache Ossie, tracks a spec that is itself pre-1.0 and should be expected to move.

Apache-2.0. [Source on GitHub](https://github.com/hikarilabs/semantido).

## Further reading

- [What is a semantic layer after all?](https://dragoscrintea.me/articles/02-what-is-a-semantic-layer-after-all?utm_source=semantido.ai&utm_medium=referral&utm_content=home)
- [The semantic layer landscape: what you need to know before choosing one](https://dragoscrintea.me/articles/03-semantic-layer-landscape-what-you-need-to-know?utm_source=semantido.ai&utm_medium=referral&utm_content=home)
- [The semantic layer can now fail your build](https://dragoscrintea.me/articles/06-the-semantic-layer-can-now-fail-your-build?utm_source=semantido.ai&utm_medium=referral&utm_content=home)

[All articles](further-reading.md)
