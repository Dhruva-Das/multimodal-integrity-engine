"""DOCX text extraction by walking word/document.xml directly.

python-docx misses text boxes and makes page breaks awkward to follow, so we
walk the XML ourselves in document order: paragraphs, tables (cell by cell),
content controls, inserted text, text boxes. Deleted (tracked) text and field
codes are skipped. Headers/footers live in separate parts and are ignored.

Pages: Word only writes w:lastRenderedPageBreak when it saved the file, and
programmatic exports often have no break markers at all. We use rendered or
explicit breaks when present and otherwise estimate ~450 words per page; the
paragraph number and heading path are always reported.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from config.engine_config import DocxConfig
from models.document_models import ExtractionResult, Issue, Location, TextUnit
from models.enums import IssueCode, Modality, PageSource, Severity

STAGE = "extract.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
MAX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_RATIO = 100
_HEADING = re.compile(r"^(heading|title)\s*(\d*)$", re.I)


def q(tag: str) -> str:
    return f"{{{W}}}{tag}"


def _issue(code, severity, message, hint=None) -> Issue:
    return Issue(code, severity, message, STAGE, hint)


@dataclass
class _Para:
    text: str
    kind: str
    page: int
    heading_level: int | None = None
    heading_path: list[str] = field(default_factory=list)


@dataclass
class _Walker:
    include_textboxes: bool = True
    page: int = 1
    saw_rendered: bool = False
    saw_explicit: bool = False
    pending_explicit: bool = False  # an explicit break we already counted
    paras: list[_Para] = field(default_factory=list)
    headings: list[tuple[int, str]] = field(default_factory=list)

    def _break(self, rendered: bool) -> None:
        if rendered:
            self.saw_rendered = True
            if self.pending_explicit:
                # Word writes a rendered break right after an explicit one; count once
                self.pending_explicit = False
                return
        else:
            self.saw_explicit = True
            self.pending_explicit = True
        self.page += 1

    def walk(self, element, kind: str = "body") -> None:
        for child in element:
            tag = child.tag
            if tag == q("p"):
                self.paragraph(child, kind)
            elif tag == q("tbl"):
                for cell in child.iter(q("tc")):
                    for p in cell.findall(q("p")):
                        self.paragraph(p, "table")
            elif tag == q("sdt"):
                content = child.find(q("sdtContent"))
                if content is not None:
                    self.walk(content, kind)
            elif tag == q("sectPr"):
                continue

    def paragraph(self, p, kind: str) -> None:
        ppr = p.find(q("pPr"))
        level = None
        if ppr is not None:
            if ppr.find(q("pageBreakBefore")) is not None:
                self._break(rendered=False)
            style = ppr.find(q("pStyle"))
            if style is not None:
                m = _HEADING.match(style.get(q("val"), ""))
                if m:
                    level = int(m.group(2) or 1) if m.group(1).lower() == "heading" else 0
            if ppr.find(q("numPr")) is not None and kind == "body":
                kind = "list"

        parts: list[str] = []
        textboxes: list = []
        for node in p.iter():
            if _inside(node, f"{{{MC}}}Fallback", p):
                continue
            tag = node.tag
            if tag == q("txbxContent"):
                textboxes.append(node)
            elif _inside(node, q("txbxContent"), p):
                continue
            elif tag == q("t") and not _inside(node, q("del"), p):
                parts.append(node.text or "")
            elif tag == q("tab"):
                parts.append(" ")
            elif tag == q("br"):
                if node.get(q("type")) == "page":
                    self._break(rendered=False)
                else:
                    parts.append(" ")
            elif tag == q("lastRenderedPageBreak"):
                self._break(rendered=True)

        text = " ".join("".join(parts).split())
        if text:
            self.pending_explicit = False
            if level is not None:
                self.headings = [(lv, t) for lv, t in self.headings if lv < level] + [(level, text)]
                kind = "heading"
            self.paras.append(_Para(text, kind, self.page, level, [t for _, t in self.headings]))

        if self.include_textboxes:
            for box in textboxes:
                self.walk(box, "textbox")

        if ppr is not None and ppr.find(q("sectPr")) is not None:
            sect_type = ppr.find(f"{q('sectPr')}/{q('type')}")
            if sect_type is None or sect_type.get(q("val")) in {"nextPage", "oddPage", "evenPage"}:
                self._break(rendered=False)


def _inside(node, tag: str, stop) -> bool:
    parent = node.getparent()
    while parent is not None and parent is not stop:
        if parent.tag == tag:
            return True
        parent = parent.getparent()
    return False


def _parse(zf: zipfile.ZipFile, name: str, issues: list[Issue]):
    parser = etree.XMLParser(recover=True, resolve_entities=False, no_network=True)
    root = etree.fromstring(zf.read(name), parser)
    if len(parser.error_log):
        issues.append(
            _issue(
                IssueCode.CORRUPTED_PARTIAL,
                Severity.WARNING,
                f"{name} was malformed; recovered what could be read",
            )
        )
    return root


def extract_docx(path: str | Path, cfg: DocxConfig) -> ExtractionResult:
    path = Path(path)
    result = ExtractionResult(extractor="lxml-docx-walker")
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        result.issues.append(
            _issue(
                IssueCode.CORRUPTED,
                Severity.ERROR,
                f"DOCX is not a valid zip: {exc}",
                "Re-save the document from Word or Google Docs",
            )
        )
        return result

    with zf:
        infos = zf.infolist()
        total = sum(i.file_size for i in infos)
        packed = sum(i.compress_size for i in infos) or 1
        if total > MAX_UNCOMPRESSED or total / packed > MAX_RATIO:
            result.issues.append(
                _issue(
                    IssueCode.TOO_LARGE,
                    Severity.ERROR,
                    "DOCX expands to an unreasonable size (possible zip bomb)",
                )
            )
            return result
        if "word/document.xml" not in zf.namelist():
            result.issues.append(
                _issue(IssueCode.CORRUPTED, Severity.ERROR, "DOCX has no word/document.xml")
            )
            return result

        try:
            root = _parse(zf, "word/document.xml", result.issues)
        except etree.XMLSyntaxError as exc:
            result.issues.append(
                _issue(IssueCode.CORRUPTED, Severity.ERROR, f"document.xml unreadable: {exc}")
            )
            return result

        walker = _Walker(include_textboxes=cfg.include_textboxes)
        body = root.find(q("body"))
        if body is not None:
            walker.walk(body)

        if cfg.include_footnotes and "word/footnotes.xml" in zf.namelist():
            try:
                notes = _parse(zf, "word/footnotes.xml", result.issues)
                for note in notes.findall(q("footnote")):
                    if note.get(q("type")) in {"separator", "continuationSeparator"}:
                        continue
                    walker.walk(note, "footnote")
            except etree.XMLSyntaxError:
                pass

    if not walker.paras:
        result.issues.append(_issue(IssueCode.LOW_TEXT, Severity.ERROR, "DOCX contains no text"))
        return result

    if walker.saw_rendered:
        source = PageSource.RENDERED
    elif walker.saw_explicit:
        source = PageSource.EXPLICIT
    else:
        source = PageSource.ESTIMATED
        words_so_far = 0
        for para in walker.paras:
            para.page = 1 + words_so_far // cfg.est_words_per_page
            words_so_far += len(para.text.split())

    result.meta["page_source"] = str(source)
    result.meta["n_pages"] = max(p.page for p in walker.paras)
    for idx, para in enumerate(walker.paras, start=1):
        loc = Location(
            Modality.DOCX,
            page_start=para.page,
            page_end=para.page,
            page_source=source,
            paragraph_start=idx,
            paragraph_end=idx,
            heading_path=para.heading_path,
        )
        result.units.append(TextUnit(para.text, loc, para.kind, "\n\n"))
    return result
