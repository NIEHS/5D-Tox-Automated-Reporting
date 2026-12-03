"""
ui_api.pins — the new interface's "Method and report definition" page
(module M5): the two choices a study is computed and written under.

  the analysis method      a method profile (profiles/*.yaml, ADR-0027).  The
                           application proposes one and never applies it: a
                           person chooses, and Process is refused until then.
  the report definition    given by the study (its own, its report's, or the
                           format for new studies; ADR-0029): a person chooses
                           only whether the study follows it as it is revised
                           or stays on it as it is now.

The view is derived from what is on disk and writes nothing.  The two acts go
through safeguards.guarded.
"""

from __future__ import annotations

import logging

from safeguards.refusals import Refusal, StudyRefusal, register

logger = logging.getLogger(__name__)

NEWEST = "newest"

#: The refusal of this page's own making; the rest are the shared catalog's.
PIN_REFUSALS: dict[str, Refusal] = {
    "method_unknown": Refusal(422, (
        "{name} is not an analysis method this application has. Choose one of the "
        "methods listed on the page."), "method_and_document"),
}
register(PIN_REFUSALS)


def _session(dtxsid: str):
    from ui_api.files import _session as files_session
    return files_session(dtxsid)


def _differences(n: int | None) -> str | None:
    if n is None:
        return None
    if n == 0:
        return "Agrees with every analysis setting the study's .bm2 files record."
    return (f"Differs from the analysis settings the study's .bm2 files record in "
            f"{n} place{'' if n == 1 else 's'}.")


def _method(dtxsid: str, session, state: dict) -> dict:
    from pipeline import method_profile as mp
    from ui_api.read_model import _live_mismatches

    served = (state.get("pins") or {}).get("method") or {}
    pin = mp.read_pin(dtxsid)
    chosen = mp.chosen_by_person(pin)
    name = (pin or {}).get("name") if chosen else None
    mode = mp.pin_mode(pin) if chosen else None
    series = (pin or {}).get("series") or mp.DEFAULT_SERIES
    newest = mp.newest_profile(series)
    suggestion = served.get("suggestion") or (None if chosen else mp.suggest_profile(dtxsid))
    overlay = mp.study_overlay(dtxsid)
    integrated = session / "integrated.json"

    choices = []
    for prof in sorted((p for p in mp.list_profiles() if p["series"] == series),
                       key=lambda p: p["effective"], reverse=True):
        n = None
        if integrated.is_file():
            try:
                settings = mp.resolve(prof["name"], overlay=overlay,
                                      overlay_label=f"study:{dtxsid}", probe=False)
                n = len(_live_mismatches(integrated, settings))
            except mp.MethodProfileError as exc:
                logger.warning("%s: %s does not resolve: %s", dtxsid, prof["name"], exc)
        doc = mp.load_profile(prof["name"])
        choices.append({
            "name": prof["name"],
            "describes": " ".join(str(doc.get("description") or "").split()),
            "reference": prof.get("reference"),
            "newest": prof["name"] == newest,
            "current": chosen and mode == mp.FIXED and prof["name"] == name,
            "suggested": bool(suggestion) and suggestion.get("name") == prof["name"],
            "differences": n,
            "differences_say": _differences(n),
        })

    if not chosen:
        say = ("No analysis method has been chosen for this study. The application "
               "proposes one and never applies it: Process waits for a person's choice.")
    elif mode == mp.TRACK:
        say = (f"The study follows the newest method of the {series} series, now {name}. "
               f"It moves to a newer one when one is added.")
    else:
        say = f"The study is fixed on {name}. It stays on it until another is chosen."
    out = {
        "chosen": chosen, "name": name, "mode": mode, "series": series,
        "pinned_at": (pin or {}).get("pinned_at") if chosen else None,
        "say": say,
        "suggestion": None if chosen else suggestion,
        "choices": choices,
        "follow": {"name": NEWEST, "now": newest, "current": chosen and mode == mp.TRACK,
                   "say": (f"Follow the newest method of the {series} series (now {newest}), "
                           f"and move with it when a newer one is added.")},
        "mismatches": [m.get("message") for m in served.get("mismatches") or []] if chosen else [],
        "deviations": list(served.get("deviations") or []) if chosen else [],
        "error": served.get("error"),
    }
    return out


_SOURCE_SAY = {
    "session": "this study's own document.yaml",
    "created": "the definition created for this report",
    "study": "the definition written for this study",
    "era": "a report format shared by several studies",
    "template": "a template",
}


def _definition(dtxsid: str, state: dict) -> dict:
    from document_model import definition_pin as dp
    from document_model.document_definition import era_title

    served = (state.get("pins") or {}).get("definition") or {}
    name = served.get("name")
    mode = served.get("mode")
    chosen = bool(served.get("pinned")) and served.get("pinned_by") == "person"
    title = era_title(name)["short"] if (name or "").startswith("eras/") else name
    if (name or "").startswith("sessions/"):
        title = "Created for this report"
    if mode == dp.FIXED:
        say = ("The report stays on its definition as it was when it was fixed, whatever "
               "is revised since.")
    else:
        say = ("The report follows its definition as it is revised: a section added to "
               "the format appears in this report too.")
    return {
        "name": name, "title": title,
        "source": served.get("source"),
        "source_say": _SOURCE_SAY.get(served.get("source") or "", served.get("source")),
        "mode": mode or dp.TRACK, "chosen": chosen,
        "pinned_at": served.get("pinned_at"),
        "drift": served.get("drift"),
        "say": say,
        "modes": [
            {"mode": dp.TRACK, "label": "Follow the definition as it is revised",
             "say": "For a report still being worked on.",
             "current": (mode or dp.TRACK) == dp.TRACK},
            {"mode": dp.FIXED, "label": "Stay on the definition as it is now",
             "say": "For a finished report, which must not change with the format.",
             "current": mode == dp.FIXED},
        ],
        "error": served.get("error"),
        "sections": _sections(dtxsid, state),
    }


def _sections(dtxsid: str, state: dict) -> dict:
    """Which sections the report has, as a person stated them
    (document_model.session_definition), and whether they can be changed
    here: not on a published book's content, not on a study of a report (the
    report states them), not while the report is fixed on its definition."""
    from document_model import definition_pin as dp
    from document_model import session_definition as sd
    from ui_api.studies import definition_choices

    kind = state.get("kind")
    parent = (state.get("relations") or {}).get("parent")
    owner = parent if kind == "member" and parent else dtxsid
    statement = sd.stated(owner)
    mode = ((state.get("pins") or {}).get("definition") or {}).get("mode")
    if kind == "companion":
        act = {"allowed": False, "fix_study": None,
               "say": "This is the published book's own content. Its definition is the book's."}
    elif kind == "member" and parent:
        act = {"allowed": False, "fix_study": parent,
               "say": f"This is a study of the report {parent}. Which sections the report "
                      "has is stated for the report."}
    elif sd.from_workbook(owner):
        held = sd.from_workbook(owner)
        act = {"allowed": False, "fix_study": None,
               "say": f"The sections are stated by the report definition workbook "
                      f"{held['file']}, among the files of {held.get('study') or owner}. To "
                      "change them, change the workbook and bring it in again, or remove it "
                      "from the study's files."}
    elif mode == dp.FIXED:
        act = {"allowed": False, "fix_study": None,
               "say": "The report is fixed on its definition as it was. Set it to follow "
                      "its definition to change its sections."}
    else:
        act = {"allowed": True, "fix_study": None, "say": None}
    choices = definition_choices((statement or {}).get("sections") if statement else None)
    return {
        "stated": statement is not None,
        "workbook": sd.from_workbook(owner),
        "download": None if kind == "companion" else {
            "study": owner,
            "say": "The sections as a workbook, to read in a spreadsheet or to give a "
                   "study team to answer and provide with the data package. Downloading "
                   "changes nothing."},
        "say": ("These are the sections stated for the report." if statement else
                "No definition was created for this report: it is written in the "
                "definition named above. Saving the sections below creates one, from "
                "the basic layout."),
        "act": act, **choices,
    }


def pins_view(dtxsid: str) -> dict:
    """Everything the Method and report definition page shows."""
    from ui_api.read_model import study_state

    session = _session(dtxsid)
    state = study_state(dtxsid)
    kind = state.get("kind")
    definition = _definition(dtxsid, state)
    if kind in ("companion", "report"):
        if kind == "companion":
            say = ("This is the published book's own content. Nothing is computed for it, "
                   "and its definition is the book's.")
            definition_act = {"allowed": False, "say": say}
        else:
            listed = [m.get("id") for m in (state.get("members") or []) if isinstance(m, dict)]
            say = ("A report over several studies has no analysis method of its own: each of "
                   f"its studies has. Open {', '.join(m for m in listed if m) or 'one of them'}.")
            definition_act = {"allowed": True, "say": None}
        return {"id": dtxsid, "phase": state.get("phase"), "kind": kind,
                "method": None, "method_applies": {"allowed": False, "say": say},
                "definition": definition,
                "acts": {"choose_method": {"allowed": False, "say": say},
                         "pin_definition": definition_act},
                "processed": bool(state.get("processed")), "consequence": None,
                "complete": False, "say": say, "next": {"say": say, "fix": "M1"}}

    method = _method(dtxsid, session, state)
    processed = bool(state.get("processed"))
    consequence = (
        "This study has been processed. Choosing another method changes nothing that "
        "was computed: Process must be run again, and it computes under the new method."
        if processed else None)
    if method["chosen"]:
        say = f"The analysis method is chosen: {method['name']}."
        nxt = (state.get("stands") or {}).get("next") or {"say": "Review the data", "fix": "M6"}
    else:
        say = "The analysis method is not chosen yet. Process is refused until it is."
        nxt = {"say": "Choose the analysis method", "fix": "M5"}
    return {
        "id": dtxsid, "phase": state.get("phase"), "kind": kind,
        "method": method, "method_applies": {"allowed": True, "say": None},
        "definition": definition,
        "acts": {"choose_method": {"allowed": True, "say": None},
                 "pin_definition": {"allowed": True, "say": None}},
        "processed": processed, "consequence": consequence,
        "complete": method["chosen"], "say": say, "next": nxt,
    }


# ---------------------------------------------------------------------------
# The two acts
# ---------------------------------------------------------------------------

def choose_method(dtxsid: str, name: str | None) -> dict:
    """A person's choice of the analysis method: a profile's name fixes the
    study on it, ``newest`` makes it follow its series."""
    from pipeline import method_profile as mp
    from safeguards import guarded

    _session(dtxsid)
    name = (name or "").strip()
    known = {p["name"] for p in mp.list_profiles()} | {NEWEST}
    if name not in known:
        raise StudyRefusal("method_unknown",
                           f"{name!r} is not an analysis method this application has", 422,
                           {"name": name, "known": sorted(known - {NEWEST})})
    pin = guarded.choose_method(dtxsid, name)
    view = pins_view(dtxsid)
    return {"id": dtxsid, "name": pin["name"], "mode": mp.pin_mode(pin),
            "say": view["method"]["say"], "view": view}


def definition_workbook(dtxsid: str) -> tuple[bytes, str]:
    """The report definition workbook, answered with what is stated now (else
    the basic layout), and its file name. For a study of a report: the
    report's. Nothing is written into the study."""
    import tempfile
    from pathlib import Path

    from document_model import session_definition as sd
    from pipeline import report_definition_file as rdf
    from ui_api.read_model import study_state

    _session(dtxsid)
    state = study_state(dtxsid)
    if state.get("kind") == "companion":
        raise StudyRefusal("read_only_session", f"{dtxsid} is published content", 409,
                           {"id": dtxsid})
    parent = (state.get("relations") or {}).get("parent")
    owner = parent if state.get("kind") == "member" and parent else dtxsid
    statement = sd.stated(owner)
    held = sd.from_workbook(owner)
    name = held["file"] if held else f"{owner} report definition.xlsx"
    with tempfile.TemporaryDirectory() as scratch:
        path = rdf.template(Path(scratch) / "definition.xlsx", report=owner,
                            chosen=(statement or {}).get("sections") if statement else None)
        return path.read_bytes(), name


def state_sections(dtxsid: str, sections) -> dict:
    """A person's statement of which sections the report has
    (safeguards.guarded.state_report_definition)."""
    from safeguards import guarded

    _session(dtxsid)
    before = pins_view(dtxsid)["definition"]["sections"]
    was = [s["id"] for g in before["groups"] for s in g["sections"] if s["chosen"]]
    statement = guarded.state_report_definition(dtxsid, sections)
    view = pins_view(dtxsid)
    changed = not before["stated"] or sorted(was) != sorted(statement["sections"])
    n = len(statement["sections"])
    say = ("Nothing was changed: the sections are as they were." if not changed else
           f"Saved: the report has {n} of the sections a report may have. Every view of "
           "the report follows from now on.")
    return {"id": dtxsid, "changed": changed, "say": say, "view": view}


def pin_definition(dtxsid: str, mode: str | None) -> dict:
    """A person's choice of how the study follows its report definition."""
    from safeguards import guarded

    _session(dtxsid)
    guarded.pin_definition(dtxsid, (mode or "").strip())
    view = pins_view(dtxsid)
    return {"id": dtxsid, "mode": view["definition"]["mode"],
            "say": view["definition"]["say"], "view": view}
