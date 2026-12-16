"""Per-document Markdown report, laid out so a reviewer can check a claim in seconds:
verdict and scores first, then a table of matches, then one evidence card per
match with both passages, their locations and highlighted overlap."""

from __future__ import annotations

RISK_ICON = {"HIGH": "🔴", "MEDIUM": "🟠", "LOW": "🟢", "UNABLE_TO_ASSESS": "⚪"}
LABEL_ICON = {"VERBATIM": "🟥", "NEAR_VERBATIM": "🟧", "PARAPHRASE": "🟨"}
MAX_CARDS = 10


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _card(n: int, m: dict) -> list[str]:
    icon = LABEL_ICON.get(m["match_type"], "")
    src_loc = m["matched_location"].get("display", "")
    lines = [
        f"### {n}. {icon} {m['match_type']} ← {m['matched_file']} {src_loc}".rstrip(),
        "",
        f"> **This document ({m['query_location'].get('display', '')}):** {m['highlights']['query']}",
        ">",
        f"> **Source ({src_loc}):** {m['highlights']['matched']}",
        "",
        f"{m['reason']} Semantic {m['similarity_score']:.2f} · chunk {m['chunk_similarity']:.2f} · "
        f"containment {m['lexical']['containment_3gram']:.2f} · Jaccard {m['lexical']['jaccard']:.2f}.",
    ]
    if m.get("source_url"):
        lines.append(f"Source link: {m['source_url']}")
    if m.get("also_matches"):
        lines.append(f"Also found in: {', '.join(m['also_matches'])}")
    lines.append("")
    return lines


def build_markdown_report(r: dict) -> str:
    s = r["scores"]
    ai = r.get("ai_assessment") or {}
    ai_txt = (
        f"{s['ai_generated_probability']:.0f}% ({ai.get('band', '').lower()})"
        if s["ai_generated_probability"] is not None
        else f"n/a ({ai.get('band', 'n/a').lower()})"
    )
    out = [
        f"# {r['document_id']}: integrity risk {RISK_ICON.get(r['total_integrity_risk'], '')} "
        f"{r['total_integrity_risk']}",
        "",
        f"Peer {s['peer_similarity_percentage']}% · External {s['external_similarity_percentage']}% · "
        f"AI {ai_txt} · Excluded {r['excluded']['excluded_percentage']}%",
        "",
        f"**Why:** {'; '.join(r['risk_rationale'])}.",
        "",
        r["explanations"],
        "",
    ]
    matches = r["peer_matches"] + r["multimodal_matches"] + r["external_matches"]
    matches.sort(key=lambda m: -m["words"] * m["similarity_score"])
    if matches:
        out += [
            "## Matches",
            "",
            "| # | Type | Source | Here → source | Semantic / lexical | Words |",
            "|---|---|---|---|---|---|",
        ]
        for n, m in enumerate(matches, start=1):
            out.append(
                f"| {n} | {LABEL_ICON.get(m['match_type'], '')} {m['match_type']} | "
                f"{_cell(m['matched_file'])} | {_cell(m['query_location'].get('display', ''))} → "
                f"{_cell(m['matched_location'].get('display', ''))} | {m['similarity_score']:.2f} / "
                f"{m['lexical']['containment_3gram']:.2f} | {m['words']} |"
            )
        out += ["", "## Evidence", ""]
        for n, m in enumerate(matches[:MAX_CARDS], start=1):
            out += _card(n, m)
        if len(matches) > MAX_CARDS:
            out += [
                f"_{len(matches) - MAX_CARDS} smaller matches are listed in the table and JSON._",
                "",
            ]
    else:
        out += ["No matching passages were found.", ""]

    if r["suspect_matches"]:
        out += ["## Possible paraphrases (not counted)", ""]
        for sm in r["suspect_matches"][:5]:
            out.append(
                f'- "{_cell(sm["query_sentence"])}" ~ {sm["source"]} (cosine {sm["cosine"]:.2f})'
            )
        out.append("")

    out += ["## Notes", ""]
    exc = {k: v for k, v in r["excluded"].items() if k != "excluded_percentage"}
    if exc:
        out.append(
            "- Excluded from scoring: " + ", ".join(f"{k} ({v} words)" for k, v in exc.items())
        )
    if ai.get("note"):
        out.append(f"- AI detector: {ai['note']}")
    if ai.get("caveats"):
        out.append(f"- {ai['caveats'][0]}")
    for flag in r["flags"]:
        out.append(f"- Flag: {flag}")
    for issue in r["issues"]:
        out.append(f"- {issue['severity'].title()}: {issue['code']}: {issue['message']}")
    man = r["manifest"]
    out += [
        "",
        f"_Engine {man.get('engine_version')} · config {man.get('config_hash')} · "
        f"embedder {man.get('embedder')}_",
        "",
    ]
    return "\n".join(out)
