"""Measure accuracy on labelled contracts.

    python -m eval.run_eval               the final score, on the 20 test contracts
    python -m eval.run_eval --split tune  the 10 contracts used to improve prompts

Prints a table and saves every answer to eval/results/, including the wrong ones.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from app.logs import configure_logging
from app.models import FieldStatus
from app.services.extractor import PROMPT_VERSION, extract_field
from app.services.fields import FIELDS
from app.services.llm import LLM, get_llm
from app.services.pdf_parser import parse_pdf
from eval.cuad import SPLIT_FILE, Contract, load_contracts
from eval.scoring import OUTAGES, is_correct

RESULTS_DIR = Path(__file__).parent / "results"
ROUNDS = 4  # how often to repeat a field when the AI service is too busy to answer


def evaluate(contract: Contract, llm: LLM) -> list[dict]:
    """Run the same steps as the API on one contract, and score each field."""
    _, chunks = parse_pdf(contract.pdf.read_bytes())
    rows = []
    for field in FIELDS:
        label = contract.labels[field.name]
        for _ in range(ROUNDS):
            result = extract_field(field, chunks, llm)
            if result.reason != "llm_error":
                break
        rows.append(
            {
                "contract": contract.id,
                **asdict(result),
                "correct": is_correct(result, label),
                "label": label.answer,
                "label_clauses": label.clauses,
            }
        )
    return rows


def summarize(rows: list[dict]) -> str:
    """Return the report as a Markdown table with counts and percentages."""
    lines = [
        "| Field | Accuracy | Verified accuracy | Review rate | Missed clauses |",
        "|---|---|---|---|---|",
    ]
    groups = [(field.name, [r for r in rows if r["field"] == field.name]) for field in FIELDS]
    for name, group in [*groups, ("**all fields**", rows)]:
        verified = [r for r in group if r["status"] == FieldStatus.VERIFIED]
        has_clause = [r for r in group if r["label_clauses"]]
        cells = [
            _share([r["correct"] for r in group]),
            _share([r["correct"] for r in verified]),
            _share([r["status"] == FieldStatus.NEEDS_REVIEW for r in group]),
            _share([r["status"] == FieldStatus.NOT_FOUND for r in has_clause]),
        ]
        lines.append(f"| {name} | {' | '.join(cells)} |")
    return "\n".join(lines)


def _share(hits: list[bool]) -> str:
    return f"{sum(hits)}/{len(hits)} ({sum(hits) / len(hits):.0%})" if hits else "0/0"


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure accuracy on labelled contracts.")
    parser.add_argument("--split", choices=["test", "tune"], default="test")
    split = parser.parse_args().split

    configure_logging()  # shows why an LLM call failed
    llm = get_llm()
    if llm is None:
        raise SystemExit("No API key is set for the chosen AI service. See .env.example.")
    contracts = load_contracts()
    ids = json.loads(SPLIT_FILE.read_text())[split]
    with ThreadPoolExecutor(max_workers=4) as pool:
        per_contract = pool.map(lambda contract_id: evaluate(contracts[contract_id], llm), ids)
        rows = [row for contract_rows in per_contract for row in contract_rows]

    summary = summarize(rows)
    failures = sum(row["reason"] in OUTAGES for row in rows)
    print(f"{len(ids)} {split} contracts, model {llm.model}, prompt {PROMPT_VERSION}\n")
    print(summary)
    if failures:
        raise SystemExit(
            f"\n{failures} of {len(rows)} answers failed, so this score is not valid and was not "
            "saved. The log lines above show the error. Fix it and run again."
        )

    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{split}_{llm.model}_{PROMPT_VERSION}.json"
    report = {
        "split": split,
        "model": llm.model,
        "prompt_version": PROMPT_VERSION,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "contracts": ids,
        "summary": summary.splitlines(),
        "rows": rows,
    }
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nEvery answer is in {path}")


if __name__ == "__main__":
    main()
