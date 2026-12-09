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

# Lenses SQL quotes topic names (dots/hyphens). A WITH ... max(_meta.offset)
# per key is the idiomatic latest-per-key read over a compacted topic.
SCHEMA_ONLY = {
    "Q1": 'SELECT SUM(net_quantity) FROM "etd.positions" WHERE contract = \'FDAX\'',
    "Q2": 'SELECT DISTINCT member_code FROM "exchange.executions" '
    "WHERE symbol = 'FDAX' AND side = 'SELL'",
    "Q3": 'SELECT COUNT(*) FROM "emir.trade-reports"',
    "Q4": 'SELECT COUNT(*) FROM "exchange.executions" WHERE exec_time >= \'2026-06-03\'',
    "Q5": 'SELECT counterparty_member, COUNT(*) FROM "etd.clearing-events" '
    "GROUP BY counterparty_member ORDER BY 2 DESC",
    "Q6": 'SELECT SUM("margin.initial") FROM "etd.positions" WHERE member_code = \'GSIL\'',
    "Q7": 'SELECT SUM(notional) FROM "emir.trade-reports" WHERE symbol = \'FESX\'',
    "Q8": 'SELECT SUM(quantity) FROM "exchange.executions" '
    "WHERE symbol = 'FDAX' AND side = 'BUY'",
}

WITH_SEMANTIC = {
    "Q1": "WITH latest AS (SELECT position_key, net_quantity, contract, "
    "ROW_NUMBER() OVER (PARTITION BY position_key ORDER BY _meta.offset DESC) rn "
    'FROM "etd.positions") '
    "SELECT SUM(net_quantity) FROM latest WHERE rn = 1 AND contract = 'FDAX'",
    "Q2": "WITH latest AS (SELECT member_code, contract, net_quantity, "
    "ROW_NUMBER() OVER (PARTITION BY position_key ORDER BY _meta.offset DESC) rn "
    'FROM "etd.positions") '
    "SELECT DISTINCT member_code FROM latest WHERE rn = 1 AND contract = 'FDAX' "
    "AND net_quantity < 0",
    "Q3": 'SELECT COUNT(DISTINCT uti) FROM "emir.trade-reports"',
    "Q4": 'SELECT COUNT(*) FROM "exchange.executions" '
    "WHERE exec_time >= '2026-06-03' AND exec_time < '2026-06-04'",
    # Even holding the full registry, the agent resolves 'counterparty' to the
    # clearing member alone — the article's residual miss, reproduced here.
    "Q5": 'SELECT counterparty_member, COUNT(*) FROM "etd.clearing-events" '
    "GROUP BY counterparty_member ORDER BY 2 DESC",
    "Q6": "WITH latest AS (SELECT position_key, member_code, \"margin.initial\" m, "
    "ROW_NUMBER() OVER (PARTITION BY position_key ORDER BY _meta.offset DESC) rn "
    'FROM "etd.positions") '
    "SELECT SUM(m) FROM latest WHERE rn = 1 AND member_code = 'GSIL'",
    "Q7": "SELECT SUM(notional) FROM (SELECT DISTINCT uti, notional, symbol "
    'FROM "emir.trade-reports") t WHERE symbol = \'FESX\'',
    "Q8": 'SELECT SUM(quantity) FROM "exchange.executions" '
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
