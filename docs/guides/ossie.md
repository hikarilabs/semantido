---
title: Apache Ossie (Open Semantic Interchange)
description: Export a vendor-neutral semantic model - how the mapping works, what's lossy, and why you'd want it.
---

# Apache Ossie (Open Semantic Interchange)

[Apache Ossie](https://ossie.apache.org) is a vendor-neutral format for exchanging semantic models. semantido exports to it, which means: author once in code, hand the model to whatever consumes it.

```console
pip install 'semantido[ossie]'
```

```python
from semantido.exporters import to_ossie_dict, to_ossie_yaml

layer = Base.sync_semantic_layer()

to_ossie_yaml(layer, model_name="commerce", path="model.ossie.yaml")
to_ossie_dict(layer, model_name="commerce")     # no PyYAML needed
```

Only YAML serialisation needs PyYAML. `to_ossie_dict()` works on the core installation - useful if you're handing the structure to a JSON API or your own writer.

## Why bother

The semantic layer market is unsettled and will stay that way for a while. Cube, dbt, AtScale, Wren, Snowflake, Databricks, and a dozen others all want your definitions in their format, and the switching cost is the definitions themselves.

Apache Ossie is the bet that you shouldn't have to make that choice permanent. Author in code, export to the interchange format, let the consumer of the month read it.

The honest issue: **Apache Ossie is pre-1.0.** semantido targets spec version `0.3.0.dev0`, which the spec still calls a draft and advises against using in production. Consumers accept exactly one version string, so a file written for one version is refused by a consumer built for another. Ecosystem support is early. This is a position on where things are going, not a description of where they are.

## The mapping

| semantido                                                   | Apache Ossie                                             |
|-------------------------------------------------------------|----------------------------------------------------------|
| `Table`                                                     | `dataset` (with `source = schema.table`)                 |
| `Column`                                                    | `field`, with a portable `expression.sql` and a `datatype` |
| `Table.primary_key`                                         | `dataset.primary_key`                                    |
| `Table.description`                                         | `dataset.description`                                    |
| `business_context`                                          | `dataset.ai_context.instructions`                        |
| `synonyms`                                                  | `ai_context.synonyms`                                    |
| `time_dimension`                                            | `field.dimension.is_time` + primacy note in `ai_context` |
| Foreign keys                                                | `relationships[]`, one per key, from the table that holds it |
| `<relationship>_relationship_description`                   | `relationships[].ai_context.instructions`                |
| `application_glossary`                                      | model-level `ai_context.instructions`                    |
| `privacy_level`, `sample_values`, `sql_filters`, `time_grain` | `nonportable_extensions` (vendor `SEMANTIDO`)          |

The model sits at the root of the document, next to `version`: one model per file.

**Columns.** Names and expressions use the database column name, not the Python attribute. A name that is not a plain lower-case identifier, or that is a reserved word, is double-quoted in the expression. `datatype` is left out when no portable type fits.

**Dimensions.** Time axes carry `dimension.is_time: true`. Audit timestamps, keys, and every other non-numeric column carry `is_time: false`. Numeric columns that are not keys have no `dimension` block, so a consumer can treat them as amounts to aggregate.

**Relationships.** Each is named `{from}_to_{to}`, with the key columns appended when two tables are joined more than once. A `relationship()` on columns that no foreign key covers is exported too. Many-to-many ones are skipped: map the association table and its foreign keys are exported instead.

### Consumers that only read ANSI_SQL

Field expressions are written only as portable `sql`. If your consumer reads only `ANSI_SQL` entries, add them yourself:

```python
doc = to_ossie_dict(layer, model_name="commerce")
for dataset in doc["datasets"]:
    for field in dataset["fields"]:
        field["expression"]["nonportable_dialects"] = [
            {"dialect": "ANSI_SQL", "expression": field["expression"]["sql"]}
        ]
```

## What lands in nonportable_extensions

Apache Ossie has no first-class home for some of what semantido captures, so it goes into vendor extensions:

```yaml
nonportable_extensions:
- vendor_name: SEMANTIDO
  data:
    privacy_level: confidential
```

Affected: `privacy_level`, `sample_values`, `sql_filters`, `time_grain`, primary-time-dimension primacy, and concept bindings.

**This is the lossy part, and it's worth being clear-eyed about.** A consumer that doesn't know the `SEMANTIDO` vendor will read the datasets, fields, descriptions, and relationships fine - and silently drop the privacy classification and the sample values. If your reason for exporting is to carry the classification somewhere, verify the consumer reads extensions before you rely on it.

!!! danger "Filters and privacy levels are not enforced downstream"
    With the [Apache Ossie converters](https://github.com/apache/ossie-converters) semantido is tested against, `sql_filters` and `privacy_level` do not take effect in any of these:

    | Consumer   | What happens to them            |
    |------------|---------------------------------|
    | Cube       | Kept as metadata, no warning    |
    | Databricks | Dropped, no warning             |
    | Snowflake  | Dropped, with a warning         |

    An agent on any of the three can count cancelled rows or select a confidential column. [Remove confidential columns from the layer](privacy-and-governance.md#what-they-are-actually-for) before you call `to_ossie_yaml()`, and enforce filters in the database.

## Time dimension curation

The Apache Ossie exporter does something the other exporters don't: it takes a position on which temporal columns matter.

- Declared primary axis → `dimension.is_time: true`, plus `PRIMARY time dimension for this dataset. Native grain: second.`
- Declared secondary axes (`<col>_is_time_dimension = True`) → `dimension.is_time: true`, no primacy claim
- Temporal columns matching the audit pattern → **demoted**: `dimension.is_time: false`, plus `Operational audit timestamp — do not use as a time axis for business questions.`

That demotion is active, not passive. Saying nothing about `created_at` is not neutral - a model looking for a date column will find it. See [Modeling time](modelling-time.md) for overriding the pattern.

## Models some consumers refuse

The export is valid in each of these cases, but the named converter stops with an error:

| Shape | Refused by | Way round |
|-------|------------|-----------|
| Two foreign keys from one table to the same table, such as buyer and seller to party | Cube | Map the second role to a view of the table, as its own model class |
| Composite primary key | dbt | None in the export: MetricFlow has no composite keys |
| Column name containing a space | BigQuery (LookML) | Rename the column in a view |
| `schema.table` with no catalog | Snowflake, Starburst, NVIDIA | None in the export yet: semantido writes the schema and table names as mapped |

## Options

```python
to_ossie_yaml(
    layer,
    model_name="commerce",              # required
    description="Commerce domain.",     # model-level description
    instructions="Prefer orders over legacy_orders.",   # model ai_context
    audit_pattern=re.compile(r"$^"),    # disable demotion
    path="model.ossie.yaml",              # also write to disk
)
```

`instructions` and `application_glossary` are concatenated into the model-level `ai_context.instructions`, glossary appended as `Glossary — term: meaning; ...`.

`to_ossie_yaml` returns the YAML text whether you pass `path`.

## Commit the output

The export is [deterministic](../concepts/determinism.md), so a committed `model.ossie.yaml` produces no diff until a definition actually changes - at which point the diff *is* the semantic change, isolated and reviewable. That property is most of the why the format is worth having in the repo at all.
