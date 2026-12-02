"""
ui_api.impact — the new interface's "What a change affects" page (module P2):
for the study as it stands now, what each kind of change would redo or undo,
read before the change is made.

The page has no act.  It lists every kind of change a person can make to a
study that has progressed, and for each one says what would be cleared, what
must be run again, which approvals would have to be given again, which written
sections would be marked out of date, what is kept, whether it can be undone,
and the page where the change is made.

**Nothing here is a rule of its own.**  Every statement is read from the
derivation the act itself uses, so the page and the act cannot promise
different things:

  a file brought in,       ``workflow.steps.bring_in_step`` and
  replaced or removed      ``pipeline.pool_state.remove_pool_file``: when the
                           files were already checked or combined
                           (``pool_has_progressed``) they clear what
                           ``invalidate_pool_artifacts`` clears, and mark out
                           of date the sections
                           ``workflow.reprocess.should_stale_on_reprocess``
                           selects
  the files started over   ``ui_api.files_acts.reset_dry_run``
                           (``workflow.steps.would_reset``)
  a study fact changed     a fact arrives in the study facts workbook, a file
                           (``ui_api.facts``): the consequences of a file
  another method           ``ui_api.pins.pins_view``'s ``consequence``
  Process run again        the section write gate, as
                           ``workflow.steps.materialize_result_sections`` and
                           ``materialize_summary`` apply it
  the study deleted        ``ui_api.study_steps.delete_study_dry_run``

Whether a change can be made now is asked of the safeguards
(``safeguards.acts.require``), in the words the act itself would be refused
in.  Where no derivation exists — which numbers another method changes, what a
revised report definition does to the report — the page says that the
application cannot say in advance, and does not guess.

One list is kept here that the core does not serve: the files
``invalidate_pool_artifacts`` deletes (``_CLEARED_BY_A_FILE_CHANGE``).  The
core function deletes as it lists, so it cannot be asked without doing it.
``tests/unit/test_impact_view.py`` runs the real function on a study and
holds this list to what it deleted.

Reads only.  Nothing here writes.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from safeguards.refusals import StudyRefusal

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# What a change to the files clears
# ---------------------------------------------------------------------------

#: What ``pipeline.pool_state.invalidate_pool_artifacts`` deletes, by what it
#: is to a person.  Held to the function by a test (see the module's words).
_CLEARED_BY_A_FILE_CHANGE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("check", ("validation_report.json", "precedence.json")),
    ("dataset", ("integrated.json", "_category_lookup.json", "genomics.sidecar.json",
                 "integration_basis.json")),
    ("animals", ("animal_report.json",)),
    ("results", ("session.duckdb", "session_parquet", ".session_db.fingerprint",
                 ".prepare_content.fingerprint", ".prepare_content.outputs.json")),
)

#: The saved computations a file change keeps (content-keyed, so an endpoint
#: whose data did not change is not computed again).
_KEPT_CACHE_PREFIX = "_cache_bmds_"

_CLEARED_SAY = {
    "check": "The result of the file check, with the conflicts settled between files.",
    "dataset": "The combined dataset.",
    "animals": "The accounting of the animals.",
    "results": "The results of the analysis.",
}


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def would_clear(session: Path) -> list[str]:
    """The names a change to the study's files would delete now: what
    ``invalidate_pool_artifacts`` deletes, of what is there.  Reads only."""
    names = [n for _, group in _CLEARED_BY_A_FILE_CHANGE for n in group
             if (session / n).exists()]
    names += [p.name for p in sorted(session.glob("_cache_*.json"))
              if not p.name.startswith(_KEPT_CACHE_PREFIX)]
    return names


def _cleared_rows(session: Path) -> list[dict]:
    """``would_clear`` in a person's words: one row per thing that goes."""
    there = set(would_clear(session))
    rows = []
    for what, group in _CLEARED_BY_A_FILE_CHANGE:
        hit = [n for n in group if n in there]
        if what == "results":
            hit += sorted(n for n in there if n.startswith("_cache_"))
        if hit:
            rows.append({"what": what, "say": _CLEARED_SAY[what]})
    return rows


def would_mark_out_of_date(session: Path) -> list[str]:
    """The keys of the sections a change to the study's files would mark out
    of date now: the ones ``pipeline.pool_state.stale_sections`` would select
    with ``should_stale_on_reprocess``, less the ones already marked."""
    from pipeline.session_store import iter_section_files
    from workflow.reprocess import should_stale_on_reprocess

    keys = []
    for stem, path in iter_section_files(session):
        section = _read(path)
        if not isinstance(section, dict) or section.get("stale"):
            continue
        if should_stale_on_reprocess(stem, section):
            keys.append(stem)
    return sorted(keys)


# ---------------------------------------------------------------------------
# The pieces every change is said with
# ---------------------------------------------------------------------------

def _titles(state: dict) -> dict[str, dict]:
    return {r["key"]: r for r in state.get("sections") or []}


def _named(keys: list[str], rows: dict[str, dict]) -> list[dict]:
    """Sections as the page names them: the title the Review page shows."""
    from ui_api.study_steps import _section_words

    out = []
    for key in keys:
        row = rows.get(key) or {"key": key, "title": None}
        words = _section_words(row)
        out.append({"key": key, "title": words[:1].upper() + words[1:],
                    "approved": bool(row.get("approved"))})
    return out


def _can(dtxsid: str, action: str | None) -> dict:
    """Whether the act can be done now, asked of the safeguards and answered
    in the words the act itself would be refused in: ``{allowed, say}``.

    Only the checks that read are asked (R6 and the phase).  Process's two
    further checks are read by ``_can_process`` from the pages that settle
    them: the safeguards' own check of the study parameters fingerprints the
    study's files again, which writes."""
    from ui_api.demo import pair_of
    from ui_api.read_model import ReadOnlyDiskPoolStore
    from ui_api.refusals import explain, say
    from workflow.phases import Action

    pair = pair_of(dtxsid)
    if pair and pair["role"] == "finished":
        return {"allowed": False, "say": say("demo_reference", counterpart=pair["counterpart"])}
    if action is None:
        return {"allowed": True, "say": None}
    from safeguards.acts import require
    try:
        require(dtxsid, Action(action), ReadOnlyDiskPoolStore())
    except Exception as exc:  # noqa: BLE001 — every refusal has its words
        from workflow.errors import StepError
        if not isinstance(exc, StepError):
            logger.exception("impact %s: %s could not be asked", dtxsid, action)
            return {"allowed": False, "say": "Whether this can be done now could not be read."}
        return {"allowed": False, "say": explain(exc)["error"]["say"]}
    return {"allowed": True, "say": None}


def _can_process(dtxsid: str, pins: dict) -> dict:
    """Whether Process can be run now: legal in the study's phase, every study
    fact settled, and a method chosen by a person — each in the words of the
    page that settles it."""
    from ui_api.facts import facts_view

    can = _can(dtxsid, "PROCESS")
    if not can["allowed"]:
        return can
    facts = facts_view(dtxsid)
    if not facts.get("complete"):
        return {"allowed": False, "say": facts.get("say"), "fix": "M4"}
    if not pins.get("complete"):
        return {"allowed": False, "say": pins.get("say"), "fix": "M5"}
    return can


def _change(key: str, title: str, what: str, where: str, can: dict, *, affects: bool,
            say: str, cleared=(), run_again=(), approvals=(), out_of_date=(), kept=(),
            undo: dict, cannot_say=(), **extra) -> dict:
    return {"id": key, "title": title, "what": what, "where": where, "can": can,
            "affects": affects, "say": say,
            "cleared": list(cleared), "run_again": list(run_again),
            "approvals": list(approvals), "out_of_date": list(out_of_date),
            "kept": list(kept), "undo": undo, "cannot_say": list(cannot_say), **extra}


# ---------------------------------------------------------------------------
# A change to the study's files
# ---------------------------------------------------------------------------

_OUT_OF_DATE_SAY = ("Its text is kept. It is to be read and approved again, and "
                    "publishing waits for that.")


def _files_consequence(session: Path, state: dict) -> dict:
    """What any change to the study's files does now.  The four file changes
    (a file brought in, replaced, removed; a study fact changed, which arrives
    in a file) share it, as the acts share ``invalidate_pool_artifacts``."""
    from pipeline.session_store import iter_section_files
    from workflow.reprocess import ReprocessAction, classify_section_reprocess

    rows = _titles(state)
    progressed = ((session / "validation_report.json").exists()
                  or (session / "integrated.json").exists())    # pool_has_progressed
    combined = (session / "integrated.json").is_file()
    processed = bool(state.get("processed"))
    if not progressed:
        return {"affects": False, "cleared": [], "run_again": [], "out_of_date": [],
                "approvals": [], "kept": [], "cannot_say": [], "combined": False}

    cleared = _cleared_rows(session)
    marked = _named(would_mark_out_of_date(session), rows)
    run_again = [{"say": "Check the files", "fix": "M2"}]
    if combined:
        run_again.append({"say": "Combine the files into one dataset, which accounts "
                                 "for the animals again", "fix": "M3"})
    if processed:
        run_again.append({"say": "Run Process", "fix": "P1"})

    kept = ["The study's other files, and what people stated about each of them."]
    if any(p.name.startswith(_KEPT_CACHE_PREFIX) for p in session.glob("_cache_*.json")):
        kept.append("The benchmark dose computations already made: one whose data does "
                    "not change is not computed again.")
    tables = [stem for stem, path in iter_section_files(session)
              if classify_section_reprocess(stem, _read(path))
              is ReprocessAction.REFRESH_NUMBERS]
    if tables:
        kept.append(f"The {_count(len(tables), 'results section')} built from the data "
                    f"{'stays as it is' if len(tables) == 1 else 'stay as they are'} "
                    "until Process is run again; what Process does to them then is "
                    "listed under running Process again.")
    already = [r for r in state.get("sections") or [] if r.get("has_file") and r.get("stale")]
    if marked:
        kept.append("The text of every written section, and its history.")
    if already:
        kept.append(f"{_count(len(already), 'section')} already marked out of date "
                    f"{'stays' if len(already) == 1 else 'stay'} so.")
    kept.append("The analysis method chosen and the report definition.")
    return {"affects": True, "cleared": cleared, "run_again": run_again,
            "out_of_date": marked, "approvals": [s for s in marked if s["approved"]],
            "kept": kept, "cannot_say": [], "combined": combined}


def _files_say(c: dict, verb: str) -> str:
    if not c["affects"]:
        return (f"{verb} affects nothing now: the study's files have not been checked "
                "or combined, so nothing was made from them.")
    if c["combined"]:
        return (f"{verb} clears the combined dataset and what was computed from it. The "
                "files must be checked, combined and processed again.")
    return f"{verb} clears the result of the file check. The files must be checked again."


def _member_note(state: dict) -> list[str]:
    """For a study of a report over several studies: what the application does
    not do to the report when the study's data changes."""
    parent = ((state.get("relations") or {}).get("parent")
              if state.get("kind") == "member" else None)
    if not parent:
        return []
    return [f"This study is part of the report {parent}. A change to this study's data "
            f"does not mark that report's own written text out of date: whether it "
            f"still agrees with the data is for a person to read."]


def _bring_in(dtxsid: str, c: dict, note: list[str]) -> dict:
    return _change(
        "bring_in", "Bring in or replace a study file",
        "A new data file, or a file under the name of one already in the study.",
        "M2", _can(dtxsid, "ADD_FILES"), affects=c["affects"],
        say=_files_say(c, "Bringing a file in"),
        cleared=c["cleared"], run_again=c["run_again"], approvals=c["approvals"],
        out_of_date=c["out_of_date"],
        kept=c["kept"] + ["A file that is replaced is kept among the study's removed files."],
        undo={"possible": "partly",
              "say": ("A file that was replaced is kept among the study's removed files, "
                      "and the interface has no act yet that puts it back. What was "
                      "cleared is made again by checking, combining and processing.")
              if c["affects"] else
              "A file brought in can be removed again on the Study files page."},
        cannot_say=note if c["affects"] else [])


def _remove(dtxsid: str, session: Path, c: dict, note: list[str]) -> dict:
    files_dir = session / "files"
    n = sum(1 for p in files_dir.iterdir() if p.is_file()) if files_dir.is_dir() else 0
    return _change(
        "remove_file", "Remove a study file",
        "One file taken out of the study, with what was written beside it.",
        "M2", _can(dtxsid, "REMOVE_FILE"), affects=c["affects"],
        say=_files_say(c, "Removing a file") if n else "This study has no file to remove.",
        cleared=c["cleared"], run_again=c["run_again"], approvals=c["approvals"],
        out_of_date=c["out_of_date"],
        kept=c["kept"] + ["The removed file itself: it is moved among the study's "
                          "removed files, not deleted."],
        undo={"possible": "partly",
              "say": "The file is kept among the study's removed files. The interface has "
                     "no act yet that puts it back: it is brought in again as a file."
                     + (" What was cleared is made again by checking, combining and "
                        "processing." if c["affects"] else "")},
        cannot_say=note if c["affects"] else [])


def _fact(dtxsid: str, c: dict, note: list[str]) -> dict:
    return _change(
        "fact", "Change a stated study fact",
        "The species, strain, route, vehicle, duration, dosing days, dosing schedule or "
        "dose unit. A fact is stated in the study facts workbook, which is one of the "
        "study's files: changing a fact is bringing the workbook in again.",
        "M4", _can(dtxsid, "ADD_FILES"), affects=c["affects"],
        say=_files_say(c, "Bringing the study facts workbook in again"),
        cleared=c["cleared"], run_again=c["run_again"], approvals=c["approvals"],
        out_of_date=c["out_of_date"],
        kept=c["kept"] + ["The workbook that is replaced is kept among the study's "
                          "removed files."],
        undo={"possible": "partly",
              "say": "The earlier workbook is kept among the study's removed files; the "
                     "earlier fact is stated again by bringing a workbook in that states it."},
        cannot_say=(["Which tables and sentences of the report a changed fact alters "
                     "cannot be said in advance."] + note) if c["affects"] else [])


def _start_over(dtxsid: str, state: dict) -> dict:
    """Starting the files over, from the dry run the act's own page shows."""
    from ui_api.files_acts import reset_dry_run
    from workflow.errors import StepError
    from ui_api.refusals import explain

    can = _can(dtxsid, "RESET")
    title, what = "Start the files over", "Every data file taken out of the study."
    undo_no = {"possible": "no",
               "say": "The data files cannot be brought back by the application."}
    if not can["allowed"]:
        return _change("start_over", title, what, "M2", can, affects=False,
                       say="Starting the files over cannot be done now.", undo=undo_no)
    try:
        said = reset_dry_run(dtxsid)
    except StepError as exc:
        return _change("start_over", title, what, "M2",
                       {"allowed": False, "say": explain(exc)["error"]["say"]},
                       affects=False, say="Starting the files over cannot be done now.",
                       undo=undo_no)
    rows = _titles(state)
    sections = _named(list(said.get("sections") or []), rows)
    derived = set(said.get("derived") or [])
    cleared = [{"what": "files", "say": said["say"]}]
    if derived:
        cleared.append({"what": "derived",
                        "say": "Everything made from the files: the result of the file "
                               "check, the combined dataset, the accounting of the "
                               "animals and the results of the analysis, where they exist."})
    if said.get("sections_say"):
        cleared.append({"what": "sections", "say": said["sections_say"]})
    affects = bool(said.get("data_files") or derived or sections)
    return _change(
        "start_over", title, what, "M2", can, affects=affects,
        say=said["say"],
        cleared=cleared,
        run_again=[{"say": "Bring the study's files in again, then every step after it",
                    "fix": "M2"}] if affects else [],
        approvals=[s for s in sections if s["approved"]],
        kept=[said["kept_say"]],
        undo={"possible": "no", "say": said["deleted_say"]},
        sections_removed=sections)


# ---------------------------------------------------------------------------
# The method, the report definition, Process
# ---------------------------------------------------------------------------

def _method(pins: dict) -> dict:
    method = pins.get("method") or {}
    verdict = (pins.get("acts") or {}).get("choose_method") or {"allowed": False, "say": None}
    consequence = pins.get("consequence")
    return _change(
        "method", "Choose another analysis method",
        "The method profile the statistics and the benchmark doses are computed under."
        + (f" Now: {method['name']}." if method.get("name") else " None is chosen yet."),
        "M5", {"allowed": bool(verdict.get("allowed")), "say": verdict.get("say")},
        affects=bool(consequence),
        say=consequence or ("This study has not been processed, so choosing another method "
                            "affects nothing now: nothing was computed under a method."),
        run_again=[{"say": "Run Process", "fix": "P1"}] if consequence else [],
        kept=(["Everything computed and written stays as it is until Process is run "
               "again. What Process does then is listed under running Process again.",
               "The earlier choice is kept in the study's history."] if consequence else []),
        undo={"possible": "yes",
              "say": "The earlier method can be chosen again on the same page."},
        cannot_say=(["Which numbers another method changes cannot be said before Process "
                     "is run under it."] if consequence else []))


def _definition(pins: dict) -> dict:
    d = pins.get("definition") or {}
    verdict = (pins.get("acts") or {}).get("pin_definition") or {"allowed": False, "say": None}
    fixed = d.get("mode") == "fixed"
    drift = bool(d.get("drift"))
    if fixed and drift:
        say = ("The report is fixed on its definition, and the definition has been revised "
               "since. Following it takes the revision up.")
    elif fixed:
        say = ("The report is fixed on its definition, which has not been revised since. "
               "Following it changes nothing in the report now.")
    else:
        say = ("The report follows its definition as it is revised. Fixing it keeps the "
               "report on the definition as it is now, and changes nothing in the report now.")
    return _change(
        "definition", "Fix or follow the report definition",
        "Whether the report stays on its definition as it is now, or follows it as it "
        "is revised.",
        "M5", {"allowed": bool(verdict.get("allowed")), "say": verdict.get("say")},
        affects=fixed and drift, say=say,
        kept=["Everything computed and written: the choice writes the choice alone.",
              "The earlier choice is kept in the study's history."],
        undo={"possible": "yes", "say": "The other choice can be made again on the same "
                                        "page. A report that followed a revision and is "
                                        "fixed again is fixed on the revised definition."},
        cannot_say=(["What a revised definition changes in the report (a section added, "
                     "moved or dropped) is not worked out in advance, and no section is "
                     "marked out of date by it."] if (fixed and drift) or not fixed else []))


def _process(dtxsid: str, session: Path, state: dict, pins: dict) -> dict:
    """Running Process again, as the section write gate treats what it writes
    (``workflow.steps.materialize_result_sections``, ``materialize_summary``)."""
    from pipeline.session_store import iter_section_files
    from workflow.ownership import is_owned
    from workflow.reprocess import ReprocessAction, classify_section_reprocess

    can = _can_process(dtxsid, pins)
    title = "Run Process again"
    what = "The statistics, the benchmark doses and the drafted text, computed again."
    if not state.get("processed"):
        return _change("process", title, what, "P1", can, affects=False,
                       say="Process has not been run on this study, so running it "
                           "replaces nothing.",
                       undo={"possible": "no", "say": "A run is not undone."})
    rows = _titles(state)
    tables = [stem for stem, path in iter_section_files(session)
              if classify_section_reprocess(stem, _read(path))
              is ReprocessAction.REFRESH_NUMBERS]
    at_risk = [s for s in _named(sorted(tables), rows) if s["approved"]]
    kept = ["A computation whose inputs did not change is not made again.",
            "A results section the run does not change is left as it is, and its "
            "approval stands."]
    summary = _read(session / "summary.json")
    if isinstance(summary, dict):
        if summary.get("source") != "generated":
            kept.append("The Summary: it was not written by Process, so Process does "
                        "not replace it.")
        elif is_owned(summary):
            kept.append("The Summary: a person owns its text (approved, edited or "
                        "protected), so a new one is set aside with a record and not applied.")
        else:
            kept.append("The Summary is written again when the results change; the "
                        "earlier text is kept in its history.")
    say = ("Running Process again withdraws the approval of a results section only when "
           "the run changes its numbers or its wording"
           + (f": {_count(len(at_risk), 'approved results section')} could be affected."
              if at_risk else ". No results section is approved now."))
    return _change(
        "process", title, what, "P1", can, affects=bool(at_risk), say=say,
        approvals_at_risk=at_risk, kept=kept,
        undo={"possible": "partly",
              "say": "A run is not undone. The earlier version of every section it "
                     "replaces is kept in that section's history."},
        cannot_say=["Whether a run changes any number cannot be said before it is made."])


# ---------------------------------------------------------------------------
# Deleting
# ---------------------------------------------------------------------------

def _delete(dtxsid: str, kind: str) -> dict:
    """Deleting the session, from the dry run the delete itself shows
    (``ui_api.study_steps.delete_study_dry_run``)."""
    from ui_api.refusals import explain
    from ui_api.study_steps import delete_study_dry_run

    report = kind == "report"
    title = "Delete the report" if report else "Delete the study"
    what = ("The report's own session, or one of the studies it covers." if report else
            "The study's whole folder: its files and everything made from them.")
    try:
        run = delete_study_dry_run(dtxsid)
    except StudyRefusal as exc:
        return _change("delete", title, what, "M1",
                       {"allowed": False, "say": explain(exc)["error"]["say"]},
                       affects=False, say="This cannot be deleted now.",
                       undo={"possible": "no", "say": "A deleted study cannot be brought back."})
    confirm = run["confirm"]
    parts = [{"id": p["id"], "role": p["role"], "key": p["key"], "label": p["label"],
              "deletes": [d["say"] for d in p["deletes"]],
              "approvals": list(p["approvals_lost"]), "kept_say": p["kept_say"],
              "cost_say": (p.get("cost") or {}).get("say"),
              "allowed": bool(p["allowed"]), "why_not": p.get("why_not")}
             for p in confirm.get("parts") or []]
    membership = next((d["say"] for d in confirm["deletes"] if d["what"] == "membership"), None)
    return _change(
        "delete", title, what, "M1", {"allowed": True, "say": None}, affects=True,
        say=("Deleting removes everything the study holds, and takes the study out of "
             "its report." if membership else
             "Deleting removes everything the session holds."),
        cleared=[{"what": d["what"], "say": d["say"]} for d in confirm["deletes"]],
        approvals=[{"key": None, "title": a, "approved": True}
                   for a in confirm.get("approvals_lost") or []],
        kept=[k["say"] for k in confirm.get("keeps") or []],
        undo={"possible": "no",
              "say": "A deleted study cannot be brought back by the application. "
                     + ((confirm.get("cost") or {}).get("say") or "")},
        parts=parts)


# ---------------------------------------------------------------------------
# The view
# ---------------------------------------------------------------------------

def _session(dtxsid: str) -> Path:
    """The session's folder, never created; refused when the id is malformed
    or there is no such study."""
    from common.dtxsid import validate_dtxsid
    from pipeline.session_store import session_path

    validate_dtxsid(dtxsid)
    session = session_path(dtxsid)
    if not session.is_dir():
        raise StudyRefusal("study_not_found", f"no session {dtxsid}", 404, {"id": dtxsid})
    return session


def _standing(session: Path, state: dict) -> list[dict]:
    """What the study holds now that a change could touch, as the page's
    opening lines."""
    sections = [r for r in state.get("sections") or [] if r.get("has_file")]
    approved = [r for r in sections if r.get("approved")]
    stale = [r for r in sections if r.get("stale")]
    checked = (session / "validation_report.json").is_file()
    combined = (session / "integrated.json").is_file()
    accounted = (session / "animal_report.json").is_file()
    processed = bool(state.get("processed"))
    rows = [
        {"id": "checked", "there": checked, "fix": "M2",
         "say": "The files are checked." if checked else "The files are not checked."},
        {"id": "combined", "there": combined, "fix": "M3",
         "say": "The files are combined into one dataset." if combined
         else "The files are not combined into one dataset."},
        {"id": "accounted", "there": accounted, "fix": "M6",
         "say": "The animals are accounted for." if accounted
         else "The animals are not accounted for."},
        {"id": "processed", "there": processed, "fix": "P1",
         "say": "The analysis has been run." if processed
         else "The analysis has not been run."},
        {"id": "sections", "there": bool(sections), "fix": "D1",
         "say": (f"{_count(len(sections), 'section')} of the report "
                 f"{'has' if len(sections) == 1 else 'have'} text; {len(approved)} approved"
                 + (f", {len(stale)} marked out of date." if stale else "."))
         if sections else "No section of the report has text yet."},
    ]
    return rows


#: What the specified page would also say, and this one does not yet.
NOT_BUILT = (
    "The effect of one named file. This page says what a change to the files does in "
    "general; what removing a particular file takes with it is shown on the Study "
    "files page, before the file is removed.",
    "The effect of a change on the report a study belongs to, beyond deleting the "
    "study. The application does not work out whether the report's own written text "
    "still agrees after the data of one of its studies changes.",
    "Which numbers, tables or sentences a change would alter. That is known only once "
    "the analysis has been run again.",
)


def impact_view(dtxsid: str) -> dict:
    """Everything the "What a change affects" page shows."""
    from ui_api.pins import pins_view
    from ui_api.read_model import study_state

    session = _session(dtxsid)
    state = study_state(dtxsid)
    kind = state.get("kind")
    base = {"id": dtxsid, "kind": kind, "phase": state.get("phase"),
            "processed": bool(state.get("processed")), "not_built": list(NOT_BUILT)}

    if kind == "companion":
        say = ("This is the published book's own content. Nothing in it can be changed "
               "here, so no change affects it: it is rebuilt from the book by a tool.")
        return {**base, "applies": {"allowed": False, "say": say}, "say": say,
                "standing": [], "changes": [], "studies": [], "report": None,
                "not_built": []}

    pins = pins_view(dtxsid)
    if kind == "report":
        members = [{"id": m.get("id"), "key": m.get("key"), "exists": bool(m.get("exists"))}
                   for m in state.get("members") or [] if isinstance(m, dict)]
        say = ("A report over several studies has no data of its own. A change to the "
               "files, the facts, the method or the analysis is made in one of its "
               "studies, and what it affects is shown on that study's page. What can be "
               "changed on the report itself is listed here.")
        return {**base, "applies": {"allowed": True, "say": None}, "say": say,
                "standing": [], "studies": members, "report": None,
                "changes": [_definition(pins), _delete(dtxsid, kind)]}

    c = _files_consequence(session, state)
    note = _member_note(state)
    changes = [
        _bring_in(dtxsid, c, note),
        _remove(dtxsid, session, c, note),
        _start_over(dtxsid, state),
        _fact(dtxsid, c, note),
        _method(pins),
        _definition(pins),
        _process(dtxsid, session, state, pins),
        _delete(dtxsid, kind),
    ]
    touched = sum(1 for ch in changes if ch["affects"])
    if not c["affects"] and not state.get("processed"):
        say = ("Nothing has been made from this study's files yet, so a change to them "
               "undoes nothing. What each change would do is listed below.")
    else:
        say = (f"{_count(touched, 'kind')} of change would redo or undo something on this "
               "study as it stands now. Each is listed below with what it would cost.")
    return {**base, "applies": {"allowed": True, "say": None}, "say": say,
            "standing": _standing(session, state), "changes": changes, "studies": [],
            "report": (state.get("relations") or {}).get("parent") if kind == "member" else None}


__all__ = ["impact_view", "would_clear", "would_mark_out_of_date", "StudyRefusal"]
