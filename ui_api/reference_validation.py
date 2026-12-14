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
CHEMICAL_SAY = ("A source gathered for the Background, or added by a person, is searched for "
                "the names of the test article: in its entry and in the text the writer was "
                "given of it. A source that names it nowhere may still be rightly cited, or "
                "may be about another chemical: a program cannot tell, so the question is "
                "asked here, and either answer says why.")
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
                 "chemical_say": CHEMICAL_SAY,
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

    session = existing_session(dtxsid)
    names = chemical_flags(session, record)
    found = rv.work(record, rv.load(dtxsid), {s for s, f in names.items() if not f["named"]})
    readings = model_readings(session, found["references"])
    listed = [r for r in found["references"]]
    statements = _statements(listed)
    references = []
    for ref in listed:
        shown = _entry(dtxsid, {**ref, "sentences": []}, statements)
        shown.pop("cited_in", None)
        flag = names.get(ref["slug"])
        references.append({
            **shown, "identity": ref["identity"],
            "sentences": [{**s, "reading": readings.get((ref["slug"], s["id"]))}
                          for s in ref["sentences"]],
            # Whether the source names the test article (None: not asked of a
            # source of this origin), and the verdict the page asks for when
            # it does not.
            "names_test_article": _names_say(flag) if flag else None,
            "chemical": ref["chemical"],
            # Whether a model can be asked to read the sentences against the
            # source: only where the text the writer was given is on record.
            "reading": _reading_act(flag, ref),
            "settled": ref["settled"], "rejected": ref["rejected"]})
    counts = found["counts"]
    state = ("nothing" if not counts["verdicts"] else "rejected" if counts["rejected"]
             else "to_give" if counts["to_give"] else "complete")
    return {**out, "state": state, "check_state": stand, "say": _progress_say(counts),
            "check_failed_say": ("The citation check that these references come from found "
                                 "errors. They are listed on the Citations tab; correcting "
                                 "them may change this list.") if stand == FAILED else None,
            "references": references, "counts": counts, "act": _act(dtxsid)}


def chemical_flags(session, record: dict) -> dict:
    from rendering.reference_chemical import flags
    return flags(session, record)


def model_readings(session, references: list[dict]) -> dict:
    from narrative.citation_reading import readings_that_hold
    return readings_that_hold(session, references)


def _names_say(flag: dict) -> dict:
    """The flag in words: what was searched, for what, and what was found."""
    searched = " and ".join(flag["searched"])
    looked_for = ", ".join(f"{t['term']} ({t['what']})" for t in flag["terms"])
    if flag["named"]:
        say = ("Names the test article: " + ", ".join(t["term"] for t in flag["by"])
               + f" (found in {searched}).")
    else:
        say = (f"Does not name the test article. Searched: {searched}. Looked for: "
               f"{looked_for}."
               + ("" if flag["text_on_record"] else " The text of the source itself is not "
                  "on record, so only its entry could be searched."))
    return {"named": flag["named"], "by": flag["by"], "searched": flag["searched"],
            "text_on_record": flag["text_on_record"], "say": say}


def _reading_act(flag: dict | None, ref: dict) -> dict | None:
    """Whether a model can be asked to read this reference's sentences."""
    if flag is None:
        return None
    if not ref["sentences"]:
        return {"allowed": False, "say": "No printed sentence cites this source."}
    if not flag["text_on_record"]:
        return {"allowed": False,
                "say": ("The text of this source is not on record, so a model has nothing "
                        "to read the sentences against.")}
    return {"allowed": True, "say": None}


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
                 note: str | None = None, question: str | None = None) -> dict:
    """Record a person's verdict on a reference (``sentence`` None) or on one
    sentence that cites it. Refused while no citation check holds, on a study
    of a report, on a published book's content and on the finished side of a
    demonstration pair; a rejection without a reason; a reference or sentence
    the check does not list."""
    from rendering import reference_verdicts as rv

    record = _record_that_holds(dtxsid)
    try:
        if question == rv.CHEMICAL and slug not in {
                s for s, f in chemical_flags(existing_session(dtxsid), record).items()
                if not f["named"]}:
            raise rv.VerdictError("verdict_not_asked",
                                  "This question is asked only of a source that does not "
                                  "name the test article.")
        rv.give(dtxsid, record, slug, verdict, sentence=sentence, note=note, by="person",
                question=question)
    except rv.VerdictError as error:
        raise _refuse(dtxsid, error) from error
    logger.info("%s: %s on %s%s", dtxsid, verdict, slug, f" sentence {sentence}" if sentence else "")
    what = ("the source's use for this chemical" if question else
            "the sentence" if sentence else "the reference")
    return {"ok": True,
            "say": (f"Recorded: {what} is validated." if verdict == rv.VALIDATED
                    else f"Recorded: {what} is rejected. Publishing waits until it is corrected.")}


def ask_model(dtxsid: str, slug: str) -> dict:
    """Ask a language model to read the sentences that cite one reference
    against the text the writer was given of it: for each, whether what it
    states is about the test article according to the source.  The answers
    are kept and shown beside the sentences as a model's reading; they are no
    verdict and count toward nothing.  Refused where the text of the source
    is not on record, for a source the question is not asked of, and when no
    model the study's data may go to answers."""
    from narrative import citation_reading as cr
    from narrative.model_policy import ModelNotAllowed
    from rendering import reference_verdicts as rv
    from rendering.reference_chemical import texts_given

    record = _record_that_holds(dtxsid)
    session = existing_session(dtxsid)
    flag = chemical_flags(session, record).get(slug)
    reference = next((r for r in rv.work(record, rv.load(dtxsid))["references"]
                      if r["slug"] == slug), None)
    if reference is None:
        raise _refuse(dtxsid, rv.VerdictError("verdict_reference_unknown",
                                              "The report's reference list has no such source."))
    act = _reading_act(flag, reference)
    if not act or not act["allowed"]:
        raise StudyRefusal("reading_not_possible", f"{dtxsid}: {slug} cannot be read", 409,
                           {"id": dtxsid, "why": (act or {}).get("say") or (
                               "A model's reading is offered for a source gathered for the "
                               "Background or added by a person.")})
    try:
        out = cr.ask(dtxsid, session, reference, texts_given(session)[slug], flag["terms"])
    except cr.ReadingUnavailable as unavailable:
        if isinstance(unavailable.__cause__, ModelNotAllowed):
            raise StudyRefusal("model_not_allowed", str(unavailable), 403,
                               {"id": dtxsid}) from unavailable
        raise StudyRefusal("reading_unavailable", f"{dtxsid}: {unavailable}", 502,
                           {"id": dtxsid}) from unavailable
    n = out["answered"]
    return {"ok": True, **out,
            "say": (f"A model read {n} of {out['asked']} "
                    f"{'sentence' if out['asked'] == 1 else 'sentences'} against the source. "
                    "Its reading is shown beside each sentence. It is a suggestion: the "
                    "verdict is given by a person.")}


def take_back_verdict(dtxsid: str, slug: str, *, sentence: str | None = None,
                      question: str | None = None) -> dict:
    """Withdraw a verdict; the reference or sentence then has none."""
    from rendering import reference_verdicts as rv
    from ui_api.demo import require_not_reference

    existing_session(dtxsid)
    require_not_reference(dtxsid)
    try:
        rv.take_back(dtxsid, slug, sentence=sentence, question=question)
    except rv.VerdictError as error:
        raise _refuse(dtxsid, error) from error
    return {"ok": True, "say": "The verdict is taken back."}
