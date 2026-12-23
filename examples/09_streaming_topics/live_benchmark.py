"""Put the eight questions to real models and grade the SQL by running it.

Unlike benchmark.py, whose SQL is hand-written, this scores SQL that models
generated. There is still no Kafka: each query runs in an in-memory DuckDB
holding the datagen.py records, and its result is compared with the ground
truth and with the value each failure mode would return. Q5 has no single right
number, so it passes only when the answer names both senses of 'counterparty'.

    pip install 'semantido[lint,ossie]' duckdb
    python live_benchmark.py            # grade the committed answers, no API key

    pip install anthropic openai python-dotenv
    python live_benchmark.py --run      # ask the models again (180 paid calls)

Conditions:

  schema     bare structure: topics, columns, types
  semantic   the exported context, exports/etd_streaming.semantic.md
  structure  Q5 only: that export with the prose counterparty warnings removed
             and the concepts, synonyms, grain and DISTINCT_FROM edges kept

These numbers are not comparable with the article's 5/8 -> 7/8, which came from
an agent over a live Lenses stack. The prompt below also mentions _meta.offset
and allows assumptions in SQL comments, and both probably help the models.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import datagen
import duckdb
import scorer
from concepts import registry
from generated_models import TopicBase
from questions import BY_ID, QUESTIONS

from semantido.exporters import to_markdown_schema

HERE = Path(__file__).parent
ANSWERS = HERE / "results" / "live_answers.jsonl"
MODELS = ("claude-opus-5-6", "gpt-6.3-astra")
TRIALS = {"schema": 5, "semantic": 5, "structure": 10}
TEST_MONDAY = date(2026, 6, 1)

SYSTEM_PROMPT = (
    "You write SQL over Kafka topics exposed as tables. Use only the schema context "
    "provided. Topic names contain dots and hyphens, so double-quote them, e.g. FROM "
    '"some.topic"; double-quote dotted column names too. Every topic also has a struct '
    "column _meta with fields _meta.offset, _meta.partition and _meta.timestamp. The "
    "SQL dialect is DuckDB. Today is Friday 2026-06-05; weeks start on Monday; write "
    "dates as literals, not CURRENT_DATE. Reply with a single SQL query and no "
    "markdown. You may state assumptions in SQL comments."
)

# The prose that tells the two senses of 'counterparty' apart.
COUNTERPARTY_PROSE = (
    (
        " 'Counterparty' here is the EMIR-reporting legal entity, identified by LEI — a "
        "different concept from the clearing member on etd.clearing-events."
    ),
    " — not the clearing member",
    (
        " The 'counterparty' on this topic is the CLEARING MEMBER, not the EMIR-reporting "
        "counterparty. Do not join member codes here to LEIs on emir.trade-reports — they "
        "identify different things at different grains."
    ),
    (
        " The source system labels this 'counterparty'; it is NOT the EMIR-reporting "
        "counterparty and is not LEI-identified."
    ),
    (
        " Called 'counterparty' in the clearing system, but it is NOT the EMIR-reporting "
        "counterparty and is not LEI-identified."
    ),
    (
        " The same legal entity may also be a clearing member, but the two roles are "
        "distinct concepts."
    ),
)


def build_contexts() -> dict[str, str]:
    """The schema context each condition gives the model."""
    layer = TopicBase.sync_semantic_layer(concept_registry=registry)
    semantic = (HERE / "exports" / "etd_streaming.semantic.md").read_text()
    structure = semantic
    for prose in COUNTERPARTY_PROSE:
        if prose not in structure:
            raise ValueError(f"the export no longer contains: {prose!r}")
        structure = structure.replace(prose, "")
    return {
        "schema": to_markdown_schema(layer),
        "semantic": semantic,
        "structure": structure,
    }


# --- grading ---------------------------------------------------------------


def _timestamp(millis: int) -> str:
    return f"TIMESTAMP '{datetime.fromtimestamp(millis / 1000, UTC):%Y-%m-%d %H:%M:%S}'"


def _select(record: dict) -> str:
    """One datagen record as a SELECT, with Kafka metadata under _meta."""
    columns, event_time = [], ""
    for name, value in record.items():
        if name.startswith("_"):
            continue
        if name == "as_of" or name.endswith("_time"):
            literal = event_time = _timestamp(value)
        else:
            literal = f"'{value}'" if isinstance(value, str) else repr(value)
        columns.append(f'{literal} AS "{name}"')
    ingested = _timestamp(record["_ingest"]) if "_ingest" in record else event_time
    columns.append(
        f"{{'offset': {record['_offset']}, 'partition': 0, "
        f"'timestamp': {ingested}}} AS _meta"
    )
    if "margin.initial" in record:  # so that margin.initial works unquoted too
        columns.append(
            f"{{'initial': {record['margin.initial']}, "
            f"'variation': {record['margin.variation']}}} AS margin"
        )
    return "SELECT " + ", ".join(columns)


def connect(data: datagen.Dataset) -> duckdb.DuckDBPyConnection:
    """A fresh in-memory database with no file or network access."""
    connection = duckdb.connect(":memory:", config={"enable_external_access": "false"})
    for topic, records in {
        "exchange.executions": data.executions,
        "etd.clearing-events": data.clearing_events,
        "etd.positions": data.positions,
        "emir.trade-reports": data.trade_reports,
    }.items():
        rows = " UNION ALL ".join(_select(record) for record in records)
        connection.execute(f'CREATE TABLE "{topic}" AS {rows}')
    return connection


def _matches(rows: list[tuple], expected) -> bool:
    """A list must equal one whole column; a number must be in the only row."""
    if isinstance(expected, list):
        return any(
            sorted(map(str, column)) == sorted(expected)
            for column in zip(*rows, strict=True)
        )
    if len(rows) != 1:
        return False
    for cell in rows[0]:
        try:
            if float(cell) == float(expected):
                return True
        except (TypeError, ValueError):
            continue
    return False


def grade(qid: str, sql: str, data: datagen.Dataset) -> scorer.Verdict:
    """Run the SQL and name the failure mode when the result is wrong."""
    if qid == "Q5":
        return scorer.diagnose(qid, sql)
    try:
        rows = connect(data).execute(sql).fetchall()
    except duckdb.Error as exc:
        return scorer.Verdict(qid, False, f"SQL error: {str(exc).splitlines()[0]}")
    if _matches(rows, datagen.truth(data)[qid]):
        return scorer.Verdict(qid, True, "correct")
    for name, value in datagen.distractors(data)[qid].items():
        if isinstance(value, (list, int, float)) and _matches(rows, value):
            return scorer.Verdict(qid, False, f"matched distractor '{name}'")
    return scorer.Verdict(qid, False, "other wrong value")


def to_test_week(sql: str, run_date: str) -> str:
    """Move dates in the week of the run back to the test week.

    Some models ignore the date in the prompt and use the real one. Their SQL is
    otherwise unchanged, so the mistake can be separated from the schema traps.
    """
    asked = date.fromisoformat(run_date)
    monday = asked - timedelta(days=asked.weekday())

    def shift(match: re.Match) -> str:
        try:
            offset = date.fromisoformat(match[0]) - monday
        except ValueError:
            return match[0]
        in_week = timedelta(0) <= offset <= timedelta(days=7)
        return str(TEST_MONDAY + offset) if in_week else match[0]

    return re.sub(r"\d{4}-\d{2}-\d{2}", shift, sql)


def report(answers: list[dict]) -> None:
    """Print scores per model and condition, then every kind of failure."""
    data = datagen.build()
    failures: Counter = Counter()
    for model in dict.fromkeys(a["model"] for a in answers):
        print(f"\n{model}")
        for condition in TRIALS:
            subset = [
                a for a in answers if (a["model"], a["condition"]) == (model, condition)
            ]
            if not subset:
                continue
            passed: Counter = Counter()
            as_generated = 0
            for answer in subset:
                qid = answer["qid"]
                as_generated += grade(qid, answer["sql"], data).passed
                sql = to_test_week(answer["sql"], answer["run_date"])
                verdict = grade(qid, sql, data)
                passed[qid] += verdict.passed
                if not verdict.passed:
                    failures[(model, condition, qid, verdict.reason)] += 1
            asked = Counter(a["qid"] for a in subset)
            majority = sum(passed[q] * 2 > asked[q] for q in asked)
            print(
                f"  {condition:<10}{passed.total()}/{len(subset)} answers, "
                f"{majority}/{len(asked)} questions by majority"
                f"  (dates as generated: {as_generated}/{len(subset)})"
            )
            print("    " + "  ".join(f"{q} {passed[q]}/{asked[q]}" for q in asked))
    print("\nFailures")
    for (model, condition, qid, reason), count in sorted(failures.items()):
        print(f"  {count}x {model} {condition} {qid}: {reason}")


# --- asking the models -----------------------------------------------------


def _clients() -> dict:
    """SDK clients, which read ANTHROPIC_API_KEY and OPENAI_API_KEY."""
    import anthropic
    import openai

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:  # a convenience, not a requirement
        pass
    return {
        "claude": anthropic.Anthropic(max_retries=5),
        "gpt": openai.OpenAI(max_retries=5),
    }


def ask(clients: dict, model: str, context: str, question: str) -> str:
    """One question, one model, one SQL string."""
    prompt = f"Schema context:\n\n{context}\n\nQuestion: {question}"
    if model.startswith("claude"):
        message = clients["claude"].messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in message.content if b.type == "text")
    else:
        completion = clients["gpt"].chat.completions.create(
            model=model,
            max_completion_tokens=16000,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        text = completion.choices[0].message.content or ""
    fenced = re.search(r"```(?:sql)?\s*(.+?)```", text, re.DOTALL | re.IGNORECASE)
    return (fenced[1] if fenced else text).strip()


def run(models: list[str]) -> list[dict]:
    """Ask every question. An API error stops the run instead of scoring as a miss."""
    contexts, clients = build_contexts(), _clients()
    jobs = [
        (model, condition, question.qid, trial)
        for model in models
        for condition, trials in TRIALS.items()
        for question in QUESTIONS
        if condition != "structure" or question.qid == "Q5"
        for trial in range(trials)
    ]

    def answer(job: tuple) -> dict:
        model, condition, qid, trial = job
        return {
            "model": model,
            "condition": condition,
            "qid": qid,
            "trial": trial,
            "run_date": date.today().isoformat(),
            "sql": ask(clients, model, contexts[condition], BY_ID[qid].text),
        }

    with ThreadPoolExecutor(max_workers=10) as pool:
        return list(pool.map(answer, jobs))


def main() -> None:
    parser = argparse.ArgumentParser(description="Score model-generated SQL.")
    parser.add_argument("--run", action="store_true", help="ask the models (paid)")
    parser.add_argument("--models", nargs="+", default=list(MODELS))
    parser.add_argument("--answers", type=Path, default=ANSWERS, help="answers file")
    args = parser.parse_args()

    if args.run:
        answers = run(args.models)
        args.answers.parent.mkdir(exist_ok=True)
        args.answers.write_text(
            "".join(json.dumps(a, ensure_ascii=False) + "\n" for a in answers)
        )
    report([json.loads(line) for line in args.answers.read_text().splitlines()])


if __name__ == "__main__":
    main()
