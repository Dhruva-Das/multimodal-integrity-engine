"""Batch outputs: summary.json, summary.md and the asymmetric similarity matrix as CSV."""

from __future__ import annotations

import csv
import io

from services.reporting.markdown_report import RISK_ICON


def build_summary(
    reports: list[dict],
    matrix: dict[str, dict[str, float]],
    clusters: list[list[str]],
    template_clusters: list[dict],
    skipped: list[dict],
    run_info: dict,
) -> dict:
    rows = []
    for r in reports:
        rows.append(
            {
                "document_id": r["document_id"],
                "risk": r["total_integrity_risk"],
                "peer_pct": r["scores"]["peer_similarity_percentage"],
                "external_pct": r["scores"]["external_similarity_percentage"],
                "overall_pct": r["overall_match_percentage"],
                "ai_probability": r["scores"]["ai_generated_probability"],
                "ai_band": (r.get("ai_assessment") or {}).get("band"),
                "excluded_pct": r["excluded"]["excluded_percentage"],
                "status": r["status"],
                "flags": r["flags"],
                "issues": [i["code"] for i in r["issues"]],
            }
        )
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["risk"]] = counts.get(row["risk"], 0) + 1
    return {
        "documents": rows,
        "risk_counts": counts,
        "similarity_matrix": matrix,
        "clusters": clusters,
        "shared_passages": template_clusters,
        "skipped_files": skipped,
        "run": run_info,
    }


def matrix_csv(doc_ids: list[str], matrix: dict[str, dict[str, float]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["row_doc (% of its text found in column doc)", *doc_ids])
    for a in doc_ids:
        w.writerow([a, *[("" if a == b else matrix.get(a, {}).get(b, 0.0)) for b in doc_ids]])
    return buf.getvalue()


def summary_markdown(summary: dict) -> str:
    docs = summary["documents"]
    out = ["# Integrity check summary", ""]
    out.append(
        " · ".join(
            f"{RISK_ICON.get(k, '')} {k}: {v}" for k, v in sorted(summary["risk_counts"].items())
        )
    )
    out += [
        "",
        "| Document | Risk | Peer % | External % | Overall % | AI | Excluded % | Notes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for d in sorted(docs, key=lambda d: d["document_id"]):
        ai = (
            f"{d['ai_probability']:.0f}% {d['ai_band'].lower()}"
            if d["ai_probability"] is not None
            else (d["ai_band"] or "n/a").lower()
        )
        notes = ", ".join(d["issues"] + d["flags"])
        out.append(
            f"| {d['document_id']} | {RISK_ICON.get(d['risk'], '')} {d['risk']} | {d['peer_pct']} | "
            f"{d['external_pct']} | {d['overall_pct']} | {ai} | {d['excluded_pct']} | {notes} |"
        )

    ids = sorted(d["document_id"] for d in docs if d["status"] != "failed")
    matrix = summary["similarity_matrix"]
    if ids:
        out += [
            "",
            "## Similarity matrix",
            "",
            "Each cell is the % of the **row** document's assessable text found in the **column** "
            "document (so it is not symmetric).",
            "",
        ]
        out.append("| | " + " | ".join(f"`{i[:14]}`" for i in ids) + " |")
        out.append("|---" * (len(ids) + 1) + "|")
        for a in ids:
            cells = []
            for b in ids:
                v = matrix.get(a, {}).get(b, 0.0)
                cells.append(
                    "–" if a == b else (f"**{v:g}**" if v >= 20 else (f"{v:g}" if v else ""))
                )
            out.append(f"| `{a[:14]}` | " + " | ".join(cells) + " |")

    if summary["clusters"]:
        out += ["", "## Clusters of related documents", ""]
        out += [f"- {', '.join(c)}" for c in summary["clusters"]]
    if summary["shared_passages"]:
        out += ["", "## Shared passages (template / boilerplate decisions)", ""]
        for c in summary["shared_passages"]:
            out.append(
                f"- **{c['label']}** in {c['df']} documents: {c['reason']}. "
                f'Preview: "{c["preview"][:160]}…"'
            )
    failed = [d for d in docs if d["status"] == "failed"]
    if failed:
        out += ["", "## Files that could not be assessed", ""]
        out += [f"- {d['document_id']}: {', '.join(d['issues'])}" for d in failed]
    if summary["skipped_files"]:
        out += ["", "## Skipped (not submissions)", ""]
        out += [f"- {s['file']}: {s['reason']}" for s in summary["skipped_files"]]
    run = summary["run"]
    out += [
        "",
        f"_{run.get('documents')} files · {run.get('elapsed_s')} s · engine "
        f"{run.get('engine_version')} · config {run.get('config_hash')}_",
        "",
    ]
    return "\n".join(out)
