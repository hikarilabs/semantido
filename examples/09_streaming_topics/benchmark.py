"""Score two conditions with the failure-aware validator.

The candidate SQL below is ILLUSTRATIVE — authored to show how the scorer
grades each failure mode, not a transcript of a live agent run. The article's
headline figures (schema-only 5/8 -> +semantic 7/8, +25pp, replicated across a
manual run and a Lenses-MCP run) came from a real agent over the live stack;
reproducing them needs Kafka + Lenses + an LLM, which this self-contained
example deliberately does not require.

What this file reproduces faithfully is the SHAPE of the result:

  * the semantic layer flips the schema-only traps (compacted-topic history
    sum, dual-sided double count, side-vs-direction, event-vs-ingestion time);
  * and its own residual miss is Q5 — the counterparty homonym — where the
    registry describes the ambiguity but does not resolve which sense a
    business question means by default. That is the article's central finding.

Run:  python benchmark.py
"""

from __future__ import annotations

import scorer
from questions import QUESTIONS

# Every query below runs in Lenses SQL (tested with 6.3), which quotes topic names
# with dots or hyphens. It has no ROW_NUMBER() or COUNT(DISTINCT ...), and SELECT
# DISTINCT runs but returns wrong rows, so these group in a subquery instead.

# Joins each position to the last offset of its key: the latest-per-key read over a
# compacted topic. The key has a position_key field too, hence _value.position_key.
_LATEST_POSITIONS = (
    'FROM "etd.positions" AS p INNER JOIN ('
    "SELECT _value.position_key AS k, MAX(_meta.offset) AS last_offset "
    'FROM "etd.positions" GROUP BY _value.position_key'
    ") AS latest ON p._meta.offset = latest.last_offset "
)

SCHEMA_ONLY = {
    "Q1": "SELECT SUM(net_quantity) AS net FROM \"etd.positions\" WHERE contract = 'FDAX'",
    "Q2": 'SELECT member_code, COUNT(*) AS sells FROM "exchange.executions" '
    "WHERE symbol = 'FDAX' AND side = 'SELL' GROUP BY member_code",
    "Q3": 'SELECT COUNT(*) AS trades FROM "emir.trade-reports"',
    "Q4": 'SELECT COUNT(*) AS fills FROM "exchange.executions" '
    "WHERE exec_time >= '2026-06-03'",
    "Q5": 'SELECT counterparty_member, COUNT(*) AS events FROM "etd.clearing-events" '
    "GROUP BY counterparty_member ORDER BY events DESC",
    "Q6": 'SELECT SUM(margin.initial) AS margin FROM "etd.positions" '
    "WHERE member_code = 'GSIL'",
    "Q7": 'SELECT SUM(notional) AS total FROM "emir.trade-reports" '
    "WHERE symbol = 'FESX'",
    "Q8": 'SELECT SUM(quantity) AS lots FROM "exchange.executions" '
    "WHERE symbol = 'FDAX' AND side = 'BUY'",
}

WITH_SEMANTIC = {
    "Q1": f"SELECT SUM(p.net_quantity) AS net {_LATEST_POSITIONS}"
    "WHERE p.contract = 'FDAX'",
    "Q2": f"SELECT p.member_code {_LATEST_POSITIONS}"
    "WHERE p.contract = 'FDAX' AND p.net_quantity < 0",
    "Q3": "SELECT COUNT(*) AS trades FROM ("
    'SELECT uti, COUNT(*) AS sides FROM "emir.trade-reports" GROUP BY uti)',
    "Q4": 'SELECT COUNT(*) AS fills FROM "exchange.executions" '
    "WHERE exec_time >= '2026-06-03' AND exec_time < '2026-06-04'",
    # Even holding the full registry, the agent resolves 'counterparty' to the
    # clearing member alone — the article's residual miss, reproduced here.
    "Q5": 'SELECT counterparty_member, COUNT(*) AS events FROM "etd.clearing-events" '
    "GROUP BY counterparty_member ORDER BY events DESC",
    "Q6": f"SELECT SUM(p.margin.initial) AS margin {_LATEST_POSITIONS}"
    "WHERE p.member_code = 'GSIL'",
    "Q7": "SELECT SUM(notional) AS total FROM ("
    'SELECT uti, MAX(notional) AS notional FROM "emir.trade-reports" '
    "WHERE symbol = 'FESX' GROUP BY uti)",
    "Q8": 'SELECT SUM(quantity) AS lots FROM "exchange.executions" '
    "WHERE symbol = 'FDAX' AND side = 'BUY'",
}


def run(label: str, candidates: dict[str, str]) -> int:
    print(f"\n{label}")
    print("-" * 74)
    passed = 0
    for q in QUESTIONS:
        v = scorer.diagnose(q.qid, candidates[q.qid])
        mark = "PASS" if v.passed else "MISS"
        passed += v.passed
        print(f"  {q.qid} {mark}  {v.reason}")
    print(f"  => {passed}/{len(QUESTIONS)}")
    return passed


def main() -> None:
    print("=" * 74)
    print("FAILURE-AWARE BENCHMARK (illustrative candidate SQL)")
    print("=" * 74)
    base = run("schema-only", SCHEMA_ONLY)
    sem = run("+ semantic layer", WITH_SEMANTIC)
    n = len(QUESTIONS)
    delta = round((sem - base) / n * 100)
    print("\n" + "-" * 74)
    print(f"content effect: {base}/{n} -> {sem}/{n}  ({delta:+d} pp)")
    print(
        "The residual miss is Q5: the registry describes the counterparty\n"
        "homonym but does not say which sense a business question defaults to.\n"
        "A v0.6 preferred-sense annotation is the candidate fix."
    )


if __name__ == "__main__":
    main()
