"""Stands in for run_integrity_check.py in the queue tests, without loading models.

What it does is controlled by files in the input folder: 'exit' holds the exit
code, 'hang' makes it wait on the first attempt.
"""

import argparse
import sys
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--input_dir", type=Path)
parser.add_argument("--output_dir", type=Path)
args, _ = parser.parse_known_args()

args.output_dir.mkdir(parents=True)
(args.output_dir / "partial.json").write_text("{}")
attempt = args.output_dir.parent.name
if (args.input_dir / "hang").exists() and attempt == "attempt_1":
    print("hanging", flush=True)
    time.sleep(20)
if (args.input_dir / "exit").exists():
    print("simulated failure", flush=True)
    sys.exit(int((args.input_dir / "exit").read_text()))
(args.output_dir / "summary.json").write_text(f'{{"attempt": "{attempt}"}}')
