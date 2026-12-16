"""Inverted index of word and character shingles per sentence.

Gives the lexical candidate channel: sentence pairs that share a word 5-gram
(typed text), or enough char 5-grams / word 3-grams (speech, where ASR
spelling noise breaks long word n-grams).
"""

from __future__ import annotations

from collections import defaultdict

from models.document_models import Document
from models.enums import Modality
from utils.text_metrics import char_ngrams, word_ngrams

SentKey = tuple[str, int]


class ShingleIndex:
    def __init__(self):
        self.word5: dict[tuple, list[SentKey]] = defaultdict(list)
        self.word3: dict[tuple, list[SentKey]] = defaultdict(list)
        self.grams: dict[SentKey, dict[str, set]] = {}
        self.is_audio: dict[str, bool] = {}

    def add(self, doc: Document) -> None:
        self.is_audio[doc.doc_id] = doc.modality is Modality.AUDIO
        for s in doc.sentences:
            if not s.assessable:
                continue
            tokens = s.match_text.split()
            key = (doc.doc_id, s.idx)
            g = {
                "w3": word_ngrams(tokens, 3),
                "w5": word_ngrams(tokens, 5),
                "c5": char_ngrams(s.match_text, 5),
            }
            self.grams[key] = g
            for x in g["w5"]:
                self.word5[x].append(key)
            for x in g["w3"]:
                self.word3[x].append(key)

    def candidates(self, key: SentKey, audio_char5: float, audio_word3: int) -> set[SentKey]:
        """Sentences in other documents lexically linked to `key`."""
        g = self.grams.get(key)
        if not g:
            return set()
        out: set[SentKey] = set()
        for x in g["w5"]:
            out.update(k for k in self.word5[x] if k[0] != key[0])
        # if either side is speech, also accept looser evidence
        shared3: dict[SentKey, int] = defaultdict(int)
        for x in g["w3"]:
            for k in self.word3[x]:
                if k[0] != key[0] and (self.is_audio[key[0]] or self.is_audio[k[0]]):
                    shared3[k] += 1
        out.update(k for k, n in shared3.items() if n >= audio_word3)
        if self.is_audio[key[0]]:
            # few transcript sentences per clip, so a direct scan is cheap here
            for k, other in self.grams.items():
                if k[0] != key[0] and other["c5"] and g["c5"]:
                    if len(g["c5"] & other["c5"]) / len(g["c5"]) >= audio_char5:
                        out.add(k)
        return out
