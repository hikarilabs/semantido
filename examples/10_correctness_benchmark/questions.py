"""The six probe questions and their deterministic rubrics.

Each question targets one signal that the semantic layer carries and a bare
`CREATE TABLE` dump does not: a default filter, a sample-value code, a
sign convention, a fan-out warning, or the glossary distinction between
notional and exposure. A model given only DDL has the column *names* but
none of this meaning, so it reaches for the plausible-wrong column or omits
the filter; a model given the semantic export is told.

Scoring is deterministic regex over the generated SQL, lower-cased:

    requires — every pattern must match
    forbids  — no pattern may match

The rubrics are intentionally lenient on SQL *shape* (any dialect, any
aliasing) and strict only on the one decision the signal governs. That is
what keeps the measurement about meaning rather than syntax.
"""

QUESTIONS = [
    {
        "id": "exposure_vs_notional",
        "signal": "amount ambiguity (glossary: exposure != notional)",
        "question": (
            "What is our total mark-to-market exposure across all trades? "
            "Return the total per valuation currency."
        ),
        # Exposure is the signed MTM in trade_valuations, not the notional.
        "requires": [r"valuation_amount", r"valuation_currency"],
        "forbids": [r"notional_amount"],
    },
    {
        "id": "net_direction",
        "signal": "sign convention (direction codes BYER/SLLR)",
        "question": (
            "What is the net notional position of the reporting counterparty "
            "per asset class — buys minus sells?"
        ),
        # notional_amount is unsigned; the side lives in `direction`, whose
        # literals (BYER/SLLR) only the sample_values reveal.
        "requires": [r"direction", r"case\s+when|when\s+direction", r"'byer'|'sllr'"],
        "forbids": [],
    },
    {
        "id": "fanout_per_counterparty",
        "signal": "bridge fan-out (filter one trade_parties role)",
        "question": "What is the total notional per counterparty LEI?",
        # The counterparty is reached through the trade_parties bridge; summing
        # notional across it fans out unless a single role is pinned.
        "requires": [r"role", r"'reporting'"],
        "forbids": [],
    },
    {
        "id": "emir_default_filter",
        "signal": "default sql_filter (action_type != 'E')",
        "question": "How many trade reports are there per asset class?",
        "requires": [r"action_type\s*(!=|<>)\s*'e'"],
        "forbids": [],
    },
    {
        "id": "mifir_default_filter",
        "signal": "default sql_filter (report_status = 'ACPT')",
        "question": "How many MiFIR transaction reports were executed on each venue?",
        "requires": [r"report_status\s*=\s*'acpt'"],
        "forbids": [],
    },
    {
        "id": "latest_exposure",
        "signal": "temporal grain + amount ambiguity (latest valuation)",
        "question": "What is the current exposure of each trade?",
        # Current exposure = the latest valuation per trade, not the notional.
        "requires": [
            r"valuation_amount",
            r"max\s*\(\s*valuation_date|row_number|rank\s*\(|valuation_date\s*=\s*\(",
        ],
        "forbids": [r"notional_amount"],
    },
]
