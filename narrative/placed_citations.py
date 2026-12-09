"""
narrative/placed_citations.py — citations a person places in the report's text.

The text of a report is written by the program from the data, or by a model;
none of it is typed in the application.  A person who wants a source cited at
a place in it says so: *this sentence of this part cites this source*.  That
statement is kept (``citations_placed.json`` in the session that holds the
text) and applied whenever the session's text is loaded for a report
(``rendering.latex_export.load_session_data``) or shown: the source's token is
put at the end of the sentence, after any citation already there, as the
writers put theirs.  The stored text is not changed, so a text the program
writes again from the data keeps the citation as long as the sentence stands.

A sentence is matched by its words: the citation marks in it (tokens,
"[3]", "[P2]") and the spacing are left out of the comparison, so the form a
sentence is shown in does not matter.  A placement whose sentence is no longer
in the part's text is not applied, and is reported as such: nothing is guessed.

The record::

    {"placements": [{"id": "p3fa9c1d2", "part": "summary", "sentence": <as chosen>,
                     "slug": "s3fa9c1d2e0", "by": "person", "at": <iso time>}]}

No LLM; no network; I/O only on the session's own file.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from common.session_files import read_json_or, write_json_file

from narrative.sources import NUMBERED_RE, POOLED_RE, TOKEN_RE, token

FILE = "citations_placed.json"

# Where each written part's text sits in the data a report is rendered from
# (rendering.latex_export.load_session_data).  A part not named here is looked
# for in all of them.
ROOTS = {
    "background": ("background",),
    "methods": ("methods",),
    "results": ("apical_sections", "unified_narratives", "internal_dose"),
    "bmd_summary": ("bmd_summary",),
    "summary": ("summary",),
    "genomics": ("genomics_sections", "gene_set_narrative", "gene_narrative",
                 "gene_set_intro", "gene_set_summary", "gene_intro"),
}

_MARKS = re.compile("|".join(mark.pattern for mark in (TOKEN_RE, NUMBERED_RE, POOLED_RE)))
#: Where one sentence of a paragraph ends and the next begins.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")
_CLOSING = re.compile(r"[.!?][\"'”’)\]]*$")


def sentences(paragraphs) -> list[str]:
    """The sentences of a section's paragraphs, in order, each without the
    space around it; what is not text is passed over."""
    return [s.strip() for p in paragraphs or [] if isinstance(p, str)
            for s in SENTENCE_END.split(p) if s.strip()]


def plain(sentence: str) -> str:
    """A sentence's words: without its citation marks, the punctuation that
    closes it and its spacing.  Two forms of one sentence are equal by it."""
    words = _MARKS.sub("", sentence or "")
    words = re.sub(r"\s+", " ", words).strip()
    words = re.sub(r"\s+([.,;:!?])", r"\1", words)
    return _CLOSING.sub("", words).strip()


def roots_of(part: str) -> tuple[str, ...]:
    if part.startswith("genomics"):
        return ROOTS["genomics"]
    return ROOTS.get(part) or tuple(k for keys in ROOTS.values() for k in keys)


def load(session_dir) -> list[dict]:
    """The placements recorded in a session, in the order they were made."""
    blob = read_json_or(Path(session_dir) / FILE, {})
    return [p for p in blob.get("placements") or [] if isinstance(p, dict) and p.get("slug")]


def _write(session_dir, placements: list[dict]) -> None:
    write_json_file(Path(session_dir) / FILE, {"placements": placements})


def place(session_dir, part: str, sentence: str, slug: str, *, by: str, at: str) -> dict:
    """Record that ``sentence`` of ``part`` cites ``slug``; returns the
    placement, with ``new`` False when the same one was already recorded.
    Raises ValueError for a sentence with no words."""
    words = plain(sentence)
    if not words:
        raise ValueError("the sentence has no words")
    placements = load(session_dir)
    for p in placements:
        if p.get("part") == part and p.get("slug") == slug and plain(p.get("sentence")) == words:
            return {**p, "new": False}
    ident = "p" + hashlib.sha256(f"{part}|{slug}|{words}".encode()).hexdigest()[:9]
    made = {"id": ident, "part": part, "sentence": sentence.strip(), "slug": slug,
            "by": by, "at": at}
    _write(session_dir, placements + [made])
    return {**made, "new": True}


def remove(session_dir, ident: str) -> bool:
    """Take a placement back.  False when there is no such placement."""
    placements = load(session_dir)
    kept = [p for p in placements if p.get("id") != ident]
    if len(kept) == len(placements):
        return False
    _write(session_dir, kept)
    return True


def _cite_in(paragraph: str, wanted: dict[str, list[dict]], applied: set[str]) -> str:
    """``paragraph`` with the token of every placement whose sentence it
    holds put at the end of that sentence."""
    pieces = SENTENCE_END.split(paragraph)
    if not any(plain(piece) in wanted for piece in pieces):
        return paragraph
    out = []
    for piece in pieces:
        for placement in wanted.get(plain(piece), []):
            applied.add(placement["id"])
            if placement["slug"] in TOKEN_RE.findall(piece):
                continue                                   # already cited there
            closing = _CLOSING.search(piece.rstrip())
            body = piece.rstrip()
            at = closing.start() if closing else len(body)
            head, tail = body[:at], body[at:]
            # After a citation already there, the two make one run; otherwise
            # a space before it, as the writers write theirs.
            joined = head if TOKEN_RE.search(head[-40:]) and head.rstrip().endswith("]]") else head.rstrip() + " "
            piece = joined + token(placement["slug"]) + tail
        out.append(piece)
    return " ".join(out)


def apply_to(value, placements: list[dict], applied: set[str] | None = None):
    """``value`` (a paragraph, or lists and dicts of them) with the
    placements applied; the ids applied are added to ``applied``."""
    applied = applied if applied is not None else set()
    wanted: dict[str, list[dict]] = {}
    for p in placements:
        wanted.setdefault(plain(p.get("sentence")), []).append(p)
    if not wanted:
        return value

    def walk(x):
        if isinstance(x, str):
            return _cite_in(x, wanted, applied)
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x

    return walk(value)


def apply_to_data(data: dict, placements: list[dict]) -> set[str]:
    """Apply a session's placements to the data its report is rendered from,
    each within its part's text; returns the ids applied."""
    applied: set[str] = set()
    by_part: dict[str, list[dict]] = {}
    for p in placements:
        by_part.setdefault(str(p.get("part") or ""), []).append(p)
    for part, mine in by_part.items():
        for root in roots_of(part):
            if root in data:
                data[root] = apply_to(data[root], mine, applied)
    return applied
