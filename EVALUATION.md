# Evaluation

## Setup & reproducibility

The development-set numbers below were generated offline (local reference corpus only, no web search) on CPU at commit `7f9e0b7`:

```bash
python evaluation/evaluate.py
```

Total runtime across all scenario sweeps and ablations was `607 s`; the full 15-file batch (`S5`) took `83 s`. Raw metrics are saved to `evaluation/results/metrics.json`, with individual run artifacts under `evaluation/results/runs/` and pre-fix baselines archived in `evaluation/results/archive/`.

Ground truth lives in `sample_submissions/dataset_manifest.json`, which defines expected risk tiers and exact word spans for every planted relation.

**Scope caveat:** Treat the 15 graded files as a development set rather than a blind test set. One bug fix (Failure 1 below) was implemented after inspecting a false positive on `sub_04`, so post-fix accuracy on these files is optimistic. All similarity thresholds and AI-detector calibration weights were fitted on separate public benchmarks (STS-B, PAWS, MRPC, synthetic mutations, and a 70-text AI/human reference set)—no parameters were tuned directly on the 15 graded files.

### Test set composition

Nine files share an identical hand-written case prompt and reference list at the top (mirroring real competition entries) that should be masked rather than scored. Originals are public-domain U.S. government texts (2020–2022); the prompt and both paraphrases were written by hand without AI.

| File | Description | Expected risk |
|---|---|---|
| `sub_01.pdf` | Original (CRS, mandi sourcing) | `HIGH` in full batch (`sub_12` copies it); `LOW` in S4 |
| `sub_02.pdf` | Original + one pasted 103-word paragraph from `sub_01` | `HIGH` |
| `sub_03.pdf` | Original whose 3rd paragraph is read aloud in `pitch_01` | `MEDIUM` (`LOW` in S4, where `pitch_01` is absent) |
| `sub_04.pdf` | Original with heavy PDF layout noise (headers, footers, page numbers) | `LOW` |
| `sub_05.pdf` | Zero-byte PDF | `UNABLE_TO_ASSESS` |
| `sub_06.pdf` | LLM-generated report | `MEDIUM` |
| `sub_07.docx` | Original (CRS, port bottlenecks) | `HIGH` (source of `sub_08` paraphrase) |
| `sub_08.docx` | Hand-written, paragraph-reordered paraphrase of `sub_07` | `HIGH` |
| `sub_09.docx`, `sub_10.docx` | Clean originals | `LOW` |
| `sub_11.docx` | Original + verbatim Wikipedia paragraph + paraphrased CRS passage | `MEDIUM` |
| `sub_12.docx` | Exact copy of `sub_01` | `HIGH` |
| `pitch_01.mp4` | Clean TTS reading of `sub_03` paragraph 3 | `HIGH` |
| `pitch_02.mp4` | Unrelated UK-voice pitch with 10 dB SNR background noise | `LOW` |
| `pitch_03.mp4` | Silent video track | `UNABLE_TO_ASSESS` |

---

## Independent evaluation

The 15 files above are a development set, so on 24 December 2026 the frozen engine was also tested on public data that played no part in building it, with one completed run per test. The [plan](evaluation/independent/PLAN.md), with samples, scores and rules, was pushed in commit `9f33ee5` before any of this data was scored. These numbers describe the engine at that commit. Two of the problems they show were then fixed and [re-tested on fresh data](#re-test-after-two-fixes). Brackets are 95% intervals; per-item results are in `evaluation/independent/results/`.

| Test | Result |
|---|---|
| Copied student answers flagged (Clough & Stevenson, whole class) | 55 of 57, 96% [88, 99] |
| **Honest student answers flagged, same test** | **22 of 38, 58% [42, 72]** |
| Reworded passages traced to their source (Webis-CPC-11) | 237 of 300, 79% [74, 83] |
| Unrelated passages flagged, same test | 0 of 300, 0% [0, 1.3] |
| Copied spans in documents, all types (PAN) | precision 0.92, recall 0.54, plagdet 0.64 [0.59, 0.68] |
| LLM essays called AI (DACTYL) | 145 of 250, 58% [52, 64] |
| Essays by English learners called AI, same test | 8 of 250, 3.2% [1.6, 6.2] |

### What it shows

**Honest answers to the same question are flagged far too often.** This is the most serious weakness found, and the 15 files did not show it. With the whole class in one batch, 22 of 38 honest answers were flagged, 12 of them HIGH. Checked one at a time, 11 of 38 were flagged, 2 of them HIGH. So about half the false alarms come from comparing classmates with each other, and the rest from overlap with the Wikipedia article on the topic. These are short answers defining textbook terms, where similar wording is hard to avoid. Longer business reports may do better, but this test can't show that.

**Copying is found well unless the text is scrambled or condensed.** Heavily reworded student answers were flagged in 18 of 19 cases. Of the two copied answers that were missed, one (`g4pE_taska`) is a thorough rewrite sharing 3% of its three-word phrases with the source. The other (`g2pE_taskc`) copies a different Wikipedia article that was not in the test library, so an offline run had nothing to match it to. By type of copying in the PAN documents:

| Type | Pairs with copying | Flagged | Precision | Recall |
|---|---|---|---|---|
| Verbatim | 60 | 60 | 0.92 | 0.87 |
| Machine-translated and back | 60 | 40 | 0.92 | 0.47 |
| Randomly scrambled | 60 | 26 | 0.90 | 0.27 |
| Summarised | 10 | 9 | 1.00 | 0.36 |

Only 10 of the 60 sampled summary pairs contain copying, which was not known when the plan was written, so that row is weak evidence. None of the 110 pairs without copying was flagged (60 planned, plus those 50).

**The AI score rarely accuses a human, but misses many LLM essays.** AUROC is 0.93 [0.90, 0.96], below the 0.986 measured on the development reference set. Detection varies by model: 26% of Claude 3.5 Haiku essays and 38% of Claude 3.5 Sonnet, against 76% for Gemini 1.5 Flash. Groups are small (14 to 34 essays). A further 77 of the 250 human essays were reported as inconclusive. Another 23 essays (12 human, 11 LLM) were too short for a verdict and count as not flagged. Precision was 95%, but only because half the essays were AI-written. If 1 essay in 10 were, the same rates would give about 67%.

### What it does not show

- Speech transcription, PDF extraction and full-length business reports have no independent test.
- Essays were fully human or fully AI-written. Edited AI drafts and LLM rewording were not tested, and the LLMs date from 2024.
- Wrapped lines were joined before testing. The engine's loader for plain-text reference files treats each line as a paragraph, so a hard-wrapped `.txt` source is matched less well than shown here. This is a known bug.
- The Clough texts came from a mirror, and overlap between the essays and the classifier's training data was only checked by sampling. The plan has the details.

## Re-test after two fixes

The first evaluation pointed at two rules, not at the models:

- **Classmates.** 187 of the 189 matches behind the flagged honest answers rested on meaning alone. A match like that now counts between two submissions only if one of its sentences also shares wording (3-gram containment of at least 0.25), or if it covers at least 70% of the submission. Otherwise it is listed as a suspect.
- **AI verdict.** The verdict was withheld whenever the two detectors disagreed. That hid 43 LLM essays scoring 70 or more and protected one human. The combined score now decides, and the report notes the disagreement.

Both were then tested on texts the first evaluation had not used, under the old and the new rule. The [plan](evaluation/independent/RETEST_PLAN.md) was committed before scoring (`fc00fe5`), but unlike the first one it was not published beforehand.

| Test | Old rule | New rule |
|---|---|---|
| **Honest essays on the same topic flagged** (300 students, 10 topics) | 135, 45% [40, 51] | **62, 21% [17, 26]** |
| Of those, rated HIGH | 45, 15% [11, 20] | 21, 7% [5, 11] |
| Reworded classmate caught (300 pairs) | 236, 79% [74, 83] | 226, 75% [70, 80] |
| Reworded passage matched to the wrong student | 0 | 0 |
| LLM essays called AI (250) | 143, 57% [51, 63] | 182, 73% [67, 78] |
| Essays by English learners called AI (250) | 2, 0.8% [0.2, 2.9] | 4, 1.6% [0.6, 4.0] |

- **One honest student in five is still flagged.** That is too many to act on without reading both texts. The 21 HIGH essays share at most 7% of their eight-word runs with any classmate, so these are real false alarms and not hidden copying. One of them has 93% of its text matched on meaning.
- **The first fix has a price.** Ten rewordings caught before are now missed and none were gained, some with up to 70% of the text matched. A single reworded paragraph inside a longer report was not tested, and the new rule is likely to be weaker there.
- **Detection still depends on the model.** Llama 3.3 70B essays are found 38% of the time and Claude 3.5 Sonnet 54%, against 95% for DeepSeek V3 (22 to 26 essays each). If 1 essay in 10 were AI-written, about 83% of the essays called AI would be.
- **Outside sources are unaffected.** Their rule did not change, and 50 rerun passages scored the same as before. False alarms from overlap with a reference article therefore remain. On the Clough answers, which were used to develop the fix, 13 of 38 honest ones are still flagged.
- Students on one topic are not independent samples, so the real uncertainty in the first two rows is somewhat wider than the intervals.

## Results on the development set

### Risk verdicts

Each scenario is evaluated as an isolated batch, followed by all 15 files together (`S5`):

| Run | Files | Accuracy | Misclassified |
|---|---|---|---|
| S1 — Cross-modal (`sub_03` + `pitch_01`) | 2 | `1.00` | — |
| S2 — Paraphrase (`sub_07` + `sub_08`) | 2 | `1.00` | — |
| S3 — Corrupt / silent inputs | 3 | `1.00` | — |
| S4 — Shared template (auto-masking) | 5 | `1.00` | — |
| S4 — Shared template (`--template` flag) | 5 | `1.00` | — |
| S5 — Full batch | 15 | `0.93` | `sub_06` (expected `MEDIUM`, got `LOW`) |
| **Aggregate (all runs)** | **32** | **`0.97`** | |
| *Ablation:* S5 with template masking disabled | 15 | `0.60` | 6 clean files pushed to `HIGH` by shared prompt |

S5 confusion matrix (rows = expected, columns = predicted):

| | `LOW` | `MEDIUM` | `HIGH` | `UNABLE` |
|---|---|---|---|---|
| **`LOW`** | 4 | 0 | 0 | 0 |
| **`MEDIUM`** | 1 | 2 | 0 | 0 |
| **`HIGH`** | 0 | 0 | 6 | 0 |
| **`UNABLE_TO_ASSESS`** | 0 | 0 | 0 | 2 |

Both unreadable inputs failed gracefully with the expected codes (`EMPTY_FILE` on `sub_05`, `SILENT_AUDIO` on `pitch_03`) without interrupting the rest of the batch.

### Document-pair detection & ablations (S5)

Out of 78 possible document pairs in S5, 5 represent real copying relations:

| Configuration | Precision | Recall |
|---|---|---|
| **Full engine** | **`1.00`** | **`1.00`** |
| Engine without template masking | `0.13` | `1.00` |
| Chunk cosine ≥ 0.80 only, no masking | `0.11` | `0.80` |
| Word 3-gram containment ≥ 0.5 only, no masking | `0.13` | `1.00` |
| Chunk cosine ≥ 0.80 only, with masking | `1.00` | `0.60` |
| Word 3-gram containment ≥ 0.5 only, with masking | `1.00` | `1.00` |

Three takeaways stand out here. First, shared-text masking dominates pair precision: without it, the 9 files containing the case prompt generate 33 false pairs across every method. Second, naive 240-token chunk embeddings miss localized copying—a single 103-word copied paragraph gets diluted inside a larger chunk, which is why the engine aligns at sentence granularity and treats chunks only as context. Third, once masking is enabled, a plain lexical 3-gram baseline also hits `1.00 / 1.00` at the *document-pair* level because `sub_08` retains enough surface phrasing in two paragraphs to trigger a link. The actual value of semantic matching only becomes clear at the sentence level below.

### Sentence-level paraphrase recall (`sub_08` vs `sub_07`)

| Method | Words of `sub_08` matched (out of 392) |
|---|---|
| Full engine | `201` (`51%`) |
| Sentence-level word 3-gram containment ≥ 0.5 | `33` (`8%`) |

Representative sentences caught semantically where 3-gram overlap is effectively zero:

| `sub_08` sentence (typos preserved from input) | 3-gram | Cosine | Label |
|---|---|---|---|
| "Trucker think it is important to port to open in morning and lunch times rather than whole night." | `0.00` | `0.84` | `PARAPHRASE` |
| "In 2021 from March to July sales were 20% high than 2019." | `0.00` | `0.85` | `PARAPHRASE` |
| "In general, port truckers have to often paid by there, which consequentially tends to long waits reduce their earning during these waits at port gates." | `0.04` | `0.91` | `PARAPHRASE` |

### Passage localisation (S5)

Every planted span was recovered cleanly with exact boundaries:

| Planted relation | Precision | Recall | Span (words) |
|---|---|---|---|
| Pasted paragraph (`sub_02` ← `sub_01`) | `1.00` | `1.00` | 103 |
| Verbatim Wikipedia paragraph (`sub_11`) | `1.00` | `1.00` | 73 |
| Paraphrased CRS passage (`sub_11`) | `1.00` | `1.00` | 73 |
| Pitch video reading `sub_03` (`pitch_01`) | `1.00` | `1.00` | 72 |

For the cross-modal case, the report localises `pitch_01` at `00:00:00 - 00:00:32` directly against `sub_03` page 2, paragraph 3, lines 20–25.

### Speech-to-text (`faster-whisper` `small`, `int8`, CPU)

| Clip | Audio condition | Raw WER | Normalised WER |
|---|---|---|---|
| `pitch_01` | US voice, clean | `0.057` | `0.000` |
| `pitch_02` | UK voice, 10 dB SNR noise | `0.204` | `0.000` |

Every raw transcription error was surface formatting (`"pre -sold"`, numeral vs. spelled-out words, punctuation)—exactly the differences the matching normaliser strips before alignment.

### AI-generation detector

Because the graded batch contains only one AI-authored file, detector discrimination was measured on a separate 70-text labelled set (35 AI, 35 human: 30 from MAGE CMV and 40 on case-competition topics):

| Signal | AUROC | Precision @ 0.70 | Recall @ 0.70 |
|---|---|---|---|
| Classifier (`tabularisai/ai-text-detection`) | `0.959` | `0.96` | `0.71` |
| Zero-shot Fast-DetectGPT (`Qwen2.5-0.5B`) | `0.860` | — | — |
| Combined logistic model | `0.986` (`0.984` CV) | `0.96` | `0.66` |

On the 15 graded files, all human-written submissions score between `5%` and `25%`. The LLM-written `sub_06` also scores `5%` (detailed below).

---

## Failure analysis

### 1. Topical false positive against a long Wikipedia article (`sub_04` — fixed)

Initially, `sub_04` (a clean CRS document on EV fleets) was misclassified as `MEDIUM` with `12.7%` external similarity and a 65-word flagged "paraphrase" from Wikipedia's *Electric vehicle battery* article. Before this fix, accuracy stood at `0.80` on S4 and `0.875` overall (archived in `evaluation/results/archive/`).

**Root cause:** Three adjacent sentences in `sub_04`—covering warranties, second-life batteries, and 70% capacity retention—matched sentences `137`, `187`, and `20` of the Wikipedia article with cosines of `0.76`, `0.87`, and `0.74`. None crossed the `0.88` standalone threshold, so they should have been filtered out as isolated topical overlap. However, the original neighbour rule only checked whether adjacent sentences in the *query* document had hits—so the three sentences vouched for each other even though their targets were scattered across 160+ sentences of the reference article.

**Fix & residual trade-off:** I tightened the neighbour rule so a supporting hit must also land within 8 sentences of its neighbour's target in the *source* document. This still tolerates local paragraph/sentence shuffling while blocking scattered topical collisions. `sub_04` dropped to `LOW` with zero impact on `sub_08` or the CRS paraphrase in `sub_11`, and the three sentences remain visible under `PARAPHRASE_SUSPECT`. The remaining blind spot is an adversarial mosaic paraphrase stitching together single sentences pulled from widely separated sections of a long source—those now require either cosine ≥ `0.88` or `--verify` cross-encoder confirmation.

### 2. Frontier LLM prose missed (`sub_06` — open)

`sub_06` should have been rated `MEDIUM` via the AI signal, but landed at `LOW` with a `5%` combined score—lower than several human files. Both underlying signals missed it completely: the classifier output `0.001` on the unmasked prose (`0.14` on raw text), and the Qwen curvature criterion returned `-2.0` (firmly in the human distribution).

This isn't a bug in the wiring; it's a known ceiling of open AI detectors. `sub_06` was generated by a 2026 frontier model in a restrained business-report register that sits right on top of the human reference distribution, whereas open classifiers are trained heavily on older model families (where our held-out AUROC is `0.986`). Tuning thresholds to force `sub_06` over the line would wreck false-positive rates on real students. The honest mitigation is architectural: surface AI scores strictly as advisory with explicit caveats, and never allow the AI signal alone to trigger `HIGH`.

### 3. Partial word recall on the messy hand-written paraphrase (`sub_08` — accepted)

`sub_08` gets the right verdict (`HIGH`), but only `201` of its `392` paraphrased words are counted; the remaining half drop to `PARAPHRASE_SUSPECT` or go unmatched. Inspecting the misses shows three distinct causes:

- **Short sentences lack semantic mass:** *"Many ships were waiting in LA and Long Beach."* (9 words) only hits cosine `0.73`.
- **Heavy typos break subword tokenisation:** *"Trukers also faces delviery during personnel in inlands where load out time are high."* drops all the way to `0.51`.
- **Orphaned high-cosine hits:** *"The backup has caused shortages for factories and retialers…"* scores `0.86`, just under the `0.88` standalone cutoff, with no counted neighbour next to it.

Adding spell-normalisation prior to embedding and running the cross-encoder automatically over contiguous suspect spans would recover a good chunk of these words, at the cost of extra CPU latency. Given that document-level detection already fires reliably at `HIGH`, I kept the default path fast and left `--verify` opt-in.

---

## Design trade-offs

**`all-MiniLM-L6-v2` over larger encoders.** At 22M parameters (384-d), MiniLM embeds the 15-file batch in a couple of seconds on CPU. Larger encoders (BGE/E5 base or large) score higher on paraphrase benchmarks, particularly on lexical-inversion traps like PAWS, but take multiples of the CPU time and RAM on a machine already sharing memory with Whisper and two AI-detection models. Sentence-level proximity rules and the opt-in cross-encoder bridge most of that gap.

**Exact `IndexFlatIP` with `range_search`.** At batch sizes of dozens to low hundreds of submissions, exact inner-product search is effectively free and avoids adding ANN recall loss as another error variable. Choosing `range_search` over fixed `top-k` prevents shared templates or repetitive boilerplate from saturating the candidate list. (HNSW only becomes necessary for incremental search across historical archives at 10k+ scale.)

**Paraphrase threshold at `τ = 0.80`.** Sweeping sentence cosine across 731 labelled public pairs (STS-B, PAWS, MRPC):

| `τ` | All pairs (731): P / R / F0.5 | Low-overlap pairs (373): P / R / F0.5 |
|---|---|---|
| `0.60` | `0.71 / 0.87 / 0.74` | `0.50 / 0.64 / 0.52` |
| `0.70` | `0.72 / 0.86 / 0.75` | `0.51 / 0.60 / 0.53` |
| **`0.80`** | **`0.72 / 0.82 / 0.74`** | **`0.47 / 0.46 / 0.47`** |
| `0.90` | `0.72 / 0.78 / 0.74` | `0.42 / 0.33 / 0.40` |

Overall F0.5 is essentially flat across the sweep, and low-overlap precision plateaus near `0.50` even around `0.65` because of PAWS-style hard negatives. In an academic integrity setting, a false accusation is far more damaging than missing a loose paraphrase, so I biased conservative at `0.80`—which held up at `1.00` pair precision on the graded set.

**Combined AI score vs. classifier alone.** Adding the zero-shot Qwen curvature feature improves ranking AUROC from `0.959` to `0.986` at equal precision (`0.96`). At the `0.70` threshold the standalone classifier catches 2 more positives out of 35, which is within noise at this sample size, while the second signal gives an independent check: when the two disagree, the report says so. Withholding the verdict in that case was tried first and cost more than it protected (see the re-test above).

**Whisper `small` (`int8`) on CPU.** Hits `0.000` normalised WER on both test clips, including 10 dB SNR noise. `--asr-fast` (`base`) is wired up for constrained machines (not benchmarked here), and GPU environments automatically promote to `large-v3-turbo`.

**Single-process memory footprint.** Holding Whisper, MiniLM, `tabularisai/ai-text-detection`, and `Qwen2.5-0.5B` simultaneously in RAM is heavy enough that one dev run OOM'd on a constrained laptop. For local runs, `--no-ai` and `--asr-fast` shed most of that footprint; in a production deployment, each model belongs in its own worker pool.