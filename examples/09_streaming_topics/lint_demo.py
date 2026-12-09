"""The streaming failure modes the linter DOES catch — and the one it doesn't.

Two scenes, both static (no Kafka, no query execution):

  1. The counterparty homonym surfaces at the column level (SL005): the synonym
     'counterparty' is claimed by two columns bound to two different concepts.
     The DISTINCT_FROM edge between those concepts keeps it a warning, not an
     SL006 error, and renders an explicit disambiguation section in the export.

  2. The naive member-code -> LEI join is rejected statically. Because the
     concepts sit at different grains and are asserted DISTINCT_FROM, the same
     join trips both SL008 (grain) and SL009 (denotation). A Kafka topic name
     is not a bare SQL identifier, so it must be quoted — exactly as Lenses SQL
     requires — for the linter to resolve it.

What the linter still does NOT catch: the agent silently resolving an ambiguous
business question ("which counterparties...") to one sense. The registry
describes the ambiguity; it does not say which sense a question means by
default. That gap is the subject of the article, and a candidate for a v0.6
preferred-sense annotation.

Run:  python lint_demo.py
"""

from __future__ import annotations

from concepts import registry
from generated_models import TopicBase

from semantido.generators.semantic_layer import Relationship
from semantido.lint import lint_layer

RULE = "-" * 74


def show(findings, *, only=None) -> None:
    rows = [f for f in findings if only is None or f.code in only]
    if not rows:
        print("  (clean)")
        return
    for f in rows:
        print(f"  {f.code} {f.severity.value:<7} {f.location}")
        print(f"          {f.message}")


def main() -> None:
    layer = TopicBase.sync_semantic_layer(concept_registry=registry)

    print("=" * 74)
    print("STREAMING LINT — the homonym surfaces, the naive join is rejected")
    print("=" * 74)

    print("\n1. SL005 — the counterparty homonym at the column level")
    print(RULE)
    show(lint_layer(layer), only={"SL005", "SL006"})
    print(
        "\n  Two topics, two systems, one surface form. The DISTINCT_FROM edge\n"
        "  between clearing_member and counterparty_emir keeps this a warning\n"
        "  (not an SL006 error) and renders a disambiguation section in the\n"
        "  exported context."
    )

    print("\n2. SL008 + SL009 — the naive member-code -> LEI join")
    print(RULE)
    layer.add_relationship(
        Relationship(
            from_table="etd.clearing-events",
            to_table="emir.trade-reports",
            join_condition=(
                '"etd.clearing-events".counterparty_member = '
                '"emir.trade-reports".reporting_counterparty_lei'
            ),
            relationship_type="many_to_many",
            description="Naive 'counterparty' join across clearing and EMIR.",
        )
    )
    print(
        "\n  A clearing member code is not an LEI: different grains\n"
        "  (clearing_member vs legal_entity) and concepts asserted\n"
        "  DISTINCT_FROM. The equality matches nothing real, and the linter\n"
        "  rejects it before any agent query is generated:\n"
    )
    show(lint_layer(layer), only={"SL008", "SL009"})

    print("\n" + RULE)
    print("Everything above ran with no Kafka connection and no query execution.")
    print(RULE)


if __name__ == "__main__":
    main()
