"""Symmetric normalisation applied to every modality before lexical comparison.

A transcript says "four point two percent", the PDF says "4.2%". Both become
"4.2 percent". The same goes for case, curly quotes, fillers ("um"), inline
citations and a few British/American spellings. Display text is never changed.
"""

from __future__ import annotations

import re

_UNITS = {
    "zero": 0,
    "oh": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_SCALES = {
    "hundred": 100,
    "thousand": 1_000,
    "lakh": 100_000,
    "million": 1_000_000,
    "crore": 10_000_000,
    "billion": 1_000_000_000,
}
_NUMBER_WORDS = set(_UNITS) | set(_TENS) | set(_SCALES)

_FILLERS = re.compile(r"\b(?:um+|uh+|erm+|er|ah+|hmm+|you know|i mean)\b[,]?\s*", re.I)
_CITATION = re.compile(
    r"\((?:[A-Z][A-Za-z'\-]+(?: et al\.?| and [A-Z][A-Za-z'\-]+)?,? \d{4}[a-z]?(?:[;,] ?)?)+\)"
    r"|\[\d+(?:[,–\-]\s*\d+)*\]"
)
_PERCENT = re.compile(r"(\d)\s*%")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"})
_BRITISH = {
    "organisation": "organization",
    "organisations": "organizations",
    "optimise": "optimize",
    "optimised": "optimized",
    "utilisation": "utilization",
    "utilise": "utilize",
    "analyse": "analyze",
    "analysed": "analyzed",
    "centre": "center",
    "centres": "centers",
    "behaviour": "behavior",
    "favour": "favor",
    "labour": "labor",
    "programme": "program",
    "licence": "license",
    "colour": "color",
    "modelling": "modeling",
    "travelling": "traveling",
}
_DECIMAL = re.compile(r"\d+\.\d+")
_TOKEN = re.compile(r"[a-z]+|\d+(?:\.\d+)?|\S")


def strip_citations(text: str) -> str:
    return _CITATION.sub(" ", text)


def _words_to_number(tokens: list[str]) -> str | None:
    """['four', 'point', 'two'] -> '4.2'; ['twenty', 'five'] -> '25'."""
    if "point" in tokens:
        i = tokens.index("point")
        whole = _words_to_number(tokens[:i]) if i else "0"
        decimals = [str(_UNITS[t]) for t in tokens[i + 1 :] if t in _UNITS and _UNITS[t] < 10]
        if whole is None or not decimals or len(decimals) != len(tokens) - i - 1:
            return None
        return f"{whole}.{''.join(decimals)}"
    total, current = 0, 0
    for t in tokens:
        if t in _UNITS:
            current += _UNITS[t]
        elif t in _TENS:
            current += _TENS[t]
        elif t == "hundred":
            current = max(current, 1) * 100
        elif t in _SCALES:
            total += max(current, 1) * _SCALES[t]
            current = 0
        else:
            return None
    return str(total + current)


def _spoken_numbers(tokens: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] in _NUMBER_WORDS and tokens[i] not in ("oh",):
            j = i
            while j < len(tokens) and (tokens[j] in _NUMBER_WORDS or tokens[j] in ("point", "and")):
                j += 1
            span = [t for t in tokens[i:j] if t != "and"]
            while span and span[-1] == "point":
                span.pop()
                j -= 1
            number = _words_to_number(span) if span else None
            if number is not None:
                out.append(number)
                i = j
                continue
        out.append(tokens[i])
        i += 1
    return out


def normalize_for_matching(text: str) -> str:
    text = strip_citations(text).translate(_QUOTES)
    text = _FILLERS.sub(" ", text)
    text = _THOUSANDS.sub("", text)
    text = _PERCENT.sub(r"\1 percent", text)
    text = text.lower().replace("per cent", "percent")
    tokens = [_BRITISH.get(t, t) for t in _TOKEN.findall(text)]
    tokens = _spoken_numbers(tokens)
    tokens = [t for t in tokens if t.isalnum() or _DECIMAL.fullmatch(t)]
    return " ".join(tokens)
