"""
rendering/reference_verdicts.py — a person's validation of a report's
references: the part of the citations no check can make (ADR-0043).

The citation check (rendering.citations_validate) settles what a machine can:
every citation names a recorded source, the entry is complete, its DOI is
registered.  It says itself what it does not judge.  Two of those things are a
person's to settle, and this module records the person's verdict on each:

  * of a REFERENCE: the entry describes the work its DOI or address leads to;
  * of a SENTENCE that cites it: the source supports the sentence.

A third question is asked only of a reference that does not name the study's
test article (rendering.reference_chemical: the entry and the text the writer
was given were searched for the chemical's names):

  * of such a REFERENCE: it is rightly cited for this chemical.  Either
    answer says why, since a program found no reason of its own.

The work is DERIVED from the citation check's record: the references the
report lists and the sentences that cite each, as printed.  So there is work
only once a check holds, and a report whose citations were never checked has
none to show.

The verdicts (``reference_verdicts.json`` in the report's session) are
statements, kept with what they were made on:

  {"references": {slug: {"verdict", "note", "at", "by", "entry"}},
   "sentences":  {slug: {sentence id: {"verdict", "note", "at", "by", "sentence"}}},
   "chemical":   {slug: {"verdict", "note", "at", "by", "entry"}}}

Whether a verdict still holds is derived, never stored.  A reference's verdict
holds while the entry reads as it did when the verdict was given (so does the
answer to the third question).  A
sentence's verdict holds while that sentence is still printed citing that
source: a sentence written again in other words is another sentence, with no
verdict.  Nothing is ever removed by a change of the report; a verdict that no
longer applies simply is not counted.

``unsettled`` is what the publish gate reads (workflow.engine): a rejection
blocks, and so does anything without a verdict that holds.
"""

from __future__ import annotations

import hashlib

from common.session_files import read_json_or, session_file, write_json_file

FILE = "reference_verdicts.json"

VALIDATED, REJECTED = "validated", "rejected"
VERDICTS = (VALIDATED, REJECTED)

# The states a reference or a sentence is in, derived.
NOT_GIVEN, OUT_OF_DATE = "not_given", "out_of_date"


class VerdictError(ValueError):
    """A verdict that cannot be recorded; ``code`` says why."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def sentence_id(sentence: str) -> str:
    """The name a sentence is kept under: of its words, not of its place."""
    flat = " ".join(str(sentence).split())
    return hashlib.sha256(flat.encode("utf-8")).hexdigest()[:16]


#: The question of a reference that is not about its entry: see the module docstring.
CHEMICAL = "chemical"


def _empty() -> dict:
    return {"references": {}, "sentences": {}, CHEMICAL: {}}


def _clean(blob) -> dict:
    out = _empty()
    if isinstance(blob, dict):
        for part in out:
            if isinstance(blob.get(part), dict):
                out[part] = blob[part]
    return out


def load(dtxsid: str) -> dict:
    """The verdicts given on a report's references; none when there is no record."""
    return _clean(read_json_or(session_file(dtxsid, FILE)))


def _save(dtxsid: str, verdicts: dict) -> None:
    write_json_file(session_file(dtxsid, FILE), verdicts)


def _given(kept: dict | None, holds: bool) -> dict:
    if not isinstance(kept, dict) or kept.get("verdict") not in VERDICTS:
        return {"state": NOT_GIVEN}
    out = {"state": kept["verdict"] if holds else OUT_OF_DATE, "verdict": kept["verdict"],
           "note": kept.get("note"), "at": kept.get("at"), "by": kept.get("by")}
    return out


def work(record: dict | None, verdicts: dict | None, unnamed=()) -> dict:
    """The references to validate and where each stands.

    ``record``: the citation check's record that holds (None: there is no
    work to show).  Each reference carries its own state (``identity``) and
    its citing sentences with theirs; ``settled`` is true when the reference
    and every one of its sentences are validated.  ``unnamed``: the slugs of
    the references that do not name the test article
    (rendering.reference_chemical.flagged); each carries the third question
    (``chemical``), which is part of what settles it.
    """
    verdicts = _clean(verdicts)
    references = []
    for ref in (record or {}).get("references") or []:
        slug = ref.get("slug")
        if not slug:
            continue
        kept = verdicts["references"].get(slug)
        identity = _given(kept, isinstance(kept, dict) and kept.get("entry") == ref.get("entry"))
        of_slug = verdicts["sentences"].get(slug)
        of_slug = of_slug if isinstance(of_slug, dict) else {}
        sentences = []
        for text in ref.get("sentences") or []:
            sid = sentence_id(text)
            sentences.append({"id": sid, "text": text, **_given(of_slug.get(sid), True)})
        chemical = None
        if slug in unnamed:
            asked = verdicts[CHEMICAL].get(slug)
            chemical = _given(asked, isinstance(asked, dict)
                              and asked.get("entry") == ref.get("entry"))
        states = [identity["state"], *(s["state"] for s in sentences),
                  *([chemical["state"]] if chemical else [])]
        references.append({
            **{k: v for k, v in ref.items() if k != "sentences"},
            "identity": identity, "sentences": sentences, "chemical": chemical,
            "rejected": REJECTED in states,
            "settled": all(s == VALIDATED for s in states),
        })
    def states_of(r: dict) -> list[str]:
        return [r["identity"]["state"], *(s["state"] for s in r["sentences"]),
                *([r["chemical"]["state"]] if r["chemical"] else [])]

    total = sum(len(states_of(r)) for r in references)
    done = sum(states_of(r).count(VALIDATED) for r in references)
    rejected = sum(states_of(r).count(REJECTED) for r in references)
    return {
        "references": references,
        "counts": {"references": len(references),
                   "references_settled": sum(r["settled"] for r in references),
                   "not_naming": sum(r["chemical"] is not None for r in references),
                   "verdicts": total, "validated": done, "rejected": rejected,
                   "to_give": total - done - rejected},
    }


def unsettled(record: dict | None, verdicts: dict | None, unnamed=()) -> list[dict]:
    """What publishing waits for, of a citation check that holds: a blocker
    for the rejections, and one for what has no verdict that holds."""
    counts = work(record, verdicts, unnamed)["counts"]
    out = []
    if counts["rejected"]:
        out.append({"section_key": "references", "reason": "references_rejected",
                    "count": counts["rejected"]})
    if counts["to_give"]:
        out.append({"section_key": "references", "reason": "references_not_validated",
                    "count": counts["to_give"], "of": counts["verdicts"]})
    return out


def _target(record: dict | None, slug: str, sentence: str | None) -> tuple[dict, str | None]:
    """The reference (and the sentence's words) a verdict is about, as the
    check that holds lists them."""
    for ref in (record or {}).get("references") or []:
        if ref.get("slug") != slug:
            continue
        if sentence is None:
            return ref, None
        for text in ref.get("sentences") or []:
            if sentence_id(text) == sentence:
                return ref, text
        raise VerdictError("verdict_sentence_unknown",
                           "No sentence the report prints cites this source under that name.")
    raise VerdictError("verdict_reference_unknown",
                       "The report's reference list has no such source.")


def give(dtxsid: str, record: dict | None, slug: str, verdict: str, *,
         sentence: str | None = None, note: str | None = None, by: str | None = None,
         question: str | None = None) -> dict:
    """Record a person's verdict on a reference (``sentence`` None) or on one
    sentence that cites it (``sentence``: its id).  A rejection says why.
    ``question`` CHEMICAL: the verdict is on whether the reference is rightly
    cited for this chemical; it says why whichever way it goes."""
    from common.clock import now_iso

    if verdict not in VERDICTS:
        raise VerdictError("verdict_unknown", f"A verdict is one of: {', '.join(VERDICTS)}.")
    note = (note or "").strip() or None
    if question not in (None, CHEMICAL) or (question and sentence is not None):
        raise VerdictError("verdict_unknown", "There is no such question of a reference.")
    if verdict == REJECTED and not note:
        raise VerdictError("verdict_needs_reason", "A rejection says what is wrong.")
    if question == CHEMICAL and not note:
        raise VerdictError("verdict_needs_reason",
                           "The source does not name the test article: the answer says why "
                           "it is rightly cited for this chemical.")
    ref, text = _target(record, slug, sentence)
    from common.actor import about, current_name
    # named as a reader knows it: its number and title, not its internal name
    label = str(ref.get("title") or ref.get("entry") or slug)
    number = ref.get("number")
    about("reference", (f"[{number}] " if number is not None else "") + label[:100])
    if text is not None:
        about("sentence", text[:120])
    kept = {"verdict": verdict, "note": note, "at": now_iso(), "by": current_name() or by}
    verdicts = load(dtxsid)
    if question == CHEMICAL:
        verdicts[CHEMICAL][slug] = {**kept, "entry": ref.get("entry")}
    elif sentence is None:
        verdicts["references"][slug] = {**kept, "entry": ref.get("entry")}
    else:
        verdicts["sentences"].setdefault(slug, {})[sentence] = {**kept, "sentence": text}
    _save(dtxsid, verdicts)
    return verdicts


def take_back(dtxsid: str, slug: str, *, sentence: str | None = None,
              question: str | None = None) -> dict:
    """Withdraw a verdict: the reference or sentence then has none."""
    verdicts = load(dtxsid)
    if question == CHEMICAL:
        found = verdicts[CHEMICAL].pop(slug, None)
    elif sentence is None:
        found = verdicts["references"].pop(slug, None)
    else:
        found = (verdicts["sentences"].get(slug) or {}).pop(sentence, None)
    if found is None:
        raise VerdictError("verdict_not_given", "There is no verdict to take back.")
    _save(dtxsid, verdicts)
    return verdicts
