"""
ui_api/reference_validation.py — validating the report's references: the
page's read and its two acts (ADR-0043).

The core is ``rendering.reference_verdicts``: the work is derived from the
citation check that holds, a verdict is a person's statement on a reference
or on a sentence that cites it, and whether it still holds is derived. This
module says where the page stands in words, joins each reference with what
the Citations tab shows of it (its link, where it came from, the statements a
knowledge base took from a paper), and refuses what cannot be done.

The references are the report's: a study of a report over several studies is
pointed at its report. A published book's content is published as it is and
has nothing to validate here.
"""

from __future__ import annotations

import logging

from ui_api.sessions import existing_session
from ui_api.studies import StudyRefusal
from ui_api.writing import _kind

logger = logging.getLogger(__name__)

WHAT_SAY = ("The citation check settles what a program can: every citation names a recorded "
            "source, its entry is complete, its DOI is registered or its address answers. Two "
            "things it does not judge are a person's to say, here, for every reference the "
            "report lists.")
IDENTITY_SAY = ("The reference: the entry describes the work its DOI or address leads to. "
                "Open the link and compare the authors, year, title, journal and pages.")
SUPPORT_SAY = ("Each sentence that cites it: the source supports the sentence. Compare the "
               "sentence with the statements taken from the paper and, where it matters, with "
               "the paper itself.")
HOLDS_SAY = ("A verdict holds while what it was given on stands: a reference's while its entry "
             "reads the same, a sentence's while that sentence is still printed citing that "
             "source. A sentence written again in other words is asked again.")

_WAITS = {
    "not_checked": ("The references are listed by the citation check, and the citations of "
                    "this report have not been checked yet. Check the citations first."),
    "out_of_date": ("The report changed after its citations were checked, so the list of "
                    "references may no longer be the report's. Check the citations again; "
                    "the verdicts already given are kept and hold wherever the reference and "
                    "the sentence are unchanged."),
}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _act(dtxsid: str) -> dict:
    """Whether a verdict can be given on this session, and why not."""
    from ui_api.demo import require_not_reference
    from ui_api.refusals import explain

    try:
        require_not_reference(dtxsid)
    except Exception as exc:  # noqa: BLE001 — shown as the reason, in plain words
        return {"allowed": False, "say": explain(exc)["error"]["say"]}
    return {"allowed": True, "say": None}


def _progress_say(counts: dict) -> str:
    if not counts["verdicts"]:
        return "The report lists no reference: there is nothing to validate."
    if counts["rejected"]:
        return (f"{_plural(counts['rejected'], 'verdict is a rejection', 'verdicts are rejections')}"
                f"; {counts['validated']} of {counts['verdicts']} validated. A rejection holds "
                "publishing until what it is about is corrected.")
    if counts["to_give"]:
        return (f"{counts['validated']} of {counts['verdicts']} verdicts given "
                f"({counts['references_settled']} of {_plural(counts['references'], 'reference', 'references')} "
                "complete). Publishing waits for the rest.")
    return (f"Every reference and every sentence that cites one is validated "
            f"({_plural(counts['references'], 'reference', 'references')}, {counts['verdicts']} verdicts).")


def validation(dtxsid: str) -> dict:
    """Where the validation of the report's references stands, and the work."""
    from rendering import reference_verdicts as rv
    from rendering.citations_validate import FAILED, PASSED, read_record, status
    from ui_api.writing_references import _entry, _statements

    existing_session(dtxsid)
    kind = _kind(dtxsid)
    out: dict = {"id": dtxsid, "kind": kind["kind"], "what_say": WHAT_SAY,
                 "identity_say": IDENTITY_SAY, "support_say": SUPPORT_SAY, "holds_say": HOLDS_SAY,
                 "references": [], "counts": None, "act": {"allowed": False, "say": None}}
    if kind["kind"] == "member":
        parent = kind["relations"]["parent"]
        return {**out, "state": "of_report", "report": {"id": parent},
                "say": ("The reference list is the report's: a study of a report prints none "
                        "of its own. The references are validated on the report's page.")}
    if kind["kind"] == "companion":
        return {**out, "state": "not_asked",
                "say": ("This is a published book's content, published as it is: its "
                        "references are not validated here.")}
    record = read_record(dtxsid)
    stand = status(dtxsid, record)["state"]
    if stand not in (PASSED, FAILED):
        return {**out, "state": "waits", "check_state": stand, "say": _WAITS[stand]}

    found = rv.work(record, rv.load(dtxsid))
    listed = [r for r in found["references"]]
    statements = _statements(listed)
    references = []
    for ref in listed:
        shown = _entry(dtxsid, {**ref, "sentences": []}, statements)
        shown.pop("cited_in", None)
        references.append({**shown, "identity": ref["identity"], "sentences": ref["sentences"],
                           "settled": ref["settled"], "rejected": ref["rejected"]})
    counts = found["counts"]
    state = ("nothing" if not counts["verdicts"] else "rejected" if counts["rejected"]
             else "to_give" if counts["to_give"] else "complete")
    return {**out, "state": state, "check_state": stand, "say": _progress_say(counts),
            "check_failed_say": ("The citation check that these references come from found "
                                 "errors. They are listed on the Citations tab; correcting "
                                 "them may change this list.") if stand == FAILED else None,
            "references": references, "counts": counts, "act": _act(dtxsid)}


def _record_that_holds(dtxsid: str) -> dict:
    """The citation check's record the verdicts are given on, or the refusal."""
    from rendering.citations_validate import FAILED, PASSED, read_record, status
    from ui_api.demo import require_not_reference

    existing_session(dtxsid)
    require_not_reference(dtxsid)
    kind = _kind(dtxsid)
    if kind["kind"] == "companion":
        raise StudyRefusal("read_only_session", f"{dtxsid} is a published book's content",
                           409, {"id": dtxsid})
    if kind["kind"] == "member":
        parent = kind["relations"]["parent"]
        raise StudyRefusal("citations_are_the_reports",
                           f"{dtxsid} is a study of the report {parent}; the report prints "
                           "the reference list", 409, {"id": dtxsid, "parent": parent})
    record = read_record(dtxsid)
    stand = status(dtxsid, record)["state"]
    if stand not in (PASSED, FAILED):
        raise StudyRefusal("references_wait_for_check",
                           f"the citation check of {dtxsid} is {stand}", 409,
                           {"id": dtxsid, "why": _WAITS[stand]})
    return record


def _refuse(dtxsid: str, error) -> StudyRefusal:
    status_code = 404 if error.code == "verdict_not_given" else 422
    return StudyRefusal(error.code, f"{dtxsid}: {error}", status_code, {"id": dtxsid})


def give_verdict(dtxsid: str, slug: str, verdict: str, *, sentence: str | None = None,
                 note: str | None = None) -> dict:
    """Record a person's verdict on a reference (``sentence`` None) or on one
    sentence that cites it. Refused while no citation check holds, on a study
    of a report, on a published book's content and on the finished side of a
    demonstration pair; a rejection without a reason; a reference or sentence
    the check does not list."""
    from rendering import reference_verdicts as rv

    record = _record_that_holds(dtxsid)
    try:
        rv.give(dtxsid, record, slug, verdict, sentence=sentence, note=note, by="person")
    except rv.VerdictError as error:
        raise _refuse(dtxsid, error) from error
    logger.info("%s: %s on %s%s", dtxsid, verdict, slug, f" sentence {sentence}" if sentence else "")
    what = "the sentence" if sentence else "the reference"
    return {"ok": True,
            "say": (f"Recorded: {what} is validated." if verdict == rv.VALIDATED
                    else f"Recorded: {what} is rejected. Publishing waits until it is corrected.")}


def take_back_verdict(dtxsid: str, slug: str, *, sentence: str | None = None) -> dict:
    """Withdraw a verdict; the reference or sentence then has none."""
    from rendering import reference_verdicts as rv
    from ui_api.demo import require_not_reference

    existing_session(dtxsid)
    require_not_reference(dtxsid)
    try:
        rv.take_back(dtxsid, slug, sentence=sentence)
    except rv.VerdictError as error:
        raise _refuse(dtxsid, error) from error
    return {"ok": True, "say": "The verdict is taken back."}
