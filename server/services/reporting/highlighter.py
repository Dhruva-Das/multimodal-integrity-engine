"""Word-level diff between two passages, rendered as Markdown.

Identical runs are **bold**; swapped words show as ~~old~~ → new, which makes
synonym paraphrasing visible at a glance.
"""

from __future__ import annotations

from difflib import SequenceMatcher


def highlight_pair(query: str, source: str) -> tuple[str, str]:
    q_tokens, s_tokens = query.split(), source.split()
    sm = SequenceMatcher(
        None, [_key(t) for t in q_tokens], [_key(t) for t in s_tokens], autojunk=False
    )
    q_out, s_out = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        q_seg, s_seg = " ".join(q_tokens[i1:i2]), " ".join(s_tokens[j1:j2])
        if op == "equal":
            q_out.append(f"**{q_seg}**")
            s_out.append(f"**{s_seg}**")
        elif op == "replace":
            q_out.append(q_seg)
            s_out.append(f"~~{s_seg}~~ → {q_seg}" if len(s_seg) < 60 else s_seg)
        elif op == "delete":
            q_out.append(q_seg)
        elif op == "insert":
            s_out.append(s_seg)
    return " ".join(q_out), " ".join(s_out)


def _key(token: str) -> str:
    return "".join(c for c in token.lower() if c.isalnum())
