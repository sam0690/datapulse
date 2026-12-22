"""Error normalisation and fingerprint (PRD §9.1). Pure functions.

Two failures that differ only in timestamps, ids, numbers, paths, hosts or quoted values
normalise to the same text, so they share a fingerprint and a trigram match.
"""

import hashlib
import re

TOKENS = ("TS", "ID", "N", "PATH", "HOST", "VAL")
_TOKEN_RE = re.compile(r"(<(?:" + "|".join(TOKENS) + r")>)")

# Order matters: each rule runs on the output of the one before it.
_RULES: list[tuple[re.Pattern[str], str]] = [
    # quoted literals (table names, column names, values)
    (re.compile(r"\"[^\"\n]*\"|'[^'\n]*'|`[^`\n]*`"), "<VAL>"),
    # uris and file paths (before timestamps: a path may contain a date)
    (re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s,;)\]}>]+"), "<PATH>"),
    (re.compile(r"\b[a-z]:\\[^\s,;)\]}>]+"), "<PATH>"),
    (re.compile(r"(?<![\w<>])(?:\.{0,2}/[\w.@+~=-]+){2,}/?"), "<PATH>"),
    # timestamps: ISO 8601, dates, clock times, epoch seconds/millis
    (
        re.compile(
            r"\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?:z|\s?[+-]\d{2}:?\d{2})?"
        ),
        "<TS>",
    ),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b"), "<TS>"),
    (re.compile(r"\b\d{1,2}:\d{2}:\d{2}(?:[.,]\d+)?\b"), "<TS>"),
    (re.compile(r"\b1\d{9}(?:\d{3})?\b"), "<TS>"),
    # uuids and long hex ids (must contain a digit and a letter)
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"), "<ID>"),
    (re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{8,}\b"), "<ID>"),
    # ip addresses, hyphenated host:port, fully qualified names (two dots or more)
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d{1,5})?\b"), "<HOST>"),
    (re.compile(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+:\d{2,5}\b"), "<HOST>"),
    (re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+){2,}(?::\d{1,5})?\b"), "<HOST>"),
]
_NUMBER = re.compile(r"(?<![a-z0-9<])\d+(?:\.\d+)?|(?<=[_\-.])\d+")
_KEEP_BEFORE = re.compile(
    r"(?:http|https|status|code|errno|error|sqlstate)\s*[:=]?\s*$"
)  # 429 vs 500 matter
_SPACE = re.compile(r"\s+")


def _lower(text: str) -> str:
    """Lowercase everything except our own <TOKENS>, so the function is idempotent."""
    return "".join(p if _TOKEN_RE.fullmatch(p) else p.lower() for p in _TOKEN_RE.split(text))


def _numbers(text: str) -> str:
    def sub(m: re.Match[str]) -> str:
        return (
            m.group(0) if _KEEP_BEFORE.search(text[max(0, m.start() - 12) : m.start()]) else "<N>"
        )

    return _NUMBER.sub(sub, text)


def normalize(message: str) -> str:
    text = _lower(message)
    for pattern, token in _RULES:
        text = pattern.sub(token, text)
    return _SPACE.sub(" ", _numbers(text)).strip()


def fingerprint(message: str) -> str:
    """sha256 of the normalised text. Equal fingerprint means an exact repeat."""
    return hashlib.sha256(normalize(message).encode()).hexdigest()
