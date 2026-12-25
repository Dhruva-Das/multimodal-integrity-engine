# Multimodal Submission Integrity Engine

Checks a batch of case-competition submissions (`PDF`, `DOCX`, `MP4`, `MP3`, `WAV`) for peer copying across modalities (e.g., a pitch video reading from another team's written report), overlap with external sources (local reference corpus plus optional web search), and AI-generated prose (advisory only).

For each submission, the engine outputs a structured JSON report and a compact Markdown report for human review. Every flagged match includes both passages side by side, source locations (page, paragraph, and line numbers for documents; timestamps for audio/video), and the rule that triggered it. Everything runs locally on CPU using open-source models—no paid APIs required.

## Quick start

Requires Python 3.10–3.13 (tested on 3.12 across Windows 11 and Linux). A virtual environment is recommended:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux / macOS
pip install -r requirements.txt

python run_integrity_check.py --input_dir ./sample_submissions --output_dir ./reports
```

The first run downloads ~2.5 GB of model weights from Hugging Face into `server/ML_MODELS/`. If you need to run offline, prefetch them beforehand with `python scripts/download_models.py`. Subsequent runs reuse the downloaded models along with the extraction and embedding cache in `.cache/`; on a laptop CPU, the 15-file sample batch finishes in roughly 1.5 minutes once cached.

`requirements.txt` pins the CPU build of PyTorch. If you have an NVIDIA GPU, install the CUDA build of `torch` instead—the engine will detect it automatically and upgrade Whisper to `large-v3-turbo`.

## Outputs

Running the CLI writes the following into `--output_dir`:

| File | Description |
|---|---|
| `<file>.json` | Per-submission report (`document_id`, `total_integrity_risk`, `scores`, `peer_matches`, `multimodal_matches`, `explanations`, plus external matches, suspects, AI assessment, flags, and exclusions) |
| `<file>.md` | Reviewer-oriented Markdown view with matched terms bolded |
| `summary.json`, `summary.md` | Batch overview table plus connected clusters of mutually overlapping files |
| `similarity_matrix.csv` | Pairwise proportion of each document matched against every other document |
| `run_manifest.json` | Code version, model revisions, active thresholds, and stage timings for reproducibility |
| `highlighted/` | Annotated copies of PDF/DOCX files with matched passages highlighted (only when `--annotate` is passed) |

`total_integrity_risk` takes one of four values: `LOW`, `MEDIUM`, `HIGH`, or `UNABLE_TO_ASSESS` (added for corrupt, empty, encrypted, or speechless files, with the specific failure code recorded in `issues`).

## CLI options

| Flag | Behavior |
|---|---|
| `--template FILE` | Case prompt or shared boilerplate to mask out (repeatable). If omitted, blocks appearing in at least 4 submissions are masked automatically |
| `--reference_dir DIR` | Local corpus for external similarity (default: `reference_corpus/`) |
| `--offline` | Disable web search and score strictly against the local corpus (also controlled by `INTEGRITY_OFFLINE=1`) |
| `--no-ai` | Skip AI-likelihood scoring to reduce runtime and RAM usage |
| `--asr-fast` | Use Whisper `base` instead of `small` |
| `--verify` | Re-score borderline paraphrase candidates with a cross-encoder (slower) |
| `--annotate` | Export highlighted PDF/DOCX copies to `highlighted/` |
| `--config FILE` | YAML file overriding default thresholds (see `server/config/default.yaml`) |
| `--workers N` | Worker processes for file extraction (default: `2`; `0` runs inline) |
| `--no-cache` | Bypass reading and writing `.cache/` |

If teams submit multiple files (e.g., a written report and a pitch video), drop a `submitters.csv` (`file,submitter_id`) into `--input_dir`. Files sharing a `submitter_id` are never matched against each other.

### Optional web search

External checks always run against `reference_corpus/`. Web search is added when `.env` (copied from `.env.example`, gitignored) has a `TAVILY_API_KEY`, a `WIKIPEDIA_USER_AGENT_CONTACT` (your own URL or email, which Wikipedia requires for a usable request rate), or both. It sends short phrases from each submission to those services. With neither set, the reports say that the web was not searched. If a search fails, the affected submission is flagged `WEB_SEARCH_INCOMPLETE`. Responses are cached under `.cache/web`.

### HTTP API & Docker

The pipeline is also wrapped in a lightweight FastAPI service:

```bash
cd server && python app.py         # Swagger UI at http://127.0.0.1:8080/docs
```

| Endpoint | Purpose |
|---|---|
| `POST /v1/batches` | Multipart upload of `files` (and optional `template`); returns a batch ID (`202`) |
| `GET /v1/batches/{id}` | Job status |
| `GET /v1/batches/{id}/summary` | Batch summary |
| `GET /v1/batches/{id}/reports/{document_id}?format=json\|md` | Individual report |
| `GET /health` | `200` when the job database and batch runner are up, otherwise `503` |

Set `AI_AUTH_TOKEN` in `.env` to enforce `Authorization: Bearer <token>`. To run in a container on port 8080, use `docker compose up --build`. The port is published on localhost only, and models, batches and the cache are kept in mounted folders on the host.

Batches are queued in SQLite (`data/batches/jobs.db`) and run one at a time. If the server is killed, waiting batches are kept and the one that was running starts again about 30 seconds after the last heartbeat. A crashed batch gets three attempts in total; bad input and timeouts are not retried. Each attempt writes to its own folder, and reports are served only once the batch is done. This makes the queue durable on one machine. Running several machines needs the broker and shared database described under scaling.

## Pipeline architecture

```
discover -> extract -> normalise & segment -> mask shared text -> embed
         -> match (peers + external) -> AI likelihood -> score & risk -> reports
```

1. **Discovery.** File types are sniffed via magic bytes rather than extensions, so a `.docx` renamed to `.pdf` still parses cleanly. Exact file duplicates are caught immediately via SHA-256.

2. **Extraction.** Every file is parsed in an isolated worker process with a timeout so a single malformed submission cannot stall or crash the batch.
   - *PDF:* `pdfminer.six` extracts text alongside bounding boxes so matches cite exact page, paragraph, and line numbers; repeated headers, footers, and page numbers are stripped. Broken files fall back to `pypdfium2`, and scanned/image-only pages go through RapidOCR.
   - *DOCX:* Direct XML traversal covering paragraphs, tables, headings, footnotes, and text boxes, using Word's recorded page breaks where present.
   - *Audio/Video:* PyAV decodes the audio stream, followed by a quick probe ladder that short-circuits on `NO_AUDIO_STREAM`, `SILENT_AUDIO`, or `NO_SPEECH` before invoking ASR. Valid tracks are transcribed with `faster-whisper` using VAD and word-level timestamps. Known Whisper silence hallucinations (e.g., *"thank you for watching"*, repetitive loops) are filtered and logged.

3. **Normalisation & segmentation.** Text is split into sentences via `pysbd`. Alongside the display text, the engine builds a normalised matching view—lowercased, numbers normalised to match spoken transcripts, inline citations and filler words stripped—so audio transcripts align directly against written prose. Downstream stages operate over three granularities: individual sentences (the evidence unit), rolling windows of up to 3 sentences (retrieval), and overlapping ~240-token chunks.

4. **Shared-text masking.** Case-competition submissions routinely paste the same prompt, rubric, or shared references. Masking strips explicit `--template` text, blocks repeated across 4+ submissions, attributed quotes, and short boilerplate. Masked spans are omitted from the similarity denominator and explicitly listed in the report rather than silently dropped. In our ablations, turning this step off collapses pair precision on the sample batch from `1.00` to `0.13`.

5. **Embedding & indexing.** Sentences and windows are embedded with `sentence-transformers/all-MiniLM-L6-v2` (384-d, L2-normalised so inner product equals cosine similarity) and indexed in FAISS `IndexFlatIP`. Retrieval uses `range_search` instead of fixed `top-k`—when several submissions share similar phrasing, fixed `top-k` fills up quickly and crowds out genuine matches. Word-shingle hashing runs in parallel to catch short verbatim overlaps that dense embeddings occasionally smooth over. Self-matches and same-submitter files are filtered out.

6. **Alignment & classification.** Each query sentence is aligned to its best counterpart (either a single sentence or two adjacent sentences) in candidate sources without enforcing document order, catching reordered paraphrases. Pairs are labelled using cosine similarity plus lexical features (3-gram containment, Jaccard, Levenshtein) into `VERBATIM`, `NEAR_VERBATIM`, `PARAPHRASE`, and `PARAPHRASE_SUSPECT` (reported for visibility, excluded from scores). To keep topically similar documents from accumulating noise, any paraphrase below `0.88` cosine only counts if a neighbouring sentence also aligns within the same region of the source. Between two submissions, a match on meaning alone also needs some shared wording, or has to cover at least 70% of the text, because honest answers to one question often say the same thing. Adjacent counted hits are merged into passages. Cross-modal matching runs through the exact same alignment path against transcript sentences.

7. **External similarity.** Runs the same matching logic against the local corpus (44 pinned CC BY-SA Wikipedia articles and 3 public-domain CRS reports) plus web results fetched from distinctive document phrases.

8. **AI-generation likelihood.** Combines two open signals via a logistic calibrator (`server/config/ai_calibration.json`): sliding 512-token windows from `tabularisai/ai-text-detection` and a Fast-DetectGPT-style curvature score from `Qwen/Qwen2.5-0.5B` (falling back to the classifier alone if the Qwen weights are unavailable). Only unmasked student prose is scored—templates, tables, and quotes are excluded. The detector abstains under 200 tokens and on non-English text, notes when the two signals strongly disagree, and returns `null` below 50 tokens.

9. **Scoring & risk tiers.** Peer and external similarity percentages represent the fraction of unmasked document words covered by counted matches.
   - `HIGH`: ≥ 35% overall similarity, or an ≥ 80-word matched passage with ≥ 15% overall similarity.
   - `MEDIUM`: ≥ 10% overall similarity, an ≥ 40-word matched passage, or an elevated AI score across ≥ 300 tokens.
   - `LOW`: everything else.

   Every rule that fired is written into `explanations`. By design, AI likelihood alone can never escalate a submission to `HIGH`.

## Evaluation summary

Full methodology, ablations, and failure post-mortems are in [EVALUATION.md](EVALUATION.md).

**Independent data.** The frozen engine was tested on public datasets that played no part in building or tuning it, with one completed run per test and a [plan](evaluation/independent/PLAN.md) published first. Two weaknesses it found were then fixed and [re-tested](evaluation/independent/RETEST_PLAN.md) on texts it had not used:

| Check | Result (95% interval) |
|---|---|
| Copied student answers flagged | 96% (88–99) |
| Reworded passages traced to their source | 79% (74–83) |
| Unrelated passages flagged | 0 of 300 |
| *Re-test:* honest essays on the same topic flagged | **21% (17–26), a known weakness**; 45% before the fix |
| *Re-test:* reworded classmate caught | 75% (70–80); 79% before the fix |
| *Re-test:* LLM essays called AI | 73% (67–78); 57% before the fix |
| *Re-test:* essays by English learners called AI | 1.6% (0.6–4.0); 0.8% before the fix |

The first three rows were measured before the fixes. The rule for outside sources has not changed since.

**Development set.** The engine was built against these 15 files, so read the numbers as a regression check, not as expected accuracy. Running `python evaluation/evaluate.py` offline against `sample_submissions/dataset_manifest.json` gives:

| Check | Result |
|---|---|
| Risk verdicts across all scenario runs | 31 / 32 correct |
| Pair-level copying detection (15-file batch) | Precision `1.00`, Recall `1.00` |
| Planted passage localisation (copy, Wikipedia, CRS paraphrase, pitch) | `1.00` precision & recall on all 4 |
| Word recall on hand-written paraphrase (`sub_08`) | `51%` (vs. `8%` for lexical 3-gram baseline) |
| AI detector on 70-text held-out reference set | AUROC `0.986` |
| ASR normalised WER (clean + 10 dB SNR noisy clip) | `0.00` on both |

The sole verdict miss is `sub_06` (an LLM-generated report that both open AI detectors score as human); see `EVALUATION.md` for the breakdown.

## Sample dataset

`sample_submissions/` holds 15 files (6 PDF, 6 DOCX, 3 MP4) built via `python scripts/build_dataset.py` from sources in `dataset_src/`. Originals are public-domain U.S. government texts (CRS, USDA, ITA). To avoid contaminating the AI detector ground truth, the shared case prompt (present in 9 files) and both paraphrases were written manually without AI assistance. One file (`sub_06`) is deliberately LLM-generated. Audio tracks were synthesized with `kokoro-onnx` (one clean, one with 10 dB SNR background noise, one silent).

All planted relations and ground-truth spans are documented in `sample_submissions/dataset_manifest.json`, with source attributions in `evaluation/DATASETS.md`.

## Scaling to 10,000 submissions

The current prototype runs on a single machine, one batch at a time. Handling 10,000 submissions (assuming ~20-page PDFs plus 5-minute pitch videos) arriving in a pre-deadline spike doesn't require rewriting the core library—it mostly changes how work is queued and split across hardware.

**Where the actual bottleneck is:** 10k documents at 20–60 chunks each produces 0.2–0.6M chunks. At 384-d float32, the entire embedding matrix is only 0.3–0.9 GB (and a quarter of that in `int8`). An exact all-pairs matrix multiply at that size takes seconds on a single GPU or a few minutes on a beefy CPU node. Vector search isn't the problem; the real bottlenecks are hundreds of audio-hours of ASR, AI-detector forward passes, OCR on scanned PDFs, and ingress bandwidth during the deadline rush.

**Target architecture:**

```
client -> presigned upload (object storage) -> stateless FastAPI -> Postgres (state/results)
       -> RabbitMQ -> stage-specific worker pools (scaled on queue depth):
            CPU: parse / OCR | GPU: ASR, embed, AI scoring | CPU: align + report
       -> ANN vector index (incremental) + object storage (reports & artifacts)
```

Key design choices for that scale:

- **Two-phase checking.** As submissions arrive, an approximate nearest-neighbour index (Qdrant or FAISS HNSW) checks them against everything received so far, prior years' archives, and the external corpus to return a provisional report within minutes. Once the deadline closes, a single exact FAISS sweep catches reverse-order matches (where an earlier submission only gets flagged after a later one copies it) without ANN recall loss.
- **Keep GPUs strictly on GPU-bound stages.** Whisper `large-v3-turbo`, embedding, and AI scoring run on autoscaling GPU workers that scale to zero outside submission windows. Extraction, masking, alignment, and report generation stay on cheap CPU workers.
- **Idempotent stages & candidate pruning.** Every stage output is keyed by `(file_hash, stage, model_version, config_hash)` behind RabbitMQ retries and a dead-letter queue, so worker crashes are harmless. Per-challenge template masking runs before indexing, and MinHash/LSH + ANN narrow the search space so sentence alignment and optional cross-encoder verification only run on candidate pairs.
- **Auditability & privacy.** Every report pins code version, model revisions, thresholds, and index snapshot. Because raw pitch videos, transcripts, and embeddings count as student data, raw video should be purged once transcription and the appeal window close, third-party search APIs replaced with a local Wikipedia dump or self-hosted search index, and every automated flag routed to human review.

On compute cost, 10k PDFs plus 10k five-minute videos work out to a few dozen GPU-hours—mostly Whisper and AI detection, roughly tens of dollars on spot instances. Raw video storage and always-on API/database infrastructure will cost more than the ML compute itself.

## Operational assumptions & constraints

- **Python & inputs.** Requires Python 3.10+ (several pinned dependencies dropped 3.9). Non-submission files in `--input_dir` (`.json`, `.md`, dotfiles) are ignored. Each file is treated as a separate submitter unless `submitters.csv` groups them.
- **Copy direction.** Without trusted submission timestamps, copy direction is reported as `undetermined`. Because coverage is asymmetric, partial copiers typically show a higher percentage than the source; exact duplicates are both marked `HIGH`.
- **DOCX pagination.** Exact page numbers are used only when Word embedded explicit page breaks; otherwise pages are estimated at 450 words/page and prefixed with `≈`. Paragraph indices and headings are always exact.
- **Scoring & masking.** Similarity percentages count `VERBATIM`, `NEAR_VERBATIM`, and `PARAPHRASE` sentences over unmasked words only (`PARAPHRASE_SUSPECT` is displayed but excluded). Automatic template detection requires a block to appear in at least 4 files—for smaller batches, pass `--template`. External coverage is bounded by `reference_corpus/` and whatever web provider is active.
- **AI score semantics & languages.** `ai_generated_probability` estimates the likelihood that a document is largely LLM-written, *not* the percentage of AI-authored words. Documents are assumed to be English; non-English text is flagged `NON_ENGLISH` (lexical matching still runs, while semantic and AI scores are marked unreliable or abstained). Audio supports any Whisper language and is flagged the same way.

## Known limitations

- **Honest answers to the same question get flagged.** About 1 in 5 honest essays on a shared topic is still rated MEDIUM or HIGH. Short definition-style answers do worse. Treat a peer match as a prompt to read both texts, never as proof.
- **Hard-wrapped `.txt` reference files match poorly.** The loader reads each line as a paragraph. Put each paragraph on one line.
- **Frontier LLM prose evades open detectors.** The single LLM-written test submission (`sub_06`) scores `5%`, reinforcing why the AI signal is strictly advisory.
- **Heavy typos degrade dense embeddings.** Misspellings fracture MiniLM's WordPiece tokens; `sub_08` still reaches `HIGH`, but only 51% of its paraphrased words cross the match threshold.
- **Word-scrambled negatives (PAWS).** Sentence-level cosine on MiniLM struggles when two sentences share vocabulary but invert meaning. The `0.80` cosine floor and source-proximity neighbour check keep false positives down at the expense of some paraphrase recall.
- **Peak RAM on CPU.** Loading Whisper, MiniLM, the AI classifier, and Qwen-0.5B in one process can squeeze low-memory laptops. Use `--no-ai` and/or `--asr-fast` when RAM is tight.

## Repository layout

```
run_integrity_check.py        CLI entry point
server/
  app.py                      FastAPI app
  config/                     settings, engine config, default.yaml, AI calibration
  models/                     dataclasses and enums (documents, matches, scores)
  routes/  middleware/        API
  services/
    ingestion/                discovery, sniffing, PDF/DOCX/media extraction, ASR, OCR
    normalization/            cleaning, sentences, match text, language check
    masking/                  template, boilerplate, quotes, citations
    representation/           windows, chunks, encoder
    matching/                 candidates, evidence, labels, passages
    external/                 reference corpus, web search providers, cache
    ai_detection/             classifier, zero-shot, combiner
    scoring/                  coverage, risk, pair matrix, clusters
    reporting/                JSON, Markdown, summary, highlighted copies
scripts/                      dataset build, model download, AI calibration
evaluation/                   evaluation harness, calibration data scripts, results
reference_corpus/             local knowledge base for external similarity
sample_submissions/           the 15 test files + dataset_manifest.json
dataset_src/                  sources the test files are built from
tests/                        pytest suite (python -m pytest; -m "not slow" for quick run)
```

## AI assistance & licensing

I used Claude Code throughout development for library/model comparisons, initial scaffolding, writing most of the boilerplate code, tests, and evaluation data scripts under my direction, debugging, and first-drafting documentation that I subsequently edited. I handled the architecture and trade-off decisions, code review, evaluation runs, and manually authored every dataset artifact that needed to be genuinely human-written (the shared case prompt and both paraphrases) so AI phrasing wouldn't leak into the detector ground truth. The single AI-written submission (`sub_06`) and the AI half of the calibration set were intentionally LLM-generated and are labelled accordingly in the manifest.

**Licences:** Wikipedia extracts are CC BY-SA (see `reference_corpus/ATTRIBUTION.md`); U.S. government texts (CRS, USDA, ITA) are public domain; third-party evaluation datasets (MAGE, EdAcc) are fetched by script into `data_raw/` and not redistributed in this repo.