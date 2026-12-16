"""Fetch a public web page and save its raw HTML plus a plain-text paragraph dump.

Used to keep a verbatim copy of every public-domain / CC BY source that the
"original human" sample texts are adapted from, so the adaptation can be
checked later with verify_adaptations.py.

Usage:
    python -I evaluation/scripts/fetch_source_text.py <slug> <url> [<out_dir>]
    python -I evaluation/scripts/fetch_source_text.py <slug> --reparse [<out_dir>]

Writes <out_dir>/<slug>.html and <out_dir>/<slug>.txt (default out_dir:
data_raw/sources). Standard library only.
"""

from __future__ import annotations

import datetime as _dt
import html
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = "integrity-engine-eval/0.1 (educational project)"
BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "td", "th", "blockquote", "dd", "dt"}
SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header", "svg", "form"}


class _Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._buf: list[str] = []
        self._depth_block = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self._flush()
            self._depth_block += 1
        elif tag == "br":
            self._buf.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in BLOCK_TAGS and self._depth_block:
            self._flush()
            self._depth_block -= 1

    def handle_data(self, data):
        if not self._skip and self._depth_block:
            self._buf.append(data)

    def _flush(self):
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        if text:
            self.blocks.append(text)
        self._buf = []


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def _br_fallback(text: str) -> list[str]:
    """For pdftohtml-style pages (text lines separated by <br>, no <p>)."""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<img[^>]*>", " ", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<hr[^>]*>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    paras, cur = [], []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            if cur:
                paras.append(" ".join(cur))
                cur = []
            continue
        if cur and cur[-1].endswith("-") and not cur[-1].endswith(" -"):
            cur[-1] = cur[-1][:-1] + line
        else:
            cur.append(line)
    if cur:
        paras.append(" ".join(cur))
    return [re.sub(r"\s+", " ", p).strip() for p in paras if p.strip()]


def html_to_paragraphs(raw: bytes) -> list[str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    p = _Extractor()
    p.feed(text)
    p._flush()
    blocks = p.blocks
    if sum(len(b.split()) for b in blocks) < 100:
        blocks = _br_fallback(text)
    out, seen = [], set()
    for b in blocks:
        b = html.unescape(b)
        if b not in seen:
            seen.add(b)
            out.append(b)
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    slug, url = argv[1], argv[2]
    out_dir = Path(argv[3]) if len(argv) > 3 else Path("data_raw/sources")
    out_dir.mkdir(parents=True, exist_ok=True)
    if url == "--reparse":  # re-extract from an already saved HTML file
        raw = (out_dir / f"{slug}.html").read_bytes()
        first = (out_dir / f"{slug}.txt").read_text(encoding="utf-8").splitlines()[0]
        url = first.replace("# url: ", "")
    else:
        raw = fetch(url)
        (out_dir / f"{slug}.html").write_bytes(raw)
    paras = html_to_paragraphs(raw)
    header = f"# url: {url}\n# retrieved: {_dt.date.today().isoformat()}\n# ----\n"
    (out_dir / f"{slug}.txt").write_text(header + "\n\n".join(paras) + "\n", encoding="utf-8")
    words = sum(len(x.split()) for x in paras)
    print(f"{slug}: {len(raw)} bytes html, {len(paras)} blocks, {words} words")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
