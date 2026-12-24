"""Check a running API from the outside: submit a small batch, wait for its reports.

python scripts/api_smoke.py submit            prints the batch id once it is running
python scripts/api_smoke.py wait <batch_id>   waits until the batch is done

CI kills the container between the two calls to show that the queue survives it.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

SAMPLES = Path(__file__).resolve().parents[1] / "sample_submissions"


def poll(client: httpx.Client, batch_id: str, wanted: set[str], timeout: float) -> dict:
    end = time.monotonic() + timeout
    job = {}
    while time.monotonic() < end:
        try:
            response = client.get(f"/v1/batches/{batch_id}")
            response.raise_for_status()
            job = response.json()
            if job["status"] in wanted:
                return job
        except httpx.TransportError:
            pass  # the server is restarting
        time.sleep(0.5)
    sys.exit(f"batch {batch_id} did not reach {sorted(wanted)}, last seen: {job}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://127.0.0.1:8080")
    p.add_argument("--timeout", type=float, default=600)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("submit")
    wait = sub.add_parser("wait")
    wait.add_argument("batch_id")
    wait.add_argument("--attempts", type=int, help="fail unless exactly this many were needed")
    args = p.parse_args()

    with httpx.Client(base_url=args.url, timeout=30) as client:
        if args.action == "submit":
            files = [
                ("files", (name, (SAMPLES / name).read_bytes()))
                for name in ("sub_01.pdf", "sub_07.docx")
            ]
            response = client.post(
                "/v1/batches", files=files, data={"offline": "true", "no_ai": "true"}
            )
            response.raise_for_status()
            batch_id = response.json()["batch_id"]
            poll(client, batch_id, {"running", "done"}, 30)
            print(batch_id)
            return

        job = poll(client, args.batch_id, {"done", "failed"}, args.timeout)
        if job["status"] == "failed":
            sys.exit(f"batch failed: {job['error']}")
        if args.attempts and job["attempts"] != args.attempts:
            sys.exit(f"expected {args.attempts} attempts, got {job['attempts']}")
        client.get(f"/v1/batches/{args.batch_id}/summary").raise_for_status()
        print(f"done after {job['attempts']} attempt(s): {', '.join(job['reports'])}")


if __name__ == "__main__":
    main()
