"""
narrative/coherence_check.py — do the report's sections agree with each other?

A report is written by several hands: code builds the results and their
sentences, models write the Background, the Summary and the interpretations,
and people change what they wrote.  A person's change stands over a model's
text, so two sections can come to say different things of one finding: a
direction, a dose, a sex, an organ, whether an effect was significant, or a
conclusion that no longer follows from a result.  No rule finds that; a reader
does.

This check has a language model read the report as printed
(rendering.printed_text) and list the pairs of statements that contradict
each other, each quoted as written and placed in its section.  It then keeps
only what it can find: a statement that is not in its section word for word
is dropped, so nothing the model made up is shown.

What it finds is for the author team, not a verdict on the text.  Each finding
is answered by a person: either the text is changed (the check then reads as
out of date, and is run again), or the person says the statements stand as
written, and why.  Publishing waits for the findings that have no answer
(workflow.publish_gate).

``coherence_check.json`` in the report's session is the record of the last
check, with the state of the report it was made on (as the citation check's:
rendering.citations_validate); ``coherence_answers.json`` keeps the answers,
by the two statements a finding is of, so an answer stays when a later check
finds the same pair again.
"""

from __future__ import annotations

import hashlib
import logging
import re

from common.session_files import read_dict_or, session_file, write_json_file

logger = logging.getLogger(__name__)

RECORD_FILE = "coherence_check.json"
ANSWERS_FILE = "coherence_answers.json"

#: The model asked.  Canonical id; the endpoint puts it in its own convention.
MODEL = "claude-sonnet-4-6"

NOT_CHECKED, OUT_OF_DATE, AGREES, DISAGREES = "not_checked", "out_of_date", "agrees", "disagrees"

#: The most a report's text may run to and still be read in one request.
_MOST = 400_000

_SYSTEM = (
    "You are checking a toxicology report for internal consistency before it is published. "
    "You are given its sections as printed. Find statements that contradict each other. "
    "Quote each statement exactly as it is written, character for character. "
    "Answer ONLY with JSON."
)


class CheckUnavailable(RuntimeError):
    """The model could not be asked, or did not answer usably."""


class AnswerError(ValueError):
    """An answer that cannot be recorded; ``code`` says why."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _flat(text) -> str:
    return " ".join(str(text or "").split())


def finding_id(a: str, b: str) -> str:
    """The name of a finding: of its two statements, in either order."""
    pair = sorted((_flat(a), _flat(b)))
    return hashlib.sha256("\x00".join(pair).encode("utf-8")).hexdigest()[:16]


def _where(section: dict) -> str:
    """A section as a reader finds it: its heading under the ones above it."""
    return section.get("where") or section["heading"]


_NUMBERED = re.compile(r"\b[Ss]ections? (\d+)\b")


def _why(said, sections: list[dict]) -> str:
    """The model's explanation, a section's number in the request replaced
    by its heading: the numbers are the request's, not the report's."""
    def named(match: re.Match) -> str:
        n = int(match.group(1))
        return f"“{_where(sections[n - 1])}”" if 0 < n <= len(sections) else match.group(0)
    return _NUMBERED.sub(named, _flat(said))


def _same_pair(one: dict, other: dict) -> bool:
    """Whether two findings are one: the same two sections, and each
    statement of one within the statement of the other (a longer quote of
    the same sentence)."""
    def within(x: dict, y: dict) -> bool:
        return x["section"] == y["section"] and (x["quote"] in y["quote"] or y["quote"] in x["quote"])
    return ((within(one["a"], other["a"]) and within(one["b"], other["b"]))
            or (within(one["a"], other["b"]) and within(one["b"], other["a"])))


def _prompt(sections: list[dict]) -> str:
    parts = []
    for i, section in enumerate(sections, 1):
        parts.append(f"=== SECTION {i}: {_where(section)} ===\n{section['text']}\n")
    return (
        "The report, section by section:\n\n" + "\n".join(parts) + "\n"
        "=== END OF THE REPORT ===\n\n"
        "List every pair of statements that cannot both be true as written. For example:\n"
        "  - the same finding with another direction, dose, sex, organ, tissue, or species;\n"
        "  - an effect called significant in one place and not significant in another;\n"
        "  - a number given two ways (a dose, a count, a benchmark dose, a group size);\n"
        "  - a conclusion that states the opposite of a result reported elsewhere.\n"
        "Do not list: a statement that is merely more or less detailed than another; a\n"
        "difference of wording; two statements about different endpoints, sexes or species.\n\n"
        "For each pair give the number of the section each statement is in, the statement\n"
        "quoted exactly (one sentence, copied character for character), and one or two\n"
        "sentences on why they cannot both be true. In that explanation name a section\n"
        "by its heading, never by its number. Give each pair once.\n\n"
        'Return JSON of this form, with an empty list when nothing contradicts:\n'
        '{"findings": [{"a": {"section": 3, "quote": "..."}, '
        '"b": {"section": 7, "quote": "..."}, "why": "..."}]}'
    )


def _ask(dtxsid: str, prompt: str) -> object:
    """One call to a model the study's data may go to; the parsed JSON."""
    from narrative import model_policy
    from styling_export.llm_helpers import llm_generate_json

    model_policy.check(dtxsid, [MODEL])
    return llm_generate_json("coherence_check", prompt, _SYSTEM,
                             model=MODEL, max_tokens=8192, temperature=0.0)


def _placed(side, sections: list[dict]) -> dict | None:
    """A statement the model gave, as it is in the report: its section's
    heading and its words, or None when the section does not hold them."""
    if not isinstance(side, dict):
        return None
    try:
        section = sections[int(side.get("section")) - 1]
    except (TypeError, ValueError, IndexError):
        return None
    quote = _flat(side.get("quote")).strip("\"“”")
    if len(quote) < 12 or quote not in _flat(section["text"]):
        return None
    return {"section": _where(section), "quote": quote}


def examine(dtxsid: str, sections: list[dict]) -> dict:
    """What the model finds in the sections: ``{sections, findings, dropped}``.
    A finding is two statements placed in the report and why they disagree;
    ``dropped`` counts what the model gave that could not be placed."""
    if not sections:
        return {"sections": 0, "findings": [], "dropped": 0}
    prompt = _prompt(sections)
    if len(prompt) > _MOST:
        raise CheckUnavailable("the report's text is too long to be read in one request")
    try:
        answer = _ask(dtxsid, prompt)
    except Exception as exc:
        raise CheckUnavailable(str(exc) or type(exc).__name__) from exc
    rows = answer.get("findings") if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        raise CheckUnavailable("the model's answer was not a list of findings")
    findings, seen, dropped = [], set(), 0
    for row in rows:
        a = _placed(row.get("a"), sections) if isinstance(row, dict) else None
        b = _placed(row.get("b"), sections) if isinstance(row, dict) else None
        if a is None or b is None or a == b:
            dropped += 1
            continue
        fid = finding_id(a["quote"], b["quote"])
        if fid in seen:
            continue
        seen.add(fid)
        found = {"id": fid, "a": a, "b": b, "why": _why(row.get("why"), sections)}
        if any(_same_pair(found, earlier) for earlier in findings):
            continue                     # the same two sentences, quoted longer
        findings.append(found)
    return {"sections": len(sections), "findings": findings, "dropped": dropped}


def check(dtxsid: str, *, view: str | None = None, checked_by: str | None = None,
          inputs=None) -> dict:
    """Read the report as it is presented, record what is found, and return
    the record.  Raises CheckUnavailable when the model could not be asked or
    gave nothing usable; the record already kept then stays."""
    from common.clock import now_iso
    from document_model.view_config import DEFAULT_VIEW
    from rendering.kept_render import content_fingerprint
    from rendering.printed_text import printed_sections

    view = view or DEFAULT_VIEW
    # The state the check is made on is taken before the report is read, so a
    # change made while it runs shows the record out of date.
    fingerprint = content_fingerprint(dtxsid)
    if inputs is None:
        from rendering.preview_surface import preview_inputs
        inputs = preview_inputs(dtxsid, view)
    data, tree = inputs
    found = examine(dtxsid, printed_sections(data, tree))
    record = {"dtxsid": dtxsid, "view": view, "checked_at": now_iso(), "checked_by": checked_by,
              "model": MODEL, "content_fingerprint": fingerprint, **found}
    write_json_file(session_file(dtxsid, RECORD_FILE), record)
    return record


def read_record(dtxsid: str) -> dict | None:
    return read_dict_or(session_file(dtxsid, RECORD_FILE))


def answers(dtxsid: str) -> dict:
    blob = read_dict_or(session_file(dtxsid, ANSWERS_FILE), {})
    return {fid: kept for fid, kept in blob.items() if isinstance(kept, dict)}


def findings(record: dict | None, given: dict | None) -> list[dict]:
    """The record's findings, each with the answer a person gave it (None
    when it has none)."""
    given = given if isinstance(given, dict) else {}
    out = []
    for finding in (record or {}).get("findings") or []:
        kept = given.get(finding.get("id"))
        answer = ({k: kept.get(k) for k in ("note", "at", "by")}
                  if isinstance(kept, dict) and kept.get("note") else None)
        out.append({**finding, "answer": answer})
    return out


def status(dtxsid: str, record: dict | None | bool = False, given: dict | None = None) -> dict:
    """Where the check stands, derived: ``not_checked``, ``out_of_date`` (the
    report changed after the check), ``agrees`` (the check that holds found
    nothing) or ``disagrees``, with how many findings have no answer."""
    from rendering.kept_render import content_fingerprint

    if record is False:
        record = read_record(dtxsid)
    if not isinstance(record, dict):
        return {"state": NOT_CHECKED}
    out = {"checked_at": record.get("checked_at"), "checked_by": record.get("checked_by"),
           "model": record.get("model")}
    if record.get("content_fingerprint") != content_fingerprint(dtxsid):
        return {"state": OUT_OF_DATE, **out}
    found = findings(record, answers(dtxsid) if given is None else given)
    return {"state": DISAGREES if found else AGREES, **out, "findings": len(found),
            "unanswered": sum(f["answer"] is None for f in found)}


def unanswered(dtxsid: str, record: dict | None, given: dict | None) -> list[dict]:
    """What publishing waits for (the maintainer's decision, 2026-12-15): a
    check that holds, and a person's answer to each of its findings.  A check
    never made (``coherence_not_checked``) or made on a report that has
    changed since (``coherence_out_of_date``) blocks as the citation check
    does; a check that holds blocks while a finding has no answer."""
    stand = status(dtxsid, record, given)
    if stand["state"] in (NOT_CHECKED, OUT_OF_DATE):
        return [{"section_key": "coherence", "reason": f"coherence_{stand['state']}"}]
    if stand["state"] != DISAGREES or not stand["unanswered"]:
        return []
    return [{"section_key": "coherence", "reason": "contradictions_unanswered",
             "count": stand["unanswered"], "of": stand["findings"]}]


def answer(dtxsid: str, finding: str, note: str | None, *, by: str | None = None) -> dict:
    """Record that the two statements of a finding stand as written, and why."""
    from common.actor import about, current_name
    from common.clock import now_iso

    note = _flat(note)
    if not note:
        raise AnswerError("coherence_answer_needs_reason",
                          "The answer says why the two statements stand as written.")
    found = next((f for f in (read_record(dtxsid) or {}).get("findings") or []
                  if f.get("id") == finding), None)
    if found is None:
        raise AnswerError("coherence_finding_unknown", "The last check has no such finding.")
    about("section", found["a"]["section"])
    about("section", found["b"]["section"])
    kept = answers(dtxsid)
    kept[finding] = {"note": note, "at": now_iso(), "by": current_name() or by,
                     "a": found["a"]["quote"], "b": found["b"]["quote"]}
    write_json_file(session_file(dtxsid, ANSWERS_FILE), kept)
    return kept


def take_back(dtxsid: str, finding: str) -> dict:
    kept = answers(dtxsid)
    if kept.pop(finding, None) is None:
        raise AnswerError("coherence_answer_not_given", "There is no answer to take back.")
    write_json_file(session_file(dtxsid, ANSWERS_FILE), kept)
    return kept
