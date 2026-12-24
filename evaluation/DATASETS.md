# Evaluation data: sources, licences and build plan

Status as of 2026-12-16. This file records:

- where every piece of evaluation data came from;
- its licence, and whether it may be committed to the public repository;
- how the source texts map onto the 15 graded files;
- what a human still has to write.

Everything here was collected by script, so it can be re-fetched. The scripts are in `evaluation/scripts/` and use the standard library only.

## 1. Summary table

"Commit-safe" means the licence allows redistribution in a public GitHub repo (public domain, CC0, CC BY, CC BY-SA with attribution, or similar). Anything else stays in `data_raw/`, which is gitignored and re-fetched by a script.

| Source | Used for | Licence | Commit-safe? | Size here | Location | URL | Retrieved |
|---|---|---|---|---|---|---|---|
| CRS reports R46348, R46231, IN11800, IN11945, IN11598, R46713 (via EveryCRSReport.com) | Originals B, C, D, G, X2, X3 | Public domain (U.S. Government work; CRS notice: "not subject to copyright protection in the United States") | Yes (excerpts) | 6 adapted texts | `dataset_src/originals/` (raw: `data_raw/sources/`) | everycrsreport.com/reports/<ID>.html | 2026-12-16 |
| USDA ERS *Amber Waves* (2021-07 SNAP online; 2021-10 food spending) | Originals E, F | Public domain (USDA) | Yes | 2 texts | same | ers.usda.gov/amber-waves/2021/... | 2026-12-16 |
| ITA India Country Commercial Guide: E-Commerce; Distribution & Sales Channels | Originals A, X1 | Public domain (Dept. of Commerce) | Yes | 2 texts | same | trade.gov/country-commercial-guides/india-ecommerce, ...-distribution-and-sales-channels-0 | 2026-12-16 |
| ITA India CCG: Digital Economy | pitch_02 script | Public domain | Yes | 1 script, 49 words | `dataset_src/speech/` | trade.gov/country-commercial-guides/india-digital-economy | 2026-12-16 |
| English Wikipedia, 44 articles | External KB (R4 source) | CC BY-SA 4.0 | Yes, with `ATTRIBUTION.md` | 44 files, 127,778 words, ~1 MB | `reference_corpus/wikipedia/` | per-article permalinks in `ATTRIBUTION.md` | 2026-12-16 |
| CRS R44603 (USPS parcels), R47227 (EV battery minerals), R46332 (fintech) | KB case sources CS1–CS3 (CS1 is the R5 source) | Public domain | Yes | 3 files, 1,462 words | `reference_corpus/case_sources/` | see file headers | 2026-12-16 |
| LLM texts (claude-opus-5-5) | sub_06; spare AI positive; 10 AI reference docs | Own generation | Yes | 2 + 10 files | `dataset_src/llm/`, `evaluation/ai_ref_domain/ai/` | — | 2026-12-16 |
| PAWS labeled_final (test) | Paraphrase calibration: positives + adversarial hard negatives | "May be freely used for any purpose" (Google); sentences from Wikipedia (CC BY-SA) | Yes (attribute Google + Wikipedia) | 200 pairs (79 / 121) | `data_raw/calibration/paws.jsonl` | huggingface.co/datasets/google-research-datasets/paws | 2026-12-16 |
| APTY (paraphrase types) | Typed paraphrase positives | CC BY-SA 4.0 | Yes | 93 pairs (all positive) | `data_raw/calibration/apty.jsonl` | huggingface.co/datasets/worta/apty | 2026-12-16 |
| STS-B (GLUE stsb, validation) | Graded similarity (raw score kept) | Card defers to the original sources (mixed news / captions / forums) | **No** (unclear) | 200 pairs (47 / 84 / 69 unlabelled middle) | `data_raw/calibration/stsb.jsonl` | huggingface.co/datasets/nyu-mll/glue | 2026-12-16 |
| MRPC (GLUE mrpc, test) | News paraphrase pairs | MSR licence terms | **No** | 100 pairs (68 / 32) | `data_raw/calibration/mrpc.jsonl` | same | 2026-12-16 |
| Synthetic mutations | Calibration of VERBATIM / NEAR_VERBATIM / reorder rules, plus hard negatives | Derived from the KB (CC BY-SA / PD) | Yes (but regenerable) | 300 pairs from 1,221 KB paragraphs | `data_raw/calibration/mutations.jsonl` | `make_mutations.py` | 2026-12-16 |
| MAGE test split, CMV domain | AI held-out set (out of domain) | HF card Apache-2.0; GitHub CC BY 4.0; upstream Reddit text | **No** | 30 docs (15 human / 15 GPT-3.5 or davinci-003) | `data_raw/ai_ref/mage/` | huggingface.co/datasets/yaful/MAGE | 2026-12-16 |
| CRS / ERS excerpts, pre-Nov-2022 | AI held-out set (in-domain human) | Public domain | Yes | 10 docs, 314–468 words | `evaluation/ai_ref_domain/human/` | file headers | 2026-12-16 |
| LibriSpeech test-clean | ASR WER sanity check (read speech) | CC BY 4.0 | Yes | 3 clips, 3.5–12.4 s | `data_raw/asr/` | huggingface.co/datasets/openslr/librispeech_asr | 2026-12-16 |
| EdAcc test (Indian English ×3, Nigerian English ×1) | ASR on accented conversational speech | Card text says "Public Domain, CC-BY-SA 4.0" (ambiguous; treat as CC BY-SA) | Yes as CC BY-SA, but flagged | 4 clips, 3.6–7.6 s | `data_raw/asr/` | huggingface.co/datasets/edinburghcstr/edacc | 2026-12-16 |
| speechocean762 (adults) | ASR on Mandarin-L1 read English | CC BY 4.0 (OpenSLR 101); HF card says Apache-2.0 | Yes | 2 clips, 3.5–4.5 s | `data_raw/asr/` | huggingface.co/datasets/mispeech/speechocean762 | 2026-12-16 |

Total downloaded: **about 13 MB** in `data_raw/`, of which 6.5 MB is the EveryCRSReport index CSV, and ~1 MB in `reference_corpus/`. This is far under the 500 MB budget.

Blocked during collection:

- USDA FAS GAIN reports (India retail / online grocery; ideal topically) and FHWA's urban-freight primer refused or timed out for our generic client. They were **not** worked around and are not used.
- BLS, GAO, congress.gov and transportation.gov return 403 to scripted clients. CRS reports were taken from EveryCRSReport.com, a public mirror, instead.
- Two case sources were dropped after review because each was a topical twin of a graded original: ERS 2024 online grocery (twin of E, the sub_09 negative control) and CRS IN11919 global food prices (twin of G, the sub_11 base). A KB text on the same topic could make a negative control match by paraphrase, which the lexical overlap check cannot see.

## 2. Graded-set source texts and the plan for sub_01 … sub_12

### Construction rules

All "original human" texts are built by `evaluation/scripts/build_originals.py` from `evaluation/originals_spec.json`.

**What the builder may do:**

- copy whole source paragraphs;
- drop sentences;
- remove footnote markers and date stamps;
- apply a small, declared noun-substitution list (e.g. "U.S. companies" → "GreenCart").

The only text not taken from a source is the short section headings. The editor wrote no connecting sentences.

**How this is checked:**

- `evaluation/scripts/verify_adaptations.py` re-reads the raw source copy in `data_raw/sources/`. It currently confirms that **every body sentence of all 10 originals, the pitch_02 script and the 3 case sources is verbatim source text** (after the declared substitutions).
  - It also checks, independently of the footnote rule, that every number in the output occurs in the raw source.
  - The number check caught a real bug in the first build: the CRS footnote-marker regex was turning decimals into "7. percent" and "$1. billion" in E and F. This is now fixed; footnote stripping only applies to CRS sources and no longer touches decimals.
  - The one expected exception is AI-reference doc H09, where two source paragraphs are joined across a page-break sidebar. Its header says so.
- `evaluation/sources_index.tsv` records the exact fetch URL and a SHA-256 prefix of every saved source page. Paragraph indices are positional, so a re-fetched page that has changed (trade.gov pages are revised yearly) must be checked against these hashes before rebuilding.
- `evaluation/scripts/check_overlap.py` shows **no unplanned shared run of ≥ 10 tokens** between any two dataset texts, or between dataset texts and the KB. The only flagged pair is the planned B ↔ pitch_01.

**What the check found and fixed:** it caught one real problem. ERS's 2024 article (an earlier case source) repeated a SNAP-pilot sentence of original E almost word for word, which would have made the negative control sub_09 match the KB. That case source was later dropped altogether (see §1).

### Inventory (`dataset_src/originals/`)

| ID | Words | Source (publisher, date) | Content | Used in |
|---|---|---|---|---|
| A | 440 | ITA, India CCG E-Commerce (2026 revision) | India e-commerce demand, channel strategy | not used (post-2022, swapped out) |
| B | 429 | CRS R46348 (2020-05) | Perishable produce supply chain disruption | sub_03, pitch_01 |
| C | 485 | CRS R46231 (2020-02) | EV options, charging levels, battery life | sub_04 |
| D | 466 | CRS IN11800 (2021-11) | Supply chain bottlenecks: demand shift, port gates, driver detention time | sub_07 (sub_08 paraphrases it) |
| E | 463 | USDA ERS (2021-07) | Online grocery purchasing growth (SNAP online pilot) | sub_09 |
| F | 474 | USDA ERS (2021-10) | Shift of food spending from away-from-home to at-home | sub_10 |
| G | 409 | CRS IN11945 (2022-06) | Food price inflation, drivers, policy | sub_11 |
| X1 | 366 | ITA, India CCG Distribution (2025/26 revision) | Distribution tiers, franchising | not used (post-2022, swapped out) |
| X2 | 518 | CRS IN11598 (2021-02) | Zero-emission trucks, drayage | sub_02 |
| X3 | 440 | CRS R46713 (2021-03) | India's mandi / APMC system and the 2020 farm laws | sub_01, sub_12 |

A and X1 come from trade.gov pages revised after 2022. To keep every "human" original
clearly older than ChatGPT, they were replaced by the spares X3 and X2. The mapping is
`ORIGINAL_FOR` in `scripts/build_dataset.py`.

### File-by-file mapping (as built)

"Template" means the hand-written case prompt plus its 3 references
(`dataset_src/case_prompt.md`), placed at the start of the file. Exact spans for every
planted relation are in `sample_submissions/dataset_manifest.json`.

| File | Built from | Expected risk |
|---|---|---|
| sub_01.pdf | template + X3 | HIGH in the full batch (sub_12 copies all of it), LOW in S4 |
| sub_02.pdf | template + X2, with sub_01's 2nd paragraph (about 100 words) inserted after X2's 2nd paragraph (R1) | HIGH |
| sub_03.pdf | template + B; B's 3rd paragraph is the pitch_01 script (R6) | MEDIUM (LOW in S4) |
| sub_04.pdf | template + C, laid out with running header, footer and page numbers | LOW |
| sub_05.pdf | 0 bytes | UNABLE_TO_ASSESS (`EMPTY_FILE`) |
| sub_06.pdf | template + `dataset_src/llm/sub_06_llm_report.md` (LLM-written) | MEDIUM |
| sub_07.docx | D, no template (R3 source) | HIGH |
| sub_08.docx | `dataset_src/sub_08_paraphrase.md`, the author's hand-written paraphrase of D, paragraphs reordered, no template (R3) | HIGH |
| sub_09.docx | template + E | LOW |
| sub_10.docx | template + F | LOW |
| sub_11.docx | template + G, with the Wikipedia *Dark store* paragraph inserted verbatim after G's 1st paragraph (R4) and the author's paraphrase of the CS1 passage (`dataset_src/sub_11_kb_paraphrase.md`) inserted two paragraphs later (R5) | MEDIUM |
| sub_12.docx | sub_01's full content as DOCX (R2) | HIGH |

Both passages in sub_11 stay under 80 words and are kept apart by G's own paragraphs.
If they were adjacent they would merge into one longer passage, and sub_11 would go to
HIGH.

The hand-written paraphrase in sub_08 keeps some of D's phrasing in its 2nd and 3rd
paragraphs and rewords the 1st and 4th thoroughly. That mix is realistic. The
evaluation uses it to compare the engine with a word-overlap baseline sentence by
sentence (EVALUATION.md).

### Speech scripts (`dataset_src/speech/`)

- **`pitch_01_script.md`**: exactly sub_03's paragraph 3 (about 70 words, ≈ 28 s at 150 wpm, US voice `af_heart`). The build script should read the paragraph from B, not from this copy, so the two can never drift apart.
- **`pitch_02_script.md`**: an original pitch adapted from a public-domain source used nowhere else (ITA India CCG Digital Economy). It is 3 verbatim sentences, 49 words, ≈ 19–20 s, intended for the UK voice `bm_george` with noise at 10 dB SNR. `check_overlap.py` shows it shares nothing with any graded text or KB file beyond the stock phrase "the Unified Payments Interface (UPI)".
- **pitch_03** is silent and needs no text.

### LLM documents (`dataset_src/llm/`)

| File | Use | Words | Header |
|---|---|---|---|
| `sub_06_llm_report.md` | Full case-answer report for sub_06 | 671 | `author: llm:claude-opus-5-5`, with prompt and date |
| `llm_spare.md` | Spare AI positive (executive summary), because sub_12 became a full copy of sub_01 in v1.1. **Not** used in the AI held-out set, because it shares the case and figures with sub_06 and would leak the graded positive into threshold setting | 664 | same |

## 3. Calibration and evaluation corpora

### 3.1 Paraphrase / plagiarism calibration

Survey: licences were read from the HF API, dataset cards, the Zenodo API and GitHub LICENSE files on 2026-12-16.

| Corpus | Licence | Size | What it gives us | Commit? |
|---|---|---|---|---|
| **PAWS** (labeled_final) | "May be freely used for any purpose"; text from Wikipedia | 108k pairs | Adversarial word-swap negatives with high lexical overlap. These are the best stress test for a cosine-only PARAPHRASE rule | Yes |
| MRPC | MSR licence | 5.8k | News paraphrases | No |
| STS-B | Mixed upstream sources | 8.6k, graded 0–5 | Graded similarity, useful for the null distribution and threshold curves | No |
| Quora Question Pairs | Quora terms, non-commercial | 404k | Short question duplicates. Off-genre; skipped | No |
| PAN-PC-09 / 10 / 11 | CC BY 4.0 (Zenodo 3250083 / 3250123 / 3250095) | 1.7–2.4 GB zips | Gold standard for document-level text alignment and plagdet | Licence yes, size no. Not downloaded |
| PAN13/14 text alignment | No licence field (Zenodo 3715980 / 3716022) | 29 MB / 12 MB | Alignment with obfuscation types | No (unclear). Not downloaded |
| Webis-CPC-11 | CC BY 4.0 (Zenodo 3251771) | 19.5 MB | 7.8k crowd-sourced *passage-level* paraphrases (passages, closest to our sub_08 case) | Yes. Next step: add ~50 pairs |
| Webis Text Reuse Corpus 2012 | CC BY-SA 4.0 (Zenodo 1341602) | 121 MB | Essays written with real text reuse | Yes. Not downloaded |
| Wahle et al., machine-paraphrased plagiarism (Zenodo 3608000; HF `jpwahle/machine-paraphrase-dataset`) and "Are neural LMs good plagiarists" (Zenodo 4621403) | CC BY 4.0 | 200k / 262k | Machine-paraphrased (SpinBot, GPT-3 and so on) single texts **with labels, not source–paraphrase pairs** | Card yes, though the underlying text is arXiv / Wikipedia / theses. Not used for pair calibration |
| PlagBench (2024) | No LICENSE in the GitHub repo; full set by e-mail only | 46.5k in the paper | LLM-generated verbatim / paraphrase / summary plagiarism | No |
| APTY (2024) | CC BY-SA 4.0 | 575 | Paraphrases annotated with paraphrase type | Yes |
| ETPC | `unknown` | ~5k | Typed paraphrases | No |

**Downloaded** by `fetch_calibration.py` into `data_raw/calibration/` (JSONL: `{a, b, label, source, kind[, score]}`):

| Corpus | Pairs | Positives | Negatives | Notes |
|---|---|---|---|---|
| PAWS | 200 | 79 | 121 | |
| APTY | 93 | 93 | 0 | |
| STS-B | 200 | 47 (score ≥ 4) | 84 (score ≤ 2) | The other 69 keep `label: null` and the raw `score` |
| MRPC | 100 | 68 | 32 | |

The licence-clean core (PAWS + APTY) is 293 pairs. STS-B and MRPC are local-only extras.

**Synthetic mutations** (`make_mutations.py`, seed 2026) produce 300 labelled pairs from 1,221 KB paragraphs of 40–160 words, in `data_raw/calibration/mutations.jsonl`:

| Label | Mutation type | Pairs |
|---|---|---|
| Positive | verbatim | 30 |
| Positive | partial_copy (50–70% of sentences embedded after unrelated text) | 30 |
| Positive | deletion (20% of words) | 30 |
| Positive | sentence_shuffle | 30 |
| Positive | number_to_words | 30 |
| Positive | synonym_swap (built-in 100-word table, ≥ 3 swaps) | 30 |
| Positive | light_paraphrase (synonyms + shuffle + 10% deletion) | 30 |
| Negative | **hard_negative_same_topic** (from another document, highest content-word Jaccard) | 60 |
| Negative | random_negative | 30 |

WordNet is not used, to keep the script stdlib-only. The synonym table can be swapped for WordNet later.

### 3.2 AI-detection held-out reference set (§19.2)

**Exclusions follow the detector's model card.** The MVP detector `tabularisai/ai-text-detection` lists these training sources: RAID, artem9k/ai-text-detection-pile, tabularisai/oak, andythetechnerd03/AI-human-text, NicolaiSivesind/human-vs-machine, Roxanne-WANG/AI-Text_Detection (SeqXGPT) and Varun53/AI_text_detection. Following them through:

- the artem9k pile contains **HC3, Reddit WritingPrompts, GPT-2 WebText output and IvyPanda essays**;
- andythetechnerd03 contains **PERSUADE** essays: tens of thousands of hits for the PERSUADE prompts "Face on Mars" and "Electoral College".

So HC3, Ghostbuster (IvyPanda essays, WritingPrompts), PERSUADE and OUTFOX (built on PERSUADE) are **excluded** as contaminated, along with RAID.

| Dataset | Verdict |
|---|---|
| M4 / M4GT-Bench | No licence; Google Drive / gated |
| DetectRL | No licence; viewer broken |
| TuringBench | News copyright |
| MGTBench | Not verified |

None of these were used.

**Assembled** by `fetch_ai_ref.py`: **50 documents, 25 human / 25 AI**, manifest at `data_raw/ai_ref/manifest.jsonl`.

| Part | Human | AI | Lengths | Location | Commit? |
|---|---|---|---|---|---|
| MAGE CMV (argumentative, out of domain) | 15 `cmv_human` (Reddit r/ChangeMyView, pre-2022) | 15 by gpt-3.5-turbo / text-davinci-003 (continuation, topical, specified) | ≥ 200 words; median 273 human / 244 AI | `data_raw/ai_ref/mage/` | No |
| In-domain business / policy prose | 10 public-domain CRS / ERS excerpts, all published **before Nov 2022**, from paragraphs not used in the graded set | 10 LLM-written (claude-opus-5-5) texts on the same topics in the same "policy brief" register (prompts in headers) | Human 314–468 words; AI 270–294 words | `evaluation/ai_ref_domain/` | Yes |

The in-domain part matches the graded set's genre, so it is the better guide for threshold choice. The MAGE part shows how the detector behaves on texts written by older models.

Caveats:

- The in-domain human docs come from the same CRS/ERS reports as several originals, though from different paragraphs. Thresholds tuned on them may fit that register.
- The in-domain AI docs are shorter (about 280 words) than the human ones (about 360). Length is a confound, so report results by length as well.
- MAGE labels are inverted in the source (1 = human); the manifest uses 1 = AI.
- 40–60 docs gives a wide AUROC confidence interval, so report it with a bootstrap CI.
- No claude-family or 2025–26 model text is in the MAGE part, which is the "unseen frontier model" risk of §12.

### 3.3 ASR (real human speech)

Survey of real-speech corpora:

| Corpus | Licence | Access | Verdict |
|---|---|---|---|
| LibriSpeech | CC BY 4.0 | HF rows API | Used |
| Mozilla Common Voice | CC0 | Since Oct 2025 only via **Mozilla Data Collective** (account + terms); the HF `common_voice_17_0` repo is emptied | Not used |
| VCTK | CC BY 4.0 | HF repo is script-based; fetch from Edinburgh DataShare if needed | Not used |
| **EdAcc** | Card says "Public Domain, CC-BY-SA 4.0" | HF; 631 Indian-English test rows | Used |
| **AI4Bharat Svarah** | CC BY 4.0 | Gated on HF (token + contact sharing) | Not downloaded |
| L2-ARCTIC | CC BY-NC 4.0 | Download form | No |
| Speech Accent Archive | CC BY-NC-SA | — | No |
| AfriSpeech-200 | CC BY-NC-SA 4.0 | — | No |
| speechocean762 | CC BY 4.0 / Apache-2.0 | HF | Used |

**Downloaded** by `fetch_asr_clips.py`: 9 clips, 2.1 MB, all ≤ 15 s, in `data_raw/asr/`. Reference transcripts are in `data_raw/asr/manifest.jsonl`.

| Clip | Speaker | Length | Notes |
|---|---|---|---|
| `libri_01` – `libri_03` | 3 speakers, read speech (LibriSpeech) | 3.5 / 7.8 / 12.4 s | |
| `edacc_in_01` – `edacc_in_03` | Indian English, conversational | 3.6 / 5.9 / 7.6 s | Contains "uh", which the reference keeps, so use the jiwer normaliser |
| `edacc_ng_01` | Nigerian English | 5.6 s | Spelled-out participant ID |
| `so762_01`, `so762_02` | Mandarin-L1 adults reading English | 3.5 / 4.5 s | |

Transcripts are upper-case and unpunctuated. Compute WER with and without the Whisper English normaliser (§19.2).

**Note for the build script:** the pipeline ingests MP4. Mux each clip over a still slide with `imageio-ffmpeg`: `ffmpeg -loop 1 -i slide.png -i clip.wav -shortest -c:v libx264 -tune stillimage -c:a aac out.mp4`. Then run the same WER check through the MP4 path. Add the LibriSpeech/EdAcc/speechocean762 attribution to the README if the MP4s are committed.

### 3.4 Edge-case fixtures (§18.6): how to create each

Almost all can be generated in `tests/edge_cases/` by a pytest fixture script on Windows with pip-only packages: reportlab, pypdf, python-docx, Pillow, numpy, imageio-ffmpeg (which bundles a static ffmpeg), and msoffcrypto-tool.

| Fixture | Recipe | Needs special tool? |
|---|---|---|
| MP4 with no audio stream | `ffmpeg -f lavfi -i color=c=white:s=640x360:d=5 -an -c:v libx264 noaudio.mp4` (ffmpeg path from `imageio_ffmpeg.get_ffmpeg_exe()`) | No |
| Noise-only MP4 | numpy white noise → `wave` (stdlib) WAV → mux as above | No |
| Low-volume speech (peak −40 dBFS) | Scale a TTS WAV by 10^(−40/20)/peak → mux | No |
| Truncated MP4 | Write the first 60% of a valid MP4's bytes (stdlib). With the default moov-at-end layout, this gives CORRUPTED | No |
| Random-bytes `.mp4` | `os.urandom(50_000)` | No |
| 6-second clip, < 15 words | TTS of one 10-word sentence → mux | No |
| Encrypted PDF | pypdf: `w = PdfWriter(clone_from=src); w.encrypt(user_password="x", owner_password="y", algorithm="AES-256")`. Also add an owner-password-only variant (empty user password), which should still open | No |
| Scanned image-only PDF | Pillow: render text onto an image (`ImageDraw.text`), add slight rotation/noise, `img.save("scan.pdf")` (Pillow writes PDF directly). Or reportlab `drawImage` | No |
| `(cid:)` font PDF | reportlab with an embedded TTF, then use pypdf to delete `/ToUnicode` from every font dictionary in page `/Resources`. pdfminer then emits `(cid:NN)` | No (a few lines of pypdf) |
| `.pdf` that is really a DOCX | Copy a DOCX's bytes to `fake.pdf` | No |
| Legacy `.doc` | **Real file:** LibreOffice `soffice --headless --convert-to doc x.docx` (not pip). **pip-only fallback:** an OLE2 stub, i.e. the CFB magic `D0 CF 11 E0 A1 B1 1A E1` plus padding. Enough to test the "unsupported legacy format" path, but not a parseable document. Commit the generated real file once, so tests do not need LibreOffice | **Yes, for a real .doc** |
| Password-protected `.docx` | `msoffcrypto-tool` (pip, pure Python, OOXML encryption supported since v5): `msoffcrypto-tool -e -p secret in.docx locked.docx`. The output is an OLE2/CFB container, so sniffing must detect it as ENCRYPTED, not as a ZIP | pip package only |
| DOCX with text only in tables / text boxes | python-docx tables. Text box: inject a `w:txbxContent` (VML/DrawingML) fragment with `OxmlElement` / lxml, because python-docx has no text-box API | No |
| Tracked changes | Inject `w:ins` / `w:del` run wrappers with author/date attributes via `OxmlElement` | No |
| 1-word DOCX; Hindi DOCX | python-docx. For Hindi, use a CC BY-SA paragraph from Hindi Wikipedia (attribute it) or a public-domain Government of India text whose status has been checked; do not machine-translate | No |
| Quote-wrapped copy with fake citation | python-docx: a paragraph of a KB text in quotation marks, followed by "(Sharma, 2021)" | No |
| Same stem `x.pdf` + `x.docx`; nested folder; stray `notes.json`; empty dir; single-file dir; template-only doc; 3 byte-identical files; ring of 3 | stdlib (`shutil.copy`, `pathlib`) plus the builders above | No |

Only the real legacy `.doc` needs a tool outside pip. Committing that one generated file avoids the dependency.

## 4. Hand-written texts (done)

The author wrote these by hand, without AI help. They are used as written, typos
included:

1. **`dataset_src/case_prompt.md`**: the shared case prompt (Case / Question /
   Instructions) and 3 references. It is the template in 9 files.
2. **`dataset_src/sub_08_paraphrase.md`**: a 392-word paraphrase of original D, with
   its paragraphs reordered.
3. **`dataset_src/sub_11_kb_paraphrase.md`**: a 74-word paraphrase of the CS1 passage.

`dataset_manifest.json` records them as `human`, and `placeholders_present` is
`false`.

## 5. Risks

- **AI-written government text.** Every original used in the graded set was published
  between Feb 2020 and Jun 2022. A and X1 (2025/26 revisions) were swapped out for
  that reason. The pitch_02 script still comes from a 2025/26 page. It is 49 words,
  below the 200-token minimum for an AI verdict, so it cannot affect any AI result.
- **Formulaic register.** CRS/ERS prose is impersonal and formulaic, which is the kind of text detectors over-flag (§12 caveats). Treat any ELEVATED score on an original as a finding for the failure analysis, not as a bug in the data.
- **Memorisation.** Public CRS reports and Wikipedia are almost certainly in LLM pre-training data. A perplexity-based signal (the Fast-DetectGPT stretch goal) may score them as low-perplexity, i.e. AI-like. The ModernBERT classifier is less exposed, but not immune. This is a candidate failure case (§19.5).
- **External search finds the real sources.** With `online: auto`, Tavily or Wikipedia search can find trade.gov, everycrsreport.com and ers.usda.gov. The negative controls sub_04/09/10 would then show *external* matches to their true source and could become MEDIUM or HIGH. Options:
  - run the graded S5 batch with `--offline` (KB only) for the headline numbers;
  - or add the source URLs to a documented allow-list ("known synthetic-dataset sources");
  - or report the external hits honestly as true positives against the web.

  This must be decided before EVALUATION.md is written.
- **Detector contamination.** The AI reference set avoids every dataset named on the detector's card, and those datasets' constituents. NicolaiSivesind/human-vs-machine is gated and was not inspected. MAGE CMV could, in principle, be inside the artem9k pile; that was not verified.
- **Licence edge cases.**
  - The Wikipedia files are unchanged plain-text extracts redistributed under CC BY-SA 4.0. Keep `ATTRIBUTION.md` next to them, and note in the README that `reference_corpus/wikipedia/` is CC BY-SA while the code licence differs.
  - EdAcc's card wording ("Public Domain, CC-BY-SA 4.0") is ambiguous; treat it as CC BY-SA and attribute.
  - The MAGE card and repo disagree (Apache-2.0 vs CC BY 4.0) over Reddit text, so it stays in `data_raw/`.
  - PAWS is free to use, but its sentences are Wikipedia text (CC BY-SA), so attribute both if committed.
  - CRS reports may embed third-party material. Only CRS-authored prose was used; quotations in X3 are attributed in the text.
- **Topical twins in the KB (semantic, not lexical).** `check_overlap.py` only sees shared wording.
  - Original C (sub_04, a LOW control) is about EVs, and the KB holds six EV Wikipedia articles plus CS2 on EV battery minerals.
  - Spare X3 overlaps in topic with the *Agricultural produce market committee* article.
  - On the first engine run, embed originals × KB and list every PARAPHRASE / PARAPHRASE_SUSPECT hit. Anything above the counted threshold on C would turn a negative control into a false external match; fix it by removing that KB file, not by tuning.
- **Loose theme fit.** B, E, F and G are U.S.-specific (SNAP, CPI, H-2A visas, U.S. ports). That is the price of not rewriting human text: only noun swaps were allowed. The texts are on theme (perishables, online grocery, food spending, prices) but read as U.S. evidence quoted by a student. This is acceptable for a synthetic set, but worth one sentence in the README.
- **Wikipedia drift.** Articles change. Everything is pinned by revision ID; the R4 anchor uses Dark store revision 1364091527.
- **Small n.** 50 AI-reference docs and ~600 calibration pairs give wide intervals. Report confidence intervals rather than point estimates.

The data for the independent evaluation (Clough & Stevenson, Webis-CPC-11, PAN 2013/2014, DACTYL) is described in `evaluation/independent/PLAN.md` and `RETEST_PLAN.md`. It must not be used for tuning.

## 6. Reproduce / next steps

```bash
python -I evaluation/scripts/build_reference_kb.py     # 44 Wikipedia articles + ATTRIBUTION.md
python -I evaluation/scripts/build_originals.py        # originals + case sources from data_raw/sources
python -I evaluation/scripts/verify_adaptations.py     # every sentence verbatim?
python -I evaluation/scripts/check_overlap.py          # no unplanned overlaps?
python -I evaluation/scripts/fetch_calibration.py      # PAWS / APTY / STS-B / MRPC subsets
python -I evaluation/scripts/make_mutations.py         # 300 synthetic pairs
python -I evaluation/scripts/fetch_ai_ref.py           # 50-doc AI held-out set
python -I evaluation/scripts/fetch_asr_clips.py        # 9 real-speech clips
```

`data_raw/sources/` itself is re-fetched with `fetch_source_text.py <slug> <url>`. The exact URLs and content hashes are in `evaluation/sources_index.tsv`.

Next steps:

1. The human writes the three texts in §4.
2. `scripts/build_dataset.py` turns `dataset_src/` into the 15 files and the manifest. Use the anchors given in §2.
3. Do not add Webis-CPC-11 to calibration: it is now independent test data.
4. Decide the online-search policy for the graded run (see §5).
5. Generate `tests/edge_cases/` from the recipes in §3.4.
