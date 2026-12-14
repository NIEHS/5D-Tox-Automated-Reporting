"""
ui_api.setup — the new interface's "Report setup" page (module D5), first
version: who wrote the report and how it is published.

The authors and contributors and the publication details (report number, DOI,
date) are in no data file: the study
team states them, typed on this page (the maintainer's decision, 2026-12-01:
they are details of the report, not of the data).  ``pipeline.report_details``
is the one place they are read, checked and written; this module says, for the
session the page is opened on, which of them are that session's to state, what
is on record, and what the report prints from it.

  a report over several studies   the people and the publication details
  a study of such a report        nothing: they are its report's
  a study that is a report alone  the people and the publication details

The strain designation of the title is a study fact, stated with the strain on
the Study facts page (ui_api.facts) and not here (2026-12-03: no overlap).
  a published book's content      nothing: the book's are the book's

The view is derived from what is on disk and writes nothing.  The save goes
through safeguards.guarded.

Not here (the rest of D5, not built): the report's structure, its layout
styles, saved views, the files deposited with the report.
"""

from __future__ import annotations

import logging

from safeguards.refusals import Refusal, StudyRefusal, register
from ui_api.sessions import existing_folder

logger = logging.getLogger(__name__)

#: The refusals of this page's own making; the rest are the shared catalog's.
SETUP_REFUSALS: dict[str, Refusal] = {
    "report_details_invalid": Refusal(422, (
        "The details were not saved: {problems}"), None),
    "report_details_are_the_reports": Refusal(409, (
        "This is a study of the report {parent}. The authors, contributors and "
        "publication details are the report's, stated on its Report setup page."), "study"),
}

#: What this page states (the maintainer, 2026-12-03: no overlap with Study
#: facts). The strain designation is a study fact: it is stated with the
#: strain, on the Study facts page, and nowhere else.
PAGE_PARTS = ("authors", "contributors", "publication")
register(SETUP_REFUSALS)

#: A person, as a row states them: the key, its heading, what to enter.
PERSON_FIELDS = (
    ("name", "Name", "As the report prints it, for example \"J.A. Smith\"."),
    ("role", "Role", "The person's part in the study, for example \"Study Scientist\". "
                     "May be left empty."),
    ("affiliation", "Affiliation", "Where the person works, as the report prints it."),
    ("contribution", "Contribution", "What the person did, in the words the published "
                                     "reports use (\"Conducted studies and evaluated "
                                     "data\"). People who share one are listed together."),
)

PUBLICATION_FIELDS = (
    ("report_number", "Report series number", "The number in the NIEHS Report Series, "
                                              "for example 12. Assigned at publication."),
    ("doi", "DOI", "For example 10.22427/NIEHS-12. Assigned at publication."),
    ("report_date", "Publication date", "As the report prints it, for example April 2026."),
)

_PART_SAY = {
    "authors": "the authors",
    "contributors": "the contributors",
    "publication": "the publication details",
    "strain_designation": "the strain designation",
}


def _whose(dtxsid: str) -> dict:
    """Which details are this session's to state, and where the others are:
    ``{role, parts, say, report, members}``."""
    from pipeline import report_details as rd
    from ui_api.studies import session_kind

    info = session_kind(dtxsid)
    kind, relations = info["kind"], info["relations"]
    members = [m for m in relations.get("members", [])]
    if kind == "companion":
        return {"role": "companion", "parts": (), "report": None, "members": [],
                "say": "This is the published book's own content. Its authors and "
                       "publication details are the book's, and are not stated here."}
    if kind == "report":
        return {"role": "report", "parts": _here(rd.PARTS_OF["report"]), "report": None,
                "members": members,
                "say": "This report covers several studies. Its authors, contributors and "
                       "publication details are stated here, once for all of them."}
    if kind == "member":
        parent = relations.get("parent")
        return {"role": "member", "parts": _here(rd.PARTS_OF["member"]), "report": parent,
                "members": [],
                "say": f"This study is part of the report {parent}. The authors, "
                       "contributors and publication details are the report's, and are "
                       "stated on the report's Report setup page."}
    return {"role": "study", "parts": _here(rd.PARTS_OF["study"]), "report": None,
            "members": [], "say": None}


def _here(parts) -> tuple[str, ...]:
    """The details of a session that this page states."""
    return tuple(p for p in parts if p in PAGE_PARTS)


def _save_verdict(dtxsid: str, whose: dict) -> dict:
    from ui_api.demo import pair_of
    from ui_api.refusals import say

    if not whose["parts"]:
        return {"allowed": False, "say": whose["say"]}
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        return {"allowed": False, "say": say("demo_reference", counterpart=pair["counterpart"]),
                "counterpart": pair["counterpart"]}
    return {"allowed": True, "say": None}


def _missing(details: dict, parts: tuple[str, ...]) -> list[dict]:
    """What the report prints as pending because it is not stated yet. The
    publication's number and DOI are assigned at publication, so their absence
    before then is as it should be and is not listed."""
    out = []
    if "authors" in parts and not details["authors"]:
        out.append({"part": "authors",
                    "say": "No author is stated: the report's Authors part is empty."})
    if "contributors" in parts and not details["contributors"]:
        out.append({"part": "contributors",
                    "say": "No contributor is stated: the report's Contributors part is empty."})
    return out


def _versions(session) -> int:
    from pipeline import report_details as rd
    kept = session / "history" / rd.HISTORY_KEY
    return len(list(kept.glob("*.json"))) if kept.is_dir() else 0


def _people_elsewhere(session) -> list[dict]:
    """The people stated on the other reports of this store, for picking from
    instead of typing them again: one entry per name and roster, as the report
    saved most recently states them, with that report.  Read from the reports'
    own records (``front_matter.json``); nothing is taken from a published
    book's printed text."""
    from pipeline import report_details as rd

    found: dict[tuple[str, str], tuple[float, dict]] = {}
    for other in sorted(session.parent.iterdir()):
        record = other / rd.FILE
        if other == session or other.name.startswith("_") or not record.is_file():
            continue
        try:
            details, saved_at = rd.load(other), record.stat().st_mtime
        except Exception:               # a damaged record offers nobody; it is said elsewhere
            logger.warning("report details of %s could not be read", other.name)
            continue
        for roster in rd.ROSTERS:
            for person in details[roster]:
                key = (roster, person["name"].casefold())
                if person["name"] and (key not in found or found[key][0] < saved_at):
                    found[key] = (saved_at, {**person, "roster": roster, "from": other.name})
    return sorted((p for _, p in found.values()), key=lambda p: (p["roster"], p["name"].casefold()))


def details_view(dtxsid: str) -> dict:
    """Everything the Report setup page shows."""
    from pipeline import report_details as rd

    session = existing_folder(dtxsid)
    whose = _whose(dtxsid)
    details = rd.load(session)
    parts = list(whose["parts"])
    missing = _missing(details, whose["parts"])
    stated_file = (session / rd.FILE).is_file()
    if not parts:
        say = whose["say"]
    elif missing:
        say = " ".join(m["say"] for m in missing)
    else:
        say = "The report's details are stated."
    return {
        "id": dtxsid,
        "role": whose["role"],
        "whose_say": whose["say"],
        "report": whose["report"],
        "members": whose["members"],
        "parts": parts,
        "details": {k: v for k, v in details.items() if k in parts},
        "printed": rd.printed(details),
        "missing": missing,
        "stated": stated_file,
        "earlier_versions": _versions(session),
        # The people of other reports, to pick from; none when this session
        # states no people.
        "people_elsewhere": (_people_elsewhere(session)
                             if any(p in parts for p in rd.ROSTERS) else []),
        "person_fields": [{"key": k, "label": label, "help": text}
                          for k, label, text in PERSON_FIELDS],
        "publication_fields": [{"key": k, "label": label, "help": text}
                               for k, label, text in PUBLICATION_FIELDS],
        "acts": {"save": _save_verdict(dtxsid, whose)},
        "not_built": ("Which sections the report has is stated on the Report definition "
                      "page, not here. The report's layout styles and its saved views are "
                      "not set in this interface yet."),
        "say": say,
    }


def save_details(dtxsid: str, given: dict | None) -> dict:
    """Record what a person states. Refused, with nothing written, when the
    session states none of this, on the finished side of a demonstration
    pair, and when anything stated is wrong (``report_details_invalid``, with
    each problem and where it is)."""
    from pipeline import report_details as rd
    from safeguards import guarded
    from ui_api.demo import pair_of
    from workflow.store import DiskPoolStore

    existing_folder(dtxsid)
    whose = _whose(dtxsid)
    if not whose["parts"] and whose["role"] == "member":
        raise StudyRefusal("report_details_are_the_reports",
                           f"{dtxsid} is a study of {whose['report']}", 409,
                           {"id": dtxsid, "parent": whose["report"]})
    if not whose["parts"]:   # a published book's content
        raise StudyRefusal("read_only_session", f"{dtxsid} is published content", 409,
                           {"id": dtxsid})
    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        raise StudyRefusal("demo_reference", f"{dtxsid} is the finished side of a pair", 409,
                           {"counterpart": pair["counterpart"]})
    try:
        out = guarded.record_report_details(dtxsid, given or {}, DiskPoolStore(),
                                            parts=whose["parts"])
    except rd.InvalidDetails as bad:
        raise StudyRefusal("report_details_invalid", str(bad), 422,
                           {"problems": " ".join(p["say"] for p in bad.problems),
                            "items": bad.problems}) from None
    view = details_view(dtxsid)
    stated = ", ".join(_PART_SAY[p] for p in whose["parts"])
    say = ("Saved. The report prints these from now on." if out["changed"]
           else f"Nothing was changed: {stated} are as they were.")
    return {"id": dtxsid, "changed": out["changed"], "say": say, "view": view}


__all__ = ["details_view", "save_details"]
