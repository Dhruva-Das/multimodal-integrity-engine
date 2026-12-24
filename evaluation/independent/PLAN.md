# Independent evaluation: test plan

Written before the engine scored any of the data below. The 15 sample files were used to build and tune the engine, so their results say little about new submissions. This evaluation uses public data that played no part in that work.

## Rules

1. The engine, thresholds and models are frozen at the commit that contains this file. Every result file records the commit and the configuration hash, and the runner refuses to start with uncommitted code.
2. Each test runs once, with the default configuration. Nothing is tuned on the results, and they are published whatever they show.
3. If the evaluation script itself turns out to be wrong, it may be fixed and rerun. The fix, the reason and both results go in the log at the end. An engine bug found this way is reported, not fixed, until the results are published.
4. The script was debugged on invented text, on PAN 2013 training pairs and on Webis passages outside the sample. The PAN corpora share documents, so test pairs containing a document used for debugging are left out before sampling.

## Tests

All sampling uses seed 20261224. Web search is off throughout.

| Test | Data | Sample | Path through the engine |
|---|---|---|---|
| Copied student answers | Clough & Stevenson: 95 answers to 5 questions, written for a plagiarism study | All 95: 57 copied from Wikipedia to varying degrees, 38 not | DOCX files through the full pipeline, with the 5 Wikipedia articles as the reference library |
| Reworded passages | Webis-CPC-11: crowd-written paraphrases of book passages | 300 paraphrases with their original in the library, 300 without; at least 50 words | Same |
| Copied spans in documents | PAN 2014 (none, verbatim, random) and PAN 2013 (translation, summary) test sets | 60 document pairs of each type, 300 in all | Matching stage on each pair |
| AI-written essays | DACTYL test set, student essays | 250 essays by English learners, 250 by 11 commercial and open LLMs | AI detector, default models |

### Copied student answers

- An answer counts as flagged if its risk is MEDIUM or HIGH. `cut`, `light` and `heavy` should be flagged, `non` should not.
- Reported: flagged share per category, precision, recall, and AUROC of the external similarity score.
- It runs twice: once with all 95 answers as one class, and once with each answer alone. The class run is the headline because that is how the tool is used. About 19 students answered each question and many copied the same article, so the engine may treat the shared text as a template and ignore it. The second run shows how much that costs.

### Reworded passages

- A paraphrase is found if external similarity reaches the engine's own MEDIUM threshold of 10%. The passages without their original in the library give the false alarm rate.
- Only pairs that the dataset marks as valid paraphrases are used. The rejected ones include plain copies and empty answers, so they are not usable as negatives.

### Copied spans in documents

- Reported: the PAN measures (precision, recall, granularity, plagdet) by character, per type and overall, and the share of clean documents with any match.
- Engine sentences are located in the raw files by their words. The share located is reported, because a lost sentence would lower the score.

### AI-written essays

- The headline is the share of human essays called AI ("elevated", 70% or more). All of these writers are learning English, the group that AI detectors are known to misjudge.
- Also reported: share of LLM essays found, precision, AUROC, and results per LLM. Precision depends on the 50/50 mix and would be lower in a class where few people use an LLM.
- Only essays tagged as written by English learners (from ELLIPSE) are used. The other human essays in DACTYL come from IvyPanda, which is in our classifier's training data.

## Text preparation

Many Webis and PAN files are hard-wrapped, with line ends in the middle of sentences. The engine reads a plain-text reference file one line per paragraph, which would cut those sentences apart. The script therefore joins wrapped lines and keeps blank lines as paragraph breaks, for submissions and sources alike. This is a real weakness in the engine's plain-text loader and will be reported as one: a hard-wrapped `.txt` file in the reference library is matched less well than the results here suggest.

## Uncertainty

Rates have 95% Wilson intervals. AUROC and plagdet have 95% bootstrap intervals that resample whole units: students for Clough, documents elsewhere. Both use 1000 rounds.

## Known limits

- The Clough site is offline, so the texts come from a teaching mirror. File names and labels match the official index for all 95 answers; the texts themselves could not be checked against the original.
- Clough's sources are Wikipedia articles, and the embedding model may have seen Wikipedia in training. None of these texts were used to set our thresholds.
- ELLIPSE overlap with the classifier's training data was checked by sampling only. A phrase from each of six human essays was searched for in five of its public training sets (`andythetechnerd03/AI-human-text`, `artem9k/ai-text-detection-pile`, `tabularisai/oak`, `Varun53/AI_text_detection` and RAID). None was found, though 4 of the 30 searches got no answer and the search may not cover each full set. Two more sets could not be searched. Any overlap would make the detector look better than it is.
- PAN's random and translation types are machine-made and read unlike student writing.
- Every essay is either fully human or fully AI-written. Mixed cases, such as an AI draft edited by hand or a source reworded by an LLM, are not tested.
- DACTYL's prompts tell the LLM to copy the style of a given learner essay. That makes its essays harder to detect than text from a plain request.
- The LLMs date from 2024, so the results say nothing about newer ones.
- There is no independent test of speech transcription, PDF extraction or business case reports.

## Data

First 16 characters of each file's SHA-256:

| File | SHA-256 |
|---|---|
| Clough mirror zip | `28a7b734b5b2d85a` |
| Webis-CPC-11 zip | `38e2aa8a99fb88f3` |
| PAN 2014 zip | `52e659e06e23457a` |
| PAN 2013 test corpus 2 | `933eff7e73308682` |
| DACTYL test.parquet | `479de73bc1b412a3` |
| DACTYL sample.jsonl | `4c2758e3ce5fcf9a` |

Where each file comes from, and the name `run.py` expects under `data_raw/independent/`:

| Source | Local path |
|---|---|
| [Clough mirror](https://s3.amazonaws.com/video.udacity-data.com/topher/2019/January/5c4147f9_data/data.zip) | `clough/mirror.zip` |
| [Webis-CPC-11, Zenodo 3251771](https://zenodo.org/records/3251771) | `cpc11/a.zip` |
| [PAN 2014, Zenodo 3716022](https://zenodo.org/records/3716022) | `pan14/a.zip` |
| [PAN 2013, Zenodo 3715980](https://zenodo.org/records/3715980), unpacked once | the two inner corpus zips, in `pan13/` |
| [DACTYL](https://huggingface.co/datasets/ShantanuT01/DACTYL) `test.parquet` | `dactyl/test.parquet` |

The data stays out of the repository. Clough is CC BY-NC-SA, Webis-CPC-11 is CC BY, DACTYL is MIT, and the PAN records state no licence.

## Commands

```bash
uv run --no-project --with pyarrow python evaluation/independent/sample_dactyl.py
python evaluation/independent/run.py clough
python evaluation/independent/run.py cpc
python evaluation/independent/run.py pan
python evaluation/independent/run.py ai
```

## Log

All times are IST on 24 December 2026. All four result files come from commit `9f33ee5` with configuration `5461ea6fdad9`.

- **16:17** Clough, then Webis, run once. Both completed.
- **16:46** Essay test started. Stopped at about 17:13, after at least 200 essays, because the laptop ran low on memory. Scores are only written at the end, so none were saved or seen.
- **17:15** PAN test, run once out of order while memory was short. Completed.
- **17:50** Essay test restarted. The laptop went to sleep seconds later and the script then hung on a dead network connection. No essay had been scored. Stopped.
- **18:13** Essay test restarted with `HF_HUB_OFFLINE=1`, using the same cached models. Completed.
- **Addition after seeing results:** only 10 of the 60 sampled PAN summary pairs contain copying. The planned "documents flagged" rate for that type (9 of 60) is therefore misleading, and EVALUATION.md reports 9 of 10 instead, with the other 50 counted as clean documents.
- **Diagnostic after seeing results:** the two copied Clough answers that scored 0% were rerun alone to rule out a script fault. Both were read correctly. EVALUATION.md explains why they were missed.
- The `no_verdict` count in `ai.json` is 0 because short essays still get a raw score. By band, 23 essays (12 human, 11 LLM) had too little text for a verdict. They stay in the planned denominators.
- The script and engine were not changed between runs.
