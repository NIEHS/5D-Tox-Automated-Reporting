"""
narrative/citation_reading.py — a model's reading of a citing sentence
against its source: is the sentence about the test article, according to the
source?  A suggestion for the person who validates the reference, never a
verdict.

The question a program cannot settle by searching for names
(rendering.reference_chemical) is one of meaning: a document may name the
test article in passing and be about another chemical; a sentence may state
of the test article what its source says of a class.  A language model can
read the sentence beside the text the writer was given of the source and say
what it finds.  That is evidence for the person, shown as such: the verdicts
(rendering.reference_verdicts) are a person's alone, and nothing here counts
toward them or toward publishing.

Asked by a person, of one reference at a time, and only where the source's
text is on record.  The sentences and the source's text are sent to a model
the study's data may go to (narrative.model_policy), through the gateway.

``reference_readings.json`` in the report's session keeps the answers with
what each was given on::

    {slug: {sentence id: {"about": "yes" | "no" | "cannot_tell", "why",
                          "sentence", "text_hash", "model", "at"}}}

Whether a reading still holds is derived: while the sentence is still
printed citing the source, and the source's text is what it was.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from common.session_files import read_dict_or, write_json_file

logger = logging.getLogger(__name__)

FILE = "reference_readings.json"

#: The model asked.  Canonical id; the endpoint puts it in its own convention.
MODEL = "claude-haiku-4-5"

ANSWERS = ("yes", "no", "cannot_tell")

#: How much of a source's text is sent: the documents read run to hundreds of
#: thousands of characters, and what matters is what they say of the chemical.
_WINDOW = 1500          # characters kept on each side of a mention of the chemical
_MOST = 24000           # the most sent of one source

_SYSTEM = (
    "You check citations in a toxicology report. You are given the names of the report's "
    "test article, the text of a cited source, and sentences of the report that cite it. "
    "For each sentence say whether, according to the source, what the sentence states is "
    "about the test article. Use only the source's text. Answer ONLY with JSON."
)


class ReadingUnavailable(RuntimeError):
    """The model could not be asked, or did not answer usably."""


def _hash(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16]


def read(session) -> dict:
    blob = read_dict_or(Path(session) / FILE, {})
    return {slug: of for slug, of in blob.items() if isinstance(of, dict)}


def excerpt(text: str, names: list[dict]) -> str:
    """What is sent of a source: its beginning, and the passages around each
    mention of the test article, in the source's order, up to ``_MOST``
    characters.  A short text is sent whole."""
    text = str(text or "")
    if len(text) <= _MOST:
        return text
    lower = text.lower()
    spans = [(0, _WINDOW)]
    for name in names:
        term, at = name["term"].lower(), 0
        while term and (at := lower.find(term, at)) >= 0:
            spans.append((max(0, at - _WINDOW), min(len(text), at + len(term) + _WINDOW)))
            at += len(term)
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts, used = [], 0
    for start, end in merged:
        if used >= _MOST:
            break
        piece = text[start:min(end, start + _MOST - used)]
        parts.append(piece)
        used += len(piece)
    return "\n[…]\n".join(parts)


def _prompt(names: list[dict], entry: str, text: str, sentences: list[dict]) -> str:
    listed = "\n".join(f"  - {n['term']} ({n['what']})" for n in names)
    asked = "\n".join(f"  {i}. {s['text']}" for i, s in enumerate(sentences, 1))
    return (
        f"The report's test article:\n{listed}\n\n"
        f"The cited source:\n  {entry}\n\n"
        f"=== THE SOURCE'S TEXT (parts may be left out, marked […]) ===\n{text}\n"
        f"=== END OF THE SOURCE'S TEXT ===\n\n"
        f"The sentences of the report that cite this source:\n{asked}\n\n"
        "For each sentence, by its number, answer:\n"
        '  "about": "yes" when the source states this of the test article;\n'
        '           "no" when the source states it of another chemical, or of a class of\n'
        "           chemicals without saying it holds for the test article;\n"
        '           "cannot_tell" when the text given does not settle it;\n'
        '  "why": one or two sentences, quoting the words of the source the answer rests on.\n\n'
        'Return JSON of this form: {"sentences": [{"n": 1, "about": "yes", "why": "..."}]}'
    )


def _ask(dtxsid: str, prompt: str) -> object:
    """One call to a model the study's data may go to; the parsed JSON."""
    from narrative import model_policy
    from styling_export.llm_helpers import llm_generate_json

    model_policy.check(dtxsid, [MODEL])
    return llm_generate_json("citation_reading", prompt, _SYSTEM,
                             model=MODEL, max_tokens=4096, temperature=0.0)


def ask(dtxsid: str, session, reference: dict, text: str, names: list[dict]) -> dict:
    """Ask the model about every printed sentence that cites ``reference``
    (rendering.reference_verdicts.work's shape) and keep its answers.

    Returns ``{asked, answered, model}``.  Raises ReadingUnavailable when the
    model could not be asked or its answer could not be read; the readings
    already kept are left as they were."""
    from common.clock import now_iso

    sentences = list(reference.get("sentences") or [])
    if not sentences or not text or not names:
        raise ReadingUnavailable("there is nothing to read: no sentence, no text of the "
                                 "source, or no name of the test article")
    try:
        answer = _ask(dtxsid, _prompt(names, str(reference.get("entry") or ""),
                                      excerpt(text, names), sentences))
    except Exception as exc:
        raise ReadingUnavailable(str(exc) or type(exc).__name__) from exc
    rows = answer.get("sentences") if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        raise ReadingUnavailable("the model's answer was not a list of sentences")

    kept = read(session)
    of_slug = kept.setdefault(reference["slug"], {})
    answered = 0
    for row in rows:
        if not isinstance(row, dict) or row.get("about") not in ANSWERS:
            continue
        try:
            sentence = sentences[int(row.get("n")) - 1]
        except (TypeError, ValueError, IndexError):
            continue
        of_slug[sentence["id"]] = {
            "about": row["about"], "why": " ".join(str(row.get("why") or "").split()),
            "sentence": sentence["text"], "text_hash": _hash(text),
            "model": MODEL, "at": now_iso(),
        }
        answered += 1
    if not answered:
        raise ReadingUnavailable("the model answered for none of the sentences")
    write_json_file(Path(session) / FILE, kept)
    return {"asked": len(sentences), "answered": answered, "model": MODEL}


def readings_that_hold(session, references: list[dict]) -> dict[tuple[str, str], dict]:
    """{(slug, sentence id): the reading} for the sentences still printed
    citing their source, where the source's text is what the reading was made
    on.  Read only when a reading is on record."""
    kept = read(session)
    if not kept:
        return {}
    from rendering.reference_chemical import texts_given

    given = texts_given(session)
    out = {}
    for ref in references:
        of_slug = kept.get(ref.get("slug")) or {}
        text = given.get(ref.get("slug"))
        for sentence in ref.get("sentences") or []:
            reading = of_slug.get(sentence["id"])
            if (isinstance(reading, dict) and text
                    and reading.get("text_hash") == _hash(text)
                    and reading.get("about") in ANSWERS):
                out[(ref["slug"], sentence["id"])] = {
                    k: reading.get(k) for k in ("about", "why", "model", "at")}
    return out
