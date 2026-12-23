# Copyright 2025 Dragos Crintea - HikariLabs LTD
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Exports a SemanticLayer to the Open Semantic Interchange (Apache Ossie) format.

Apache Ossie (https://ossie.apache.org, core spec 0.3.0.dev0) is a
vendor-neutral YAML interchange format for semantic models, backed by
Snowflake, Databricks, dbt Labs, Salesforce, and 50+ other organizations.
This module lets semantido act as an Apache Ossie model converter: semantics are
authored code-native next to the SQLAlchemy models (the inner loop) and
emitted as an Apache Ossie YAML for the wider stack to consume (the outer loop).

Mapping summary::

    SemanticLayer - Apache Ossie
    -------------            ---
    Table                    dataset (source = schema.table)
    Column                   field (portable `sql` expression, `datatype`)
    foreign key              relationship (from = the table holding the key)
    application_context      dataset ai_context.instructions
    business_context         dataset ai_context.instructions
    synonyms                 ai_context.synonyms
    time_dimension           field dimension.is_time + PRIMARY marker
    PrivacyLevel             SEMANTIDO nonportable_extensions (no core field)
    sample_values            SEMANTIDO nonportable_extensions
    sql_filters              SEMANTIDO nonportable_extensions
    application_rules        field ai_context.instructions
    application_glossary     model ai_context.instructions
    Table.concept            dataset SEMANTIDO nonportable_extensions
    Column.concept           field SEMANTIDO nonportable_extensions
    ConceptRegistry          model SEMANTIDO nonportable_extensions (subset)

Time-dimension policy

* The table's declared ``time_dimension`` column is flagged
  ``dimension.is_time: true`` and marked as the PRIMARY time axis in
  ``ai_context`` plus an `` SEMANTIDO `` extension (Apache Ossie core has no
  primary-axis or grain concept).
* Columns with ``is_time_dimension=True`` are flagged as secondary axes.
* Remaining temporal columns (DATE/TIMESTAMP) are flagged unless their
  name matches the audit-column pattern (created_at, updated_at, ...),
  in which case they carry ``dimension.is_time: false`` (a temporal
  ``datatype`` defaults to true) and an explicit "do not use as a time
  axis" instruction. This keeps the export's signal-to-noise high for
  agentic consumers.

Usage:

    from semantido.exporters import to_ossie_yaml

    layer = MyBase.sync_semantic_layer()
    to_ossie_yaml(layer, model_name="core_banking", path="model.ossie.yaml")

PyYAML is an optional dependency (``pip install semantido[ossie]``);
``to_ossie_dict`` works without it.
"""

import json
import re
from collections import Counter
from typing import Any

from sqlalchemy.engine.default import DefaultDialect

from semantido.generators.semantic_layer import (
    Column,
    PrivacyLevel,
    RelationshipType,
    SemanticLayer,
    Table,
)

# Must match the `const` in an Apache ossie-schema.json exactly; the schema pins the
# full version string including pre-release tags.
APACHE_OSSIE_SPEC_VERSION = "0.3.0.dev0"
VENDOR = "SEMANTIDO"

_PREPARER = DefaultDialect().identifier_preparer

#: Words SQLAlchemy leaves bare that an Ossie expression cannot read bare.
_EXTRA_RESERVED = frozenset(
    {
        "by",
        "cache",
        "copy",
        "delete",
        "describe",
        "extract",
        "glob",
        "insert",
        "kill",
        "lateral",
        "merge",
        "partitioned_by",
        "pivot",
        "pragma",
        "qualify",
        "regexp",
        "returning",
        "revoke",
        "rlike",
        "straight_join",
        "tablesample",
        "truncate",
        "try_cast",
        "uncache",
        "unpivot",
        "update",
        "use",
        "with",
        "xor",
    }
)

#: SemanticLayer normalized types considered temporal.
TEMPORAL_TYPES = frozenset({"DATE", "TIMESTAMP"})

# Column names that are almost always operational/audit timestamps rather
# than business time axes. Overridable per export call.
DEFAULT_AUDIT_PATTERN = re.compile(
    r"(^|_)(created|updated|modified|inserted|deleted|loaded|ingested|"
    r"processed|sync(ed)?|etl)(_at|_on|_ts|_time|_timestamp|_date)?$",
    re.IGNORECASE,
)


def _vendor_extension(payload: dict[str, Any]) -> dict[str, Any]:
    """Wraps semantido metadata as a non-portable extension.

    ``data`` is an object of JSON values. The JSON round trip turns dates and
    decimals (sample values, mostly) into strings, which the schema requires.
    """
    return {
        "vendor_name": VENDOR,
        "data": json.loads(
            json.dumps(payload, sort_keys=True, default=str, allow_nan=False)
        ),
    }


def ossie_identifier(name: str) -> str:
    """Writes a database column name as an Ossie SQL identifier.

    Follows SQLAlchemy's rule: a lower-case regular name stays bare and matches
    in any case; anything else is double-quoted and matches exactly.
    """
    if name.lower() in _EXTRA_RESERVED:
        return _PREPARER.quote_identifier(name)
    return _PREPARER.quote(name)


def to_ossie_dict(
    semantic_layer: SemanticLayer,
    model_name: str,
    description: str | None = None,
    instructions: str | None = None,
    audit_pattern: re.Pattern = DEFAULT_AUDIT_PATTERN,
) -> dict:
    """Converts a SemanticLayer into an Apache Ossie semantic model document.

    Args:
        semantic_layer: The synchronized layer, e.g., from `sync_semantic_layer()`.
        model_name: The Apache Ossie model name.
        description: Optional model-level description.
        instructions: Optional model-level `ai_context` instructions.
        audit_pattern: Regex deciding which temporal columns are demoted to
            audit timestamps. Pass `re.compile(r"$^")` to disable demotion.

    Returns:
        dict: The Apache Ossie document, ready for YAML/JSON serialization.
    """
    model: dict[str, Any] = {
        "version": APACHE_OSSIE_SPEC_VERSION,
        "name": model_name,
    }
    if description:
        model["description"] = description

    ai_context: dict[str, Any] = {}
    ai_bits = [instructions] if instructions else []
    if semantic_layer.application_glossary:
        glossary = "; ".join(
            f"{term}: {meaning}"
            for term, meaning in semantic_layer.application_glossary.items()
        )
        ai_bits.append(f"Glossary — {glossary}")
    if ai_bits:
        ai_context["instructions"] = " ".join(ai_bits)
    if ai_context:
        model["ai_context"] = ai_context

    model_ext: dict[str, Any] = {"exporter": "semantido.exporters.ossie"}
    referenced = {
        table.concept for table in semantic_layer.tables.values() if table.concept
    } | {
        column.concept
        for table in semantic_layer.tables.values()
        for column in table.columns
        if column.concept
    }
    if semantic_layer.concept_registry is not None and referenced:
        # Embed only the closure of referenced concepts, so a large
        # organization-wide registry does not bloat every model export.
        model_ext["concept_registry"] = semantic_layer.concept_registry.subset(
            referenced
        ).to_dict()
    model["nonportable_extensions"] = [_vendor_extension(model_ext)]

    model["datasets"] = [
        _table_to_dataset(table, audit_pattern)
        for table in semantic_layer.tables.values()
    ]

    relationships = _relationships_to_ossie(semantic_layer)
    if relationships:
        model["relationships"] = relationships

    return model


def to_ossie_yaml(
    semantic_layer: SemanticLayer,
    model_name: str,
    path: str | None = None,
    **kwargs,
) -> str:
    """Serializes a SemanticLayer to an Apache Ossie YAML, optionally writing it to a file.

    Requires PyYAML (``pip install semantido[ossie]``).

    Args:
        semantic_layer: The synchronized layer.
        model_name: The Apache Ossie model name.
        path: Optional filesystem path to also write the YAML to.
        **kwargs: Forwarded to `to_ossie_dict`.

    Returns:
        str: The Apache Ossie document as YAML text.
    """
    try:
        import yaml  # pylint: disable=C0415
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "PyYAML is required for Apache Ossie YAML export. "
            "Install it with: pip install semantido[ossie]"
        ) from exc

    doc = to_ossie_dict(semantic_layer, model_name=model_name, **kwargs)
    text = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=88)
    if path is not None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return text


# --------------------------------------------------------------------------- #
# Tables -> datasets                                                          #
# --------------------------------------------------------------------------- #
def _table_to_dataset(table: Table, audit_pattern: re.Pattern) -> dict:
    dataset: dict[str, Any] = {
        "name": table.name,
        "source": f"{table.schema}.{table.name}" if table.schema else table.name,
    }
    # Keys name fields. A caller may have filtered a column out of the layer (the
    # privacy guide shows how), and a key on it is then dropped as a whole.
    declared = {column.name for column in table.columns}
    unique_keys = [list(k) for k in table.unique_keys or [] if declared.issuperset(k)]
    if table.primary_key and declared.issuperset(table.primary_key):
        dataset["primary_key"] = list(table.primary_key)
    if unique_keys:
        # Apache Ossie Foundation section 6.4 infers relationship cardinality from
        # declared keys; omitting a unique key degrades every relationship
        # targeting those columns to worst-case N:N.
        dataset["unique_keys"] = unique_keys
    if table.description:
        dataset["description"] = table.description

    instructions = " ".join(
        bit for bit in (table.application_context, table.business_context) if bit
    )
    ai_context: dict[str, Any] = {}
    if instructions:
        ai_context["instructions"] = instructions
    if table.synonyms:
        ai_context["synonyms"] = table.synonyms
    if ai_context:
        dataset["ai_context"] = ai_context

    dataset_ext: dict[str, Any] = {}
    if table.sql_filters:
        dataset_ext["sql_filters"] = table.sql_filters
    if table.concept:
        dataset_ext["concept"] = table.concept
    if dataset_ext:
        dataset["nonportable_extensions"] = [_vendor_extension(dataset_ext)]

    dataset["fields"] = [
        _column_to_field(column, table, audit_pattern) for column in table.columns
    ]
    return dataset


def _column_to_field(column: Column, table: Table, audit_pattern: re.Pattern) -> dict:
    field: dict[str, Any] = {
        "name": column.name,
        "expression": {"sql": ossie_identifier(column.name)},
    }
    if column.logical_type:
        field["datatype"] = column.logical_type
    if column.description:
        field["description"] = column.description

    is_primary = column.name == table.time_dimension
    is_temporal = column.data_type in TEMPORAL_TYPES
    is_audit = is_temporal and bool(audit_pattern.search(column.name))
    is_time = is_primary or column.is_time_dimension or (is_temporal and not is_audit)

    ai_bits = _build_time_field(field, column, is_primary, is_time, is_audit)
    if "dimension" not in field and _is_attribute(column, table):
        field["dimension"] = {"is_time": False}
    if column.application_rules:
        ai_bits.extend(column.application_rules)

    ai_context: dict[str, Any] = {}
    if column.synonyms:
        ai_context["synonyms"] = column.synonyms
    if ai_bits:
        ai_context["instructions"] = " ".join(ai_bits)
    if ai_context:
        field["ai_context"] = ai_context

    extension = _build_field_extension(column, is_primary)
    if extension:
        field["nonportable_extensions"] = [_vendor_extension(extension)]

    return field


def _is_attribute(column: Column, table: Table) -> bool:
    """True for a column to group by: a key, or anything that is not a number.

    Consumers read a field without a ``dimension`` block as a measure input.
    """
    return (
        column.logical_type not in ("Integer", "Decimal", "Float")
        or column.is_foreign_key
        or column.name in (table.primary_key or [])
    )


def _build_time_field(
    field: dict,
    column: Column,
    is_primary: bool,
    is_time: bool,
    is_audit: bool,
) -> list[str]:
    """Populates the ``dimension`` block and returns time-related ``ai_bits``."""
    ai_bits: list[str] = []
    if is_time:
        field["dimension"] = {"is_time": True}
        if is_primary:
            ai_bits.append("PRIMARY time dimension for this dataset.")
            if column.time_grain:
                ai_bits.append(f"Native grain: {column.time_grain.value}.")
    elif is_audit:
        # A temporal datatype defaults to is_time: true, so the opt-out is explicit.
        field["dimension"] = {"is_time": False}
        ai_bits.append(
            "Operational audit timestamp — do not use as a time axis for "
            "business questions."
        )
    return ai_bits


def _build_field_extension(column: Column, is_primary: bool) -> dict[str, Any]:
    """Builds the vendor extension dict for a field (empty dict when nothing to add)."""
    extension: dict[str, Any] = {}
    if column.privacy_level and column.privacy_level != PrivacyLevel.PUBLIC:
        extension["privacy_level"] = column.privacy_level.value
    if column.sample_values:
        extension["sample_values"] = column.sample_values
    if is_primary:
        extension["is_primary_time_dimension"] = True
    if column.time_grain:
        extension["time_grain"] = column.time_grain.value
    if column.concept:
        extension["concept"] = column.concept
    return extension


# --------------------------------------------------------------------------- #
# Relationships                                                               #
# --------------------------------------------------------------------------- #
def _relationships_to_ossie(layer: SemanticLayer) -> list[dict]:
    """Builds one relationship per foreign key, from the side that holds it.

    Foreign keys carry the direction and keep composite keys whole, and they
    include keys no ``relationship()`` attribute mentions. A ``relationship()``
    supplies the description, and is exported itself only when it joins on
    columns no foreign key covers. ``cardinality`` stays unset: a foreign key is
    many-to-one, which is the default, and some consumers refuse other values.
    Many-to-many links travel as the foreign keys of a mapped association table.
    """
    # Keyed on the set of column pairs: a relationship() may list a composite key
    # in another order than its constraint, and that is still the same join.
    edges: dict[tuple[str, str, frozenset], dict[str, Any]] = {}

    def edge(source: str, target: str, pairs: list[tuple[str, str]]) -> dict[str, Any]:
        return edges.setdefault((source, target, frozenset(pairs)), {"pairs": pairs})

    for table in layer.tables.values():
        for foreign_key in table.foreign_keys or []:
            pairs = list(zip(foreign_key.columns, foreign_key.to_columns))
            edge(table.name, foreign_key.to_table, pairs)

    for rel in layer.relationships:
        if rel.relationship_type is RelationshipType.MANY_TO_MANY:
            continue
        source, target = rel.from_table, rel.to_table
        forward = [
            (_column_of(left, source, layer), _column_of(right, target, layer))
            for left, right in _parse_join_condition(rel.join_condition)
        ]
        backward = [(far, near) for near, far in forward]
        if (target, source, frozenset(backward)) in edges:
            edge(target, source, backward).setdefault("inverse", rel.description)
        elif (source, target, frozenset(forward)) in edges or (
            rel.relationship_type is not RelationshipType.ONE_TO_MANY
        ):
            edge(source, target, forward)["description"] = rel.description
        else:
            edge(target, source, backward)["inverse"] = rel.description

    declared = {name: {c.name for c in t.columns} for name, t in layer.tables.items()}
    kept = [
        (source, target, text)
        for (source, target, _), text in edges.items()
        if declared.get(source, set()).issuperset(near for near, _ in text["pairs"])
        and declared.get(target, set()).issuperset(far for _, far in text["pairs"])
    ]
    pair_counts = Counter((source, target) for source, target, _ in kept)

    result = []
    for from_table, to_table, text in kept:
        columns = [near for near, _ in text["pairs"]]
        targets = [far for _, far in text["pairs"]]
        name = f"{from_table}_to_{to_table}"
        if pair_counts[(from_table, to_table)] > 1:
            name = f"{name}_{'_'.join(columns)}"
        entry: dict[str, Any] = {
            "name": name,
            "from": from_table,
            "to": to_table,
            "from_columns": columns,
            "to_columns": targets,
        }
        description = text.get("description") or text.get("inverse")
        if description:
            # Relationships have no description field; ai_context is the home
            # for join semantics prose.
            entry["ai_context"] = {"instructions": description}
        result.append(entry)
    return result


def _parse_join_condition(join_condition: str) -> list[tuple[str, str]]:
    """Parses 'a.b = c.d AND e.f = g.h' into [('a.b', 'c.d'), ('e.f', 'g.h')]."""
    pairs = []
    for clause in join_condition.split(" AND "):
        left, _, right = clause.partition("=")
        pairs.append((left.strip(), right.strip()))
    return pairs


def _column_of(qualified: str, table_name: str, layer: SemanticLayer) -> str:
    """'schema.table.column' -> 'column', where any of the three may hold dots."""
    table = layer.tables.get(table_name)
    schema = f"{table.schema}." if table and table.schema else ""
    return qualified.removeprefix(f"{schema}{table_name}.")
