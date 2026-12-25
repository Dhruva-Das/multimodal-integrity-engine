# Re-test plan

Written before any text listed here was scored. The first evaluation ([PLAN.md](PLAN.md)) found two problems, and the fixes were developed on its data, so that data can no longer measure them.

## What changed in the engine

1. **Classmates.** A match based on meaning alone now counts between two submissions only if one of its sentences also shares wording (3-gram containment of at least 0.25), or if the match covers at least 70% of the submission. Otherwise it is listed as a suspect.
2. **AI verdict.** When the two detectors disagree, the combined score now decides and the report carries a note. Before, the verdict was withheld.

Matches with outside sources use the same rule as before. As a check, 50 passages from the first evaluation were rerun against their sources and all 50 scores were identical. The outside-source tests are therefore not repeated.

## Tests

Each text is scored under the old and the new rule.

| Test | Data | Size | Question |
|---|---|---|---|
| `classmates` | Unused human essays from DACTYL (ELLIPSE), grouped by topic | 10 topics, 30 students each | How many honest students are flagged? |
| `rewording` | Unused Webis-CPC-11 pairs, submitted as two students' work | 300 pairs, 50 per batch | Is a student who rewords a classmate still caught? |
| `essays` | Unused DACTYL essays | 250 human, 250 LLM | How many AI essays are found, and how many humans are accused? |

- Seed 20261225. No text was in the first sample. The Webis passages also differ from the first sample by their original text, not only by their number.
- "Flagged" means MEDIUM or HIGH risk. "Caught" also requires the match to point at the right classmate.
- Rates are reported with 95% Wilson intervals. Students on one topic are not fully independent, so the real uncertainty for `classmates` is somewhat larger.

## What would count against the fixes

- `classmates`: the new rule does not flag fewer honest students than the old one. If the old rule already flags almost nobody, the test is too easy to say anything, and will be reported that way.
- `rewording`: the new rule catches clearly fewer rewordings. Any loss is reported as the price of the first fix.
- `essays`: the share of humans called AI rises above 5%.

Nothing will be tuned on these results.

## Known limits

- The essays are opinion pieces. The first evaluation's false alarms came from short definitions of textbook terms, where honest wording is closer, so this test may be easier. No clean public dataset of that kind was found: HC3 was considered and rejected because the similarity model was trained on ELI5, its source.
- Topic labels stand in for the exact question the students were given.
- The Webis passages are short and mostly literary, and here the whole submission is a rewording. A single reworded paragraph inside a longer report is not covered.
- Under the 70% rule, whole-text rewordings are the easiest case for the new rule.
- The LLM essays come from 2024 models.
- 13 of 38 honest Clough answers are still flagged after the fix, on data already seen. Many of these come from outside-source matching, which this re-test does not cover.

## How to run

Put the DACTYL and Webis files where [PLAN.md](PLAN.md) lists them, then:

```bash
uv run --no-project --with pyarrow python evaluation/independent/sample_retest.py
python evaluation/independent/retest.py classmates
python evaluation/independent/retest.py rewording
python evaluation/independent/retest.py essays
```

## Log

- The script was tried only on invented text and on Clough and Webis texts scored in the first evaluation.
- 24 December 2026: all three tests ran once at commit `fc00fe5`, without interruption. The plan was committed locally first and not published until afterwards.
- Results are in `results/classmates.json`, `rewording.json` and `essays.json`, and are discussed in [EVALUATION.md](../../EVALUATION.md). The `classmates` and `essays` conditions were not met. For `rewording` the loss is small but one-sided: 10 of 300 catches were lost and none gained. It is reported as the price of the first fix.
- **Check after seeing results:** the 21 honest essays rated HIGH were compared with their classmates for shared eight-word runs. The highest overlap was 7%, so none looks copied. No count was changed.
