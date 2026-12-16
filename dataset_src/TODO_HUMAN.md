# What the human author still has to write

These pieces must be typed by a person, without an AI assistant (no ChatGPT/Claude/Copilot rewording, no
"improve this" tools, no Grammarly rewrite suggestions; spell-check is fine). If an LLM writes or polishes
them, the AI detector will flag them and the ground truth for "human" documents is wrong (DESIGN.md D2, §18.3).

Write each item into the file named below. Put a two-line header at the top:

```
author: human
written: YYYY-MM-DD (no AI assistance)
```

---

## 1. The shared case prompt + 3 citations (the template for 9 documents)

- **File:** `dataset_src/case_prompt.md`
- **Length:** about 150 words of prompt text, then 3 citation lines.
- **Used in:** sub_01, 02, 03, 04, 06, 09, 10, 11, 12 (prepended verbatim). Scenario 4 depends on it being identical in every member file.

**Guidance**

- Write it like a real case-competition brief:
  - a title line ("GreenCart Case Challenge 2026 – Round 1");
  - 3–4 sentences of company background (GreenCart, 10-minute grocery delivery from dark stores in three metros);
  - the task in imperative form ("Analyse…", "Recommend…", "Estimate…");
  - 2–3 instructions (word limit, format, deadline).
- Imperatives and a "Question"/"Instructions" heading are what DESIGN.md §10.2 uses as prompt-like cues. Without them the auto-template gets the `VERIFY_AUTO_TEMPLATE` flag.
- Make the citations citation-shaped so the bibliography mask catches them: `Author/Agency (YYYY). Title. Publisher. URL`. Real public sources fit the theme and are honest, for example:
  - `U.S. International Trade Administration (2026). India Country Commercial Guide: Online Marketplace and E-Commerce. https://www.trade.gov/country-commercial-guides/india-ecommerce`
  - `Congressional Research Service (2021). Supply Chain Bottlenecks at U.S. Ports (IN11800).`
  - `USDA Economic Research Service (2021). Food Spending by U.S. Consumers Fell Almost 8 Percent in 2020. Amber Waves.`
- Do not paste sentences from any source into the prompt body. It must be your own words.
- Optional: add one short boilerplate line (≤ 40 words), e.g. "Prepared for the GreenCart Challenge 2026, Round 1". This exercises the BOILERPLATE rule. If you add it, put it in every template member.

## 2. sub_08: the paraphrase of sub_07 (Scenario 2, relation R3)

- **Source to paraphrase:** `dataset_src/originals/D_supply_chain_bottlenecks.md` (466 words, 4 paragraphs, 21 sentences).
- **File:** `dataset_src/sub_08_paraphrase.md`
- **Length:** 400–500 words. No template, no headings.

**What a good paraphrase test looks like (checklist)**

- [ ] **Every argument is kept.** D makes these points:
  1. global supply chains split production across countries and depend on container shipping;
  2. staggered Asian lockdowns congested ports;
  3. consumer demand shifted from services to goods, and retail sales were 20% above 2019;
  4. ships queued at Los Angeles/Long Beach, causing shortages and lost export sales;
  5. port gate hours and night-shift wage costs;
  6. truckers preferring lunch-hour and early-morning gate openings;
  7. GAO corroborated FMC;
  8. driver shortage claims and unpaid waiting time;
  9. detention time counting against driving hours;
  10. the 2018 DOT Inspector General finding.

  The reader should be able to match each of your sentences to one of D's.
- [ ] **Reorder sentences.** Within each paragraph, and move at least one paragraph, e.g. start with the trucker problems and end with the global context. The engine is meant to tag the passage `reordered: true` (DESIGN.md §9.3).
- [ ] **Change the wording.** Use synonyms and restructure, e.g. "backing up at seaports" → "piling up at harbours", "detention time" → "unpaid hours spent waiting to unload". Change clause order and voice (active ↔ passive). Merge two short sentences into one, or split a long one.
- [ ] **Avoid long verbatim runs.** No 5-word run should be identical to D, except unavoidable names and numbers ("Federal Maritime Commission", "20%", "2015"). The target is word 3-gram containment below 0.5 per sentence, so the engine labels it PARAPHRASE rather than NEAR_VERBATIM.
- [ ] **Keep the numbers and named entities.** Dates, 20%, FMC, GAO, DOT. That keeps the semantic match strong (cosine above 0.80 is expected), while Jaccard and Levenshtein stay low, which is exactly what Scenario 2 asks for.
- [ ] **Add nothing new**, no new arguments and no new facts. Do not drop more than one minor sentence.
- [ ] **Self-check** after writing, by running `python -I evaluation/scripts/check_overlap.py`. The sub_08 vs D line should show few or no shared 5-grams.

## 3. sub_11: the paraphrased knowledge-base paragraph (relation R5)

- **Source passage (public domain):** `reference_corpus/case_sources/CS1_crs_postal_parcels_2022.md`, paragraph 3, sentences 2–4 (73 words):

  > Between 2008 and 2020, total mail volume decreased from 202.7 billion to 129.2 billion pieces, or a drop of 73.5 billion pieces. During the same period, however, shipping and package volume more than doubled, from 3.3 billion pieces in 2008 to 7.3 billion pieces in 2020. While package mail represents a small portion of total mail volumes, it requires larger facilities, specialized equipment, and more manual work compared to the largely automated process of sorting letter mail.

- **File:** `dataset_src/sub_11_kb_paraphrase.md`
- **Length:** 60–70 words, one paragraph.
- **Why this passage:** it is deliberately off-topic for original G (food price inflation). If the KB contained a text on G's own topic, G's own sentences could match it as paraphrases and blur the R5 ground truth.
- Follow the same checklist as item 2 (keep all points, reorder the clauses, change the wording, keep the numbers).
- The build script places it in sub_11 **at least one paragraph away** from the verbatim Wikipedia paragraph. If the two were adjacent, they would merge into one ~140-word passage (≥ 80 words), and sub_11 would become HIGH instead of the planned MEDIUM (§13.2).

## 4. Final review of the adapted originals (A–G, X1–X3) and pitch scripts

- **Files:** `dataset_src/originals/*.md`, `dataset_src/speech/*.md`
- **Allowed edits:**
  - delete sentences or paragraphs;
  - swap nouns (company/city names, "U.S." → a neutral term). Record each swap in the `noun substitutions` list in the header, and edit `evaluation/originals_spec.json` so the build is reproducible.
- **Not allowed:** writing new sentences or "smoothing" with an AI tool.
- **After any change:**
  - run `python -I evaluation/scripts/build_originals.py`, then `python -I evaluation/scripts/verify_adaptations.py`. Every sentence must still be reported as verbatim;
  - run `python -I evaluation/scripts/check_overlap.py`, which must show no unplanned overlaps.
- **Decisions for you:**
  - **A and X1:** the ITA pages are 2025/2026 revisions. If you want only pre-2022 human text, swap A for X3 (CRS 2021) and use X2 for sub_02. Each original's word count must stay in the 350–500 range (see the arithmetic in `evaluation/DATASETS.md`).
  - **B paragraph 3 (70 words):** this is the pitch_01 script. If you trim it, re-copy it into `dataset_src/speech/pitch_01_script.md`, or better, have the build script read it from B.
  - **Optional realism (not recommended):** if you add sentences of your own to an original, `verify_adaptations.py` will (correctly) report them as non-source text. Mark that file `author: human` (not `human-adapted`) in the manifest, and note it in DATASETS.md.
