"""Read the CUAD contracts and their labels."""

import ast
import csv
import re
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data" / "CUAD_v1"
SPLIT_FILE = Path(__file__).parent / "split.json"

COLUMNS = {
    "parties": "Parties",
    "agreement_date": "Agreement Date",
    "effective_date": "Effective Date",
    "governing_law": "Governing Law",
    "liability_cap": "Cap On Liability",
}


@dataclass(frozen=True)
class Label:
    """What the lawyers wrote for one field of one contract."""

    clauses: list[str]  # text copied from the contract; empty when there is no such clause
    answer: str  # their short answer, such as "3/5/20" or "New York"


@dataclass(frozen=True)
class Contract:
    id: str
    pdf: Path
    labels: dict[str, Label]


def load_contracts() -> dict[str, Contract]:
    """Return every contract whose PDF can be matched to its labels, by ID."""
    if not DATA_DIR.exists():
        raise SystemExit(f"CUAD is missing. Follow the README to unpack it into {DATA_DIR}")
    pdfs = {_key(p.name): p for p in DATA_DIR.rglob("*") if p.suffix.lower() == ".pdf"}
    with open(DATA_DIR / "master_clauses.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    contracts = {}
    for row in rows:
        pdf = pdfs.get(_key(row["Filename"]))
        if pdf:
            labels = {
                field: Label(ast.literal_eval(row[column]), row[f"{column}-Answer"].strip())
                for field, column in COLUMNS.items()
            }
            contracts[pdf.stem] = Contract(pdf.stem, pdf, labels)
    return contracts


def _key(filename: str) -> str:
    """Some names differ only in case or punctuation between the CSV and the PDF files."""
    return re.sub(r"[^a-z0-9]", "", filename.lower())
