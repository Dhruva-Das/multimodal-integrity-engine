"""Draw the DACTYL sample into a JSONL file. Needs pyarrow, which the engine does not:

    uv run --no-project --with pyarrow python evaluation/independent/sample_dactyl.py

Only rows tagged ELL are used. Those human essays come from ELLIPSE; the untagged ones
come from IvyPanda, which is in the training data of the detector being tested.
"""

import json
import random
from pathlib import Path

import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parents[2] / "data_raw" / "independent" / "dactyl"
SEED, PER_CLASS = 20261224, 250

rows = [
    r
    for r in pq.read_table(DATA / "test.parquet").to_pylist()
    if r["domain"] == "student_essays"
    and '"ELL"' in str(r["category_info"])
    and not r["model"].startswith("ShantanuT01/")  # small fine-tuned models, a separate task
]
rng = random.Random(SEED)
with open(DATA / "sample.jsonl", "w", encoding="utf-8") as out:
    for target in (0, 1):
        pool = sorted((r for r in rows if r["target"] == target), key=lambda r: r["id"])
        print("human" if target == 0 else "ai", "pool:", len(pool))
        for r in rng.sample(pool, PER_CLASS):
            row = {"id": r["id"], "label": target, "model": r["model"], "text": r["text"]}
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
