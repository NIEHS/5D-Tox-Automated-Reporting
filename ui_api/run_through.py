"""
ui_api.run_through — the steps of a study taken one after another, in one act.

A study whose package is complete (its files, its workbook of study facts, a
method a person chose) needs no decision between bringing the files in and
reading the results.  This act takes each next step in turn, by the SAME
guarded steps the pages use:

  1. check the files (and ask a language model what each is, as the Files
     page does with its check);
  2. combine the files into one dataset and account for every animal;
  3. Process, the results sections and the Summary.

**It decides nothing.**  It goes on until a safeguard refuses, and that
refusal, in its own words and with its own place to clear it, is where the
run stops: problems the check found, a method no person chose, a study fact
neither recorded nor stated.

**It gives no person's word.**  Confirming what each file was read as is a
person's word (the Files page); combining does not wait for it, so the run
does not give it.  The plan says how many files are not confirmed.  What ran before the stop
stays done; running it again takes up from there.  A step already done is
not done again.

``plan`` says, from the study as it stands, which steps a run would take and
what is known now to stop it.  Nothing is stored: where a study stands is
derived (invariant 3), before the run and after every step of it.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Iterator

from ui_api.studies import StudyRefusal

logger = logging.getLogger(__name__)

# A file's classification that still waits for a person's word.
_WAITING = ("unconfirmed", "not_recognized", "needs_reconfirm")

AFTER_SAY = ("After the run a person reads what it made: the data review, the results "
             "sections, the benchmark doses the screen flags, the written sections, the "
             "references, and what the check of the sections against each other found. "
             "Nothing the run makes is approved by it, and the Word file is a draft until "
             "all of that is done.")
MEMBER_SAY = ("This is a study of the report {parent}. Its own steps are run here; the "
              "report's (the Background, the two checks, the Word file) are run from the "
              "report's page, which runs every study's steps first.")


def _unconfirmed(dtxsid: str) -> int:
    """How many files still wait for a person's word on what they are."""
    from ui_api.files import files_view

    return sum(1 for row in files_view(dtxsid).get("files") or []
               if row["classification"]["status"] in _WAITING)


def _stands(dtxsid: str) -> dict:
    """Where the study stands now, derived: phase, processed, method chosen,
    and whether what Process ran under has changed since."""
    from pipeline.method_profile import chosen_by_person, read_pin
    from workflow.engine import WorkflowEngine, is_processed
    from workflow.store import DiskPoolStore

    store = DiskPoolStore()
    engine = WorkflowEngine(dtxsid, store)
    since = [b for b in engine.publish_readiness().get("blocking") or []
             if b.get("reason") in ("method_changed_since_process",
                                    "facts_changed_since_process")
             and (b.get("session") or dtxsid) == dtxsid]
    return {"phase": engine.state().phase.value,
            "processed": is_processed(store.session_dir(dtxsid)),
            "method_chosen": chosen_by_person(read_pin(dtxsid)),
            "changed_since_process": bool(since)}


def _add(steps: list, step, title, state, say, fix=None, **more) -> None:
    steps.append({"step": step, "title": title, "state": state, "say": say, "fix": fix, **more})


def _study_steps(dtxsid: str) -> list[dict]:
    """The steps of a study with data of its own, from where it stands."""
    stands = _stands(dtxsid)
    phase = stands["phase"]
    steps: list[dict] = []

    def add(*args, **more):
        _add(steps, *args, **more)

    if phase == "EMPTY":
        add("check", "Check the files", "waits",
            "The study has no files. They are brought in on the Study files page.", "M2")
    elif phase == "UPLOADED":
        add("check", "Check the files", "will_run",
            "Each file is read, and the files are held against each other and against "
            "the workbook of study facts.")
    elif phase == "VALIDATION_ERRORS":
        add("check", "Check the files", "waits",
            "The check found problems to fix in the files. They are listed on the Study "
            "files page; the check is run again there once they are fixed.", "M2")
    else:
        add("check", "Check the files", "done", "The files were checked.")

    if phase in ("EMPTY", "UPLOADED", "VALIDATION_ERRORS"):
        add("confirm", "Confirm what each file is", "not_run",
            "The run does not confirm what each file was read as: that is a person's "
            "word, given on the Study files page. Combining does not wait for it.", "M2")
    else:
        n = _unconfirmed(dtxsid)
        if n:
            add("confirm", "Confirm what each file is", "not_run",
                f"{n} file{'s are' if n != 1 else ' is'} not confirmed as the check read "
                f"{'them' if n != 1 else 'it'}. The run does not confirm: that is a "
                "person's word, given on the Study files page. Combining does not wait "
                "for it.", "M2")
        else:
            add("confirm", "Confirm what each file is", "done", "Every file is confirmed.")

    blocked = any(s["state"] == "waits" for s in steps)
    if phase in ("INTEGRATED", "APPROVED") and not blocked:
        add("combine", "Combine the files and account for every animal", "done",
            "The files are combined into one dataset.")
    else:
        add("combine", "Combine the files and account for every animal",
            "after" if blocked else "will_run",
            "The files are combined into one dataset, and every animal is accounted for.")

    if not stands["method_chosen"]:
        add("process", "Process", "waits",
            "No person has chosen the analysis method. It is never chosen by the "
            "application: it is chosen on the Method and layout page.", "M5")
    elif stands["processed"] and not stands["changed_since_process"] \
            and all(s["state"] in ("done", "not_run") for s in steps):
        add("process", "Process", "done",
            "The study is processed under the method and the facts as they stand.")
    else:
        add("process", "Process", "after" if blocked else "will_run",
            "The statistics, the benchmark doses and the genomic results are computed, "
            "and the results sections and the Summary are written. It is refused, and "
            "the run stops, if a study fact is neither recorded in the files nor stated.")
    return steps


def _report_stands(dtxsid: str) -> dict:
    """Where the report's own steps stand, derived: whether the Background is
    written, the two checks made last, and the kept Word file."""
    from common.session_files import read_dict_or, session_folder
    from narrative import coherence_check
    from rendering import citations_validate
    from rendering.kept_render import content_fingerprint
    from ui_api import preview

    background = read_dict_or(session_folder(dtxsid) / "background.json", None) or {}
    word = "none"
    try:
        word = preview._kept_state(dtxsid, preview._BY_KEY["docx"], content_fingerprint(dtxsid),
                                   preview._kept_folder(dtxsid))["state"]
    except Exception:  # noqa: BLE001 — a kept copy that cannot be read is not one
        pass
    return {"background": bool(background.get("paragraphs")),
            "citations": citations_validate.status(dtxsid)["state"],
            "coherence": coherence_check.status(dtxsid)["state"],
            "word": word}


def _report_steps(dtxsid: str, before: list[dict]) -> list[dict]:
    """The report's own steps, after its studies' (``before``)."""
    stands = _report_stands(dtxsid)
    steps: list[dict] = []
    waits = any(s["state"] == "waits" for s in before)
    runs = any(s["state"] in ("will_run", "after") for s in before)

    def state(done: bool) -> str:
        nonlocal runs
        if done and not runs:
            return "done"
        runs = True
        return "after" if waits else "will_run"

    # A Background already written is kept whatever runs before it: only the
    # steps after it read the report as it then stands.
    if stands["background"]:
        _add(steps, "background", "Write the Background", "done",
             "The Background is written. It is kept as it is.")
    else:
        runs = True
        _add(steps, "background", "Write the Background", "after" if waits else "will_run",
             "The public hazard assessments of the chemical are gathered and a language "
             "model writes the Background from them, as a draft. It is refused, and the "
             "run stops, if the sources cannot be reached.")
    held = stands["citations"] in ("passed", "failed")
    _add(steps, "citations", "Check the citations", state(held),
         ("The citations were checked on the report as it stands"
          + ("." if stands["citations"] == "passed" else
             "; the check found errors, listed on the Written sections page."))
         if held and not runs else
         "Every citation is held against the recorded sources, and every source against "
         "the DOI system or its address.", "D2" if stands["citations"] == "failed" else None)
    held = stands["coherence"] in ("agrees", "disagrees")
    _add(steps, "coherence", "Check the sections against each other", state(held),
         ("The sections were checked against each other on the report as it stands"
          + ("." if stands["coherence"] == "agrees" else
             "; what the check found is answered on the Review page."))
         if held and not runs else
         "A language model reads the report as printed and lists the statements that "
         "cannot both be true. A person answers each on the Review page.",
         "D1" if stands["coherence"] == "disagrees" else None)
    _add(steps, "word", "Make the Word file", state(stands["word"] == "current"),
         "The Word file of the report as it stands is kept, on the Preview and downloads "
         "page." if stands["word"] == "current" and not runs else
         "The report is rendered as a Word file and kept, marked as a draft while "
         "anything publishing waits for is open. It is downloaded from the Preview and "
         "downloads page.", "D3")
    return steps


def plan(dtxsid: str) -> dict:
    """What a run would do now: ``{id, kind, steps: [{step, title, state, say,
    fix}], act: {allowed, say}, after_say, member_say}``.

    ``state``: ``done``; ``will_run``; ``waits`` (known now to stop the run,
    with the page that clears it in ``fix``); ``after`` (later than a step
    that waits: whether it can run is known when the run reaches it);
    ``not_run`` (a person's word the run does not give, and nothing waits
    for).

    A study on its own: its steps, then the report's (the Background, the
    two checks made last, the Word file).  A report over several studies:
    one step for each study (its own steps, listed on its page), then the
    report's.  A study of such a report: its own steps only."""
    from ui_api.demo import pair_of
    from ui_api.sessions import existing_session
    from ui_api.studies import session_exists, session_kind

    existing_session(dtxsid)
    kind = session_kind(dtxsid)
    what = kind["kind"]
    steps: list[dict] = []
    member_say = None
    if what == "report":
        for member in kind["relations"]["members"]:
            sid = member["id"]
            own = _study_steps(sid) if session_exists(sid) else []
            waits = next((s for s in own if s["state"] == "waits"), None)
            to_run = [s["title"] for s in own if s["state"] == "will_run"]
            title = f"The {member.get('key') or sid} study"
            if not own:
                _add(steps, f"study:{sid}", title, "waits",
                     f"The study {sid} does not exist.", None, study=sid)
            elif waits and not to_run:
                _add(steps, f"study:{sid}", title, "waits", waits["say"], waits["fix"], study=sid)
            elif to_run:
                _add(steps, f"study:{sid}", title, "will_run",
                     "Its steps are run: " + ", ".join(t[0].lower() + t[1:] for t in to_run)
                     + "." + (f" It then stops: {waits['say']}" if waits else ""),
                     waits["fix"] if waits else None, study=sid)
            else:
                _add(steps, f"study:{sid}", title, "done", "The study is processed.", study=sid)
        steps += _report_steps(dtxsid, steps)
    elif what != "companion":
        # a study on its own answers for its report too; a study of a report,
        # and a working copy that is no chemical's own study, for its data only
        steps = _study_steps(dtxsid)
        if what == "study":
            steps += _report_steps(dtxsid, steps)
        elif what == "member":
            member_say = MEMBER_SAY.format(parent=kind["relations"].get("parent"))

    to_run = [s for s in steps if s["state"] == "will_run"]
    finished = pair_of(dtxsid)
    if what == "companion":
        act = {"allowed": False,
               "say": "This is a published book's content, kept for comparison: no step is "
                      "run on it."}
    elif finished and finished["role"] == "finished":
        act = {"allowed": False,
               "say": "This is the finished report of a pair: steps are run on its live copy."}
    elif not to_run:
        waits = next((s for s in steps if s["state"] == "waits"), None)
        act = {"allowed": False,
               "say": waits["say"] if waits else "Every step is done: there is nothing to run."}
    else:
        act = {"allowed": True, "say": None}
    return {"id": dtxsid, "kind": what, "steps": steps, "act": act, "after_say": AFTER_SAY,
            "member_say": member_say}


def _run_study(dtxsid: str, report, *, mark: str = "") -> dict:
    """A study's steps, each by its guarded step, until one refuses.
    ``mark``: put before each unit's name and words (a report's run names the
    study).  Returns ``{ran, …}``."""
    from safeguards import guarded
    from safeguards.acts import require
    from ui_api import long_acts
    from ui_api.files_acts import _guess_with_the_check
    from ui_api.process_run import _compound_name, unit_say
    from workflow.engine import WorkflowEngine
    from workflow.phases import Action
    from workflow.store import DiskPoolStore

    store = DiskPoolStore()
    key, words = (f"{mark}:", f"{mark}: ") if mark else ("", "")

    def told(unit: str, status: str, say: str, ms: float | None = None) -> None:
        report(f"{key}{unit}", status, f"{words}{say}", ms)

    def phase() -> str:
        return WorkflowEngine(dtxsid, store).state().phase.value

    ran: list[str] = []
    if phase() == "UPLOADED":
        with long_acts.timed_step(told, "check", "Checking the study's files"):
            guarded.validate_step(dtxsid, store)
        _guess_with_the_check(dtxsid, store, told)
        ran.append("check")
    if phase() == "VALIDATION_ERRORS":
        raise StudyRefusal("run_through_files_have_problems",
                           f"{dtxsid}: the check found problems", 409, {})
    if phase() == "VALIDATED":
        require(dtxsid, Action.INTEGRATE, store)
        identity = store.read_json(dtxsid, "identity.json")
        with long_acts.timed_step(told, "integrate", "Combining the files into one dataset"):
            guarded.integrate_step(dtxsid, identity if isinstance(identity, dict) else None,
                                   store)
        ran.append("combine")
    if phase() == "INTEGRATED":
        with long_acts.timed_step(told, "accounting", "Accounting for every animal"):
            guarded.generate_animal_report_step(dtxsid, store)

    stands = _stands(dtxsid)
    summary: dict = {}
    if not stands["processed"] or stands["changed_since_process"] or ran:
        require(dtxsid, Action.PROCESS, store, method=True)
        params = {"compound_name": _compound_name(dtxsid, store)}

        def on_unit(unit: str, status: str, ms: float | None) -> None:
            told(f"unit:{unit}", status, unit_say(unit), ms)

        with long_acts.unit_events(dtxsid, on_unit):
            with long_acts.timed_step(told, "process", "The analysis"):
                payload = asyncio.run(guarded.process_step(dtxsid, params, store))
        with long_acts.timed_step(told, "result_sections", "Writing the results sections"):
            written = guarded.materialize_result_sections(dtxsid, store)
        with long_acts.timed_step(told, "summary", "Writing the Summary"):
            guarded.materialize_summary(dtxsid, store)
        ran.append("process")
        summary = {"apical_sections": len(payload.get("sections") or []),
                   "genomics_sections": len(payload.get("genomics_sections") or []),
                   "result_sections": len(written.get("materialized") or [])}
    return {"ran": ran, **summary}


def _run_report(dtxsid: str, report) -> dict:
    """The report's own steps, each by the act its page uses, until one
    refuses: the Background where none is written, the citation check and the
    check of the sections against each other where neither holds, the Word
    file.  Returns ``{ran, word}``."""
    from ui_api import coherence, long_acts, preview, writing_acts

    ran: list[str] = []
    stands = _report_stands(dtxsid)
    if not stands["background"]:
        writing_acts._require_act(dtxsid, writing_acts.BACKGROUND)
        steps = long_acts.Steps(report)
        try:
            writing_acts._write_background(dtxsid, steps)
        except BaseException:
            steps.failed()
            raise
        steps.done()
        ran.append("background")
    if _report_stands(dtxsid)["citations"] not in ("passed", "failed"):
        writing_acts._require_act(dtxsid, writing_acts.CITATIONS)
        steps = long_acts.Steps(report)
        try:
            writing_acts._check_citations(dtxsid, steps)
        except BaseException:
            steps.failed()
            raise
        steps.done()
        ran.append("citations")
    if _report_stands(dtxsid)["coherence"] not in ("agrees", "disagrees"):
        with long_acts.timed_step(report, "coherence",
                                  "A language model reads the sections against each other"):
            coherence.run_check(dtxsid)
        ran.append("coherence")
    with long_acts.timed_step(report, "word", "Making the Word file"):
        made = preview.deliverable_file(dtxsid, "docx")
    ran.append("word")
    return {"ran": ran, "word": {"filename": made["filename"], "bytes": len(made["content"])}}


def start_run_through(dtxsid: str) -> Iterator[str]:
    """Take the steps one after another, told as it goes (ui_api.long_acts):
    a study's, then its report's; for a report over several studies, each
    study's, then the report's.  Refused before anything is run: on the
    finished side of a pair, on a published book's content, when the plan has
    nothing to run, and while another long act runs on the study or on a
    study of the report.  A refusal met on the way ends the run as that
    refusal; what ran before it stays done."""
    from ui_api import long_acts
    from ui_api.demo import require_not_reference
    from ui_api.sessions import existing_session
    from ui_api.studies import session_kind

    session = existing_session(dtxsid)
    require_not_reference(dtxsid)
    planned = plan(dtxsid)
    if not planned["act"]["allowed"]:
        waits = next((s for s in planned["steps"] if s["state"] == "waits"), None)
        raise StudyRefusal("run_through_nothing_to_run", f"{dtxsid}: nothing to run", 409,
                           {"why": planned["act"]["say"], "fix_module": waits and waits["fix"]})
    kind = session_kind(dtxsid)
    members = ([(m["id"], m.get("key") or m["id"]) for m in kind["relations"]["members"]]
               if kind["kind"] == "report" else [])

    def work(report) -> dict:
        ran: list[str] = []
        out: dict = {}
        if kind["kind"] == "report":
            for sid, key in members:
                done = _run_study(sid, report, mark=f"{key} study")
                ran += [f"{key}: {step}" for step in done["ran"]]
        else:
            out = _run_study(dtxsid, report)
            ran += out.pop("ran")
        if kind["kind"] in ("study", "report"):
            made = _run_report(dtxsid, report)
            ran += made["ran"]
            out["word"] = made["word"]
        logger.info("%s: steps run through: %s", session.name, ", ".join(ran))
        return {"ran": ran, **out, "after_say": AFTER_SAY}

    what = ("the report's steps, one after another" if kind["kind"] in ("study", "report")
            else "the study's steps, one after another")
    return long_acts.start(dtxsid, what, work, path=f"/api/v2/studies/{dtxsid}/run-through",
                           also=tuple(sid for sid, _ in members))
