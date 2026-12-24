# Integrity check summary

HIGH: 6 · LOW: 5 · MEDIUM: 2 · UNABLE_TO_ASSESS: 2

| Document | Risk | Peer % | External % | Overall % | AI | Excluded % | Notes |
|---|---|---|---|---|---|---|---|
| pitch_01.mp4 | HIGH | 100.0 | 0.0 | 100.0 | 15% insufficient_text | 0.0 |  |
| pitch_02.mp4 | LOW | 0.0 | 0.0 | 0.0 | 25% insufficient_text | 0.0 |  |
| pitch_03.mp4 | UNABLE_TO_ASSESS | 0.0 | 0.0 | 0.0 | n/a | 0.0 | SILENT_AUDIO |
| sub_01.pdf | HIGH | 98.2 | 0.0 | 98.2 | 20% low | 27.3 | RING_MEMBER |
| sub_02.pdf | HIGH | 16.4 | 0.0 | 16.4 | 15% low | 21.1 | RING_MEMBER |
| sub_03.pdf | MEDIUM | 16.2 | 0.0 | 16.2 | 20% low | 27.8 |  |
| sub_04.pdf | LOW | 0.0 | 0.0 | 0.0 | 25% low | 24.5 |  |
| sub_05.pdf | UNABLE_TO_ASSESS | 0.0 | 0.0 | 0.0 | n/a | 0.0 | EMPTY_FILE |
| sub_06.pdf | LOW | 0.0 | 0.0 | 0.0 | 5% low | 19.8 |  |
| sub_07.docx | HIGH | 49.1 | 0.0 | 49.1 | 10% low | 0.0 |  |
| sub_08.docx | HIGH | 51.3 | 0.0 | 51.3 | 5% low | 0.0 |  |
| sub_09.docx | LOW | 0.0 | 0.0 | 0.0 | 15% low | 26.3 |  |
| sub_10.docx | LOW | 0.0 | 0.0 | 0.0 | 15% low | 25.9 |  |
| sub_11.docx | MEDIUM | 0.0 | 26.2 | 26.2 | 20% low | 23.0 |  |
| sub_12.docx | HIGH | 98.2 | 0.0 | 98.2 | 20% low | 27.3 | RING_MEMBER |

## Similarity matrix

Each cell is the % of the **row** document's assessable text found in the **column** document (so it is not symmetric).

| | `pitch_01.mp4` | `pitch_02.mp4` | `sub_01.pdf` | `sub_02.pdf` | `sub_03.pdf` | `sub_04.pdf` | `sub_06.pdf` | `sub_07.docx` | `sub_08.docx` | `sub_09.docx` | `sub_10.docx` | `sub_11.docx` | `sub_12.docx` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `pitch_01.mp4` | – |  |  |  | **100** |  |  |  |  |  |  |  |  |
| `pitch_02.mp4` |  | – |  |  |  |  |  |  |  |  |  |  |  |
| `sub_01.pdf` |  |  | – | **23.1** |  |  |  |  |  |  |  |  | **98.2** |
| `sub_02.pdf` |  |  | 16.4 | – |  |  |  |  |  |  |  |  | 16.4 |
| `sub_03.pdf` | 16.2 |  |  |  | – |  |  |  |  |  |  |  |  |
| `sub_04.pdf` |  |  |  |  |  | – |  |  |  |  |  |  |  |
| `sub_06.pdf` |  |  |  |  |  |  | – |  |  |  |  |  |  |
| `sub_07.docx` |  |  |  |  |  |  |  | – | **49.1** |  |  |  |  |
| `sub_08.docx` |  |  |  |  |  |  |  | **51.3** | – |  |  |  |  |
| `sub_09.docx` |  |  |  |  |  |  |  |  |  | – |  |  |  |
| `sub_10.docx` |  |  |  |  |  |  |  |  |  |  | – |  |  |
| `sub_11.docx` |  |  |  |  |  |  |  |  |  |  |  | – |  |
| `sub_12.docx` |  |  | **98.2** | **23.1** |  |  |  |  |  |  |  |  | – |

## Clusters of related documents

- pitch_01.mp4, sub_03.pdf
- sub_01.pdf, sub_02.pdf, sub_12.docx
- sub_07.docx, sub_08.docx

## Shared passages (template / boilerplate decisions)

- **TEMPLATE** in 9 documents: shared opening passage in 9 documents. Preview: "Case:- Greencart is fast delivery/shipping platform for groceries which are being use on daily basis, it works by having a dark store in each area of the cities…"

## Files that could not be assessed

- pitch_03.mp4: SILENT_AUDIO
- sub_05.pdf: EMPTY_FILE

Web not searched: External % covers the local reference library only.

_15 files · 80.3 s · engine 0.1.0 · config 1c39f8f1eb3f_
