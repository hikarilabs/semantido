---
title: Upgrading semantido
description: What to change in your code and saved exports when a semantido release breaks something.
---

# Upgrading semantido

Each release that breaks something has a section here, newest first. The [changelog](../changelog.md) lists everything that changed. This page covers what to do about it.

For any upgrade:

1. Commit your current exports.
2. Upgrade, run your linter gate, and export again.
3. Read the diff. Every change in it should match an entry below or an edit to your models.

Exports are [deterministic](../concepts/determinism.md), so nothing else shows up in that diff.

## 0.7.0 to 0.7.1

No code changes. Two things change in saved exports:

- `Interval` columns have the type `INTERVAL` in Markdown and JSON. They were `DATETIME`.
- In Markdown, a table's primary time dimension no longer carries the line "Secondary time dimension".

## 0.6 to 0.7

**You are affected if** you read or store the Apache Ossie export, have columns whose database name differs from the Python attribute, or still call `to_osi_dict()` or `to_osi_yaml()`. SQLAlchemy 2.1.10 or later is now required.

| What changed | 0.6 | 0.7 | What to do |
|---|---|---|---|
| Function names | `to_osi_dict()`, `to_osi_yaml()` | `to_ossie_dict()`, `to_ossie_yaml()` | Rename the calls. The arguments are the same. |
| `ossie_exporter.DEFAULT_DIALECT` | Available | Removed | Remove the import. |
| Ossie spec version | `0.2.0.dev0` | `0.3.0.dev0` | Use a consumer that accepts the new version. |
| Ossie model | `doc["semantic_model"][0]` | `doc` | Read the model from the root of the document. |
| Ossie field expression | `dialects`, with an `ANSI_SQL` entry | `sql` | Read `expression["sql"]`, or [add `ANSI_SQL` back](ossie.md#consumers-that-only-read-ansi_sql). |
| Ossie extensions | `custom_extensions`, with `data` as a JSON string | `nonportable_extensions`, with `data` as an object | Rename the key and drop the `json.loads()`. |
| Ossie relationships | From `relationship()` attributes | From foreign keys | See [Relationships](#relationships). |
| Column names | Python attribute name | Database column name | See [Renamed columns](#renamed-columns). |

### The Ossie document

The same field in both versions:

```yaml
# 0.6
version: 0.2.0.dev0
semantic_model:
- name: shop
  datasets:
  - name: orders
    fields:
    - name: ordered_on
      expression:
        dialects:
        - dialect: ANSI_SQL
          expression: ordered_on
      custom_extensions:
      - vendor_name: SEMANTIDO
        data: '{"is_primary_time_dimension": true}'
```

```yaml
# 0.7
version: 0.3.0.dev0
name: shop
datasets:
- name: orders
  fields:
  - name: ordered_on
    expression:
      sql: ordered_on
    datatype: Date
    nonportable_extensions:
    - vendor_name: SEMANTIDO
      data:
        is_primary_time_dimension: true
```

### Relationships

0.7 exports one relationship per foreign key, so a stored export can gain, lose or rename some:

| In your models | 0.6 | 0.7 |
|---|---|---|
| A foreign key with no `relationship()` | Not exported | Exported, such as `invoice_to_party` |
| Two foreign keys from `trade` to `party` | Both named `trade_to_party` | `trade_to_party_buyer_id` and `trade_to_party_seller_id` |
| A many-to-many `relationship()` | Exported | Skipped. Map the association table to export its keys. |

Relationship cardinality is no longer in the Ossie export. If a consumer looks up relationships by name, check the names it uses.

### Renamed columns

This applies to columns mapped under another name:

```python
status = Column("order_status", String)
```

0.6 exported this column as `status`, and 0.7 exports it as `order_status`, in every format. Two follow-ups:

- **Regenerate stored groundings.** Until you do, SL007 reports that the old name, such as `orders.status`, no longer exists in the layer.
- **Expect new lint findings.** SL008 and SL009 can now match these columns in your joins, so a join they missed before can fail your build.
