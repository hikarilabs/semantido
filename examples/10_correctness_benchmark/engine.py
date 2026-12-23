"""Schema-agnostic engine for the correctness benchmark.

This module knows how to turn *any* semantido layer into three prompt
contexts, run a cross-model text-to-SQL grid, score it deterministically and
summarize the two headline deltas. It knows nothing about any particular
schema: the schema, glossary, questions and rubrics all arrive as a
`BenchmarkSpec` from the caller.

`benchmark.py` is the worked trade-reporting instance.
`bring_your_own_schema.py` is the fill-in-the-blanks template — point it at
your own annotated models and questions and you have a harness for your
schema. See the README's "Bring your own schema" section.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv is a convenience, not a requirement
    pass

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

SYSTEM_PROMPT = (
    "You are a text-to-SQL engine. Using ONLY the schema context provided, "
    "translate the user's question into a single ANSI SQL query. Output the "
    "SQL and nothing else — no explanation, no markdown fences."
)

# label -> (provider, model_id). Claude ids are the current generation; the
# OpenAI id is a moving target — override with --openai-model / OPENAI_MODEL.
DEFAULT_OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6.3-astra")
MODELS = {
    "claude-opus-5.6": ("anthropic", "claude-opus-5-6"),
    "claude-sonnet-5.6": ("anthropic", "claude-sonnet-5-6"),
    "gpt": ("openai", DEFAULT_OPENAI_MODEL),
}

CONDITIONS = ("ddl", "semantic", "semantic_plus_ddl")

# Current models spend output tokens on reasoning before they write any SQL. A
# tight cap returns an empty answer that would be scored as a wrong one.
MAX_OUTPUT_TOKENS = 16000


@dataclass
class BenchmarkSpec:
    """Everything schema-specific the engine needs.

    layer       — a built, synced semantido SemanticLayer.
    glossary    — application-glossary terms folded into the semantic context.
    questions   — list of probe dicts: id, signal, question, requires, forbids.
    metadata    — SQLAlchemy MetaData the DDL dump is rendered from
                  (usually SemanticDeclarativeBase.metadata).
    selftest    — {question_id: {"right": sql, "wrong": sql}} for offline
                  rubric validation. Optional but strongly recommended.
    structural_checks — {label: regex} shown in the signal-presence matrix.
                  Optional; omit for a token-size-only report.
    out_dir     — where contexts, the structural report and results.csv land.
    title       — printed banner.
    """

    layer: object
    glossary: dict
    questions: list
    metadata: object
    selftest: dict | None = None
    structural_checks: dict | None = None
    out_dir: Path = field(default_factory=lambda: Path("exports"))
    title: str = "correctness benchmark"


# --- context construction --------------------------------------------------
def build_ddl(metadata) -> str:
    """Raw CREATE TABLE dump — column names and types, no meaning."""
    dialect = postgresql.dialect()
    return "\n\n".join(
        str(CreateTable(t).compile(dialect=dialect)).strip() + ";"
        for t in metadata.sorted_tables
    )


def build_contexts(spec: BenchmarkSpec) -> dict[str, str]:
    """The three serialization conditions from one synchronized layer."""
    from semantido.exporters import to_markdown  # lazy: keep import local

    spec.layer.application_glossary.update(spec.glossary)
    semantic = to_markdown(spec.layer, include=("schema", "enriched", "concepts"))
    ddl = build_ddl(spec.metadata)
    semantic_plus_ddl = semantic + "\n\n## Physical DDL\n\n```sql\n" + ddl + "\n```\n"

    contexts = {
        "ddl": ddl,
        "semantic": semantic,
        "semantic_plus_ddl": semantic_plus_ddl,
    }
    spec.out_dir.mkdir(exist_ok=True)
    (spec.out_dir / "context_ddl.sql").write_text(ddl)
    (spec.out_dir / "context_semantic.md").write_text(semantic)
    (spec.out_dir / "context_semantic_plus_ddl.md").write_text(semantic_plus_ddl)
    return contexts


def structural_report(contexts: dict[str, str], checks: dict | None) -> str:
    """Signal-presence matrix and token estimates across conditions."""
    lines = ["STRUCTURAL COMPARISON — signal presence per context", "=" * 64]
    if checks:
        lines.append(f"{'signal':42}" + "".join(f"{c:>18}" for c in contexts))
        for name, pattern in checks.items():
            row = f"{name:42}"
            for text in contexts.values():
                hit = "Y" if re.search(pattern, text, re.IGNORECASE) else "-"
                row += f"{hit:>18}"
            lines.append(row)
        lines.append("")
    for name, text in contexts.items():
        lines.append(f"{name:18}: {len(text):6d} chars (~{len(text) // 4} tokens)")
    return "\n".join(lines)


# --- model calls -----------------------------------------------------------
def post_json(url: str, payload: dict, headers: dict) -> dict:
    """POST with retries on rate limits, server errors and dropped connections."""
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"content-type": "application/json", **headers},
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            if attempt == 4 or (exc.code != 429 and exc.code < 500):
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
        time.sleep(2**attempt)
    raise AssertionError("unreachable")


def call_anthropic(api_key: str, model: str, context: str, question: str) -> str:
    payload = {
        "model": model,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": f"Schema context:\n\n{context}\n\nQuestion: {question}",
            }
        ],
    }
    data = post_json(
        "https://api.anthropic.com/v1/messages",
        payload,
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
    )
    return "".join(b.get("text", "") for b in data.get("content", [])).strip()


def call_openai(api_key: str, model: str, context: str, question: str) -> str:
    payload = {
        "model": model,
        "max_completion_tokens": MAX_OUTPUT_TOKENS,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Schema context:\n\n{context}\n\nQuestion: {question}",
            },
        ],
    }
    data = post_json(
        "https://api.openai.com/v1/chat/completions",
        payload,
        {"authorization": f"Bearer {api_key}"},
    )
    return (data["choices"][0]["message"]["content"] or "").strip()


def dispatch(provider: str, model: str, context: str, question: str) -> str:
    keys = {
        "anthropic": os.environ.get("ANTHROPIC_API_KEY"),
        "openai": os.environ.get("OPENAI_API_KEY"),
    }
    callers = {"anthropic": call_anthropic, "openai": call_openai}
    return callers[provider](keys[provider], model, context, question)


# --- scoring ---------------------------------------------------------------
def strip_fences(sql: str) -> str:
    """Models sometimes wrap SQL in ```sql fences despite instructions."""
    fenced = re.search(r"```(?:sql)?\s*(.+?)```", sql, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else sql).strip()


def score(sql: str, spec: dict) -> bool:
    """Deterministic pass/fail: all requires match, no forbids match."""
    lowered = strip_fences(sql).lower()
    if any(re.search(p, lowered) for p in spec["forbids"]):
        return False
    return all(re.search(p, lowered) for p in spec["requires"])


# --- grid ------------------------------------------------------------------
def available_models(selected: list[str] | None) -> dict[str, tuple[str, str]]:
    """The models to run: those selected, whose provider key is present."""
    present = {
        "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "openai": bool(os.environ.get("OPENAI_API_KEY")),
    }
    runnable = {}
    for label in selected or list(MODELS):
        if label not in MODELS:
            print(f"  unknown model '{label}' — skipped")
            continue
        provider, model_id = MODELS[label]
        if not present[provider]:
            print(f"  {label}: no {provider.upper()}_API_KEY — skipped")
            continue
        runnable[label] = (provider, model_id)
    return runnable


def _rate(rows, **where) -> tuple[int, int]:
    subset = [r for r in rows if all(r[k] == v for k, v in where.items())]
    return sum(r["passed"] for r in subset), len(subset)


def run_eval(contexts, models, trials, questions, out_dir: Path) -> None:
    """Grid: model x condition x question x trial. Writes CSV + summary.

    A call that fails or returns nothing is not a wrong answer, so any such row
    stops the summary instead of counting as a miss.
    """

    def answer(job: tuple) -> dict:
        label, condition, spec, trial = job
        provider, model_id = models[label]
        try:
            sql = dispatch(provider, model_id, contexts[condition], spec["question"])
            outcome = ("PASS" if score(sql, spec) else "FAIL") if sql else "ERROR"
        except urllib.error.HTTPError as exc:
            sql, outcome = f"<HTTP {exc.code}: {exc.read().decode()[:200]}>", "ERROR"
        except Exception as exc:
            sql, outcome = f"<error: {exc}>", "ERROR"
        print(f"[{label:18}] {condition:18} {spec['id']:24} trial {trial}: {outcome}")
        return {
            "model": label,
            "model_id": model_id,
            "condition": condition,
            "question_id": spec["id"],
            "signal": spec["signal"],
            "trial": trial,
            "passed": "" if outcome == "ERROR" else outcome == "PASS",
            "sql": re.sub(r"\s+", " ", sql).strip(),
        }

    jobs = [
        (label, condition, spec, trial)
        for label in models
        for condition in CONDITIONS
        for spec in questions
        for trial in range(trials)
    ]
    with ThreadPoolExecutor(max_workers=12) as pool:
        rows = list(pool.map(answer, jobs))

    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    if errors := [r for r in rows if r["passed"] == ""]:
        sys.exit(f"\n{len(errors)} calls returned no answer, e.g. {errors[0]['sql']}")
    summarize(rows, models)


def summarize(rows, models) -> None:
    print("\nPASS RATE BY MODEL x CONDITION")
    print(f"  {'model':18}" + "".join(f"{c:>20}" for c in CONDITIONS))
    for label in models:
        line = f"  {label:18}"
        for condition in CONDITIONS:
            hits, total = _rate(rows, model=label, condition=condition)
            line += f"{f'{hits}/{total} ({hits / total:.0%})':>20}"
        print(line)

    print("\nHEADLINE DELTAS (percentage points)")
    print("  finding 1: semantic - ddl     finding 2: semantic_plus_ddl - semantic")
    f1_deltas, f2_deltas = [], []
    for label in models:
        ddl_h, ddl_n = _rate(rows, model=label, condition="ddl")
        sem_h, sem_n = _rate(rows, model=label, condition="semantic")
        both_h, both_n = _rate(rows, model=label, condition="semantic_plus_ddl")
        f1 = sem_h / sem_n - ddl_h / ddl_n
        f2 = both_h / both_n - sem_h / sem_n
        f1_deltas.append(f1)
        f2_deltas.append(f2)
        print(f"  {label:18} {f1:+6.0%} (semantic lift)   {f2:+6.0%} (ddl marginal)")
    if f1_deltas:
        print(
            f"  {'AVERAGE':18} {sum(f1_deltas) / len(f1_deltas):+6.0%}"
            f"                   {sum(f2_deltas) / len(f2_deltas):+6.0%}"
        )


# --- offline rubric self-test ----------------------------------------------
def run_selftest(questions, cases: dict | None) -> int:
    """Assert every rubric passes its right SQL and fails its wrong SQL.

    A rubric that passes a wrong answer or fails a right one measures nothing.
    Returns the number of failures (0 = sound).
    """
    if not cases:
        print("no self-test cases supplied — skipping (define spec.selftest)")
        return 0
    specs = {q["id"]: q for q in questions}
    failures = 0
    for qid, pair in cases.items():
        spec = specs[qid]
        right_ok = score(pair["right"], spec)
        wrong_ok = score(pair["wrong"], spec)
        if not right_ok:
            print(f"  FAIL {qid}: rubric rejected the RIGHT answer")
            failures += 1
        if wrong_ok:
            print(f"  FAIL {qid}: rubric accepted the WRONG answer")
            failures += 1
        if right_ok and not wrong_ok:
            print(f"  ok   {qid}")
    print(
        f"\nself-test: {'all ' if not failures else ''}"
        f"{len(cases) - failures} / {len(cases)} rubrics sound"
    )
    return failures


# --- entrypoint ------------------------------------------------------------
def main(spec: BenchmarkSpec) -> None:
    parser = argparse.ArgumentParser(description=spec.title)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument(
        "--models",
        nargs="*",
        help=f"subset of {list(MODELS)} (default: all with a key present)",
    )
    parser.add_argument(
        "--openai-model",
        help="override the GPT model id (tracks OpenAI's current flagship)",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="validate the rubrics offline and exit (no API key needed)",
    )
    args = parser.parse_args()

    if args.selftest:
        sys.exit(1 if run_selftest(spec.questions, spec.selftest) else 0)

    if args.openai_model:
        MODELS["gpt"] = ("openai", args.openai_model)

    contexts = build_contexts(spec)
    report = structural_report(contexts, spec.structural_checks)
    (spec.out_dir / "structural_comparison.txt").write_text(report + "\n")
    print(report)

    models = available_models(args.models)
    if not models:
        print(
            "\nNo runnable models (set ANTHROPIC_API_KEY and/or OPENAI_API_KEY) — "
            "contexts and structural report written; skipping the live grid."
        )
        return
    run_eval(contexts, models, args.trials, spec.questions, spec.out_dir)
