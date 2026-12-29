"""Choose the evaluation contracts at random. Run once; the result is kept in split.json.

`tune` contracts may be used to improve prompts and search. `test` contracts give the final
score and must never be used for tuning.
"""

import json
import random

from eval.cuad import SPLIT_FILE, load_contracts

SEED = 2026


def main() -> None:
    if SPLIT_FILE.exists():
        raise SystemExit(f"{SPLIT_FILE} already exists. A new split would mix the two groups.")
    ids = sorted(load_contracts())
    chosen = random.Random(SEED).sample(ids, 30)
    split = {"seed": SEED, "tune": sorted(chosen[:10]), "test": sorted(chosen[10:])}
    SPLIT_FILE.write_text(json.dumps(split, indent=2, ensure_ascii=False) + "\n")
    print(f"Chose 10 tune and 20 test contracts from {len(ids)}.")


if __name__ == "__main__":
    main()
