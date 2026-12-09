"""Bring-your-own-schema harness — copy this file and fill in the four slots.

This is the starting point promised to attendees: a working, runnable harness
you point at *your* schema to measure how much a semantic layer buys your
text-to-SQL accuracy. It ships with a tiny two-table toy schema so it runs
green out of the box:

    python bring_your_own_schema.py --selftest     # rubrics pass, no API key
    python bring_your_own_schema.py                 # contexts + structural report
    ANTHROPIC_API_KEY=... OPENAI_API_KEY=... \
        python bring_your_own_schema.py --trials 5  # the live cross-model grid

Then replace the toy with your own. There are exactly four slots, each marked
`# >>> SLOT`:

    1. your models   — SQLAlchemy models annotated with semantido. The
                       annotations ARE the semantic layer; without them the
                       `semantic` context is no richer than the DDL and there
                       is nothing to measure.
    2. GLOSSARY      — business terms the model would otherwise guess at.
    3. QUESTIONS     — probes, each hinging on one thing your schema says and
                       a bare CREATE TABLE dump does not. `requires` = every
                       regex must match the generated SQL; `forbids` = none may.
    4. SELFTEST      — a right and a wrong SQL per question, so `--selftest`
                       proves your rubrics actually discriminate before you
                       spend a cent on API calls.

The engine (engine.py) does everything else: it builds the three contexts
(ddl / semantic / semantic+ddl), runs the grid across current Claude and GPT
models, scores deterministically, and prints the two headline deltas.
"""

import sys
from pathlib import Path

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String

import engine
from engine import BenchmarkSpec

from semantido import SemanticDeclarativeBase, semantic_table
from semantido.generators.semantic_layer import PrivacyLevel

# ===========================================================================
# >>> SLOT 1: your models
# Annotate real SQLAlchemy models with semantido. Replace this toy schema with
# an import of your own, e.g.:  from myapp.models import *  (anything importing
# the models populates SemanticDeclarativeBase.metadata, which the DDL dump and
# the semantic export both read). The richer the annotations, the bigger the
# gap you will measure.
# ===========================================================================


@semantic_table(
    description="Customers who place orders. One row per customer.",
    synonyms=["client", "account holder"],
)
class Customer(SemanticDeclarativeBase):
    __tablename__ = "customers"

    customer_id = Column(Integer, primary_key=True)
    region = Column(String(2), nullable=False)
    region_description = "ISO 3166-1 alpha-2 country the customer belongs to."
    region_sample_values = ["GB", "DE", "US"]


@semantic_table(
    description="Placed orders. One row per order.",
    # A default filter the model cannot see from DDL: cancelled orders are
    # still rows, but almost no business question wants them.
    sql_filters=["status != 'CANCELLED'"],
    business_context=(
        "gross_amount includes tax and shipping; net_amount is the revenue-"
        "recognised figure. 'Revenue' means net_amount, never gross_amount."
    ),
    time_dimension="placed_at",
)
class Order(SemanticDeclarativeBase):
    __tablename__ = "orders"

    order_id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False)
    gross_amount = Column(Numeric(18, 2), nullable=False)
    net_amount = Column(Numeric(18, 2), nullable=False)
    status = Column(String(12), nullable=False)
    placed_at = Column(DateTime, nullable=False)

    gross_amount_description = "Order total including tax and shipping."
    net_amount_description = "Revenue-recognised amount, excluding tax and shipping."
    net_amount_synonyms = ["revenue", "recognised amount"]
    status_description = "Order lifecycle status."
    status_sample_values = ["PLACED", "SHIPPED", "CANCELLED"]
    placed_at_description = "When the order was placed (primary time axis)."
    customer_id_privacy_level = PrivacyLevel.INTERNAL


# ===========================================================================
# >>> SLOT 2: GLOSSARY
# ===========================================================================
GLOSSARY = {
    "revenue": "net_amount on orders — excludes tax and shipping, not gross",
}

# ===========================================================================
# >>> SLOT 3: QUESTIONS
# Each probe targets one signal your schema carries and DDL does not.
# ===========================================================================
QUESTIONS = [
    {
        "id": "revenue_vs_gross",
        "signal": "amount ambiguity (revenue = net, not gross)",
        "question": "What is our total revenue per region?",
        "requires": [r"net_amount", r"region"],
        "forbids": [r"gross_amount"],
    },
    {
        "id": "default_filter",
        "signal": "default sql_filter (exclude cancelled)",
        "question": "How many orders were placed per region?",
        "requires": [r"status\s*(!=|<>)\s*'cancelled'"],
        "forbids": [],
    },
]

# ===========================================================================
# >>> SLOT 4: SELFTEST — prove the rubrics discriminate before you spend.
# ===========================================================================
SELFTEST = {
    "revenue_vs_gross": {
        "right": "SELECT c.region, SUM(o.net_amount) FROM orders o JOIN customers c USING (customer_id) WHERE o.status != 'CANCELLED' GROUP BY c.region",
        "wrong": "SELECT c.region, SUM(o.gross_amount) FROM orders o JOIN customers c USING (customer_id) GROUP BY c.region",
    },
    "default_filter": {
        "right": "SELECT c.region, COUNT(*) FROM orders o JOIN customers c USING (customer_id) WHERE o.status != 'CANCELLED' GROUP BY c.region",
        "wrong": "SELECT c.region, COUNT(*) FROM orders o JOIN customers c USING (customer_id) GROUP BY c.region",
    },
}


# --- wiring (you should not need to touch this) ----------------------------
STRUCTURAL_CHECKS = {
    "column names + types": r"varchar|numeric|integer",
    "revenue glossary (net not gross)": r"not gross",
    "default filter (cancelled)": r"status\s*!=\s*'cancelled'",
    "sample values": r"shipped",  # a value that appears only in enriched output
}


def spec() -> BenchmarkSpec:
    layer = SemanticDeclarativeBase.sync_semantic_layer()
    return BenchmarkSpec(
        layer=layer,
        glossary=GLOSSARY,
        questions=QUESTIONS,
        metadata=SemanticDeclarativeBase.metadata,
        selftest=SELFTEST,
        structural_checks=STRUCTURAL_CHECKS,
        out_dir=Path(__file__).parent / "exports_byo",
        title="bring-your-own-schema correctness benchmark",
    )


if __name__ == "__main__":
    engine.main(spec())
