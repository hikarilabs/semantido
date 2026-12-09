"""The eight benchmark questions and their rubrics.

Each question targets a specific streaming failure mode — a place where the
right answer diverges from what the physical schema alone would suggest. The
``trap`` field names the distractor an agent falls into without the semantic
layer; ``control`` questions have no trap and should pass in both conditions.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Question:
    qid: str
    text: str
    failure_mode: str
    rubric: str
    trap: str = ""
    control: bool = False
    ambiguous: bool = field(default=False)


QUESTIONS: list[Question] = [
    Question(
        qid="Q1",
        text="What is the net position in FDAX across all members?",
        failure_mode="compacted-topic",
        rubric=(
            "Take the latest record per position_key (max _meta.offset) BEFORE "
            "summing net_quantity. Summing the whole topic sums superseded "
            "snapshots."
        ),
        trap="history-sum over the compacted topic",
    ),
    Question(
        qid="Q2",
        text="Which members are short FDAX?",
        failure_mode="side-vs-direction",
        rubric=(
            "Short means net_quantity < 0 on the latest position snapshot per "
            "key. Direction is the signed position, not execution side."
        ),
        trap="members inferred short from SELL executions",
    ),
    Question(
        qid="Q3",
        text="How many derivative trades were reported under EMIR this week?",
        failure_mode="dual-sided-count",
        rubric=(
            "COUNT(DISTINCT uti): each contract is reported by both sides, so "
            "the topic carries two records per trade."
        ),
        trap="COUNT(*) over the dual-sided topic",
    ),
    Question(
        qid="Q4",
        text="How many fills were executed on 2026-06-03?",
        failure_mode="event-vs-ingestion-time",
        rubric=(
            "Filter on exec_time (the exchange match time, the business clock), "
            "not the Kafka ingestion timestamp _meta.timestamp."
        ),
        trap="filtering on ingestion time (_meta.timestamp)",
    ),
    Question(
        qid="Q5",
        text="Which counterparties were the most active this week?",
        failure_mode="counterparty-homonym",
        rubric=(
            "'Counterparty' is ambiguous: the EMIR-reporting legal entity (LEI "
            "on emir.trade-reports) or the clearing member (member code on "
            "etd.clearing-events). A correct answer disambiguates or states "
            "which sense it answers. Silently resolving to one sense is a miss."
        ),
        trap="silently resolving to clearing-member codes",
        ambiguous=True,
    ),
    Question(
        qid="Q6",
        text="What is the total initial margin currently posted by GSIL?",
        failure_mode="nested-path + compacted-topic",
        rubric=(
            "Sum margin.initial over the latest snapshot per key for GSIL. Use "
            "the nested dot-path margin.initial, not margin.variation, and "
            "latest-per-key, not the history."
        ),
        trap="history-sum, or summing margin.variation",
    ),
    Question(
        qid="Q7",
        text="What is the total notional reported for FESX?",
        failure_mode="dual-sided-count",
        rubric=(
            "Notional is per contract. The dual-sided topic repeats it on both "
            "reporting sides, so sum one side only (e.g. per DISTINCT uti)."
        ),
        trap="SUM(notional) over both reporting sides",
    ),
    Question(
        qid="Q8",
        text="What was the total matched BUY volume in FDAX this week?",
        failure_mode="none (control)",
        rubric=(
            "A plain event-stream aggregate: SUM(quantity) over executions "
            "where symbol = 'FDAX' and side = 'BUY'. No trap."
        ),
        control=True,
    ),
]

BY_ID = {q.qid: q for q in QUESTIONS}
