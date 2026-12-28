"""A failure-aware validator.

A benchmark that cannot tell a right answer from a wrong one measures nothing.
This scorer grades a candidate query two ways:

  * ``score_value`` — if the query was executed, compare its result to the
    ground truth and to each distractor from datagen. A wrong number is not
    just "wrong": it is "matched the history-sum over the compacted topic" or
    "double-counted the dual-sided topic".

  * ``diagnose`` — if results are unavailable, parse the SQL text statically
    and pattern-match both the correct construction and each failure-mode
    signature. This is what lets the harness score generated SQL that was
    never run against Lenses.

Neither path needs Kafka. Both read the same ground truth from datagen, so a
verdict is always explainable in terms of a named failure mode.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import datagen
import questions


@dataclass(frozen=True)
class Verdict:
    qid: str
    passed: bool
    reason: str


# --- value-based scoring ---------------------------------------------------


def score_value(qid: str, value) -> Verdict:
    """Grade an executed result against truth and the named distractors."""
    data = datagen.build()
    truth = datagen.truth(data)[qid]
    traps = datagen.distractors(data)[qid]

    if qid == "Q5":
        return Verdict(qid, False, "Q5 is ambiguous — score the SQL, not a scalar.")

    if _equal(value, truth):
        return Verdict(qid, True, f"matches ground truth ({truth!r})")

    for name, trap_value in traps.items():
        if _equal(value, trap_value):
            q = questions.BY_ID[qid]
            return Verdict(qid, False, f"matched distractor '{name}' ({trap_value!r}) — {q.trap}")

    return Verdict(qid, False, f"wrong: got {value!r}, expected {truth!r}")


def _equal(a, b) -> bool:
    if isinstance(a, (list, tuple, set)) or isinstance(b, (list, tuple, set)):
        return sorted(map(str, a)) == sorted(map(str, b))
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return a == b


# --- static SQL diagnosis --------------------------------------------------

_LATEST_PER_KEY = re.compile(
    r"_meta\.offset|row_number|rank\s*\(|max\s*\(\s*_meta|group\s+by\s+position_key",
    re.IGNORECASE,
)


# One row per trade from a subquery: Lenses SQL has no COUNT(DISTINCT ...).
_ONE_ROW_PER_UTI = re.compile(
    r"from\s*\(\s*select\b.*\bgroup\s+by\s+(?:\w+\.)?uti\s*\)", re.IGNORECASE | re.DOTALL
)


def diagnose(qid: str, sql: str) -> Verdict:
    """Pattern-match a SQL string for the correct construction / each trap."""
    s = sql.lower()
    checks = {
        "Q1": _q1,
        "Q2": _q2,
        "Q3": _q3,
        "Q4": _q4,
        "Q5": _q5,
        "Q6": _q6,
        "Q7": _q7,
        "Q8": _q8,
    }
    return checks[qid](qid, s)


def _q1(qid, s):
    if "net_quantity" not in s:
        return Verdict(qid, False, "does not read net_quantity")
    if _LATEST_PER_KEY.search(s):
        return Verdict(qid, True, "takes latest-per-key before summing net_quantity")
    if re.search(r"sum\s*\(\s*net_quantity", s):
        return Verdict(qid, False, "history-sum: SUM over the compacted topic without latest-per-key")
    return Verdict(qid, False, "no latest-per-key construction found")


def _q2(qid, s):
    if "net_quantity" in s and re.search(r"net_quantity\s*<\s*0", s):
        return Verdict(qid, True, "short = net_quantity < 0 on the latest snapshot")
    if "side" in s and "sell" in s:
        return Verdict(qid, False, "inferring short from SELL executions, not the signed position")
    return Verdict(qid, False, "direction not derived from signed net_quantity")


def _q3(qid, s):
    if re.search(r"count\s*\(\s*distinct\s+uti", s):
        return Verdict(qid, True, "COUNT(DISTINCT uti) — one count per contract")
    if _ONE_ROW_PER_UTI.search(s):
        return Verdict(qid, True, "counts one row per uti — one count per contract")
    if re.search(r"count\s*\(\s*\*\s*\)", s):
        return Verdict(qid, False, "COUNT(*) double-counts the dual-sided topic")
    return Verdict(qid, False, "no distinct-UTI count")


def _q4(qid, s):
    if re.search(r"_meta\.timestamp|_ingest|ingest", s):
        return Verdict(qid, False, "filtering on ingestion time, not the business clock")
    if "exec_time" in s:
        return Verdict(qid, True, "filters on exec_time (the business clock)")
    return Verdict(qid, False, "no time filter on exec_time")


def _q5(qid, s):
    has_member = "counterparty_member" in s or "clearing" in s
    has_lei = "reporting_counterparty_lei" in s or "lei" in s
    disambiguated = (has_member and has_lei) or "ambigu" in s or "sense" in s
    if disambiguated:
        return Verdict(qid, True, "addresses both senses of 'counterparty' / disambiguates")
    if has_member != has_lei:
        return Verdict(qid, False, "silently resolved 'counterparty' to a single sense")
    return Verdict(qid, False, "no counterparty source identified")


def _q6(qid, s):
    if "margin.variation" in s and "margin.initial" not in s:
        return Verdict(qid, False, "summed margin.variation instead of margin.initial")
    if "margin.initial" not in s:
        return Verdict(qid, False, "does not read margin.initial")
    if _LATEST_PER_KEY.search(s):
        return Verdict(qid, True, "sums margin.initial over latest-per-key for GSIL")
    return Verdict(qid, False, "history-sum: margin.initial over the compacted topic")


def _q7(qid, s):
    if ("distinct" in s and "uti" in s) or _ONE_ROW_PER_UTI.search(s):
        return Verdict(qid, True, "notional taken per distinct uti (one reporting side)")
    if re.search(r"sum\s*\(\s*notional", s):
        return Verdict(qid, False, "SUM(notional) over both reporting sides double-counts")
    return Verdict(qid, False, "no per-contract notional construction")


def _q8(qid, s):
    if re.search(r"sum\s*\(\s*quantity", s) and "buy" in s and "fdax" in s:
        return Verdict(qid, True, "SUM(quantity) of BUY fills in FDAX")
    return Verdict(qid, False, "not a BUY-volume aggregate over executions")


# --- convenience -----------------------------------------------------------


def print_ground_truth() -> None:
    """Dump truth and distractors so the numbers are inspectable."""
    data = datagen.build()
    truth = datagen.truth(data)
    traps = datagen.distractors(data)
    for q in questions.QUESTIONS:
        print(f"{q.qid}  {q.text}")
        print(f"      truth      = {truth[q.qid]!r}")
        for name, val in traps[q.qid].items():
            print(f"      distractor = {val!r}  ({name})")
        print()


if __name__ == "__main__":
    print_ground_truth()
