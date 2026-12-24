# Integrity check summary

HIGH: 12 · LOW: 1 · UNABLE_TO_ASSESS: 2

| Document | Risk | Peer % | External % | Overall % | AI | Excluded % | Notes |
|---|---|---|---|---|---|---|---|
| pitch_01.mp4 | HIGH | 100.0 | 0.0 | 100.0 | 15% insufficient_text | 0.0 |  |
| pitch_02.mp4 | LOW | 0.0 | 0.0 | 0.0 | 25% insufficient_text | 0.0 |  |
| pitch_03.mp4 | UNABLE_TO_ASSESS | 0.0 | 0.0 | 0.0 | n/a | 0.0 | SILENT_AUDIO |
| sub_01.pdf | HIGH | 94.4 | 0.0 | 94.4 | 15% low | 0.0 |  |
| sub_02.pdf | HIGH | 30.7 | 0.0 | 30.7 | 10% low | 0.0 |  |
| sub_03.pdf | HIGH | 35.2 | 0.0 | 35.2 | 10% low | 0.0 |  |
| sub_04.pdf | HIGH | 20.6 | 0.0 | 20.6 | 10% low | 0.0 |  |
| sub_05.pdf | UNABLE_TO_ASSESS | 0.0 | 0.0 | 0.0 | n/a | 0.0 | EMPTY_FILE |
| sub_06.pdf | HIGH | 16.7 | 0.0 | 16.7 | 5% low | 0.0 |  |
| sub_07.docx | HIGH | 49.1 | 0.0 | 49.1 | 10% low | 0.0 |  |
| sub_08.docx | HIGH | 51.3 | 0.0 | 51.3 | 5% low | 0.0 |  |
| sub_09.docx | HIGH | 22.2 | 0.0 | 22.2 | 10% low | 0.0 |  |
| sub_10.docx | HIGH | 21.8 | 0.0 | 21.8 | 10% low | 0.0 |  |
| sub_11.docx | HIGH | 19.4 | 20.2 | 39.6 | 25% low | 0.0 |  |
| sub_12.docx | HIGH | 94.4 | 0.0 | 94.4 | 15% low | 0.0 |  |

## Similarity matrix

Each cell is the % of the **row** document's assessable text found in the **column** document (so it is not symmetric).

| | `pitch_01.mp4` | `pitch_02.mp4` | `sub_01.pdf` | `sub_02.pdf` | `sub_03.pdf` | `sub_04.pdf` | `sub_06.pdf` | `sub_07.docx` | `sub_08.docx` | `sub_09.docx` | `sub_10.docx` | `sub_11.docx` | `sub_12.docx` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `pitch_01.mp4` | – |  |  |  | **100** |  |  |  |  |  |  |  |  |
| `pitch_02.mp4` |  | – |  |  |  |  |  |  |  |  |  |  |  |
| `sub_01.pdf` |  |  | – | **39.8** | **23** | **23** | **23** |  |  | **23** | **23** | **23** | **94.4** |
| `sub_02.pdf` |  |  | **30.7** | – | 17.8 | 17.8 | 17.8 |  |  | 17.8 | 17.8 | 17.8 | **30.7** |
| `sub_03.pdf` | 11.7 |  | **23.5** | **23.5** | – | **23.5** | **23.5** |  |  | **23.5** | **23.5** | **23.5** | **23.5** |
| `sub_04.pdf` |  |  | **20.6** | **20.6** | **20.6** | – | **20.6** |  |  | **20.6** | **20.6** | **20.6** | **20.6** |
| `sub_06.pdf` |  |  | 16.7 | 16.7 | 16.7 | 16.7 | – |  |  | 16.7 | 16.7 | 16.7 | 16.7 |
| `sub_07.docx` |  |  |  |  |  |  |  | – | **49.1** |  |  |  |  |
| `sub_08.docx` |  |  |  |  |  |  |  | **51.3** | – |  |  |  |  |
| `sub_09.docx` |  |  | **22.2** | **22.2** | **22.2** | **22.2** | **22.2** |  |  | – | **22.2** | **22.2** | **22.2** |
| `sub_10.docx` |  |  | **21.8** | **21.8** | **21.8** | **21.8** | **21.8** |  |  | **21.8** | – | **21.8** | **21.8** |
| `sub_11.docx` |  |  | 19.4 | 19.4 | 19.4 | 19.4 | 19.4 |  |  | 19.4 | 19.4 | – | 19.4 |
| `sub_12.docx` |  |  | **94.4** | **39.8** | **23** | **23** | **23** |  |  | **23** | **23** | **23** | – |

## Clusters of related documents

- pitch_01.mp4, sub_01.pdf, sub_02.pdf, sub_03.pdf, sub_04.pdf, sub_06.pdf, sub_09.docx, sub_10.docx, sub_11.docx, sub_12.docx
- sub_07.docx, sub_08.docx

## Files that could not be assessed

- pitch_03.mp4: SILENT_AUDIO
- sub_05.pdf: EMPTY_FILE

Web not searched: External % covers the local reference library only.

_15 files · 96.1 s · engine 0.1.0 · config c653e0cf747d_
