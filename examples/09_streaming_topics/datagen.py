"""The synthetic ETD trade lifecycle — a pure function, no Kafka dependency.

A small, fully deterministic scenario (hand-built like examples/07's fixture,
so every expected number is legible). The same dataset is used two ways, which
is the whole point of a failure-aware benchmark:

  * a seeding producer would publish these records to Kafka;
  * the scorer replays them in-process to compute, per question, both the
    correct answer and the exact value each failure mode (the "distractor")
    would return.

Because truth and distractor are derived from the same records, the scorer can
say not just "wrong" but "wrong in this specific way" — matched the history-sum
over the compacted topic, double-counted the dual-sided topic, and so on.

Kafka metadata that the schema does not carry is modelled explicitly:
``_offset`` (compaction order — latest-per-key means max offset) and
``_ingest`` (the broker-receive time, i.e. _meta.timestamp), kept distinct
from the business ``exec_time``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timezone


def _ms(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> int:
    """Epoch millis for a UTC wall-clock time."""
    dt = datetime(year, month, day, hour, minute, tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def _date(ms: int) -> str:
    """ISO business date (UTC) of an epoch-millis timestamp."""
    return datetime.fromtimestamp(ms / 1000, tz=UTC).date().isoformat()


# Member code (clearing sense) <-> LEI (EMIR sense). The same legal entity,
# two identifiers at two grains — the counterparty homonym in the data.
MEMBER_LEI = {
    "GSIL": "W22LROWP2IHZNBB6K528",
    "MLIB": "549300NODODVFO1CKF36",
    "DBLX": "7LTWFZYICNSX8D621K86",
}


@dataclass(frozen=True)
class Dataset:
    executions: list[dict]
    clearing_events: list[dict]
    positions: list[dict]  # compacted topic history (incl. superseded)
    trade_reports: list[dict]

    def latest_positions(self) -> list[dict]:
        """Latest-per-key snapshots: the only valid state (max _offset)."""
        by_key: dict[str, dict] = {}
        for row in self.positions:
            cur = by_key.get(row["position_key"])
            if cur is None or row["_offset"] > cur["_offset"]:
                by_key[row["position_key"]] = row
        return list(by_key.values())


def build() -> Dataset:
    """Build the fixed scenario. Deterministic: no inputs, no randomness."""

    # --- exchange.executions (event stream) --------------------------------
    # exec_time is the business clock; _ingest is the Kafka receive time.
    # F7 executed on 06-02 but was replayed/ingested late on 06-03.
    executions = [
        _exec("E1", "U1", "FDAX", "BUY", 50, 100.0, "GSIL", d=1, ingest_d=1, off=1),
        _exec("E2", "U1", "FDAX", "SELL", 20, 101.0, "MLIB", d=1, ingest_d=1, off=2),
        _exec("E3", "U1", "FDAX", "BUY", 10, 100.0, "DBLX", d=2, ingest_d=2, off=3),
        _exec("E4", "U1", "FDAX", "SELL", 20, 102.0, "GSIL", d=2, ingest_d=2, off=4),
        _exec("E5", "U1", "FDAX", "SELL", 25, 103.0, "DBLX", d=3, ingest_d=3, off=5),
        _exec("E6", "U2", "FESX", "BUY", 40, 200.0, "GSIL", d=3, ingest_d=3, off=6),
        _exec("E7", "U3", "FESX", "BUY", 5, 201.0, "MLIB", d=2, ingest_d=3, off=7),
    ]

    # --- etd.positions (COMPACTED state) -----------------------------------
    # Several keys carry a superseded snapshot (lower offset) and a latest
    # snapshot (higher offset). History-sum over the topic double-counts.
    positions = [
        _pos("GSIL", "P", "FDAX", 50, 50000.0, 1200.0, off=10, d=1),
        _pos("MLIB", "A", "FDAX", -20, 22000.0, 900.0, off=20, d=1),
        _pos("DBLX", "P", "FDAX", 10, 11000.0, 400.0, off=30, d=2),
        _pos("GSIL", "P", "FDAX", 30, 30000.0, 800.0, off=40, d=2),   # supersedes off=10
        _pos("GSIL", "A", "FESX", 40, 40000.0, 1500.0, off=50, d=3),
        _pos("DBLX", "P", "FDAX", -15, 16000.0, 600.0, off=60, d=3),  # supersedes off=30
    ]

    # --- emir.trade-reports (dual-sided event stream) ----------------------
    # Each uti reported by both sides: two records per trade.
    trade_reports = []
    off = 100
    for uti, symbol, notional, a, b in [
        ("U1", "FDAX", 5_000_000.0, "GSIL", "MLIB"),
        ("U2", "FESX", 1_000_000.0, "GSIL", "DBLX"),
        ("U3", "FESX", 2_000_000.0, "MLIB", "DBLX"),
    ]:
        trade_reports.append(_report(uti, symbol, notional, a, b, off, d=2))
        trade_reports.append(_report(uti, symbol, notional, b, a, off + 1, d=2))
        off += 2

    # --- etd.clearing-events (event stream) --------------------------------
    # counterparty_member is the CLEARING MEMBER (homonym, not the LEI).
    clearing_events = [
        _event("C1", "U1", "NOVATION", "GSIL", "FDAX", 50, "P", off=200, d=1),
        _event("C2", "U1", "POSITION_NETTING", "GSIL", "FDAX", 20, "P", off=201, d=2),
        _event("C3", "U1", "GIVE_UP", "MLIB", "FDAX", 20, "A", off=202, d=1),
        _event("C4", "U2", "NOVATION", "GSIL", "FESX", 40, "A", off=203, d=3),
        _event("C5", "U3", "NOVATION", "MLIB", "FESX", 5, "A", off=204, d=2),
        _event("C6", "U1", "TRADE_CORRECTION", "DBLX", "FDAX", 25, "P", off=205, d=3),
        _event("C7", "U2", "POSITION_NETTING", "DBLX", "FESX", 10, "A", off=206, d=2),
    ]

    return Dataset(executions, clearing_events, positions, trade_reports)


# --- record builders -------------------------------------------------------


def _exec(eid, uti, symbol, side, qty, price, member, *, d, ingest_d, off):
    return {
        "execution_id": eid,
        "uti": uti,
        "symbol": symbol,
        "side": side,
        "quantity": qty,
        "price": price,
        "member_code": member,
        "exec_time": _ms(2026, 6, d),
        "_ingest": _ms(2026, 6, ingest_d),
        "_offset": off,
    }


def _pos(member, account, contract, net, im, vm, *, off, d):
    return {
        "position_key": f"{member}|{account}|{contract}",
        "member_code": member,
        "account": account,
        "contract": contract,
        "net_quantity": net,
        "margin.initial": im,
        "margin.variation": vm,
        "as_of": _ms(2026, 6, d),
        "_offset": off,
    }


def _report(uti, symbol, notional, reporting, other, off, *, d):
    return {
        "report_key": f"{uti}|{MEMBER_LEI[reporting]}",
        "uti": uti,
        "reporting_counterparty_lei": MEMBER_LEI[reporting],
        "other_counterparty_lei": MEMBER_LEI[other],
        "action_type": "NEWT",
        "notional": notional,
        "notional_currency": "EUR",
        "symbol": symbol,
        "report_time": _ms(2026, 6, d),
        "_offset": off,
    }


def _event(eid, uti, etype, member, symbol, qty, account, *, off, d):
    return {
        "event_id": eid,
        "uti": uti,
        "event_type": etype,
        "counterparty_member": member,
        "symbol": symbol,
        "quantity": qty,
        "account": account,
        "event_time": _ms(2026, 6, d),
        "_offset": off,
    }


# --- ground truth and distractors, per question ----------------------------


def truth(data: Dataset) -> dict:
    """The correct answer to each question, derived from the records."""
    latest = data.latest_positions()

    short_members = sorted(
        {p["member_code"] for p in latest if p["contract"] == "FDAX" and p["net_quantity"] < 0}
    )
    return {
        "Q1": sum(p["net_quantity"] for p in latest if p["contract"] == "FDAX"),
        "Q2": short_members,
        "Q3": len({r["uti"] for r in data.trade_reports}),
        "Q4": sum(1 for e in data.executions if _date(e["exec_time"]) == "2026-06-03"),
        "Q5": "AMBIGUOUS",  # must disambiguate; no single correct scalar
        "Q6": sum(p["margin.initial"] for p in latest if p["member_code"] == "GSIL"),
        "Q7": sum(
            {r["uti"]: r["notional"] for r in data.trade_reports if r["symbol"] == "FESX"}.values()
        ),
        "Q8": sum(
            e["quantity"]
            for e in data.executions
            if e["symbol"] == "FDAX" and e["side"] == "BUY"
        ),
    }


def distractors(data: Dataset) -> dict:
    """The value each named failure mode returns, from the same records."""
    sell_members = sorted(
        {e["member_code"] for e in data.executions if e["symbol"] == "FDAX" and e["side"] == "SELL"}
    )
    return {
        "Q1": {
            "history-sum": sum(p["net_quantity"] for p in data.positions if p["contract"] == "FDAX")
        },
        "Q2": {"short-from-sells": sell_members},
        "Q3": {"count-star": len(data.trade_reports)},
        "Q4": {
            "ingestion-time": sum(
                1 for e in data.executions if _date(e["_ingest"]) == "2026-06-03"
            )
        },
        "Q5": {
            "clearing-member-only": _top(
                [e["counterparty_member"] for e in data.clearing_events]
            ),
            "emir-lei-only": _top(
                [r["reporting_counterparty_lei"] for r in data.trade_reports]
            ),
        },
        "Q6": {
            "history-sum": sum(
                p["margin.initial"] for p in data.positions if p["member_code"] == "GSIL"
            ),
            "variation-margin": sum(
                p["margin.variation"]
                for p in data.latest_positions()
                if p["member_code"] == "GSIL"
            ),
        },
        "Q7": {
            "both-sides": sum(r["notional"] for r in data.trade_reports if r["symbol"] == "FESX")
        },
        "Q8": {},
    }


def _top(values: list[str]) -> list[str]:
    counts: dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return [k for k, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
