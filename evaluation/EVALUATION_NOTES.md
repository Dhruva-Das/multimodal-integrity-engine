# Evaluation notes (raw material for EVALUATION.md)

Working notes, not the final write-up. Every number below comes from
`evaluation/results/metrics.json`, produced by `python evaluation/evaluate.py` at
commit `7f9e0b7` on branch `dev`, offline (local reference corpus only), CPU, 607 s.
The numbers before the paraphrase-locality fix are kept in
`evaluation/results/archive/metrics_before_locality_fix.json`.

Caveat to state up front: the 15 graded files are a development set. The
locality fix (failure 1 below) was made after seeing the sub_04 miss on this same
set, so the post-fix number is optimistic. The calibration sets (STS-B, PAWS,
MRPC, mutations, AI reference set) were not used to make that fix.

## Dataset

- 15 files in `sample_submissions/`: 6 PDF (one empty), 6 DOCX, 3 MP4 (one silent).
- Ground truth lives in `sample_submissions/dataset_manifest.json`.
- Hand-written by the author, with no AI help:
  - the shared case prompt;
  - the sub_08 paraphrase of original D;
  - the sub_11 paraphrase of the CRS passage.
- Planned relations:
  - R1: partial exact copy, sub_02 ← sub_01 (103 words).
  - R2: full copy, sub_12 ← sub_01.
  - R3: paraphrase with paragraphs reordered, sub_08 ← sub_07.
  - R4: verbatim Wikipedia paragraph in sub_11 (73 words).
  - R5: paraphrased CRS passage in sub_11 (73 words).
  - R6: cross-modal, pitch_01.mp4 reads a paragraph of sub_03 (72 words).
  - R7: shared case prompt in 9 files, expected to be excluded rather than flagged.
- AI-written: sub_06 (LLM-written report).
- Originals used as negatives: sub_03, sub_04, sub_09, sub_10. All are public-domain
  government text from before 2023.

## Risk verdicts (LOW / MEDIUM / HIGH / UNABLE_TO_ASSESS)

| Run | Files | Accuracy | Misses |
|---|---|---|---|
| S1 cross-modal | 2 | 1.00 | none |
| S2 paraphrase | 2 | 1.00 | none |
| S3 degraded files | 3 | 1.00 | none |
| S4 shared template | 5 | 1.00 (0.80 before fix) | none (before: sub_04) |
| S4 + `--template` file | 5 | 1.00 | none |
| S5 all 15 | 15 | 0.933 (0.867 before fix) | sub_06 expected MEDIUM, got LOW |
| All runs | 32 | 0.969 (0.875 before fix) | |
| S5 without template masks | 15 | 0.60 | 6 files pushed to HIGH by the shared prompt |

## Pair level (does doc A copy doc B?), S5, 78 pairs, 5 true

| System | Precision | Recall |
|---|---|---|
| Engine | 1.00 | 1.00 |
| Engine without template masks | 0.13 | 1.00 (33 false pairs) |
| Chunk cosine ≥ 0.80, no masks | 0.11 | 0.80 |
| Word 3-gram containment ≥ 0.5, no masks | 0.13 | 1.00 |
| Chunk cosine ≥ 0.80, with masks | 1.00 | 0.60 (misses R1 and R2) |
| Word 3-gram containment ≥ 0.5, with masks | 1.00 | 1.00 |

Honest reading:

- **Template masking does most of the work at pair level.** Without it, every
  method drowns in the shared case prompt.
- **With masks, the simple lexical baseline also gets this table right.** The
  sub_08 paraphrase keeps enough of D's wording in its paragraphs 2–3 to link the pair.
- **Chunk-level cosine alone misses the partial copies.** A 103-word copied
  paragraph inside a long document doesn't move a whole-chunk vector enough.

## Sentence level on the real paraphrase (sub_08 vs sub_07)

Same pipeline, sentences of sub_08 checked one by one:

| | Words counted as copied (of 392) |
|---|---|
| Engine (VERBATIM / NEAR_VERBATIM / PARAPHRASE) | 201 (51%) |
| Word 3-gram containment ≥ 0.5 per sentence | 33 (8%) |

- **The engine catches sentences with no shared trigram.** For example,
  "Trucker think it is important to port to open in morning and lunch times rather than
  whole night." has containment 0.00 and cosine 0.84, and is labelled PARAPHRASE.
- **"In 2021 from March to July sales were 20% high than 2019."** also has
  containment 0.00, cosine 0.85, and is labelled PARAPHRASE.
- **The lexical baseline only finds the patch-written sentences.** For example,
  "While some ports encourage nighttime activity…" has containment 0.64.
- **This is where semantic matching earns its place, not in the pair table.**

## Passage localisation (S5)

| Relation | Recall | Precision | Words |
|---|---|---|---|
| R1 partial copy | 1.00 | 1.00 | 103 |
| R4 external verbatim (Wikipedia) | 1.00 | 1.00 | 73 |
| R5 external paraphrase (CRS) | 1.00 | 1.00 | 73 |
| R6 cross-modal (pitch_01 → sub_03) | 1.00 | 1.00 | 72 |

- R6 is reported as `00:00:00 - 00:00:32` in the clip against sub_03, p.2 ¶3 lines 20–25.
- Status codes: sub_05 is EMPTY_FILE and pitch_03 is SILENT_AUDIO, both correct in S3
  and S5.

## Speech-to-text (faster-whisper small, CPU)

| Clip | Voice | WER raw | WER normalised |
|---|---|---|---|
| pitch_01 | US TTS, clean | 0.057 | 0.000 |
| pitch_02 | UK TTS, noise at 10 dB SNR | 0.204 | 0.000 |

- All remaining errors are formatting: "pre -sold", numerals versus words, punctuation.

## AI-likelihood

Reference set: 70 texts, 35 AI and 35 human: 30 from MAGE (CMV) and 40 on the case domain (two sets of 20, `domain` and `in_domain` in metrics.json).

| Signal | AUROC |
|---|---|
| Classifier (tabularisai/ai-text-detection) | 0.959 |
| Zero-shot Fast-DetectGPT criterion (Qwen2.5-0.5B) | 0.860 |
| Combined (logistic, 2 features) | 0.986 (cross-validated 0.984) |

At the "elevated" cut-off of 0.70:

| | Precision | Recall |
|---|---|---|
| Classifier | 0.962 | 0.714 |
| Combined | 0.958 | 0.657 |

Graded files: every human file scores 5–25%. sub_06, the only AI file, scores 5% (see
failure 2).

Decision: keep the combined score. It ranks better, and the recall gap at 0.70 is 2
texts out of 35.

## Paraphrase threshold sweep (sentence cosine τ), 731 labelled pairs

| τ | All: P / R / F0.5 | Semantic-only (containment < 0.5, 373 pairs): P / R / F0.5 |
|---|---|---|
| 0.60 | 0.713 / 0.874 / 0.740 | 0.500 / 0.642 / 0.523 |
| 0.625 | 0.720 / 0.871 / 0.746 | 0.513 / 0.634 / 0.534 (best) |
| 0.70 | 0.722 / 0.861 / 0.746 | 0.510 / 0.602 / 0.526 |
| 0.80 (current) | 0.723 / 0.819 / 0.740 | 0.471 / 0.463 / 0.470 |
| 0.90 | 0.724 / 0.780 / 0.735 | 0.418 / 0.333 / 0.398 |

- **Overall F0.5 is flat across the range.** The semantic-only subset prefers 0.6–0.7,
  but even there precision is only about 0.5.
- **PAWS is the main reason.** Its word-scrambled pairs mean different things, and
  MiniLM can't tell them apart.
- **τ stays at 0.80.** On the graded set it gives pair precision 1.00, and a wrongly
  flagged student costs more than a missed paraphrase.
- **Isolated hits are further guarded.** Paraphrase hits below cosine 0.88 count only
  when a neighbour backs them up, and that neighbour must now also be near in the source.

## Failure analyses

### 1. sub_04: same-topic false positive from the reference corpus (fixed)

- **What happened:** sub_04 is an honest CRS text on EV fleets. It was rated MEDIUM:
  external 12.7%, a 65-word "paraphrase" of the Wikipedia article *Electric vehicle
  battery*.
- **Cause:** three adjacent sentences of sub_04, about battery warranties, second life
  and 70% capacity, matched sentences 137, 187 and 20 of the article, with cosines 0.76,
  0.87 and 0.74.
  - Each match on its own was below the 0.88 "strong alone" level.
  - They protected each other because they sat next to each other in sub_04. That was
    the only neighbour test.
- **Fix (commit `7f9e0b7`):** a neighbouring paraphrase only counts as support if its
  counterpart lies within 8 sentences of ours in the source.
- **Result:**
  - sub_04 goes to LOW.
  - sub_08 is unchanged (HIGH, 51.3%).
  - R5 is unchanged (recall and precision 1.0).
  - The three sentences now show up as "suspect" matches in the report instead of
    counting.
- **Residual risk:** a real paraphrase that draws scattered sentences from all over a
  long source would now be under-counted, unless individual sentences reach cosine 0.88
  or the cross-encoder (`--verify`) confirms them.

### 2. sub_06: LLM-written report not detected (open)

- **What happened:** expected MEDIUM, from the AI signal plus the shared template.
  Predicted LOW, with an AI score of 5%, lower than every human file.
- **Classifier:** gives 0.001 on the prose that is left after masking and selection.
  On the raw markdown it gives 0.14.
- **Zero-shot criterion:** −2.0, so it also reads the text as human.
- **Likely causes:**
  - The text comes from a 2026 frontier model, newer than the detectors' training data.
  - Business-report register is close to the human reference texts.
- **This is the documented weakness of current detectors.** The report shows the score
  as advisory, with caveats, and the risk table never lets AI alone produce HIGH.
- **Not fixable by tuning on this one file without overfitting.**

### 3. sub_08: about half of a real paraphrase is not counted (accepted)

- **What happened:** 201 of 392 words are counted. The rest are listed as
  PARAPHRASE_SUSPECT, or not matched at all.
- **Patterns among the misses:**
  - **Very short sentences:** "Many ships were waiting in LA and Long Beach.", 9 words,
    cosine 0.73.
  - **Heavily garbled sentences:** "Trukers also faces delviery during personnel in
    inlands…", cosine 0.51. Spelling errors break MiniLM's word pieces.
  - **Isolated hits:** "The backup has caused shortages…", cosine 0.86, has no counted
    neighbour.
- **The verdict is still correct (HIGH)**, and the suspect sentences are listed in the
  report for a reviewer.
- **Possible improvements:**
  - spelling normalisation before embedding;
  - running the cross-encoder by default on suspects whose neighbours are suspects.

## Things measured elsewhere / still to add

- Grader-default run (online, no API key, live Wikipedia, fresh caches): see the next
  section once filled in.
- Runtime: S5 batch of 15 files offline took 82.7 s, with warm caches and models
  already downloaded. The whole evaluation took 607 s.
