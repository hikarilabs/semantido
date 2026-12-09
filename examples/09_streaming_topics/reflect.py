"""Reflect Kafka topic schemas into semantido declarative models.

This is the streaming analogue of SQLAlchemy's ``metadata.reflect(engine)``:
instead of interrogating a database for its tables, it interrogates a Schema
Registry for its topics. Here the "registry" is the local ``schema_registry/``
directory of Avro ``.avsc`` files — in production it would be a Confluent /
Apicurio Schema Registry reached over HTTP, and nothing else would change.

Two layers, two owners, two rates of change:

  * Tier 3 — the physical layer (fields, types, nullability, the key schema
    that fixes the primary key, Avro docstrings, nested-record dot-paths).
    Owned by the registry. Regenerated on every schema evolution. Never
    hand-edited.

  * Tier 1 — the semantic overlay (``overlay.yaml``): concepts, sign
    conventions, stream-shape rules, the business time axis. Owned by humans.
    The registry does not know these and never will.

``reflect.py`` merges the two into ``generated_models.py`` deterministically.

    python reflect.py            # regenerate generated_models.py
    python reflect.py --check    # CI gate: fail if the committed file is stale

The ``--check`` gate is the governance control. Evolve a schema upstream and
forget to reconcile the overlay, and the committed models drift from what the
registry now says: the gate fails loudly before anything reaches production.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
REGISTRY_DIR = HERE / "schema_registry"
OVERLAY_PATH = HERE / "overlay.yaml"
GENERATED_PATH = HERE / "generated_models.py"

# Avro primitive -> (SQLAlchemy type expression, import name)
_TYPE_MAP = {
    "string": "String",
    "int": "Integer",
    "long": "BigInteger",
    "float": "Float",
    "double": "Numeric",
    "boolean": "Boolean",
}


def _py(value: Any) -> str:
    """Render a Python literal deterministically (JSON is a valid subset)."""
    return json.dumps(value, ensure_ascii=False)


def _resolve_type(avro_type: Any) -> tuple[str, bool, bool]:
    """Resolve an Avro field type.

    Returns ``(sqla_type, nullable, is_record)``. Unions ``["null", X]`` mark
    the column nullable and resolve to X. A ``timestamp-millis`` logical type
    maps to ``DateTime`` so it can serve as a semantic time dimension.
    """
    nullable = False
    if isinstance(avro_type, list):  # union
        non_null = [t for t in avro_type if t != "null"]
        nullable = len(non_null) != len(avro_type)
        avro_type = non_null[0]

    if isinstance(avro_type, dict):
        if avro_type.get("type") == "record":
            return "record", nullable, True
        logical = avro_type.get("logicalType")
        if logical in ("timestamp-millis", "timestamp-micros"):
            return "DateTime", nullable, False
        return _TYPE_MAP[avro_type["type"]], nullable, False

    return _TYPE_MAP[avro_type], nullable, False


def _flatten(fields: list[dict], prefix: str = "") -> list[dict]:
    """Flatten Avro fields, descending into nested records.

    A nested record field ``margin`` with sub-field ``initial`` becomes a
    single flat field whose ``path`` is the Lenses dot-path ``margin.initial``.
    """
    out: list[dict] = []
    for field in fields:
        sqla, nullable, is_record = _resolve_type(field["type"])
        path = f"{prefix}{field['name']}"
        if is_record:
            record = field["type"]
            if isinstance(record, list):
                record = next(t for t in record if t != "null")
            out.extend(_flatten(record["fields"], prefix=f"{path}."))
        else:
            out.append(
                {
                    "path": path,
                    "attr": path.replace(".", "_"),
                    "sqla": sqla,
                    "nullable": nullable,
                    "doc": field.get("doc", ""),
                }
            )
    return out


def _load_topics() -> dict[str, dict]:
    """Load and pair every ``<topic>-value`` / ``<topic>-key`` schema."""
    topics: dict[str, dict] = {}
    for path in sorted(REGISTRY_DIR.glob("*-value.avsc")):
        topic = path.name[: -len("-value.avsc")]
        value = json.loads(path.read_text())
        key_path = REGISTRY_DIR / f"{topic}-key.avsc"
        key = json.loads(key_path.read_text())
        topics[topic] = {
            "fields": _flatten(value["fields"]),
            "doc": value.get("doc", ""),
            "key_fields": [f["name"] for f in key["fields"]],
        }
    return topics


def _class_name(topic: str, overlay: dict) -> str:
    """Class name from the overlay, else derived from the topic's last segment."""
    declared = overlay.get(topic, {}).get("table", {}).get("class_name")
    if declared:
        return declared
    tail = topic.split(".")[-1]
    return "".join(part.capitalize() for part in tail.replace("-", "_").split("_"))


def _column_types(topics: dict[str, dict]) -> list[str]:
    """The SQLAlchemy Column types actually used, for a tidy import."""
    used = {"Column"}
    for spec in topics.values():
        for field in spec["fields"]:
            used.add(field["sqla"])
    return sorted(used)


def _render(topics: dict[str, dict], overlay: dict) -> str:
    """Render the full generated_models.py source."""
    lines: list[str] = [
        '"""GENERATED by reflect.py — do not edit by hand.',
        "",
        "Physical schema reflected from schema_registry/*.avsc (Tier 3); human",
        "semantics merged from overlay.yaml (Tier 1). Regenerate with",
        "`python reflect.py`; CI gates staleness with `python reflect.py --check`.",
        '"""',
        "",
        "from sqlalchemy import " + ", ".join(_column_types(topics)),
        "from sqlalchemy.orm import DeclarativeBase",
        "",
        "from semantido import semantic_table",
        "from semantido.models.semantic_base import SemanticBase",
        "",
        "",
        "class TopicBase(SemanticBase, DeclarativeBase):",
        '    """Declarative base used only for semantic extraction (never bound).',
        "",
        "    There is no engine, no connection string, no create_all(). __tablename__",
        "    is a Kafka topic name, which SQLAlchemy accepts because it is a string.",
        '    """',
        "",
    ]

    for topic in sorted(topics):
        spec = topics[topic]
        tbl = overlay.get(topic, {}).get("table", {})
        cols = overlay.get(topic, {}).get("columns", {})
        cls = _class_name(topic, overlay)

        deco: list[str] = []
        deco.append(f"    description={_py(tbl.get('description', spec['doc']))},")
        if tbl.get("synonyms"):
            deco.append(f"    synonyms={_py(tbl['synonyms'])},")
        if tbl.get("concept"):
            deco.append(f"    concept={_py(tbl['concept'])},")
        if tbl.get("application_context"):
            deco.append(
                f"    application_context={_py(tbl['application_context'])},"
            )
        if tbl.get("time_dimension"):
            deco.append(f"    time_dimension={_py(tbl['time_dimension'])},")

        lines.append("")
        lines.append("@semantic_table(")
        lines.extend(deco)
        lines.append(")")
        lines.append(f"class {cls}(TopicBase):")
        lines.append(f"    __tablename__ = {_py(topic)}")
        lines.append("")

        for field in spec["fields"]:
            attr, path = field["attr"], field["path"]
            ov = cols.get(path, {})
            is_pk = path in spec["key_fields"]

            args = [field["sqla"]]
            if path != attr:  # dotted: carry the real Lenses path as the DB name
                args.insert(0, _py(path))
            if is_pk:
                args.append("primary_key=True")
            elif not field["nullable"]:
                args.append("nullable=False")
            lines.append(f"    {attr} = Column({', '.join(args)})")

            # description: overlay wins; fall back to the Avro docstring. The
            # real Lenses dot-path is recorded for any flattened nested field.
            desc = ov.get("description") or field["doc"]
            if path != attr:
                desc = f"Lenses path `{path}`. {desc}".strip()
            if desc:
                lines.append(f"    {attr}_description = {_py(desc)}")
            if ov.get("concept"):
                lines.append(f"    {attr}_concept = {_py(ov['concept'])}")
            if ov.get("synonyms"):
                lines.append(f"    {attr}_synonyms = {_py(ov['synonyms'])}")
            if ov.get("sample_values"):
                lines.append(
                    f"    {attr}_sample_values = {_py(ov['sample_values'])}"
                )
            if ov.get("application_rules"):
                lines.append(
                    f"    {attr}_application_rules = {_py(ov['application_rules'])}"
                )
            if ov.get("privacy_level"):
                lines.append(
                    f"    {attr}_privacy_level = {_py(ov['privacy_level'])}"
                )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def generate() -> str:
    """Build the generated_models.py source from the registry and overlay."""
    overlay = yaml.safe_load(OVERLAY_PATH.read_text()) or {}
    topics = _load_topics()
    return _render(topics, overlay)


def main(argv: list[str]) -> int:
    source = generate()
    check = "--check" in argv

    if check:
        current = GENERATED_PATH.read_text() if GENERATED_PATH.exists() else ""
        if current != source:
            print(
                "DRIFT: generated_models.py is stale.\n"
                "A schema evolved upstream without the overlay being reconciled.\n"
                "Run `python reflect.py` and review the diff before shipping."
            )
            return 1
        print("generated_models.py is up to date with the registry + overlay.")
        return 0

    GENERATED_PATH.write_text(source)
    print(f"wrote {GENERATED_PATH.relative_to(HERE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
