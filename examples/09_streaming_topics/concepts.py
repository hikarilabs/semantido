"""Concept registry for the streaming ETD / EMIR schema.

The physical schema (schema_registry/*.avsc) says nothing about meaning. This
registry is where the stream-shape semantics live, and it is the part a human
owns forever — schema evolution can never regenerate it.

Two failure modes become machine-checkable once the concepts are declared:

  * identifier grain — a clearing member code identifies a member/account
    relationship; an LEI identifies a legal entity. They live at different
    grains, so equating them in a join is an SL008 error. The naive
    "join member codes to LEIs" is caught statically, not left to prose.

  * the counterparty homonym — ``counterparty`` means the clearing member on
    ``etd.clearing-events`` and the EMIR-reporting legal entity on
    ``emir.trade-reports``. Two concepts share the label "Counterparty"; a
    ``DISTINCT_FROM`` edge renders the disambiguation section and makes a
    member-to-LEI join an SL009 error too.

Stream shape itself is also a concept: a ``position_snapshot`` is the netted
state of a key (latest-per-key is the only valid aggregate), declared
DISTINCT_FROM an ``execution`` (an immutable fill you may aggregate freely).
"""

from semantido import ConceptRegistry, OntologySource

registry = ConceptRegistry(namespace="etd")
registry.add_source(
    OntologySource(
        name="etd_streaming",
        namespace="urn:hikarilabs:etd-streaming",
        version="1.0.0",
    )
)

# --- stream shape: event vs. state -----------------------------------------

execution = registry.concept(
    "execution",
    "An immutable exchange fill. An event: every record is a new fact, so "
    "aggregating across the whole stream is valid. A fill is not a position — "
    "a BUY fill can reduce a short.",
    synonyms=["fill", "match"],
    grain="execution",
)

position_snapshot = registry.concept(
    "position_snapshot",
    "The netted position state for one (member, account, contract) key at a "
    "point in time, published to a COMPACTED topic. Each record supersedes "
    "the previous one for its key: only latest-per-key is a position; any "
    "aggregate over the full history double-counts.",
    synonyms=["position state", "net position snapshot"],
    grain="position_snapshot",
    distinct_from=execution,
)

# --- identifiers, each at its own grain ------------------------------------

uti = registry.concept(
    "uti",
    "Unique Trade Identifier per ISO 23897. Identifies one derivative "
    "contract, shared bilaterally: both counterparties report the same UTI.",
    synonyms=["UTI", "trade identifier"],
    grain="contract",
)

lei = registry.concept(
    "lei",
    "ISO 17442 Legal Entity Identifier. Identifies a legal entity, not a "
    "clearing relationship and not an account.",
    synonyms=["LEI", "legal entity identifier"],
    grain="legal_entity",
)

# --- the counterparty homonym ----------------------------------------------

clearing_member = registry.concept(
    "clearing_member",
    "The clearing member on a clearing event or position, identified by a "
    "member code. Called 'counterparty' in the clearing system, but it is NOT "
    "the EMIR-reporting counterparty and is not LEI-identified.",
    label="Counterparty",
    synonyms=["counterparty", "clearing member", "member"],
    grain="clearing_member",
)

counterparty_emir = registry.concept(
    "counterparty_emir",
    "EMIR Refit Table 1 Field 4: the reporting counterparty, a legal party to "
    "the derivative contract, identified by LEI. The same legal entity may "
    "also be a clearing member, but the two roles are distinct concepts.",
    label="Counterparty",
    synonyms=["counterparty", "reporting counterparty"],
    grain="legal_entity",
    distinct_from=clearing_member,
)

# --- measures --------------------------------------------------------------

net_position = registry.concept(
    "net_position",
    "Signed net lots held on a position snapshot: positive LONG, negative "
    "SHORT. This — not execution side — is position direction.",
    synonyms=["net quantity", "net position", "position"],
    grain="position_snapshot",
)

__all__ = [
    "clearing_member",
    "counterparty_emir",
    "execution",
    "lei",
    "net_position",
    "position_snapshot",
    "registry",
    "uti",
]
