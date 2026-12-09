"""Build the semantic layer for the streaming topics, gate it, export it.

The point of the experiment: this is the *same* pipeline as the relational
case in examples/01_getting_started. The models are declarative classes; the
registry is a ConceptRegistry; the sync, the lint gate and the exporters do
not know — and do not care — that __tablename__ is a Kafka topic rather than
a Postgres table. A semantido model turns out to be a schema descriptor that
happens to be executable against a database when you want it to be.

    pip install 'semantido[lint,ossie]'
    python reflect.py          # (re)generate the models from the registry
    python build_semantic.py

Stage 1 syncs the layer from the reflected models and the concept registry.
Stage 2 lints it — errors fail the build, warnings do not. Stage 3 exports
the agent context (JSON, Markdown, Ossie YAML) and the groundings document.
"""

from __future__ import annotations

import sys
from pathlib import Path

from concepts import registry
from generated_models import (
    ClearingEvents,
    Executions,
    Positions,
    TopicBase,
    TradeReports,
)

from semantido.exporters import (
    to_groundings_file,
    to_json_file,
    to_markdown_file,
    to_ossie_yaml,
)
from semantido.lint import lint_layer

OUT = Path(__file__).parent / "exports"


def gate(layer) -> None:
    """Fail the build on lint errors; report warnings without failing."""
    findings = lint_layer(layer)
    errors = [f for f in findings if f.severity.value == "error"]
    warnings = [f for f in findings if f.severity.value == "warning"]

    for f in findings:
        print(f"  {f.code} {f.severity.value:<7} {f.location}: {f.message}")

    if errors:
        print(f"\nlint FAILED - {len(errors)} error(s)")
        sys.exit(1)
    print(f"lint clean - {len(warnings)} warning(s), 0 errors")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    registry.validate()
    layer = TopicBase.sync_semantic_layer(concept_registry=registry)

    layer.application_glossary.update(
        {
            "compacted topic": "a Kafka topic where only the latest record per "
            "key is retained; aggregate latest-per-key, never the history",
            "UTI": "Unique Trade Identifier per ISO 23897, shared bilaterally",
            "net position": "signed lots on the latest etd.positions snapshot; "
            "positive LONG, negative SHORT",
            "_meta.timestamp": "Kafka ingestion time (broker receive); NOT the "
            "business event time",
        }
    )

    gate(layer)

    to_json_file(layer, str(OUT / "etd_streaming.semantic.json"))
    to_markdown_file(layer, str(OUT / "etd_streaming.semantic.md"))
    to_ossie_yaml(
        layer,
        model_name="etd_emir_streaming",
        description=(
            "Synthetic ETD clearing / EMIR streaming schema (Kafka topics) used "
            "in the semantido x Lenses sandbox."
        ),
        instructions=(
            "Topics are either event streams (aggregate freely) or COMPACTED "
            "state topics (latest-per-key only). Direction is a signed quantity "
            "on the position snapshot, never an execution side. Trade-time "
            "questions use the business clock column, never _meta.timestamp."
        ),
        path=str(OUT / "etd_streaming.ossie.yaml"),
    )
    to_groundings_file(layer, str(OUT / "groundings.yaml"))

    concepts = registry.to_dict()["concepts"]
    print(
        f"\ntopics={len(layer.tables)} "
        f"columns={sum(len(t.columns) for t in layer.tables.values())} "
        f"concepts={len(concepts)} "
        f"grains={len({c['grain'] for c in concepts.values() if c.get('grain')})}"
    )


if __name__ == "__main__":
    main()
