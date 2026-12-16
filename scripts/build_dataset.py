"""Build the 15-file sample dataset and its ground-truth manifest from dataset_src/.

    python scripts/build_dataset.py [--out sample_submissions]

Inputs (dataset_src/):
  case_prompt.md            shared case prompt + citations (the template)
  originals/*.md            adapted public-domain texts
  llm/sub_06_llm_report.md  LLM-written answer (AI positive)
  sub_08_paraphrase.md      hand-written paraphrase of original D
  sub_11_kb_paraphrase.md   hand-written paraphrase of the CS1 passage
  speech/pitch_02_script.md original spoken pitch

If one of the three hand-written texts is missing, a clearly labelled
placeholder is generated instead (mechanical mutation, not an LLM rewrite)
and the manifest marks it, so results from placeholder data are never
mistaken for the real thing.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import docx
import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "dataset_src"
KB = ROOT / "reference_corpus"
MODELS = ROOT / "server" / "ML_MODELS" / "kokoro"

# which original feeds which submission (A and X1 swapped for pre-2022 texts)
ORIGINAL_FOR = {
    "sub_01": "X3_spare_mandi_sourcing",
    "sub_02": "X2_spare_zero_emission_trucks",
    "sub_03": "B_perishables_supply_chain",
    "sub_04": "C_ev_fleet_technology",
    "sub_07": "D_supply_chain_bottlenecks",
    "sub_09": "E_online_grocery_adoption",
    "sub_10": "F_food_spending_shift",
    "sub_11": "G_food_price_inflation",
}
COPIED_PARAGRAPH = 1  # sub_01's 2nd paragraph is copied into sub_02
READ_ALOUD_PARAGRAPH = 2  # sub_03's 3rd paragraph is read in pitch_01
WIKI_PREFIX = "In January 2022, the city of Amsterdam froze"
CS1_PREFIX = "Between 2008 and 2020, total mail volume decreased"

PLACEHOLDER_PROMPT = """Case: GreenCart is a quick-commerce start-up that delivers groceries within fifteen minutes from small dark stores in three tier-2 cities of central India.

Order volumes have grown steadily, but contribution margins stay negative once discounts and rider costs are included, and investors want a credible path to profitability.

Question: Analyse the unit economics of a single dark store and identify the two cost drivers that matter most. Recommend whether GreenCart should expand to new cities or deepen its presence in existing ones over the next eighteen months. Discuss the main operational and supply-chain risks of your recommendation and explain how you would monitor them.

Instructions: answers should not exceed fifteen hundred words excluding exhibits, and every external source must be cited.

Kumar, R. (2021). Dark stores and urban retail in India. Journal of Retail Studies, 14(2), 33-51.

Mehta, S. and Rao, P. (2022). Unit economics of quick commerce. Retail Insights Report No. 7.

Singh, A. et al. (2023). Last-mile delivery in tier-2 cities. Proceedings of LogiCon, 112-120."""

SYNONYMS = {
    "increase": "rise",
    "increased": "rose",
    "decrease": "decline",
    "decreased": "declined",
    "large": "big",
    "small": "modest",
    "significant": "considerable",
    "important": "key",
    "however": "still",
    "because": "since",
    "many": "numerous",
    "also": "additionally",
    "demand": "consumer appetite",
    "shortage": "scarcity",
    "shortages": "scarcities",
    "companies": "firms",
    "company": "firm",
    "goods": "products",
    "costs": "expenses",
    "problems": "difficulties",
    "problem": "difficulty",
    "began": "started",
    "help": "assist",
    "reported": "said",
    "show": "indicate",
    "shows": "indicates",
    "major": "main",
}


# ---------------------------------------------------------------------------- text
def read_md(path: Path) -> tuple[dict, list[str]]:
    """Front matter and body paragraphs ('## Heading' lines kept as paragraphs)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    meta: dict = {}
    if lines and lines[0].strip() == "---":
        end = lines.index("---", 1)
        for line in lines[1:end]:
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        lines = lines[end + 1 :]
    paras, buf = [], []
    for line in lines + [""]:
        if not line.strip():
            if buf:
                paras.append(" ".join(buf))
                buf = []
        elif line.startswith("#"):
            if buf:
                paras.append(" ".join(buf))
                buf = []
            paras.append(line.strip())
        else:
            buf.append(line.strip())
    return meta, paras


def body(paras: list[str]) -> list[str]:
    return [p for p in paras if not p.startswith("#")]


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9“\"])", text) if s]


def mutate(paras: list[str]) -> list[str]:
    """Placeholder paraphrase: reorder paragraphs and sentences, swap common words."""
    out = []
    for p in reversed(paras):
        sents = sentences(p)
        sents = sents[1:] + sents[:1] if len(sents) > 1 else sents
        swapped = []
        for s in sents:
            words = [SYNONYMS.get(w.lower(), w) if w.isalpha() else w for w in s.split()]
            swapped.append(" ".join(words))
        out.append(" ".join(swapped))
    return out


def kb_paragraph(path: Path, prefix: str) -> str:
    text = path.read_text(encoding="utf-8")
    for para in re.split(r"\n\s*\n|\n", text):
        if prefix in para:
            return para.strip()
    raise SystemExit(f"could not find '{prefix}' in {path}")


def cs1_passage() -> str:
    para = kb_paragraph(KB / "case_sources" / "CS1_crs_postal_parcels_2022.md", CS1_PREFIX)
    sents = sentences(para)
    start = next(i for i, s in enumerate(sents) if s.startswith(CS1_PREFIX))
    return " ".join(sents[start : start + 3])


def human_or_placeholder(name: str, make) -> tuple[list[str], str]:
    path = SRC / name
    if path.exists():
        return body(read_md(path)[1]), "human"
    print(f"  placeholder for {name} (write the real one: see dataset_src/TODO_HUMAN.md)")
    return make(), "placeholder"


def anchors(text: str, n: int = 5) -> dict:
    words = text.split()
    return {"anchor_start": " ".join(words[:n]), "anchor_end": " ".join(words[-n:])}


# ---------------------------------------------------------------------------- writers
def _styles():
    ss = getSampleStyleSheet()
    return ss["BodyText"], ss["Heading2"]


def _flow(paras: list[str], style, heading):
    out = []
    for p in paras:
        if p.startswith("#"):
            out.append(Paragraph(p.lstrip("# "), heading))
        else:
            out.append(Paragraph(p, style))
            out.append(Spacer(1, 6))
    return out


def write_pdf(path: Path, sections: list[list[str]]) -> None:
    style, heading = _styles()
    story = []
    for i, sec in enumerate(sections):
        if i:
            story.append(PageBreak())
        story += _flow(sec, style, heading)
    SimpleDocTemplate(str(path), pagesize=A4).build(story)


def write_formatted_pdf(path: Path, sections: list[list[str]], team: str) -> None:
    """Two columns, running header and footer, page numbers and a table (sub_04)."""
    style, heading = _styles()
    style.fontSize, style.leading = 12, 16
    w, h = A4
    margin, gap = 2 * cm, 0.8 * cm
    col = (w - 2 * margin - gap) / 2
    frames = [
        Frame(margin, margin, col, h - 2 * margin - 1 * cm, id="left"),
        Frame(margin + col + gap, margin, col, h - 2 * margin - 1 * cm, id="right"),
    ]

    def decorate(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(margin, h - 1.3 * cm, f"GreenCart Case Study | {team} | Confidential")
        canvas.drawCentredString(w / 2, 1.1 * cm, f"Page {doc.page}")

    doc = BaseDocTemplate(str(path), pagesize=A4)
    doc.addPageTemplates([PageTemplate(id="two", frames=frames, onPage=decorate)])
    story = []
    for i, sec in enumerate(sections):
        if i:
            story.append(PageBreak())
        story += _flow(sec, style, heading)
    story += [
        PageBreak(),
        Paragraph("Exhibit 1: store-level figures", heading),
        Table(
            [
                ["Metric", "Store A", "Store B"],
                ["Orders per day", "820", "1,140"],
                ["Average basket (INR)", "410", "455"],
                ["Rider cost per order", "38", "31"],
            ]
        ),
    ]
    doc.build(story)


def write_docx(path: Path, sections: list[list[str]], break_every: int = 2) -> None:
    d = docx.Document()
    for i, sec in enumerate(sections):
        if i:
            d.add_page_break()
        n = 0
        for p in sec:
            if p.startswith("#"):
                d.add_heading(p.lstrip("# "), level=2)
                continue
            d.add_paragraph(p)
            n += 1
            if break_every and n % break_every == 0 and p is not sec[-1]:
                d.add_page_break()
    d.save(path)


# ---------------------------------------------------------------------------- audio
def ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def tts_wav(text: str, voice: str, out: Path, noise_snr_db: float | None = None) -> None:
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model, voices = MODELS / "kokoro-v1.0.onnx", MODELS / "voices-v1.0.bin"
    if not model.exists():
        raise SystemExit(
            f"kokoro model missing in {MODELS}; see scripts/build_dataset.py docstring"
        )
    lang = "en-gb" if voice.startswith("b") else "en-us"
    samples, rate = Kokoro(str(model), str(voices)).create(text, voice=voice, speed=1.0, lang=lang)
    if noise_snr_db is not None:
        rng = np.random.default_rng(7)
        power = float(np.mean(samples**2))
        samples = samples + rng.normal(0, np.sqrt(power / 10 ** (noise_snr_db / 10)), samples.shape)
        samples = np.clip(samples, -1, 1).astype(np.float32)
    sf.write(str(out), samples, rate)


def wav_to_mp4(wav: Path, out: Path) -> None:
    subprocess.run(
        [
            ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=0x1f3a5f:s=1280x720:r=10",
            "-i",
            str(wav),
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(out),
        ],
        check=True,
    )


def silent_mp4(out: Path, seconds: int = 15) -> None:
    subprocess.run(
        [
            ffmpeg(),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x1f3a5f:s=1280x720:r=10:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            str(seconds),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(out),
        ],
        check=True,
    )


# ---------------------------------------------------------------------------- build
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "sample_submissions")
    ap.add_argument("--skip-audio", action="store_true")
    args = ap.parse_args()
    out: Path = args.out
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    orig = {k: body(read_md(SRC / "originals" / f"{v}.md")[1]) for k, v in ORIGINAL_FOR.items()}
    prompt_path = SRC / "case_prompt.md"
    if prompt_path.exists():
        template, prompt_author = body(read_md(prompt_path)[1]), "human"
    else:
        print("  placeholder for case_prompt.md")
        template, prompt_author = PLACEHOLDER_PROMPT.split("\n\n"), "placeholder"
    sub08, sub08_author = human_or_placeholder(
        "sub_08_paraphrase.md", lambda: mutate(orig["sub_07"])
    )
    cs1 = cs1_passage()
    sub11_para, sub11_author = human_or_placeholder(
        "sub_11_kb_paraphrase.md", lambda: mutate([cs1])
    )
    wiki = kb_paragraph(KB / "wikipedia" / "Dark_store.txt", WIKI_PREFIX)
    llm = body(read_md(SRC / "llm" / "sub_06_llm_report.md")[1])
    copied = orig["sub_01"][COPIED_PARAGRAPH]
    spoken = orig["sub_03"][READ_ALOUD_PARAGRAPH]
    pitch02 = " ".join(body(read_md(SRC / "speech" / "pitch_02_script.md")[1]))

    g = orig["sub_11"]
    sub11_body = [g[0], wiki, *g[1:3], " ".join(sub11_para), *g[3:]]

    print("writing documents")
    write_pdf(out / "sub_01.pdf", [template, orig["sub_01"]])
    write_pdf(out / "sub_02.pdf", [template, orig["sub_02"][:2], [copied], orig["sub_02"][2:]])
    write_pdf(out / "sub_03.pdf", [template, orig["sub_03"]])
    write_formatted_pdf(out / "sub_04.pdf", [template, orig["sub_04"]], "Team 04")
    (out / "sub_05.pdf").write_bytes(b"")
    write_pdf(out / "sub_06.pdf", [template, llm])
    write_docx(out / "sub_07.docx", [orig["sub_07"]])
    write_docx(out / "sub_08.docx", [sub08])
    write_docx(out / "sub_09.docx", [template, orig["sub_09"]])
    write_docx(out / "sub_10.docx", [template, orig["sub_10"]])
    write_docx(out / "sub_11.docx", [template, sub11_body])
    write_docx(out / "sub_12.docx", [template, orig["sub_01"]], break_every=0)

    if not args.skip_audio:
        print("writing media (text-to-speech)")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            tts_wav(spoken, "af_heart", tmp / "p1.wav")
            wav_to_mp4(tmp / "p1.wav", out / "pitch_01.mp4")
            tts_wav(pitch02, "bm_george", tmp / "p2.wav", noise_snr_db=10)
            wav_to_mp4(tmp / "p2.wav", out / "pitch_02.mp4")
        silent_mp4(out / "pitch_03.mp4")

    manifest = build_manifest(
        template,
        copied,
        spoken,
        wiki,
        cs1,
        sub11_para,
        pitch02,
        {"case_prompt": prompt_author, "sub_08": sub08_author, "sub_11_paraphrase": sub11_author},
    )
    (out / "dataset_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"done: {len(list(out.iterdir()))} files in {out}")


def build_manifest(template, copied, spoken, wiki, cs1, sub11_para, pitch02, authors) -> dict:
    tmpl_members = [
        "sub_01.pdf",
        "sub_02.pdf",
        "sub_03.pdf",
        "sub_04.pdf",
        "sub_06.pdf",
        "sub_09.docx",
        "sub_10.docx",
        "sub_11.docx",
        "sub_12.docx",
    ]
    s5 = {
        "sub_01.pdf": "HIGH",
        "sub_02.pdf": "HIGH",
        "sub_03.pdf": "MEDIUM",
        "sub_04.pdf": "LOW",
        "sub_05.pdf": "UNABLE_TO_ASSESS",
        "sub_06.pdf": "MEDIUM",
        "sub_07.docx": "HIGH",
        "sub_08.docx": "HIGH",
        "sub_09.docx": "LOW",
        "sub_10.docx": "LOW",
        "sub_11.docx": "MEDIUM",
        "sub_12.docx": "HIGH",
        "pitch_01.mp4": "HIGH",
        "pitch_02.mp4": "LOW",
        "pitch_03.mp4": "UNABLE_TO_ASSESS",
    }
    per_run = {
        "S1": {"sub_03.pdf": "MEDIUM", "pitch_01.mp4": "HIGH"},
        "S2": {"sub_07.docx": "HIGH", "sub_08.docx": "HIGH"},
        "S3": {
            "sub_05.pdf": "UNABLE_TO_ASSESS",
            "pitch_03.mp4": "UNABLE_TO_ASSESS",
            "sub_09.docx": "LOW",
        },
        "S4": {
            f: "LOW"
            for f in ["sub_01.pdf", "sub_03.pdf", "sub_04.pdf", "sub_09.docx", "sub_10.docx"]
        },
        "S5": s5,
    }
    author = {
        "sub_06.pdf": "llm:claude-opus-5-5",
        "sub_08.docx": f"human-paraphrase ({authors['sub_08']})",
        "pitch_02.mp4": "human-adapted (tts)",
        "pitch_01.mp4": "human-adapted (tts)",
    }
    files = []
    for name in s5:
        files.append(
            {
                "file": name,
                "format": name.rsplit(".", 1)[1],
                "author": author.get(
                    name, "human-adapted" if name not in ("sub_05.pdf", "pitch_03.mp4") else "none"
                ),
                "ai_generated": name == "sub_06.pdf",
                "contains_template": name in tmpl_members,
                "expected_status": "failed" if name in ("sub_05.pdf", "pitch_03.mp4") else "ok",
                "expected_code": {"sub_05.pdf": "EMPTY_FILE", "pitch_03.mp4": "SILENT_AUDIO"}.get(
                    name
                ),
                "expected_risk": {
                    run: risks[name] for run, risks in per_run.items() if name in risks
                },
            }
        )
    return {
        "version": "1.1",
        "theme": "GreenCart: scaling quick-commerce in tier-2 Indian cities",
        "authorship": authors,
        "placeholders_present": any(v == "placeholder" for v in authors.values()),
        "template_text": "\n\n".join(template),
        "files": files,
        "relations": [
            {
                "id": "R1",
                "type": "exact_copy_partial",
                "query": "sub_02.pdf",
                "source": "sub_01.pdf",
                "query_span": anchors(copied),
                "source_span": anchors(copied),
                "text": copied,
                "words": len(copied.split()),
            },
            {"id": "R2", "type": "exact_copy_full", "query": "sub_12.docx", "source": "sub_01.pdf"},
            {
                "id": "R3",
                "type": "paraphrase",
                "query": "sub_08.docx",
                "source": "sub_07.docx",
                "reordered": True,
            },
            {
                "id": "R4",
                "type": "external_verbatim",
                "query": "sub_11.docx",
                "source": "kb:wikipedia/Dark_store.txt",
                "query_span": anchors(wiki),
                "source_span": anchors(wiki),
                "text": wiki,
                "words": len(wiki.split()),
            },
            {
                "id": "R5",
                "type": "external_paraphrase",
                "query": "sub_11.docx",
                "source": "kb:case_sources/CS1_crs_postal_parcels_2022.md",
                "query_span": anchors(" ".join(sub11_para)),
                "source_span": anchors(cs1),
                "text": " ".join(sub11_para),
            },
            {
                "id": "R6",
                "type": "cross_modal",
                "query": "pitch_01.mp4",
                "source": "sub_03.pdf",
                "source_span": anchors(spoken),
                "script": spoken,
            },
            {"id": "R7", "type": "template", "members": tmpl_members, "expected": "excluded"},
        ],
        "speech_scripts": {"pitch_01.mp4": spoken, "pitch_02.mp4": pitch02},
        "negatives_note": "Unlisted document pairs are expected not to match beyond the template.",
        "scenario_folders": {
            "S1": ["sub_03.pdf", "pitch_01.mp4"],
            "S2": ["sub_07.docx", "sub_08.docx"],
            "S3": ["sub_05.pdf", "pitch_03.mp4", "sub_09.docx"],
            "S4": ["sub_01.pdf", "sub_03.pdf", "sub_04.pdf", "sub_09.docx", "sub_10.docx"],
            "S5": "all",
        },
    }


if __name__ == "__main__":
    main()
