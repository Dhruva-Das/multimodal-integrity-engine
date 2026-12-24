# Multimodal Submission Integrity & Plagiarism Detection Engine

## Architecture & Design Document (v1.1)

- **Date:** 2026-12-16
- **Status:** original design. README.md and EVALUATION.md describe what was built.
- **Constraints:** 100% local and open source, CPU-first (free Colab T4 optional), FastAPI as the service layer, Python CLI as the graded entry point.
- **Source brief:** `ww.pdf`, "AI/ML Engineer: Multimodal Submission Integrity & Plagiarism Detection Engine".

How this was produced:

1. Six parallel research tracks checked primary sources (model cards, PyPI, papers, official docs) as of Dec 2026: extraction, ASR, embeddings, plagiarism alignment, AI-text detection, 10k scaling.
2. The research was synthesised into v1.0.
3. An independent adversarial review checked v1.0 against the brief only, with none of our rationale. It found 5 critical and 10 major issues.
4. This is v1.1, which fixes them (see the changelog).

Numbers marked **(est.)** are derived from benchmarks or arithmetic and are re-measured during the build.

---

## Changelog v1.0 → v1.1 (from the adversarial review)

| ID | Problem found in v1.0 | Fix in v1.1 | § |
|---|---|---|---|
| C1 | Auto-template masking ran on *merged passages*, so real copying could be masked: 3 identical files, or a ring copying the paragraph right after the header, ended up as "template" | Template detection now runs at **sentence level before alignment**. Blocks are split by member set. Extra guards: block < 85% of each doc with ≥ 40 unmasked words left, dominance (df ≥ 0.8 × the most-shared block), df ≥ max(4, ⌈0.15·N⌉) | §10 |
| C2 | The stop-shingle rule (≥ 50% of docs) wiped out lexical evidence in 2–5-file folders | The stop list is removed from matching (template masking now does that job). Containment never uses a stop list | §9 |
| C3 | The risk table was symmetric and self-contradictory (victims marked HIGH; template-only docs got 3 different verdicts) | One decision table with explicit precedence. Sources are expected MEDIUM ("your text appears in X"). Flags never change risk | §13 |
| C4 | The recursive walk would ingest `dataset_manifest.json` as a submission; report names could collide | Extension **allowlist** plus content sniffing; `*.json`/`*.md`/hidden files are skipped and listed. Reports are named `<file incl. ext>.json` | §6.1, §14 |
| C5 | Not buildable in 72 h: no early end-to-end slice, about 40 dependencies, undefined MVP AI score | **Vertical slice by H24**, about 20 core dependencies, an explicit MVP/stretch split, and a defined MVP AI score | §17, §23 |
| M1 | The S2 dataset reorders sentences, but merging required monotonic order, so the paraphrase fell apart into uncounted pieces | Coverage is credited **per query sentence (non-monotonic)**. Monotonic merging is used only to group display passages | §9 |
| M2 | Global top-k over overlapping windows saturates (template copies fill the slots) | **FAISS `range_search` (exact, all pairs ≥ τ)** instead of top-k | §9 |
| M3 | Stage-order circularity: masks needed matches, and `kb_hit` needed the external stage | New order: sentences → masks → windows → peer → external. TEMPLATE is decided before any KB check | §4 |
| M4 | The prompt-likeness gate pushed every template doc to MEDIUM in realistic batches | Gate removed. Short institutional boilerplate is a separate rule. "Verify" notes never raise risk | §10 |
| M5 | DOCX made with python-docx has no rendered breaks, so every DOCX page was null | The dataset inserts explicit page breaks, and an **estimated page** (`page_source: "estimated"`) is the fallback | §6.3 |
| M6 | The OR-silence gate would skip low-volume real speech | SILENT only if peak < −55 dBFS. Audio is **peak-normalised before VAD**, and VAD decides | §6.4 |
| M7 | A short AI doc could never move the verdict; the schema deviated | ELEVATED with ≥ 300 tokens → MEDIUM. LLM docs in the dataset are ≥ 600 tokens. AI is evaluated separately. Deviations are documented | §12, §13 |
| M8 | Coverage counted unaligned gap sentences; the matrix's timing relative to resolution was unclear; SAME_SUBMITTER removed text from D | Only aligned sentences are credited. The matrix is computed before resolution. SAME_SUBMITTER is removed from the numerator only. One token definition | §13 |
| M9 | Setup was not single-command; "reproducible" output contained a timestamp | `pip install -r requirements.txt` → run (models auto-download, optional prefetch script). Volatile fields live only in `run_manifest.json` | §15 |
| M10 | Offline KB alone gives 0% on graders' web-sourced text | Stated openly. Web-search chain (Wikipedia API → Tavily if a key is set), cached, with offline fallback; on by default (D5) | §11, §0 |
| final check | 40% size cap broke short docs; boilerplate skewed dominance; trailing citations unmasked; sentence vectors missing; dataset verdicts not walked through the risk table | Cap replaced by < 85% + ≥ 40 unmasked words; boilerplate excluded from dominance; citation-shaped lines masked anywhere; sentences embedded + chunk index kept; per-run expected verdict table | §8, §10, §18 |
| your decisions | Finer locations + highlighted copies | PDF matches give page + paragraph + line range; DOCX gives page + paragraph + heading (no lines, by design); optional `--annotate` writes highlighted PDF/DOCX copies (stretch) | §5, §6.2, §14, §23 |
| your decisions | MP3/WAV support; web search beyond Wikipedia | Audio-only `.mp3`/`.wav` follow the same probe ladder; provider chain local KB → Wikipedia → Tavily (key via `.env`) → mock, with everything cached | §6.1, §11, §0 |
| minor | Furniture test unreachable, < 15-word transcripts, forced-English ASR, quote-wrapping evasion, missing full-copy and template-free control, Python version drift, missing thresholds and enums, no Levenshtein metric | All addressed (sub_04 ≥ 3 pp; whole-doc window; language-detecting ASR; QUOTE_HEAVY flag; sub_12 full cross-format copy; one version policy; Appendix A completed; rapidfuzz Levenshtein added) | various |

---

## 0. Decisions that need your input

The design picks a default for each item. Change any of them before the build starts.

| # | Question | Default chosen | Why it matters |
|---|---|---|---|
| D1 | **Python version.** The brief says 3.9+, but current pdfminer.six, pypdf, PyAV 16 and Docling need ≥ 3.10, and 3.9 went EOL in Oct 2025. | **Support 3.10–3.13, develop and test on 3.12.** Recorded under "Assumptions" in the README. | 3.12 is the only version every dependency (including optional ones) supports. |
| D2 | **Who writes the "original human" sample texts?** If an LLM writes them, the AI detector correctly flags them and the ground truth is corrupted. | **Adapt public-domain human text** (e.g. US federal agency reports, CC BY World Bank texts) for originals A–G; **you hand-write** the 150-word case prompt and the sub_08 paraphrase. | This is the biggest threat to the validity of the evaluation (§18.3). It is also the biggest time sink, and adapting reduces it. |
| D3 | **FastAPI scope.** | **Core library + graded CLI + a thin FastAPI app (~150 lines)** over the same core, with a local job runner. The production queue design is described, not built (§21). | You keep a service layer without the BackgroundTasks anti-pattern or extra infrastructure. |
| D4 | **AI detector budget.** | **MVP:** ModernBERT classifier only (0.6 GB). **Stretch:** Fast-DetectGPT on Qwen2.5-0.5B (+1 GB) with a logistic combiner. | CPU latency, download size, and the 72-hour limit. |
| D5 | **Web search for "external" similarity.** | **Decided: `online: auto`.** Fallback chain: local KB → Wikipedia API → **Tavily web search (only if `TAVILY_API_KEY` is set in `.env`)** → offline mock. `--offline` forces the local KB only. Everything fetched is cached, and the cache for the sample run is committed, so graders reproduce it offline. | Phrases from submissions go to Wikipedia/Tavily. That is fine for synthetic data; in production use self-hosted SearXNG or a local Wikipedia dump instead. The key is never committed (`.env` is gitignored; `.env.example` documents it). |
| D6 | **PyMuPDF (AGPL).** | **Not used.** pdfminer.six + pypdfium2 (MIT/BSD/Apache). | Licence hygiene. pdfminer also handles two-column reading order. |

---

## 1. What "SOTA" means for this brief

Here "state of the art" means **the highest score on the stated rubric that you can still defend line by line in the follow-up interview.** It does not mean the largest model stack. The rubric rewards three things:

- correctness and edge cases (45%);
- honest evaluation (20%);
- explainability (15%).

Model size is not on the list. The brief's FAQ also says: *"We prioritize candidates who understand the underlying mechanics (chunking, embeddings, dot-products/cosine distance, thresholding) rather than those who blindly chain high-level wrappers."*

The design is therefore **classic plagiarism-detection science (PAN text alignment, containment, document frequency) + small modern models**. Every non-trivial piece (cosine, containment, coverage, template rules) is hand-written and unit-tested.

| Rubric criterion (weight) | What wins it | Where |
|---|---|---|
| Correctness & core functionality (25%) | Clean 3-format extraction; cosine = dot product of L2-normalised vectors (tested); exact self-exclusion by `doc_id`; coverage % with no double-counting | §6, §8, §9, §13 |
| Scenarios & multimodal edge cases (20%) | Distinct statuses for no-audio, silent, no-speech and corrupt; sentence-level template isolation that survives small *and* mixed batches; cross-modal matches with timestamps | §6.4, §10, §9, §20 |
| Own evaluation (20%) | Per-scenario folder runs + full batch; pair, sentence and document metrics; threshold sweeps; ablations; honest failure analysis; calibration data kept separate from test data | §19 |
| Explainability (15%) | Evidence cards: exact passages, diff highlights, page / paragraph / `HH:MM:SS`, label, one-line reason, verifiable in < 30 s | §14 |
| Scaling (10%) | Sizing by arithmetic; "the index is not the bottleneck: ingest, AI detection and ASR are"; Flat vs HNSW justified with numbers | §21 |
| Code quality & docs (10%) | Typed modular package, per-file fault isolation, ~20 core dependencies, single-command setup, scenario tests | §16, §22 |

---

## 2. Design principles

1. **One core, many shells.** All logic lives in the `integrity_engine` package. The CLI, the FastAPI app, tests and the evaluation harness are thin callers.
2. **Retrieve with embeddings, prove with sentence-level evidence.** Every counted match is a set of aligned query sentences, each with a concrete counterpart, labelled by both semantic and lexical features.
3. **Match small, report big.** Matching uses 1–3-sentence windows (15–60 words). Reports show 200–256-token chunks for context.
4. **Percentages are coverage, never cosine.** A score is the fraction of a document's assessable words that are aligned to a source.
5. **Decide boilerplate first, at sentence level, then match the rest.** Templates are masked before alignment, so they can never absorb real copying.
6. **Exclude transparently, never delete.** Masked text is labelled, counted in "Excluded %", and previewed.
7. **Weak signals never convict alone.** The AI score can raise MEDIUM, never HIGH. It abstains on short text.
8. **Fault isolation per file, page and stage. Reproducible output** (pinned models, config hash, input SHA-256s; report bodies have no timestamps).

---

## 3. Key architecture decisions (ADR summary)

| ID | Decision | Chosen | Rejected | Rationale |
|---|---|---|---|---|
| A1 | PDF text | **pdfminer.six** per page (`LAParams(boxes_flow=0.5)`) + **pypdfium2** for triage and fallback | PyMuPDF (AGPL, heavy since 2.x), pdfplumber (no reading order), Docling/Marker (GB-scale torch; Marker weights OpenRAIL-M) | pdfminer is the only pure-Python lib passing the py-pdf two-column test. pdfium scores 97% quality at 0.3 s/doc and tolerates broken files |
| A2 | DOCX text | **python-docx + custom lxml body walker** (tables, text boxes, `w:ins`/`w:sdt`, page breaks) | mammoth, docx2txt, pandoc, docx2python | python-docx alone misses text boxes and footnotes; the walker keeps document order and break signals |
| A3 | ASR | **faster-whisper 1.2.1, `small` multilingual, int8 CPU**, language auto-detected, Silero VAD, word timestamps. Audio is decoded by **our own PyAV code into a NumPy array** | openai-whisper (torch + ffmpeg CLI), WhisperX (pyannote), Vosk (2022, no punctuation) | RTF ≈ 0.13 on CPU int8. VAD cut hallucinations to 0.2% (Bag-of-Hallucinations). The NumPy path avoids the faster-whisper 1.2.1 × PyAV ≥ 19 breakage and needs no system ffmpeg |
| A4 | Embeddings | **all-MiniLM-L6-v2** (switch: `all-mpnet-base-v2`) | bge/gte/e5 (cosine compressed into 0.6–1.0), Qwen3-Emb-0.6B (25× larger), jina v3/v5 (non-commercial), EmbeddingGemma (gated) | Trained on paraphrase/duplicate pairs, wide score spread, no prefixes. **256-word-piece cap, trained at 128**, which is why matching units are short |
| A5 | Granularity | **Sentences** (evidence & coverage) + **1–3-sentence windows** (retrieval) + **200–256-token chunks** (report context, KB) | Chunk-only cosine | Chunk-only cosine fails twice: a 40-word transcript is diluted inside a long chunk, and a shared header contaminates a chunk of original text. PAN 2025 systems all aligned at sentence level |
| A6 | Alignment | **Exact FAISS range search → per-sentence best counterpart (order-free) → label → monotonic grouping for display → one best source per sentence** | Max/mean cosine per pair; strictly monotonic seed-extend (breaks on reordered paraphrase) | Keeps PAN's seed-and-verify logic but is robust to sentence reordering |
| A7 | Lexical layer | Word 3/5-gram **containment**, Jaccard, **normalised Levenshtein** (rapidfuzz); char 5-grams for ASR text | MinHash/LSH at prototype scale | Containment is asymmetric (a short passage inside a long one) and exact. Levenshtein matches the brief's wording |
| A8 | Index | **FAISS `IndexFlatIP`** (exact cosine) with `range_search`, behind a `VectorIndex` interface (NumPy fallback) | HNSW/IVF at prototype scale | Exact is cheap here (§21). Range search returns *all* pairs above threshold, with no top-k saturation |
| A9 | Template/boilerplate | **Sentence-level, pre-alignment:** explicit `--template` + automatic blocks split by member set, with df, position, size and dominance guards + short-boilerplate rule + quotes/bibliography masks | df-only cutoffs (MOSS `-m`); merged-passage clustering (v1.0) | Separates template from ring in small and mixed batches, and can never mask whole-document or subset copying (§10) |
| A10 | External | **Local reference KB** (Wikipedia subset CC BY-SA + case sources) in a **FAISS Flat index, same alignment as peers**, plus a cached **web-search provider chain** (Wikipedia API → Tavily if a key is set → mock) | Live scraping without a cache; Google CSE (closed to new customers, shuts down Jan 2027); Bing API (retired); BM25/RRF (moved to the production tier) | Works offline and is deterministic via the cache; covers web-sourced copying when online |
| A11 | AI likelihood | **MVP:** `tabularisai/ai-text-detection` (ModernBERT, MIT). **Stretch:** + Fast-DetectGPT (Qwen2.5-0.5B) + logistic combiner. Abstains < 200 tokens | roberta-base-openai-detector (GPT-2 era); Binoculars-Falcon-7B (28 GB) | Strongest small open classifier on RAID; honest about out-of-distribution limits |
| A12 | Risk | **Rule table with explicit precedence**; flags never change risk | Weighted black-box score | Every verdict lists the rules that fired |
| A13 | Concurrency | **pebble process pool** with hard per-file timeouts for parsing and ASR; models loaded once per worker; batched embedding in the main process | Threads; FastAPI BackgroundTasks | Windows spawn; PDFium is not thread-safe; hung C parsers must be killable |
| A14 | Service | **FastAPI + local JobBackend** (in-process registry + `ProcessPoolExecutor(1)`, results on disk). Production: **Celery + RabbitMQ** behind the same interface | BackgroundTasks; Celery + Redis (1 h visibility-timeout redelivery) | Matches FastAPI's own guidance for heavy computation |

---

## 4. System overview: two tiers, one core

```
  run_integrity_check.py (graded) ─┐
  FastAPI (local job API) ─────────┼─► integrity_engine core ◄── evaluation harness / pytest
                                   │   interfaces: Extractor · ASR · Encoder · VectorIndex ·
                                   │   KBProvider · AIDetector · JobBackend · ArtifactStore
  Prototype tier (this repo): local FS + .cache · FAISS Flat in-process · process pool · reports/
  Production tier (§21):      S3-API store · FAISS GPU sweep + Qdrant · Celery/RabbitMQ/KEDA · Postgres
```

### 4.1 Stage order (v1.1; masks are decided before matching)

```
P1  Discover    allowlist (.pdf .docx .mp4 + content sniff), sha256, skip manifests/hidden
P2  Extract     (process pool, per-file timeout) PDF │ DOCX │ MP4 probe → ASR  → units + Location
P3  Normalise   display text + symmetric match text → SENTENCES (with page / para / time)
P4  Masks       explicit template · AUTO template blocks · short boilerplate · quotes · bibliography
                (sentence-level, lexical, needs no embeddings)
P5  Represent   WINDOWS (unmasked sentences only) + CHUNKS → MiniLM (cached) → FAISS Flat;
                n-gram postings
P6  Peer match  FAISS range_search (exact, ≥ τ_seed) ∪ lexical hits → per-sentence best counterpart
                per source doc → label → evidence minimum → passages for display
P7  External    same procedure against reference-KB index + cached web chain (Wikipedia API → Tavily if key → mock)
P8  AI          classifier on assessable prose (+ stretch zero-shot) → band / abstain
P9  Score       coverage %, asymmetric matrix (pre-resolution), graph analysis (rings, shared sources),
                risk table + flags
P10 Report      <file>.json / <file>.md per input · summary.md/json · similarity_matrix.csv · run_manifest
```
A failed file at any stage gets a short `UNABLE_TO_ASSESS` report, and the batch continues.

---

## 5. Core data model (Pydantic v2, `frozen=True`, `extra="forbid"`)

```python
class Location(BaseModel):
    modality: Literal["pdf", "docx", "audio", "kb"]
    page_start: int | None; page_end: int | None
    page_source: Literal["pdf", "rendered", "explicit", "estimated", "none"] | None
    paragraph_start: int | None; paragraph_end: int | None   # DOCX/KB paragraph; PDF text block on the page
    line_start: int | None; line_end: int | None             # PDF only: line numbers on the page (1-based)
    bboxes: list[tuple[int, float, float, float, float]] = [] # PDF only: (page, x0, y0, x1, y1), used by --annotate
    heading_path: list[str] = []
    t_start: float | None; t_end: float | None          # seconds (audio)
    char_start: int; char_end: int                        # offsets into display text

MaskLabel  = Literal["TEMPLATE", "BOILERPLATE", "QUOTED_ATTRIBUTED", "BIBLIOGRAPHY", "FURNITURE"]
MatchLabel = Literal["VERBATIM", "NEAR_VERBATIM", "PARAPHRASE", "PARAPHRASE_SUSPECT"]
SourceKind = Literal["peer", "external", "same_submitter"]
Flag = Literal["TEMPLATE_HEAVY", "QUOTE_HEAVY", "RING_MEMBER", "VERIFY_AUTO_TEMPLATE",
               "NO_ASSESSABLE_TEXT", "LOW_TEXT", "ASR_LOW_CONFIDENCE", "OCR_REQUIRED",
               "NON_ENGLISH", "DUPLICATE_EXACT", "SHARED_EXTERNAL_SOURCE"]

class Sentence(BaseModel): id, doc_id, text, match_text, n_words, location, mask: MaskLabel | None
class Window(BaseModel):   id, doc_id, sentence_ids, text, location
class Chunk(BaseModel):    id, doc_id, sentence_ids, text, n_tokens, location
class SentenceEvidence(BaseModel):   # the atomic unit of a match
    query_sentence_id, source_doc, source_sentence_ids: list[int],
    label: MatchLabel, cos: float, containment_3g: float, jaccard: float, lev_ratio: float
class Match(BaseModel):              # a display passage = group of evidence for one source
    match_id, query: Passage, source: Passage, source_kind: SourceKind, modality_pair,
    label: MatchLabel, words, similarity_score, chunk_similarity, lexical, reordered: bool,
    reason, highlights_md, direction: Literal["undetermined", "query_later", "query_earlier"],
    also_matches: list[str]
class Document(BaseModel): doc_id, file_name, file_sha256, text_sha256, detected_type, declared_ext,
                           status: Literal["ok", "partial", "failed"], errors, warnings, flags,
                           sentences, windows, chunks, lang, stats, extractor_versions
```

- `doc_id` is the path relative to `input_dir`.
- Self-exclusion uses `doc_id` plus an optional `submitter_id` group.

---

## 6. Stage 1–2: Discovery & ingestion

### 6.1 Discovery (fixes C4)
1. Walk `input_dir` recursively in sorted order, with no symlink escapes.
2. **Never ingest:**
   - hidden or system files;
   - `dataset_manifest.json`, any `*.json`, `*.md`, `*.csv` or `*.txt` metadata.

   These are listed in the summary under "skipped (not a submission)".
3. **Candidates:**
   - `.pdf`, `.docx`, `.mp4` (also `.mov`/`.m4a`/`.m4v`) and **audio-only `.mp3` / `.wav`** (beyond the brief, cheap to support: PyAV decodes them natively and they follow the same probe ladder minus the video checks);
   - **plus any other file whose magic bytes say PDF, DOCX, MP4, MP3 (`ID3` or MPEG frame sync `0xFFE`) or WAV (`RIFF…WAVE`)** (processed with an `EXTENSION_MISMATCH` warning);
   - an unrecognised binary or `.doc` gets an `UNSUPPORTED_TYPE` / `LEGACY_FORMAT` report.
4. **Sniffing:**

   | Bytes | Meaning |
   |---|---|
   | `%PDF-` within the first 1 KB | PDF |
   | `PK\x03\x04` + `word/document.xml` | DOCX |
   | ftyp box at offset 4 | ISO media (MP4 family) |
   | OLE2 `D0CF11E0…` containing the UTF-16 string "EncryptedPackage" | `ENCRYPTED` (password-protected .docx) |
   | OLE2 otherwise | `LEGACY_FORMAT` (.doc) |

5. **Hashing:** streaming SHA-256 per file. Byte-identical files get the `DUPLICATE_EXACT` flag and are still matched (100% VERBATIM is real copying).
6. **Caps:** 50 MB, 300 pages, 15 min of media → `TOO_LARGE`, or `LIMIT_TRUNCATED` when processing continues.
7. **Report names:** the full relative path with `/` → `__`, plus `.json`/`.md`. Example: `sub_01.pdf.json`. So `x.pdf` and `x.docx` never collide.

### 6.2 PDF
1. **Triage with pypdfium2:**
   - a load error → `CORRUPTED`;
   - a password → try `""`, else `ENCRYPTED`;
   - record the page count and characters per page.
2. **Primary text with pdfminer.six**, one page at a time inside try/except. Every kept text line is recorded with its page, its block (paragraph) index on that page, its line number on that page (top to bottom, after furniture removal) and its bounding box. The char→location map is built from these, so any match maps back to **"p.3, ¶2, lines 4–9"**. On the pypdfium2 fallback path, lines come from text-range char boxes grouped by baseline, so the same fields are filled.
3. **Per-page fallback to pypdfium2** if pdfminer errors, times out, extracts < 50% of pdfium's characters, or yields > 1% `(cid:` / U+FFFD / private-use characters. `extractor_used` is recorded per page.
4. **Image-only pages:** < 20 characters with images present → `OCR_REQUIRED` flag (`NO_TEXT_LAYER` warning). OCR via RapidOCR is a **stretch** item. When it is added, OCR text is tagged `ocr=True` in matches.
5. **Header/footer ("furniture") removal:**
   - Candidates are lines in the top or bottom 9% of the CropBox.
   - Each is keyed as NFKC → casefold → digits and roman numerals replaced by `#`.
   - Keys are counted across pages with fuzzy matching (rapidfuzz ratio ≥ 90).
   - A line is removed if it appears on ≥ max(3, 40%) of pages, or on ≥ 40% of the odd or even pages.
   - Page-number-only lines are always removed.
   - Safety rails: never strip > 20% of a page or any line > 25 words.
   - Removed lines are kept in `removed_furniture[]`.
   - In documents of ≤ 2 pages only the page-number rule applies.
6. **Timeout:** 30 s + 2 s per page.

### 6.3 DOCX
1. **Zip guards:**
   - Zip bomb (Σ `file_size` > 200 MB, or compression ratio > 100) → reject.
   - `BadZipFile` or a missing `word/document.xml` → `CORRUPTED`.
   - Malformed XML is parsed with lxml `recover=True` → `CORRUPTED_PARTIAL`.
2. **Body walker:** reads paragraphs and tables in document order.
   - Collects `w:t`, `w:tab` and `w:br`, and skips `w:delText`.
   - Includes `w:ins`, `w:hyperlink`, `w:sdt` and `w:smartTag`.
   - Reads table cells once each (merged cells de-duplicated by `_tc`).
   - Reads text boxes via `mc:Choice` only.
   - Treats headers and footers as furniture.
   - Includes footnotes, tagged as such.
3. **Page (fixes M5):** `page_est` increments on `w:lastRenderedPageBreak`, explicit `w:br type=page`, `pageBreakBefore` and section breaks, without double-counting.
   - If there are no break signals → `page_source: "estimated"`, page = ⌈cumulative words / 450⌉. This is shown as "p.≈2" in reports.
   - The paragraph index and heading path are always reported.
   - The dataset generator inserts explicit page breaks, so the graded DOCX files have real page numbers.

### 6.4 MP4 / media (Scenario 3)
The probe ladder runs *before* ASR. Every exit has its own status and produces an `UNABLE_TO_ASSESS` report with a hint.

| Step | Check | Status |
|---|---|---|
| 1 | size == 0 | `EMPTY_FILE` |
| 2 | `av.open()` (PyAV, **without the `metadata_errors` kwarg**) raises FFmpegError or OSError (missing moov, random bytes) | `CORRUPTED` |
| 3 | `len(container.streams.audio) == 0` | `NO_AUDIO_STREAM` |
| 4 | Decode via `AudioResampler(s16, mono, 16 kHz)` → float32 NumPy. Errors mid-stream, or < 0.1 s of audio | `CORRUPTED_AUDIO` / `EMPTY_AUDIO` |
| 5 | **Peak < −55 dBFS** (digital near-silence; AAC silence is not exactly 0) | `SILENT_AUDIO` |
| 6 | **Peak-normalise to −3 dBFS**, then Silero VAD: speech < 0.3 s or < 2% of duration | `NO_SPEECH` |
| 7 | ASR runs, but nothing survives the post-filters | `NO_SPEECH_AFTER_ASR` |

**ASR call** (faster-whisper 1.2.1):

- CPU: `small`, int8 (`--asr-fast` → `base`).
- GPU: `large-v3-turbo`, fp16.

```python
model.transcribe(audio_np,                         # ndarray: bypasses decode_audio / PyAV-19 issue
    language=None,                                 # auto-detect; non-English → NON_ENGLISH flag
    beam_size=5, temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
    condition_on_previous_text=False, vad_filter=True,
    vad_parameters=dict(threshold=0.5, min_speech_duration_ms=250,
                        min_silence_duration_ms=500, speech_pad_ms=200),
    no_speech_threshold=0.6, log_prob_threshold=-1.0, compression_ratio_threshold=2.4,
    word_timestamps=True, hallucination_silence_threshold=2.0,
    initial_prompt=None)                           # never prompt with candidate source text
```

- **Hallucination handling, in four layers.** Most of the protection comes from never handing Whisper silence; de-looping is the backstop.
  - **Layer 0, prevention:**
    - the silence and no-speech gates above, so silent or noise-only files never reach ASR;
    - Silero VAD, so only speech regions are decoded (the Bag-of-Hallucinations paper measured 0.2% hallucinations with VAD);
    - `condition_on_previous_text=False`, which stops one repetition seeding the next 30 s window;
    - temperature fallback driven by `compression_ratio_threshold` and `log_prob_threshold`, which re-decodes repetitive or low-confidence windows;
    - `hallucination_silence_threshold=2.0`, which skips long silent gaps inside suspect segments.
  - **Layer 1, segment filter:** drop a segment if (`no_speech_prob > 0.6` and `avg_logprob < −1.0`) or `compression_ratio > 2.4`. Repetitive text compresses unusually well with zlib.
  - **Layer 2, de-looping** on the word list (original words and timestamps are kept; comparison uses lowercased words without punctuation):
    - check phrase lengths 8 down to 1;
    - when the same phrase occurs 3 or more times back to back, keep the first occurrence and delete the copies with their timestamps ("thank you thank you thank you" → "thank you");
    - two repeats ("very, very") are left alone; a deliberate triple is shortened and logged.
  - **Layer 3, known phrases.** A short list taken from the paper: "thank you for watching", "thanks for watching", "please subscribe", "subtitles by …", a lone "you". A phrase is removed only if it is the whole transcript, or more than 50% of its words fall outside the VAD speech regions. A real "thank you" at the end of a pitch is kept.
  - **Layer 4, timing sanity:**
    - drop segments overlapping VAD speech by less than 30%;
    - flag words with zero or negative duration, or a speaking rate above about 6 words/s.
  - **Audit:**
    - every removal is recorded in `asr_filtered[]` with its reason (`low_confidence`, `compression_ratio`, `loop_repeat`, `blacklist_outside_vad`, `outside_vad`);
    - more than 20% of words filtered, or low mean confidence → `ASR_LOW_CONFIDENCE`;
    - nothing left → `NO_SPEECH_AFTER_ASR`.
  - **Tests:**
    - unit tests on synthetic word lists (loops, blacklist inside vs outside VAD);
    - real clips: silent, noise-only, a pitch that genuinely ends with "thank you", and the noisy UK-voice clip;
    - EVALUATION reports the filtered share per clip next to WER.
- **Timestamps:**
  - VAD-trimmed times are restored to the original timeline by faster-whisper.
  - Sentences are built from word timestamps.
  - Citations are written `HH:MM:SS` (floor of start, ceil of end).
- **Confidence:** mean `avg_logprob` → `ASR_LOW_CONFIDENCE` flag ("verify against audio").
- **Extensions (not built):** Parakeet-TDT-0.6B-v3 via onnx-asr for higher accuracy; keyframe OCR of on-screen slides as a second cross-modal channel.

### 6.5 Fault isolation & caching
- **Process pool:** `pebble.ProcessPool` with a hard per-file timeout. The ASR model loads once per worker, and there is a dedicated media worker.
- **Issue format:** every issue carries `code`, `severity`, `stage`, `message` and `hint`.
- **Cache:** `.cache/extract/{sha256}_{ver}_{cfg}.json` (extraction and ASR) and `.cache/emb/{model_rev}/{text_sha1}.npy`. Re-runs are near-instant.
- **Language flag:** a cheap stop-word-ratio heuristic flags `NON_ENGLISH` for documents. For audio, Whisper's own language ID is used.

---

## 7. Stage 3: Normalisation & segmentation

### 7.1 Two text views
- **Display text:** cleaned but faithful. Used in reports and for offsets.
- **Match text:** a symmetric normalisation applied identically to every modality. Steps:
  - lowercase, NFKC, straight quotes and dashes;
  - Whisper `EnglishTextNormalizer`-style number canonicalisation ("four point two percent" ↔ "4.2%"; must be verified by a unit test);
  - remove fillers;
  - British → American spelling;
  - strip inline citations (`(Smith, 2020)`, `[3]`).

### 7.2 Cleaning (display), in order
1. Fix line endings, remove soft hyphens, zero-width and control characters.
2. ftfy, then NFKC.
3. De-hyphenate only before a lowercase letter.
4. Unwrap lines within blocks.
5. Strip bullet glyphs; a list item ends a sentence.
6. Tag low-alpha lines (tables, axis labels).
7. Tag sections:
   - a references heading in the last 40% of the document marks what follows as `section="references"`;
   - quoted spans ≥ 40 characters, and indented blocks, are marked `quoted`.

All cleaning happens per page or paragraph **before** concatenation, so the char→page map stays exact.

### 7.3 Sentences (the atomic evidence unit)
- **Typed text:** pysbd.
  - List items and table cells end sentences.
  - Sentences > 60 words are split at `;` `:` `,` or every 40 words.
  - Sentences < 4 words are joined to the next.
- **Transcripts:** Whisper punctuation plus word timestamps. If punctuation is missing, split at pauses > 0.5 s or every 20 words.

### 7.4 Windows (retrieval unit) and chunks (report unit)
- **Windows** are built **after** masking (P4), from unmasked sentences only.
  - 1–3 consecutive sentences, stride 1, 15–60 words, ≤ 128 MiniLM tokens.
  - Windows never span a masked sentence.
  - A document or transcript with < 15 unmasked words in total gets **one whole-document window**, so short clips still match.
- **Chunks** (the brief's "200–400 tokens with slight overlap"):
  - sentence-packed to ≈ 240 tokens (min 120, max 254 for MiniLM; configurable to 380 for mpnet/bge);
  - overlap of 1–2 sentences (≤ 20%);
  - never cross a heading; may cross pages ("pp. 3–4").
  - Used for `chunk_similarity`, report context, KB indexing, and the chunk-only ablation.
- **Not used:** semantic chunking. Its boundaries are context-dependent, which breaks shift-invariance.

---

## 8. Stage 5: Representations & indexes

- **Embeddings:**
  - `all-MiniLM-L6-v2` at a pinned revision.
  - **Sentences, windows and chunks** are all embedded, in batches of 64 sorted by length. Sentence vectors give the per-sentence cosine in §9.2, and two-sentence counterparts are embedded on demand and cached. Cost: ~1.5k sentences + ~1.5k windows + ~200 chunks ≈ seconds on CPU.
  - **L2-normalised, so dot product = cosine.** A unit test asserts this.
  - Cached by text hash.
- **Lexical:**
  - word 3/5-gram sets per sentence (match text) and char 5-grams for audio-derived sentences;
  - inverted index `shingle → [(doc, sentence)]`;
  - containment, Jaccard, `difflib` ratio and `rapidfuzz` normalised Levenshtein, all hand-written or thin wrappers.
- **Indexes:**
  - `faiss.IndexFlatIP` over **windows** (peer retrieval), over **chunks** (Task 2's chunk index: `chunk_similarity`, the chunk-only ablation, and the scaling story), and over **KB windows** (external), each with an ID map.
  - The NumPy fallback (`Q @ X.T` + mask) is tested to give identical results.
  - Indexes are saved with the run, so the API can add late documents incrementally.

---

## 9. Stage 6: Peer matching (fixes M1, M2, C2)

### 9.1 Candidates (exact, no saturation)
1. **Semantic:** `index.range_search(Q_windows, τ_seed = 0.70)` returns **every** window pair above threshold (exact). Pairs within the same `doc_id` or `submitter_id` are dropped.
2. **Lexical:**
   - typed text: any sentence pair sharing ≥ 1 word 5-gram;
   - audio side: char-5-gram containment ≥ 0.5 or ≥ 2 shared word 3-grams.
   - **No stop-shingle list.** Masks already removed templates.

### 9.2 Per-sentence evidence (order-free)
For each query sentence `s` in document A and each candidate source document B:

1. Gather the counterparts of `s` in B: B's sentences inside candidate windows that pair with any window containing `s`, plus B's sentences lexically linked to `s`.
2. Pick the **best counterpart set** `c(s,B)`: the single sentence, or two adjacent sentences (handles splits and merges), maximising `cos(s, c)`.
3. Compute features of `(s, c)`:
   - `cos` (sentence-level);
   - `cos_win`, the best window-pair cosine (context);
   - `containment_3g(s→c)`;
   - Jaccard;
   - `lev_ratio`.
4. **Label:**

| Label | Rule (MiniLM defaults; calibrated per model, Appendix A) | Counted |
|---|---|---|
| `VERBATIM` | `containment_3g ≥ 0.80` or `lev_ratio ≥ 0.90` | yes |
| `NEAR_VERBATIM` | `0.50 ≤ containment_3g < 0.80` | yes |
| `PARAPHRASE` | (`cos ≥ 0.80`) or (`cos ≥ 0.72` ∧ `cos_win ≥ 0.80`), with `containment_3g < 0.50` | yes |
| `PARAPHRASE_SUSPECT` | `0.70 ≤ max(cos, cos_win) <` the paraphrase rule | listed only |
| — | below that | dropped (topic-similar) |

5. **Evidence minimum per (A, B) pair**, which suppresses incidental single-sentence coincidences between independent answers to the same prompt:
   - counted sentences total ≥ 20 words; **or**
   - one `VERBATIM` sentence ≥ 12 words.

### 9.3 Display passages
- Counted sentences of A with the same source B are grouped when they are contiguous in A (gap ≤ 1 sentence).
- The source side is the union of their counterparts, shown in source order with locations.
- If the counterpart order is not monotonic, the passage is tagged `reordered: true`. A reordered paraphrase is a strong signal, and the reviewer sees it.
- **Passage features:**
  - `similarity_score` = the cosine of the embeddings of the two concatenated passages (if ≤ 254 tokens), else the length-weighted mean of sentence cosines;
  - `chunk_similarity`;
  - passage containment, Jaccard, Levenshtein;
  - the label is the majority label by words.
- **Optional `--verify` (stretch):** `cross-encoder/stsb-distilroberta-base` re-scores `PARAPHRASE_SUSPECT` sentences only and can promote them. Never use relevance rerankers.

### 9.4 Attribution & direction
- **Pair matrix:** `M[a][b]` is computed from all counted evidence **before** resolution. Every source keeps its edge, so rings stay visible.
- **Document coverage:** each query sentence is credited **once**, to its best source (highest label, then highest cos). Other sources are listed as `also_matches`.
- **Same submitter:** a `same_submitter` source (declared via `submissions.csv`/manifest `submitter_id`) is shown as info and excluded from the numerator only.
- **Direction:** `undetermined` unless submission timestamps are supplied. Both parties' reports show the match.

---

## 10. Stage 4: Masks: template, boilerplate, quotes, bibliography (fixes C1, M3, M4)

This runs **before** windows exist, at sentence level, with purely lexical features, so the order is never circular.

### 10.1 Explicit template (recommended; `--template file …`)
- The template file is segmented like a submission.
- Any submission sentence with `containment_3g ≥ 0.6` against a template sentence (tolerates light edits), or `lev_ratio ≥ 0.85`, is masked `TEMPLATE`.

### 10.2 Automatic template detection
1. **Group sentences** across documents as near-verbatim: identical match-text hash, or min-direction 3-gram containment ≥ 0.6. Each group has `df` = the number of distinct documents.
2. **Eligibility:** `N_assessable ≥ 4` and `df ≥ df_min = max(4, ⌈0.15·N⌉)`. Rings of 2–3 can therefore never be auto-masked.
3. **Blocks:** per document, merge consecutive eligible sentences (gap ≤ 1) **only while their member sets are the same** (Jaccard of doc sets ≥ 0.8). A header shared by 5 docs and a paragraph shared by 3 of them become two separate blocks.
4. **A block is `TEMPLATE` if all hold:**
   - (a) **position:** starts within the first 20% of the words in ≥ 80% of member docs;
   - (b) **not the whole document:** the block covers < 85% of every member document, **and** every member keeps ≥ 40 unmasked words. Whole-document duplicates can never be templates, while a 150-word header on a 150–200-word answer still is (v1.1 had a 40% cap here, which broke short submissions).
   - (c) **dominance:** its df ≥ 0.8 × the largest *non-boilerplate* block df in the batch. A block shared by a subset is not a template. BOILERPLATE blocks (≤ 40 words) are excluded from the reference, so a "Prepared for…" line in 12 docs cannot demote a 9-doc header.
5. **`BOILERPLATE`** (the brief's "short, repeated institutional boilerplate"): an eligible block of ≤ 40 words *anywhere* in the document, e.g. "Prepared for the GreenCart Challenge 2026, Round 1". It is evaluated **before** the TEMPLATE rule.
6. **Everything else stays matchable.** Shared blocks that fail (a)–(c) are matched as peers. If their df ≥ 4, the card notes "shared by k documents".
7. **Precedence:** TEMPLATE and BOILERPLATE are decided here, before any external/KB lookup. A case prompt that happens to come from Wikipedia stays TEMPLATE.
8. **`VERIFY_AUTO_TEMPLATE` flag:** set when an auto-template block has no prompt-like cues (questions, imperatives such as "Analyse"/"Recommend", "Case"/"Question"/"Instructions" headings). This covers the residual ambiguity of a ≥ 4-member ring copying an opening paragraph verbatim. **It is a flag only; it never changes risk.**

### 10.3 Other masks
- **`QUOTED_ATTRIBUTED`:** a quoted span with a citation within ±1 sentence. If more than 30% of a document's words are quote-masked, the document gets `QUOTE_HEAVY`, which stops copying wrapped in quotation marks with a fake citation from vanishing silently.
- **`BIBLIOGRAPHY`:** the references section, **plus any citation-shaped line anywhere in the document**, even without a "References" heading. A line is citation-shaped if it matches one of:
  - `Author, A. (YYYY)` or `Author et al., YYYY`;
  - a DOI or URL;
  - "Retrieved from";
  - a numbered `[n]` reference entry;
  - a journal/volume pattern.

  This handles the brief's "identical citations" in Scenario 4 wherever they appear.
- Inline citations are already stripped from match text, so identical citations never create evidence.

### 10.4 Safeguards
- Masked text is never deleted. Every report shows Excluded % with a breakdown and a template preview.
- A document > 50% masked gets `TEMPLATE_HEAVY` (flag only).
- A document that is *only* template has `D = 0` → `NO_ASSESSABLE_TEXT`, percentages 0, risk LOW (no division by zero).

### 10.5 Truth table (unit-tested)

| Situation | Outcome |
|---|---|
| S4: 5 docs share a 150-word header + citations, original answers (folder of 5, or mixed batch of 15–20) | TEMPLATE (df 5 ≥ max(4, 3); first 20%; ~20% of doc; dominant) → peer ≈ 0 → LOW |
| 3 byte-identical files | Not eligible (df 3 < 4); and even with 5 copies, covering ≥ 85% fails (b) → PEER 100% → HIGH |
| A 3-student ring copies the paragraph after a 5-doc header | Header = TEMPLATE; ring block df 3 < 4, and not dominant → PEER → flagged |
| Header shared by only 2 docs (N = 2) | Not eligible → counted as peer; without `--template` both are flagged (documented; the S4 folder has 5 docs) |
| "Prepared for…" line in 12 of 15 docs | BOILERPLATE, and it does not affect the dominance test for the header |
| 150-word header + 150–200-word original answers (5 docs) | Header ≈ 45–50% of each doc, but < 85% and ≥ 40 words left → TEMPLATE → LOW ×5 |
| Same 3 citations at the end of 5 docs, no "References" heading | Citation-shaped lines → BIBLIOGRAPHY mask → not counted |
| A 4-member ring copying the opening paragraph verbatim | TEMPLATE + `VERIFY_AUTO_TEMPLATE` flag (residual risk §24) |

---

## 11. Stage 7: External similarity

- **Reference KB** (`reference_corpus/`):
  - 30–60 Wikipedia articles on the case topics, fetched once by `scripts/build_reference_kb.py` (MediaWiki API) and committed with `ATTRIBUTION.md` (CC BY-SA 4.0: URLs and revision IDs);
  - plus 5–10 synthetic case-source texts.
- The KB is segmented like submissions, and its windows go into a separate FAISS Flat index (a few thousand vectors, so exact search is trivial).
- **Matching:** the same procedure as §9, using the KB as source documents. Results go to `external_matches` with the title, URL and revision.
- **Shared source:** two peers that both match the same KB passage get `SHARED_EXTERNAL_SOURCE`. Their peer edge is annotated "both copied from <source>".
- **Web-search provider chain (`external.online: auto`; see D5):**
  1. Extract 3–5 keyphrases per document: the top tf-idf noun phrases, plus 1–2 distinctive full sentences in quotation marks (exact-phrase queries catch verbatim copying best).
  2. Run them through the providers in order, stopping once enough candidate URLs are collected:

     | Order | Provider | Condition / behaviour |
     |---|---|---|
     | 1 | **Local KB** | Always |
     | 2 | **Wikipedia API** (search + plain-text extracts) | No key needed; configured User-Agent, ≤ 200 requests/min |
     | 3 | **Tavily Search API** | Only if `TAVILY_API_KEY` is set. Free tier ≈ 1,000 credits/month, no card. A 15-file run uses ~75 queries. Returns page content directly. **Exa** is a drop-in alternative (`SEARCH_PROVIDER=exa`) |
     | 4 | **Mock provider** | Fixtures for tests and for offline runs |

  3. **PAN download filter:** keep a result only if its snippet shares ≥ 1 word 5-gram with the document, or ≥ 50% of its 4-grams.
  4. Fetch the kept pages' text with `httpx` + `trafilatura`.
  5. Cache all queries and pages in SQLite (`.cache/web/`), keyed by provider + query and by URL, then append them to the KB for the run.
  6. Run the **same evidence matching** as for peers. `external_matches` carry the URL, title and fetch date, so a reviewer can open the source.
  7. No network, an exhausted quota or no key → silent fallback down the chain, recorded in `run_manifest.json` (which sources were used, query counts, cache hits).
  8. **Reproducibility:** the web cache for the committed sample run is committed in `reference_corpus/_web_cache/`, so the sample reports regenerate offline.

  Self-hosted SearXNG and `ddgs` are documented alternatives. Google Custom Search (closed to new customers, shutting down Jan 2027) and Bing Search API (retired) are not options.

---

## 12. Stage 8: AI-generation likelihood

- **Input:** assessable prose only (masks, quotes, references, tables and short list items removed), NFKC-normalised with zero-width characters stripped.
- **MVP signal:** `tabularisai/ai-text-detection` (ModernBERT-base, 149M, MIT; self-reported RAID AUROC 0.99, which is in-distribution).
  - 512-token windows with stride 384.
  - Output = token-weighted mean of window P(AI).
  - Thresholds are frozen from a small held-out reference set (§19.2).
- **Stretch:**
  - Fast-DetectGPT analytic criterion on `Qwen/Qwen2.5-0.5B` (one forward pass; Apache-2.0, ungated) as an independent zero-shot signal;
  - logistic combiner `[logit S1, z S2, log len]`;
  - a note in the report when the two signals disagree by > 0.4;
  - stylometric features (MTLD, sentence-length CV) as explanation only.
- **Output:**
  - `ai_generated_probability` = P(AI) × 100, rounded to 5 and clipped to 5–95. It is `null` if < 50 assessable tokens; this is documented as an assumption.
  - `ai_assessment.band`:
    - `LOW` < 30;
    - `INCONCLUSIVE` 30–70;
    - `ELEVATED` ≥ 70;
    - `INSUFFICIENT_TEXT` < 200 tokens (most 10–30 s transcripts);
    - `DISABLED` (`--no-ai`).
  - Caveats are printed in the report: non-native writers (Liang 2023: 61% false-positive rate on TOEFL essays), formulaic business prose, humanizer tools, frontier models unseen in training (worst-case AUROC ≈ 0.6 on some 2026 sets).
  - **Definition:** the likelihood that the document is *largely* LLM-written. It is not the share of AI text.
- **Policy:** the AI signal alone never gives HIGH. `ELEVATED` with ≥ 300 assessable tokens gives MEDIUM.

---

## 13. Stage 9: Scoring & risk (fixes C3, M7, M8)

### 13.1 Definitions (one token definition: whitespace words of display text)

```
T(d)      = all sentence words of d
E(d)      = words in TEMPLATE ∪ BOILERPLATE ∪ QUOTED_ATTRIBUTED ∪ BIBLIOGRAPHY sentences
D(d)      = |T(d)| − |E(d)|                                   (assessable words)
U_peer(d) = words of query sentences credited to a peer source (best-source, counted labels,
            evidence minimum met; same_submitter excluded)
U_ext(d)  = same for external sources
peer_similarity_percentage     = 100·|U_peer| / D     (0 and NO_ASSESSABLE_TEXT if D = 0)
external_similarity_percentage = 100·|U_ext| / D
overall_match_percentage       = 100·|U_peer ∪ U_ext| / D
excluded_percentage            = 100·|E| / |T|  (+ template / boilerplate / quoted / bibliography)
M[a][b]                        = 100·|words of a with counted evidence in b (pre-resolution)| / D(a)
```
Only aligned sentences are credited: gap sentences never count.

### 13.2 Risk table (evaluated top-down; first match wins)

| # | Verdict | Condition |
|---|---|---|
| 1 | `UNABLE_TO_ASSESS` | Extraction status `failed` (empty, corrupt, encrypted, no audio, silent, no speech, unsupported) |
| 2 | `HIGH` | overall ≥ 35% · **or** (a counted passage ≥ 80 words ∧ overall ≥ 15%) · **or** (overall ≥ 20% ∧ AI `ELEVATED`) |
| 3 | `MEDIUM` | overall ≥ 10% · **or** a counted passage (VERBATIM, NEAR_VERBATIM or PARAPHRASE) ≥ 40 words · **or** AI `ELEVATED` with ≥ 300 tokens |
| 4 | `LOW` | otherwise (including `NO_ASSESSABLE_TEXT`) |

- **Flags never change the verdict:** TEMPLATE_HEAVY, QUOTE_HEAVY, RING_MEMBER, VERIFY_AUTO_TEMPLATE, ASR_LOW_CONFIDENCE, OCR_REQUIRED, NON_ENGLISH, LOW_TEXT, DUPLICATE_EXACT, SHARED_EXTERNAL_SOURCE.
- **Source vs copier:** because coverage is asymmetric, the copier usually lands HIGH and the source MEDIUM ("your text appears in X; direction undetermined"). Both parties of an identical pair are HIGH. All of this is encoded as `expected_risk` in the manifest.
- `risk_rationale` lists the rule and values that fired, e.g. `["overall 41.7% ≥ 35%"]`.
- All thresholds live in config and are validated by a sweep (§19.3).

### 13.3 Graph analysis (batch)
- Connected components of documents with max(M[a][b], M[b][a]) ≥ 20% are reported as clusters.
- A component of ≥ 3 documents gives its members `RING_MEMBER`.
- Template blocks are listed with df, members and a preview.

---

## 14. Stage 10: Reports

### 14.1 Per-document JSON
The brief's keys are kept **exactly**; extensions are additive.

```jsonc
{
  "document_id": "sub_02.pdf",
  "total_integrity_risk": "HIGH",                  // + documented extra: "UNABLE_TO_ASSESS"
  "scores": { "peer_similarity_percentage": 24.6, "external_similarity_percentage": 0.0,
              "ai_generated_probability": 15.0 },  // null only if < 50 assessable tokens
  "peer_matches": [ {                              // text ↔ text
      "matched_file": "sub_01.pdf", "similarity_score": 0.97,
      "query_passage": "The core competitive advantage relies on …",
      "matched_passage": "The core competitive advantage relies on …",
      "location": { "query_page": 2, "matched_page": 2 },
      "match_id": "M-sub_02.pdf-01", "match_type": "VERBATIM", "words": 122, "reordered": false,
      "chunk_similarity": 0.91,
      "lexical": { "containment_3gram": 0.96, "jaccard": 0.88, "levenshtein_ratio": 0.95 },
      "query_location": { "page_start": 2, "page_end": 2, "page_source": "pdf", "paragraph": 3, "lines": [4, 9],
                          "heading_path": ["2 Market Entry"], "char_span": [4120, 4980] },
      "matched_location": { "page_start": 2, "page_end": 3, "page_source": "pdf", "paragraph": 5, "lines": [18, 6] },
      "reason": "122-word passage; 96% of its 3-grams occur in sub_01.pdf pp.2–3 → verbatim",
      "highlights_md": "…", "direction": "undetermined", "also_matches": ["sub_12.docx"] } ],
  "multimodal_matches": [ {                        // one side is an audio transcript
      "matched_file": "pitch_01.mp4", "similarity_score": 0.93,
      "query_passage": "…", "matched_passage": "…",
      "location": { "query_page": 1, "matched_timestamp": "00:00:01 - 00:00:24" },
      "match_type": "NEAR_VERBATIM", "modality_pair": "pdf→audio", "asr_confidence": "high" } ],
  "external_matches": [ { "source_title": "…", "source_url": "https://en.wikipedia.org/wiki/…",
                          "revision_id": 0, "similarity_score": 0.88, "match_type": "PARAPHRASE" } ],
  "explanations": "24.6% of this document's assessable text (172 of 699 words) matches …",
  "status": "ok", "flags": [], "warnings": [],
  "excluded": { "excluded_percentage": 17.7, "template": 17.7, "boilerplate": 0, "quoted_attributed": 0,
                "bibliography": 0, "template_preview": "Case: GreenCart is a quick-commerce …" },
  "overall_match_percentage": 24.6,
  "breakdown_by_label": { "VERBATIM": 17.5, "NEAR_VERBATIM": 0.0, "PARAPHRASE": 7.1 },
  "suspect_matches": [],
  "ai_assessment": { "band": "LOW", "tokens_scored": 980, "classifier": 0.11, "caveats": ["…"] },
  "risk_rationale": ["HIGH rule 2b: counted passage 122 words ≥ 80 and overall 24.6% ≥ 15%"],
  "manifest": { "engine_version": "1.1.0", "config_hash": "…", "file_sha256": "…",
                "models": { "embedder": "sentence-transformers/all-MiniLM-L6-v2@<rev>", "asr": "…", "ai": "…" } }
}
```

- **Report bodies contain no timestamps or run IDs**; those live in `run_manifest.json`. Re-runs therefore give byte-identical reports.
- **Locations:**
  - PDF: page, paragraph (text block on the page) and line range, e.g. `p.2 ¶3 l.4–9`; across a page break, `p.2 l.18 – p.3 l.6`.
  - DOCX: `query_page` comes from explicit/rendered breaks, or is estimated (`page_source`), plus `query_paragraph` and `heading_path`. **No line numbers for DOCX**: Word line breaks depend on fonts, margins and printer, so they would differ between machines. The paragraph is the precise, stable unit.
  - Audio: `query_timestamp` / `matched_timestamp` as `HH:MM:SS - HH:MM:SS`.

### 14.2 Per-document Markdown (≤ 30 s to verify)

```
# sub_02.pdf: Integrity risk 🔴 HIGH
Peer 24.6% · External 0% · AI 15% (LOW) · Excluded 17.7% (template)
Why: 122-word verbatim passage from sub_01.pdf and overall 24.6% ≥ 15%.

| # | Type | Source | Where (this → source) | sem / lex / lev | Words |
|---|------|--------|-----------------------|-----------------|-------|
| 1 | 🟥 VERBATIM | sub_01.pdf (also sub_12.docx) | p.2 ¶3 l.4–9 → p.2 l.18 – p.3 l.6 | .97 / .96 / .95 | 122 |

### Evidence 1: 🟥 VERBATIM ← sub_01.pdf p.2 l.18 – p.3 l.6
> This doc (p.2 ¶3 l.4–9): "…**The core competitive advantage relies on vertical integration of** suppliers…"
> Source (p.2):   "…**The core competitive advantage relies on vertical integration of** ~~suppliers~~ → vendors…"
Reason: 96% of 3-grams shared · semantic .97 · chunk .91
```

- **Legend:** 🟥 VERBATIM · 🟧 NEAR · 🟨 PARAPHRASE · 🔍 suspect · ⬜ excluded.
- **Highlights:** `difflib` opcodes (equal → **bold**, replace → `~~old~~ → new`). For a reordered paraphrase, each sentence pair is shown on its own line.
- **Further sections:**
  - Excluded content (template preview, df, members);
  - AI assessment (band and caveats);
  - Processing notes (flags, warnings, ASR confidence);
  - Reproducibility (model revisions, config hash).
- Rendered with Jinja2.

### 14.3 Batch outputs
- `summary.md` / `summary.json`:
  - per-file table: risk, peer, external, overall, AI band, excluded %, status, flags;
  - the asymmetric **N×N matrix** (Markdown heat table + `similarity_matrix.csv`);
  - clusters / rings;
  - template blocks;
  - skipped files;
  - failures with codes and hints;
  - stage timings.
- `run_manifest.json`: inputs and hashes, versions, seeds, thresholds, online sources, run_id, timestamps.
- The `explanations` field is **deterministic template-based text** built from the computed facts. It is never written by an LLM.

---

## 15. Orchestration, CLI, FastAPI (prototype tier)

### 15.1 Orchestration
- **Phase 1:** per file, in the pebble pool, with timeouts.
- **Phase 2:** corpus-level, in the main process: masks → embeddings → matching → scoring → reports.
- **Logging:** structured, one line per file per stage, plus a progress bar.

### 15.2 CLI and setup (fixes M9)

```
pip install -r requirements.txt        # CPU torch index URL pinned inside
python run_integrity_check.py --input_dir ./sample_submissions --output_dir ./reports
   [--template PATH ...] [--reference_dir ./reference_corpus] [--config config/default.yaml]
   [--embedder all-MiniLM-L6-v2|all-mpnet-base-v2] [--asr-fast] [--device cpu|cuda]
   [--workers N] [--no-ai] [--offline] [--verify] [--evaluate sample_submissions/dataset_manifest.json]
```

- **Models auto-download** on first use (HF cache, about 1 GB for the MVP). `python scripts/download_models.py` prefetches for offline use.
- When offline and the models are missing, a clear message and exit code 2 are given. All other failures are per-file.
- Sample reports for the committed dataset are **committed** in `reports/`, so graders see output even before installing.
- Exit codes: 0 when the run completed (failed files reported) · 2 for bad arguments, empty input or missing models offline.

### 15.3 FastAPI (thin, same core)

```
POST /v1/batches                      multipart files[] (+ template[]) → 202 {batch_id}
POST /v1/batches/{id}/documents       late submission → matched against the saved batch index
GET  /v1/batches/{id}                 status + per-stage progress
GET  /v1/batches/{id}/summary         summary.json
GET  /v1/batches/{id}/reports/{file}  ?format=json|md
GET  /healthz · /readyz (models loaded)
```

- **Job backend:** an in-process registry plus `ProcessPoolExecutor(max_workers=1)` started in the FastAPI lifespan. Results go to `data/batches/{id}/`. It never uses `BackgroundTasks`.
- **Uploads:** size cap, magic-byte check and sanitised filenames.
- Production swaps the job backend for Celery (§21).

---

## 16. Repository layout

```
integrity-engine/
├── run_integrity_check.py            # thin CLI → integrity_engine.cli:main
├── pyproject.toml  requirements.txt  requirements-dev.txt
├── config/default.yaml               # thresholds per model, caps, bands, risk rules
├── src/integrity_engine/
│   ├── cli.py config.py models.py errors.py cache.py pipeline.py
│   ├── ingest/     discover.py sniff.py pdf.py docx.py media.py asr.py
│   ├── normalize/  clean.py furniture.py textnorm.py sentences.py windows.py chunker.py offsets.py
│   ├── masks/      template.py boilerplate.py quotes.py bibliography.py
│   ├── represent/  encoder.py index.py shingles.py lexical.py
│   ├── match/      candidates.py evidence.py label.py passages.py attribution.py
│   ├── external/   kb.py providers/{wikipedia,tavily,exa,mock}.py web_cache.py fetch.py
│   ├── aidetect/   classifier.py  [zeroshot.py ensemble.py: stretch]
│   ├── scoring/    coverage.py matrix.py graph.py risk.py
│   ├── report/     json_report.py md_report.py summary.py highlight.py nlg.py templates/
│   └── api/        app.py jobs.py schemas.py
├── scripts/        download_models.py build_dataset.py build_reference_kb.py calibrate.py
├── evaluation/     evaluate.py metrics.py ablations.py sweep.py asr_wer.py scenario_folders.py
├── dataset_src/    case_prompt.md originals/*.md paraphrase.md llm/*.md slides/ (inputs to build_dataset)
├── sample_submissions/   15 files + dataset_manifest.json
├── tests/          unit/ scenarios/ edge_cases/ (generated fixtures)
├── reference_corpus/  + ATTRIBUTION.md
├── reports/        committed sample output
└── README.md  EVALUATION.md  DESIGN.md
```

---

## 17. Technology stack (~20 core dependencies)

✓ = verified on PyPI on 2026-12-16. Everything else is pinned at build time.

| Concern | Package | Version | Licence |
|---|---|---|---|
| PDF | pdfminer.six · pypdfium2 | 20260107 ✓ · 5.15.2 ✓ | MIT · Apache/BSD |
| DOCX | python-docx · lxml | 1.2.0 ✓ · pin | MIT · BSD |
| Media decode | **av (PyAV) pinned 16.0.1** ✓ | 16.0.1 | BSD |
| ASR | faster-whisper · ctranslate2 (Silero VAD bundled) | 1.2.1 ✓ · 4.9.3 ✓ | MIT |
| Text | ftfy · regex · rapidfuzz · pysbd | 6.3.1 ✓ · pin · 3.14.7 ✓ · 0.3.4 ✓ | Apache/MIT |
| Embeddings | sentence-transformers · torch (CPU) | 6.3.0 ✓ · pin | Apache · BSD |
| Index | faiss-cpu · numpy | pin | MIT · BSD |
| AI | transformers (≥ 4.48, needed for ModernBERT) | pin | Apache (model MIT) |
| Runtime | pebble · pydantic v2 · typer · jinja2 | 5.2.3 ✓ · pin | LGPL (as a dependency) · MIT/BSD |
| API extra | fastapi · uvicorn · python-multipart | pin | MIT/BSD |
| Web search | httpx · trafilatura · python-dotenv (Tavily/Exa called over plain REST, no SDK) | pin | BSD · Apache · BSD |
| Dev / eval / dataset | pytest · ruff · jiwer · matplotlib · reportlab · kokoro-onnx 0.6.1 ✓ · imageio-ffmpeg 0.8.2 ✓ | pin | permissive |

- **Stretch extras:** rapidocr + onnxruntime (OCR), Qwen2.5-0.5B (zero-shot AI), the cross-encoder, pypdf (BSD; highlight annotations for `--annotate`).
- **Production-only:** Qdrant, Celery, RabbitMQ, TEI, SeaweedFS, Postgres, bm25s, datasketch.
- **Windows notes:**
  - workers use `spawn`;
  - no system ffmpeg is needed at run time (PyAV bundles FFmpeg libraries);
  - `KMP_DUPLICATE_LIB_OK=TRUE` only if a torch + ctranslate2 OpenMP clash appears (unverified).
- **H0 smoke test:** before writing pipeline code, verify that PyAV 16 + faster-whisper decode, pdfminer, ModernBERT load and faiss all install and run on the target machine (§23).

---

## 18. Dataset design & ground-truth manifest

### 18.1 Theme
A synthetic case competition: **"GreenCart: scaling quick-commerce in tier-2 Indian cities"**, with one hand-written 150-word case prompt (+ 3 citations) as the template. All texts are synthetic, public-domain or CC BY-SA (attributed).

### 18.2 The 15 graded files (6 PDF · 6 DOCX · 3 MP4)

| File | Construction | Ground truth | Expected risk (full batch) |
|---|---|---|---|
| sub_01.pdf | T + original A (3 pp) | Source of R1; identical twin of sub_12 | HIGH (100% shared with sub_12) |
| sub_02.pdf | T + original + **§2 copied verbatim from sub_01** (~120 words) | **R1 partial exact copy** | HIGH |
| sub_03.pdf | T + original B; ¶3 (~65 words) read aloud in pitch_01 | Cross-modal source | MEDIUM |
| sub_04.pdf | T + original C; **≥ 3 pp, 2-column, running header/footer, page numbers, a table** | Heavily formatted negative (tests furniture removal and column order) | LOW |
| sub_05.pdf | 0 bytes | Degraded | UNABLE_TO_ASSESS (`EMPTY_FILE`) |
| sub_06.pdf | T + **LLM-written** answer (≥ 600 tokens; model and prompt recorded) | AI positive | MEDIUM (AI ELEVATED expected) |
| sub_07.docx | Original D, **no template** | Paraphrase source | HIGH (covered by sub_08) |
| sub_08.docx | **Hand-written synonym paraphrase of sub_07, with sentences reordered**, no template | **R3 paraphrase** (Scenario 2) | HIGH |
| sub_09.docx | T + original E (explicit page breaks) | Negative control | LOW |
| sub_10.docx | T + original F (explicit page breaks) | Negative control | LOW |
| sub_11.docx | T + original G (~500 words assessable) + **one Wikipedia ¶ verbatim (~60 words)** + **one KB ¶ paraphrased (~60 words)** | **R4/R5 external** | MEDIUM (overall ≈ 24% < 35%; each passage < 80 words) |
| sub_12.docx | **Full content of sub_01 re-typeset as DOCX** | **R2 full cross-format exact copy** | HIGH |
| pitch_01.mp4 | 25 s, US TTS voice reads sub_03 ¶3, over a slide | **R6 cross-modal** (Scenario 1) | HIGH |
| pitch_02.mp4 | 20 s, UK TTS voice + 10 dB SNR noise, original pitch | Negative + ASR stress | LOW |
| pitch_03.mp4 | 15 s, **silent audio track** (`anullsrc`) | Degraded (Scenario 3) | UNABLE_TO_ASSESS (`SILENT_AUDIO`) |

- **Template members:** sub_01, 02, 03, 04, 06, 09, 10, 11, 12 (9 docs).
- **Template-free:** sub_07 and sub_08, so the Scenario 2 folder isn't dominated by a shared header.

**Expected verdict per run.** Each value comes from walking the §13.2 table with the stated word counts. In the manifest, `expected_risk` is a per-run map.

| File | S1 folder | S2 folder | S3 folder | S4 folder | S5 full batch | Rule that fires in S5 |
|---|---|---|---|---|---|---|
| sub_01.pdf | – | – | – | LOW | HIGH | identical to sub_12 → overall ≈ 100% |
| sub_02.pdf | – | – | – | – | HIGH | 120-word passage ≥ 80 ∧ overall ≈ 24% ≥ 15% |
| sub_03.pdf | MEDIUM | – | – | LOW | MEDIUM | overall ≈ 13% ≥ 10% |
| sub_04.pdf | – | – | – | LOW | LOW | — |
| sub_05.pdf | – | – | UNABLE | – | UNABLE | EMPTY_FILE |
| sub_06.pdf | – | – | – | – | MEDIUM | AI ELEVATED ∧ ≥ 300 tokens (if the detector fires; reported either way) |
| sub_07.docx / sub_08.docx | – | HIGH / HIGH | – | – | HIGH / HIGH | overall ≈ 70–90% |
| sub_09.docx | – | – | LOW | LOW | LOW | — |
| sub_10.docx | – | – | – | LOW | LOW | — |
| sub_11.docx | – | – | – | – | MEDIUM | overall ≈ 24% ≥ 10% (passages < 80 words) |
| sub_12.docx | – | – | – | – | HIGH | identical to sub_01 |
| pitch_01.mp4 | HIGH | – | – | – | HIGH | overall ≈ 90% |
| pitch_02.mp4 | – | – | – | – | LOW | — |
| pitch_03.mp4 | – | – | UNABLE | – | UNABLE | SILENT_AUDIO |

### 18.3 Authorship protocol (validity)
- **Originals A–G:** adapted from public-domain human texts (US federal agency reports; CC BY sources with attribution), ~350–500 words each, then edited by you.
- **Case prompt and sub_08 paraphrase:** hand-written by you.
- **LLM documents:** generated in a chat UI, with model and prompt recorded.
- The manifest records `author: human | human-adapted | human-paraphrase | llm:<model>`.

### 18.4 Generation (`scripts/build_dataset.py`, reproducible from `dataset_src/`)
- **PDFs:** reportlab (2-column frames, running header/footer, page numbers, a table).
- **DOCX:** python-docx (explicit page breaks, one text box, one table).
- **MP4:**
  - kokoro-onnx TTS (code MIT, model Apache-2.0; voices `af_heart` US and `bm_george` UK);
  - NumPy noise mixing;
  - muxed over a slide PNG with `imageio-ffmpeg`;
  - the silent clip via `anullsrc`.

### 18.5 `dataset_manifest.json`

```jsonc
{ "version": "1.1", "template": { "file": "dataset_src/case_prompt.md", "words": 150 },
  "files": [ { "file": "sub_02.pdf", "format": "pdf", "author": "human-adapted", "ai_generated": false,
               "contains_template": true, "expected_status": "ok",
               "expected_risk": { "S5": "HIGH" } } ],   // per-run map; e.g. sub_01: {"S4": "LOW", "S5": "HIGH"}
  "relations": [
    { "id": "R1", "type": "exact_copy_partial", "query": "sub_02.pdf", "source": "sub_01.pdf",
      "query_span": { "page": 2, "anchor_start": "The core competitive", "anchor_end": "within 18 months." },
      "source_span": { "page": 2, "anchor_start": "…", "anchor_end": "…" } },
    { "id": "R2", "type": "exact_copy_full", "query": "sub_12.docx", "source": "sub_01.pdf" },
    { "id": "R3", "type": "paraphrase", "query": "sub_08.docx", "source": "sub_07.docx", "reordered": true },
    { "id": "R4", "type": "external_verbatim", "query": "sub_11.docx", "source": "kb:<article>" },
    { "id": "R5", "type": "external_paraphrase", "query": "sub_11.docx", "source": "kb:<doc>" },
    { "id": "R6", "type": "cross_modal", "query": "pitch_01.mp4", "source": "sub_03.pdf",
      "query_span": { "t_start": 0.0, "t_end": 25.0 }, "source_span": { "page": 1, "anchor_start": "…" } },
    { "id": "R7", "type": "template", "members": ["sub_01.pdf", "…"], "expected": "excluded" } ],
  "negatives_note": "Unlisted pairs must not match beyond the template.",
  "scenario_folders": { "S1": ["sub_03.pdf", "pitch_01.mp4"], "S2": ["sub_07.docx", "sub_08.docx"],
                        "S3": ["sub_05.pdf", "pitch_03.mp4", "sub_09.docx"],
                        "S4": ["sub_01.pdf", "sub_03.pdf", "sub_04.pdf", "sub_09.docx", "sub_10.docx"],
                        "S5": "all" } }
```
Spans are **text anchors**, resolved to character spans by the evaluator, so they survive extractor changes. The manifest is excluded from ingestion (§6.1).

### 18.6 Hidden-edge-case fixtures (`tests/edge_cases/`, generated, not among the 15)
- **Media:**
  - MP4 with **no audio stream**;
  - noise-only MP4;
  - low-volume speech MP4 (peak −40 dBFS);
  - truncated MP4;
  - random-bytes `.mp4`;
  - 6-second clip with fewer than 15 words.
- **PDF and type tricks:**
  - encrypted PDF;
  - scanned image-only PDF;
  - `(cid:)` font PDF;
  - `.pdf` that is really a DOCX;
  - legacy `.doc`;
  - password-protected `.docx`.
- **DOCX content:**
  - DOCX with text only in tables or text boxes;
  - tracked changes;
  - 1-word DOCX;
  - Hindi DOCX;
  - quote-wrapped copy with a fake citation.
- **Names and layout:**
  - `x.pdf` + `x.docx` (same stem);
  - nested folder;
  - stray `notes.json`.
- **Batch shapes:**
  - empty directory;
  - single-file directory;
  - template-only document;
  - 3 byte-identical files;
  - a ring of 3 copying the paragraph after the header.

Each fixture has an expected status or verdict asserted in pytest and reported in EVALUATION.

---

## 19. Evaluation methodology (EVALUATION.md)

### 19.1 Runs
1. **Per-scenario folders** S1–S4 (from the manifest), so a grader running small folders sees the same behaviour.
2. **The full batch** S5 (15 files).
3. S4 again **with `--template`**.
4. The edge-case suite.

### 19.2 Metrics
- **Pair level:**
  - all N(N−1)/2 pairs labelled {exact, paraphrase, cross_modal, template_only, none};
  - a pair is "flagged" if it has counted evidence;
  - confusion matrix, P/R/F1, and recall per relation type.
- **Sentence level** (main alignment metric; fits the sentence-evidence design):
  - precision and recall of credited query sentences against the anchored ground-truth spans (a sentence is positive if ≥ 50% of it lies inside a span);
  - page hit-rate and timestamp hit-rate.
  - Character-level plagdet (Potthast 2010) is a stretch item.
- **Document level:**
  - confusion matrix of predicted vs `expected_risk`;
  - template-control false-positive rate (sub_04, 09, 10 should be LOW);
  - degraded-file status accuracy.
- **ASR:** WER/CER of transcripts against the known TTS scripts (jiwer, with and without the normaliser).
- **AI:**
  - per-file probability and band on the graded set, with **no AUROC claimed** (n = 1–2 positives);
  - AUROC and TPR@5% FPR on a **separate held-out reference set** of ~40–60 docs (half public-domain human, half local-LLM / chat-UI), which also fixes the MVP thresholds.

### 19.3 Calibration & sweeps (graded set never used for tuning)
- **Paraphrase calibration:**
  - ~300 auto-generated mutation pairs from KB paragraphs (verbatim, deletions, WordNet synonym swaps, sentence shuffles, number→words);
  - a small PAWS/MRPC subset (licence checked at build);
  - **hard negatives:** sentences from different public-domain texts on the same topic.
- **Sweeps:** τ_paraphrase 0.60–0.95, containment 0.3–0.9 and the risk cut-offs. Thresholds are chosen by **F0.5**, because false accusations cost more than misses.
- The null-distribution plot of unrelated-pair cosines justifies the 0.70 / 0.80 anchors.

### 19.4 Ablations

| Variant | Shows |
|---|---|
| Chunk-only cosine | Scenario 1 dilution, Scenario 4 contamination |
| Lexical-only | Misses the Scenario 2 paraphrase (Jaccard and Levenshtein low; the cosine column shows the contrast) |
| Semantic-only | Weaker verbatim labelling, ASR noise |
| No masks | Scenario 4 controls jump to HIGH |
| v1.0 df-only / merged-passage template rule | Masks the 3-identical-files case and the ring case (the reason for v1.1) |
| Monotonic-only alignment | The reordered sub_08 paraphrase falls apart |
| MiniLM vs mpnet (recalibrated); whisper `base` vs `small` | Quality vs latency (trade-off analysis) |

### 19.5 Failure analysis (≥ 2 reported with real evidence)
Candidates:

- ASR number and entity errors ("4.2%" vs "four point two");
- topic-similar SUSPECT pairs between independent same-prompt answers;
- memorised or Wikipedia text scoring AI-like;
- estimated DOCX pages;
- a lightly edited template;
- the 4-member ring ambiguity;
- external recall on web text outside the KB (M10).

### 19.6 Structure of EVALUATION.md
1. Setup and data split.
2. Results per run.
3. Confusion matrices.
4. Sweeps (plots).
5. Ablations.
6. Runtime per stage (CPU spec stated).
7. Failure analysis.
8. Trade-off analysis.
9. Limitations and threats to validity.

---

## 20. Scenario walkthroughs (v1.1)

**S1: Cross-modal (pitch_01.mp4 reads sub_03 ¶3).**

1. The probe passes; the audio is peak-normalised; VAD finds ~23 s of speech.
2. Language is detected as `en`. `small` produces ~6 sentences with word timestamps and ~10 windows.
3. `range_search` finds sub_03 ¶3 windows (cos ≈ 0.85–0.98, est.). Char-5-gram hits confirm them despite ASR typos.
4. Each transcript sentence gets a counterpart sentence, labelled NEAR_VERBATIM or VERBATIM.
5. **pitch_01:** coverage ≈ 90% → HIGH, with the card showing `00:00:01 - 00:00:24` ↔ p.1 ¶3.
6. **sub_03:** about 65 of ~700 assessable words (≈ 9%) are covered, and the passage is ≥ 40 words → MEDIUM ("your text appears in pitch_01.mp4").
7. In the 2-file S1 folder: no template masking (N < 4), but the template is not in the MP4 anyway, so the result is identical. ✔

**S2: Paraphrase (sub_07 ↔ sub_08, reordered).**

1. Sentence-level cosines are ≈ 0.75–0.92 with containment < 0.5.
2. Order-free attribution credits each sentence to its counterpart; sentences at 0.72–0.80 count when their window context reaches ≥ 0.80.
3. Passages are tagged `reordered: true`.
4. The card shows `semantic .86 | jaccard .21 | levenshtein .34` and `~~old~~ → new` highlights: exactly the brief's "high cosine while Jaccard/Levenshtein are low".
5. Coverage ≈ 70–90% → both HIGH. ✔

**S3: Degraded (sub_05 0 bytes, pitch_03 silent track).**

- sub_05 → `EMPTY_FILE`.
- pitch_03 → `SILENT_AUDIO` before ASR, so no hallucinations are possible.
- The edge suite covers `NO_AUDIO_STREAM`.
- Both files get `UNABLE_TO_ASSESS` reports and appear in the summary failures table; the batch continues. ✔

**S4: Template (5 docs share the header; folder of 5 and full batch).**

- **Folder of 5:**
  - N = 5, df = 5 ≥ max(4, 1); the block sits in the first 20%, is ~20% of each doc, and is dominant → TEMPLATE.
  - Inline citations are stripped and reference lines masked.
  - The original answers have no evidence → all LOW, with Excluded ≈ 18–22%. ✔
- **Full batch (N = 13 assessable, header in 9):** df 9 ≥ max(4, 2) → TEMPLATE in all 9.
  - sub_01 / sub_02 / sub_12 still match on their *answer* text, so they stay HIGH for the real copying.
  - sub_04, 09 and 10 → LOW. ✔
- **With `--template`:** identical outcome, independent of the auto-detection.

**S5: Full batch.**

- 15 inputs → 15 JSON + 15 MD reports.
- `summary.md` with the 15×15 matrix, the {sub_01, sub_02, sub_12} cluster (RING_MEMBER since ≥ 3), the template block, the failures table, and timings.
- The manifest file is skipped and listed.
- Expected CPU wall-clock ≈ 1–3 min with cached models (est.). ✔

**Hidden edge cases**

| Input | Behaviour |
|---|---|
| Encrypted PDF / DOCX | `ENCRYPTED` report + hint |
| Scanned PDF | `OCR_REQUIRED` flag + `NO_TEXT_LAYER`; OCR'd if the stretch item is built |
| Wrong extension / `.doc` | Processed by content + `EXTENSION_MISMATCH` / `LEGACY_FORMAT` |
| No-audio, noise-only, truncated MP4 | `NO_AUDIO_STREAM` / `NO_SPEECH` / `CORRUPTED` |
| Low-volume speech | Not silent (peak > −55 dBFS) → normalised → transcribed |
| < 15-word clip | One whole-document window → still matchable |
| Hindi speech | Language detected → transcribed in Hindi, `NON_ENGLISH` flag, excluded from English scoring |
| 3 byte-identical files | `DUPLICATE_EXACT`; df < 4 and whole-doc block (≥ 85%) → PEER 100% → HIGH ×3 |
| Ring of 3 after the header | Header TEMPLATE; ring block PEER → HIGH/MEDIUM + `RING_MEMBER` |
| Quote-wrapped copy with a fake citation | Quote-masked, but `QUOTE_HEAVY` flag and quoted text listed |
| `x.pdf` + `x.docx` | Reports `x.pdf.json` / `x.docx.json` |
| Stray JSON / MD in the folder | Skipped and listed |
| Template-only doc | LOW + `NO_ASSESSABLE_TEXT` + `TEMPLATE_HEAVY` |
| N = 1 / empty dir | Report with "no peers" note / exit 2 with message |

---

## 21. Production architecture for 10,000+ submissions (README scaling brief)

### 21.1 Sizing by arithmetic
- **Vectors:** 10k docs × 20–60 chunks ≈ 0.2–0.6M chunks; windows ≈ 7× that, 1.4–4M. At 384-d fp32 that is 0.3–0.9 GB (chunks) and 2–6 GB (windows); int8 is a quarter of that.
- **Exact all-pairs over chunks:** 600k² × 384 ≈ 2.8×10¹⁴ FLOP, one batched GEMM:
  - ~6–15 s on an L4 (fp16);
  - ~3–6 min on a 32-core CPU.
- **Exact all-pairs over windows:** ~25× that, so minutes on one GPU. **The index is not the bottleneck.**
- **Template detection at scale:** sentence hashing plus MinHash-LSH grouping is O(n). Masking happens *before* ANN, so templates can't saturate top-k.
- **Video:** 500–1,667 audio-hours and 1–4 TB raw arriving in the deadline burst.

### 21.2 Topology

```
Clients → gateway (Traefik/NGINX, rate limits) → FastAPI ×N (stateless; presigned multipart uploads)
   → SeaweedFS (S3 API, per-challenge prefix, object lock) · Postgres (state, matches, outbox, RLS)
   → outbox relay → RabbitMQ (quorum queues, DLX per stage, priority per challenge)
   → Celery workers (acks_late, prefetch 1), KEDA-autoscaled on queue depth, GPU pools scale to zero:
     q.ingest(CPU) → q.parse(CPU) → q.ocr(low-text pages) → q.av→q.asr(GPU: whisper-large-v3-turbo |
     Parakeet-TDT) → q.masks(CPU: sentence hashing/MinHash vs challenge template + df) → q.embed(TEI GPU)
     → q.aidetect(GPU) → q.match(CPU: Qdrant filtered ANN + lexical) → q.report(CPU → S3 WORM, webhook/SSE)
   Post-deadline: q.sweep (FAISS GPU exact all-pairs per challenge) → q.align → FINAL reports
   Qdrant: units (tenant = challenge_id, shard per challenge), reference (dense + BM25 → RRF), int8 SQ
   Observability: Prometheus/Grafana (queue depth/age, DLQ, stage latency, DCGM), OpenTelemetry, Loki
```

### 21.3 Why these choices
- **Two-phase reports:**
  - *provisional* within minutes of upload (Qdrant ANN against the current challenge, history and reference);
  - *final* after the deadline (FAISS exact sweep, which back-fills "later submission copied an earlier one");
  - late submissions are checked against the frozen snapshot, whose ID is stamped in the report.
- **FAISS for the sweep, Qdrant for serving:**
  - Qdrant's distance-matrix API *samples* points, so it cannot do the exhaustive sweep;
  - HNSW (M 16–32, ef 128–256, recall validated against Flat) is used only for the 10M+ historical corpus;
  - int8 scalar quantisation, not 1-bit (lossy at 384-d).
- **Candidate funnel:** MinHash-LSH and ANN cut the work to ~10³–10⁵ document pairs before expensive alignment. Cross-encoding all 1.8×10¹¹ chunk pairs would take about 6 GPU-years.
- **RabbitMQ, not Redis:** Celery on Redis redelivers tasks longer than 1 h in a loop. KEDA has a RabbitMQ scaler. Hatchet (Postgres-only) is the alternative.
- **SeaweedFS, not MinIO:** MinIO's community edition is maintenance-only and its images were withdrawn in Oct 2025. The code stays S3-generic (boto3).
- **TEI for embeddings:** ~650k tokens/s for MiniLM on a small GPU, so ~150M tokens takes ~4 min.
- **ASR:** Whisper-turbo (multilingual, safest for Indian English and code-switching) at ~41× real time on an L4, or Parakeet-TDT-0.6B-v3 at ~239× for English/EU languages.

### 21.4 Throughput, cost, latency (10k PDFs ≈ 20 pp + 10k × 5-min videos; L4 spot ≈ $0.35/h)

| Stage | Compute (est.) | Cost |
|---|---|---|
| ASR | 4–20 GPU-h | $1–7 |
| AI detection (ModernBERT + ≤ 1.5B LM, ≤ 8 windows/doc) | 5–20 GPU-h | $2–7 |
| Embeddings (TEI) | < 0.5 GPU-h | < $0.2 |
| Exact sweep | < 0.1 GPU-h | ≈ $0 |
| CPU (parse, OCR on low-text pages, masks, alignment) | 50–150 vCPU-h | $2–6 |
| **Total per challenge** | | **≈ $5–20 spot / $15–50 on-demand** |

- **Wall-clock:** 2–5 h on 8×L4.
- **Dominant costs:** 1–4 TB of video storage and an always-on platform (≈ $300–800/month).
- **Latency with no queueing:** PDF p50 10–20 s; 5-min video p50 30–60 s.
- **SLO:** provisional report p95 < 30 min during the burst.
- **Bottlenecks, in order:**
  1. deadline ingest bandwidth (0.5–1 Gbps bursts → multipart presigned uploads);
  2. AI-detector forward passes;
  3. ASR;
  4. OCR.

  ANN search and embedding are not bottlenecks.

### 21.5 Reliability, audit, privacy
- **Idempotency:** stage outputs are keyed by `(sha256, stage, model_rev, config_hash)`, with a unique constraint per stage in Postgres. Retries use backoff then the DLX. Permanent failures are terminal `UNPROCESSABLE(reason)`.
- **Audit manifest per report:** git SHA, image digests, HF revisions, thresholds hash, index snapshot. Reports are stored WORM.
- **Review states:**

  `RECEIVED → PROCESSING → AUTO_CLEARED | FLAGGED → UNDER_REVIEW → DISMISSED | CONFIRMED → APPEALED → FINAL`

  Each transition records reviewer and rationale. **The AI score is never an automatic penalty.**
- **Privacy:**
  - transcripts and embeddings are personal data (GDPR / India DPDP 2023);
  - raw video is deleted after audio extraction plus the appeal window;
  - the cross-challenge index needs a consent basis;
  - a shard plus prefix per challenge give O(1) purges;
  - Postgres RLS plus server-side tenant filters;
  - **no student text is sent to external search in production** (self-hosted SearXNG or a local Wikipedia dump instead).
- **Dev parity:** docker-compose (api, workers, rabbitmq, postgres, seaweedfs, qdrant, tei-cpu, grafana) on Docker Desktop + WSL2. Kubernetes in production (GPU Operator, KEDA, CloudNativePG).

---

## 22. Engineering quality

- **Lint and types:** `ruff` (lint + format, PEP 8); type hints throughout; `mypy` on `match/`, `masks/` and `scoring/`.
- **pytest:**
  - **unit:**
    - sniffing and allowlist;
    - furniture removal;
    - number normaliser;
    - window/chunk token caps;
    - offset → page mapping;
    - cosine == dot;
    - containment / Levenshtein;
    - self-exclusion;
    - coverage union;
    - **template truth table §10.5**;
    - risk precedence table.
  - **scenario:** S1–S5 on small generated fixtures (ASR tests marked `slow`).
  - **edge:** every §18.6 fixture → expected status/verdict, no exception.
  - **golden:** report JSON for the sample set, with float tolerances.
- **CI:** GitHub Actions on Windows, Python 3.12, running ruff + unit + edge tests.
- **Reproducibility:**
  - `requirements.txt` pinned;
  - model revisions pinned in config;
  - deterministic sorting and seeds;
  - report bodies free of volatile fields.
- **README "AI assistance disclosure"** section, as the brief requires.

---

## 23. Build plan (72 h, vertical slice first; fixes C5)

| Hours | Deliverable | Tier |
|---|---|---|
| H0–3 | Repo skeleton, config, CLI stub; **dependency smoke test** (PyAV 16 + faster-whisper on NumPy input, pdfminer, ModernBERT, faiss on Windows / Python 3.12) | MVP |
| H3–10 | Dataset texts (you: case prompt + sub_08 paraphrase; adapt public-domain originals; LLM docs) → `build_dataset.py` → 15 files + manifest | MVP |
| H10–24 | **Vertical slice:** discover → PDF/DOCX/MP4 extract → sentences → windows → MiniLM → FAISS range search → per-sentence evidence → coverage → basic JSON/MD on S1 + S2 | MVP |
| H24–32 | Robustness: probe ladder, error taxonomy, pebble timeouts, report naming, furniture, DOCX pages, edge fixtures | MVP |
| H32–40 | Masks (template blocks, boilerplate, quotes, bibliography) + truth-table tests; risk table; summary, matrix, graph | MVP |
| H40–46 | Reference KB build + external matching; AI classifier (MVP) + held-out threshold set | MVP |
| H46–58 | Evaluation harness: scenario folders, metrics, sweeps, ablations → EVALUATION.md with real numbers + failure analysis | MVP |
| H58–66 | README (setup, method, assumptions, scaling brief §21, AI disclosure); thin FastAPI app | MVP |
| H66–72 | Clean-venv install test, commit sample reports, final review, **freeze** (no edits after submission) | MVP |

- **Stretch (only if ahead):**
  - Fast-DetectGPT + combiner;
  - `--verify` cross-encoder;
  - RapidOCR;
  - mpnet ablation;
  - character-level plagdet;
  - `--annotate`: highlighted copies in `reports/highlighted/`. For PDF, pypdf highlight annotations are drawn on the matched lines' bounding boxes, coloured by label, with the match ID and source in the note. For DOCX, python-docx highlights the matched runs in a copy, with a comment-style marker giving the source;
  - docker image.
- **Cut order if behind:**
  1. FastAPI (describe in the README);
  2. external paraphrase (keep verbatim);
  3. ablations beyond chunk-only and lexical-only;
  4. AI threshold set (use the documented 0.5 / 0.7 bands).
- **Never cut:** S1–S5 behaviour, honest EVALUATION.md, per-file fault isolation.

---

## 24. Assumptions, risks, residual uncertainty

### 24.1 Assumptions (copied into the README)
1. Python 3.10–3.13 (tested on 3.12); the 3.9 ecosystem is end-of-life.
2. Each file is a separate submitter unless `submitter_id` is declared.
3. Copy direction is undetermined without timestamps. Coverage is asymmetric, so the copier is usually HIGH and the source MEDIUM; identical pairs are both HIGH.
4. DOCX "page" comes from explicit or rendered breaks, otherwise it is estimated (⌈words / 450⌉, labelled "≈"). The paragraph and heading are always given.
5. Peer % counts VERBATIM, NEAR_VERBATIM and PARAPHRASE sentences that meet the evidence minimum. Suspects are listed but not counted.
6. Template, boilerplate, attributed quotes and bibliography are excluded from the denominator and reported. Auto-template needs ≥ 4 documents sharing a block; otherwise use `--template`.
7. External similarity uses a local KB (Wikipedia subset + case sources) plus a cached web-search chain (Wikipedia API → Tavily if a key is provided → mock). Without network or a key it degrades to the local KB, which the brief permits.
8. `ai_generated_probability` is the likelihood that a document is *largely* LLM-written. It is `null` below 50 tokens, the band abstains below 200, and it is advisory only.
9. `total_integrity_risk` adds `UNABLE_TO_ASSESS` to the brief's levels, for files that could not be processed.
10. `*.json`, `*.md` and hidden files in the input folder are not submissions.

### 24.2 Top risks

| Risk | L | Mitigation |
|---|---|---|
| Thresholds don't transfer to the graders' hidden files | M | Calibrated on separate data; suspect band listed; thresholds in config; sweeps published |
| AI detector weak on frontier-model text | H | Advisory only, abstention, caveats; never HIGH alone |
| A ring of ≥ 4 copying the opening paragraph is masked as template | L | `VERIFY_AUTO_TEMPLATE` flag, size and dominance guards, `--template` recommended |
| External recall on web text outside the KB | M (H if offline or no key) | Provider chain with Tavily; results stated per run in EVALUATION |
| ASR errors on accents or noise | M | `small` + VAD + normalisation, char n-gram channel, semantic tolerance, WER reported |
| Dependency breakage (PyAV 19, wheels) | M | H0 smoke test, `av==16.0.1`, NumPy audio path, pinned requirements |
| Scope overrun | M | Vertical slice by H24, explicit cut order |

### 24.3 Measured during the build, not assumed
- Actual MiniLM sentence and window cosines for the paraphrase and the TTS transcript.
- Whether the number normaliser maps spoken numbers identically.
- CPU latency per stage.
- Whether 0.72 / 0.80 survive the sweep.

---

## Appendix A: default config (`config/default.yaml`)

```yaml
engine_version: 1.1.0
discover: { allow_ext: [.pdf, .docx, .mp4, .mov, .m4a, .m4v, .mp3, .wav], skip_ext: [.json, .md, .csv, .txt], sniff_unknown: true }
limits: { max_file_mb: 50, max_pages: 300, max_media_minutes: 15, doc_timeout_s: 30, per_page_timeout_s: 2,
          media_timeout_factor: 3 }
extract:
  pdf: { primary: pdfminer, fallback: pypdfium2, fallback_char_ratio: 0.5, garbled_frac: 0.01, ocr: false,
         furniture_band: 0.09, furniture_min_page_frac: 0.40, furniture_max_strip_frac: 0.20 }
  docx: { include_footnotes: true, include_textboxes: true, est_words_per_page: 450 }
media:
  probe: { silent_peak_dbfs: -55, normalize_peak_dbfs: -3, min_speech_s: 0.3, min_speech_ratio: 0.02 }
  asr: { model_cpu: small, model_cpu_fast: base, model_gpu: large-v3-turbo, compute_type_cpu: int8,
         beam_size: 5, vad: true, word_timestamps: true, condition_on_previous_text: false,
         low_conf_avg_logprob: -0.8 }
segment:
  window: { min_sentences: 1, max_sentences: 3, min_words: 15, max_words: 60, max_tokens: 128 }
  chunk: { target_tokens: 240, min_tokens: 120, max_tokens: 254, overlap_sentences: 2, max_overlap_frac: 0.2 }
embedder: { name: sentence-transformers/all-MiniLM-L6-v2, revision: <pinned>, batch_size: 64 }
thresholds:                                    # per model, from scripts/calibrate.py
  all-MiniLM-L6-v2:  { seed: 0.70, sent_paraphrase: 0.80, sent_with_context: 0.72, window_context: 0.80, suspect: 0.70 }
  all-mpnet-base-v2: { seed: 0.68, sent_paraphrase: 0.78, sent_with_context: 0.70, window_context: 0.78, suspect: 0.68 }
lexical: { verbatim_containment: 0.80, verbatim_lev: 0.90, near_containment: 0.50,
           lexical_seed_word5: 1, lexical_seed_word3_audio: 2, lexical_seed_char5_audio: 0.5 }
evidence: { min_pair_words: 20, min_single_verbatim_words: 12, passage_gap_sentences: 1 }
masks:
  template_file: { containment: 0.6, lev: 0.85 }
  auto: { min_docs_assessable: 4, df_min_abs: 4, df_min_frac: 0.15, group_containment: 0.6,
          member_set_jaccard: 0.8, position_frac: 0.20, position_quorum: 0.8, max_block_frac: 0.85, min_unmasked_words: 40,
          dominance: 0.8, boilerplate_max_words: 40 }
  quote_heavy_frac: 0.30
  template_heavy_frac: 0.50
external: { kb_dir: reference_corpus, online: auto, providers: [wikipedia, tavily, mock], search_provider_env: TAVILY_API_KEY,
            max_queries_per_doc: 5, results_per_query: 5, cache_dir: .cache/web, request_timeout_s: 15 }
ai: { enabled: true, classifier: tabularisai/ai-text-detection, window_tokens: 512, stride: 384,
      min_tokens_score: 50, min_tokens_band: 200, bands: { low: 30, elevated: 70 }, zeroshot: null }
risk: { high_overall: 35, high_passage_words: 80, high_passage_min_overall: 15, high_overall_with_ai: 20,
        medium_overall: 10, medium_passage_words: 40, medium_ai_min_tokens: 300 }
graph: { cluster_edge_pct: 20, ring_min_size: 3 }
```

## Appendix B: references

**Plagiarism detection and alignment:**

- PAN text alignment: Sanchez-Perez, Sidorov & Gelbukh 2014 (CEUR Vol-1180); Potthast et al. 2010 (COLING, plagdet); PAN 2014 overview; PAN 2025 overview (arXiv 2510.06805).
- Winnowing (Schleimer et al., SIGMOD 2003); Broder 1997 resemblance/containment.
- MOSS / JPlag / Dolos base-code options; Copyleaks and Turnitin template exclusion; Green et al. "Same Difference".
- Wahle et al. 2021/2022; PlagBench (arXiv 2406.16288).

**Model cards:**

- all-MiniLM-L6-v2 (`max_seq_length` 256, trained at 128); all-mpnet-base-v2; bge-small (score range); e5 FAQ (0.7–1.0); sbert BinaryClassificationEvaluator; cross-encoder/stsb-*.

**Extraction:** py-pdf/benchmarks; pdfminer.six, pypdfium2, python-docx docs; Docling tech report (arXiv 2408.09869).

**ASR:** faster-whisper README and v1.2.1 requirements; PyAV 19 changelog; Bag of Hallucinations (arXiv 2501.11378); Open ASR Leaderboard (arXiv 2510.06961); Parakeet-TDT-0.6B-v3 card; kokoro-onnx.

**AI-text detection:**

- Methods: Fast-DetectGPT (arXiv 2310.05130); Binoculars (arXiv 2401.12070).
- Benchmarks: RAID (arXiv 2405.07940); Spotlights & Blindspots (arXiv 2604.16607); arXiv 2603.17522.
- Failure modes: length calibration (arXiv 2611.10901); Liang et al. (arXiv 2304.02819); DIPPER (arXiv 2303.13408).

**Production infrastructure:** FAISS index guidelines and GPU wiki; Qdrant multitenancy, quantization and explore docs; Celery Redis caveats; KEDA scalers; TEI benchmark; E2E L4 ASR benchmark; FastAPI background-tasks docs; MinIO CE status.

*End of design v1.1. Next step after your approval: build in the order of §23, starting with the H0 dependency smoke test and the dataset texts.*
