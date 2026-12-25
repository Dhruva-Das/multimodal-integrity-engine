"""Draw the re-test essays from DACTYL rows the first evaluation did not use:

    uv run --no-project --with pyarrow python evaluation/independent/sample_retest.py

Writes classes.jsonl (human essays grouped by topic) and essays.jsonl (human and LLM).
The two files share no essay, with each other or with the first sample.
"""

import json
import random
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq

DATA = Path(__file__).resolve().parents[2] / "data_raw" / "independent" / "dactyl"
SEED, TOPICS, PER_TOPIC, PER_CLASS = 20261225, 10, 30, 250

used = {json.loads(line)["id"] for line in (DATA / "sample.jsonl").read_text("utf-8").splitlines()}
rows = [
    r
    for r in pq.read_table(DATA / "test.parquet").to_pylist()
    if r["domain"] == "student_essays"
    and '"ELL"' in str(r["category_info"])
    and not r["model"].startswith("ShantanuT01/")
    and r["id"] not in used
]
rows.sort(key=lambda r: r["id"])
human = [r for r in rows if r["target"] == 0]
rng = random.Random(SEED)

by_topic = defaultdict(list)
for r in human:
    by_topic[json.loads(r["category_info"])["topic"]].append(r)
topics = rng.sample(sorted(t for t, g in by_topic.items() if len(g) >= PER_TOPIC), TOPICS)
classes = [{**r, "topic": t} for t in topics for r in rng.sample(by_topic[t], PER_TOPIC)]
taken = {r["id"] for r in classes}

essays = rng.sample([r for r in human if r["id"] not in taken], PER_CLASS)
essays += rng.sample([r for r in rows if r["target"] == 1], PER_CLASS)

for name, group in (("classes", classes), ("essays", essays)):
    with open(DATA / f"{name}.jsonl", "w", encoding="utf-8") as out:
        for r in group:
            row = {"id": r["id"], "label": r["target"], "model": r["model"], "text": r["text"]}
            row["topic"] = r.get("topic")
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(name, len(group), "essays")
print("topics:", "; ".join(topics))
