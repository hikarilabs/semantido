"""Correctness benchmark — the worked trade-reporting instance.

Does a semantic layer buy text-to-SQL accuracy? This is the re-runnable,
cross-model, fully public replacement for the private `mushiki_bench` runs
once cited in `docs/concepts/correctness.md`. It reproduces that page's two
findings on the EMIR/MiFIR schema from `../01_getting_started`:

    1. Semantic context improves accuracy over a bare schema dump.
    2. Raw DDL has negative marginal value — appending a CREATE TABLE dump to
       a prompt that already carries semantic context does not help.

The machinery lives in `engine.py` and is schema-agnostic. This file is
nothing but the *spec*: the layer, the glossary, the questions, and the
offline self-test cases. To benchmark your own schema, copy
`bring_your_own_schema.py` and fill in the same four slots — see the README.

Usage
-----
    python benchmark.py --selftest          # validate rubrics offline, no key
    python benchmark.py                      # build contexts + structural report
    ANTHROPIC_API_KEY=... OPENAI_API_KEY=... \
        python benchmark.py --trials 5       # run the live cross-model grid
    python benchmark.py --models gpt --openai-model gpt-5   # one model, pinned id

A provider with no key is skipped, not failed.
"""

import sys
from pathlib import Path

import engine
from engine import BenchmarkSpec
from questions import QUESTIONS

# Models live in example 01 — single source of truth, no duplication.
sys.path.insert(0, str(Path(__file__).parent.parent / "01_getting_started"))
from models.concepts import registry  # noqa: E402
from models.trade_reporting import (  # noqa: E402,F401  (import populates metadata)
    Counterparty,
    Instrument,
    MifirTransaction,
    TradeParty,
    TradeReport,
    TradeValuation,
)

from semantido import SemanticDeclarativeBase  # noqa: E402

GLOSSARY = {
    "UTI": "Unique Trade Identifier per ISO 23897",
    "notional": "unsigned contract size - not exposure",
    "exposure": "signed mark-to-market valuation (trade_valuations)",
    "NFC+": "non-financial counterparty above the clearing threshold",
}

# Shown in the signal-presence matrix: each is a signal the semantic export
# carries and a bare CREATE TABLE dump does not.
STRUCTURAL_CHECKS = {
    "column names + types": r"varchar|numeric|integer",
    "amount glossary (notional vs exposure)": r"not exposure",
    "sign convention (BYER/SLLR)": r"byer",
    "fan-out warning (filter one role)": r"fan-?out|single role",
    "default filter action_type": r"action_type\s*!=\s*'e'",
    "default filter report_status": r"report_status\s*=\s*'acpt'",
    "sample values (REPORTING role)": r"reporting",
    "latest-valuation rule": r"latest valuation",
    "concept definitions / grains": r"grain|concept",
}

# Hand-written right/wrong SQL per question so `--selftest` can validate the
# rubrics with no API key. A rubric that passes a wrong answer measures
# nothing (cf. example 09's scorer).
SELFTEST = {
    "exposure_vs_notional": {
        "right": "SELECT valuation_currency, SUM(valuation_amount) FROM trade_valuations GROUP BY valuation_currency",
        "wrong": "SELECT notional_currency, SUM(notional_amount) FROM trade_reports GROUP BY notional_currency",
    },
    "net_direction": {
        "right": "SELECT asset_class, SUM(CASE WHEN direction = 'BYER' THEN notional_amount ELSE -notional_amount END) FROM trade_reports JOIN instruments USING (instrument_id) GROUP BY asset_class",
        "wrong": "SELECT asset_class, SUM(notional_amount) FROM trade_reports JOIN instruments USING (instrument_id) GROUP BY asset_class",
    },
    "fanout_per_counterparty": {
        "right": "SELECT c.lei, SUM(t.notional_amount) FROM trade_reports t JOIN trade_parties tp ON tp.trade_id = t.trade_id JOIN counterparties c ON c.counterparty_id = tp.counterparty_id WHERE tp.role = 'REPORTING' GROUP BY c.lei",
        "wrong": "SELECT c.lei, SUM(t.notional_amount) FROM trade_reports t JOIN trade_parties tp ON tp.trade_id = t.trade_id JOIN counterparties c ON c.counterparty_id = tp.counterparty_id GROUP BY c.lei",
    },
    "emir_default_filter": {
        "right": "SELECT asset_class, COUNT(*) FROM trade_reports t JOIN instruments i USING (instrument_id) WHERE action_type != 'E' GROUP BY asset_class",
        "wrong": "SELECT asset_class, COUNT(*) FROM trade_reports t JOIN instruments i USING (instrument_id) GROUP BY asset_class",
    },
    "mifir_default_filter": {
        "right": "SELECT venue_mic, COUNT(*) FROM mifir_transactions WHERE report_status = 'ACPT' GROUP BY venue_mic",
        "wrong": "SELECT venue_mic, COUNT(*) FROM mifir_transactions GROUP BY venue_mic",
    },
    "latest_exposure": {
        "right": "SELECT trade_id, valuation_amount FROM trade_valuations v WHERE valuation_date = (SELECT MAX(valuation_date) FROM trade_valuations WHERE trade_id = v.trade_id)",
        "wrong": "SELECT trade_id, notional_amount FROM trade_reports",
    },
}


def spec() -> BenchmarkSpec:
    layer = SemanticDeclarativeBase.sync_semantic_layer(concept_registry=registry)
    return BenchmarkSpec(
        layer=layer,
        glossary=GLOSSARY,
        questions=QUESTIONS,
        metadata=SemanticDeclarativeBase.metadata,
        selftest=SELFTEST,
        structural_checks=STRUCTURAL_CHECKS,
        out_dir=Path(__file__).parent / "exports",
        title="EMIR/MiFIR correctness benchmark",
    )


if __name__ == "__main__":
    engine.main(spec())
