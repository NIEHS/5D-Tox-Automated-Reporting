"""
ui_api.files_acts — what can be done to a study's data files (module M2).

  bring_in      take a batch of files into the study, each one checked first
  start_check   run the file check, told as it goes (a long act)

Both go through ``safeguards.guarded``, never ``workflow.steps``: whether an
act is legal in the study's phase is the safeguards' to say, not this layer's.

**Bringing files in is one act.**  The files are written to a scratch folder
beside the study's, planned against the study as it stands
(``pipeline.intake``), and only then moved in.  While any file in the batch
still waits on a person's answer — it would replace one already there, it
repeats another's contents under a new name, or a per-animal table came with
no units — nothing at all is written into the study, and the plan comes back
so the answer is given against what was actually found.  The scratch folder
goes either way.

``files_token`` is the study's files as the page last saw them.  A batch sent
against a token that no longer matches is refused (``files_changed``) rather
than applied to a study that changed underneath the page.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from pathlib import Path
from typing import BinaryIO, Iterator

from safeguards.refusals import Refusal, StudyRefusal, register

logger = logging.getLogger(__name__)

#: The refusals of this page's acts.  ``fix``: the place that clears it.
FILE_REFUSALS: dict[str, Refusal] = {
    "no_files_sent": Refusal(400, (
        "No files were sent. Choose the study's data files, or drop them on the page."),
        None),
    "answer_required": Refusal(409, (
        "{count} of the files sent need an answer before any of them is brought in: "
        "the batch is one act. Nothing was brought in."), "files"),
    "clears_combined_data": Refusal(409, (
        "Work was already done on this study's files (they were checked, or combined "
        "into one dataset). Bringing a file in clears that work and everything computed "
        "from it. Nothing was brought in: say so, and send the batch once more."), "files"),
    "files_changed": Refusal(409, (
        "The study's files changed after this page read them. Nothing was brought in; "
        "read the page again and send the batch once more."), "files"),
    "batch_refused": Refusal(400, (
        "None of the {count} files sent can be brought into a study. Nothing was "
        "brought in."), "files"),
    "classification_not_allowed": Refusal(400, "{why}", "files"),
    "classification_unknown_file": Refusal(404, (
        "This study has no file by that name. It may have been removed, or renamed."),
        "files"),
    "classification_not_a_data_file": Refusal(400, (
        "That file is not one of the study's data files — it is written beside one, "
        "and goes with it. There is nothing to say about what it holds."), "files"),
    "nothing_to_confirm": Refusal(409, (
        "There is nothing waiting to be confirmed: every file the check recognized "
        "has been confirmed already."), "files"),
    "guess_differs": Refusal(409, (
        "Every file still waiting has a guess from a language model that differs from "
        "what the file check read ({count}). They are not confirmed together: look at "
        "each one and say what it is."), "files"),
    "not_checked_yet": Refusal(409, (
        "What each file is comes from the file check, and it has not run yet. Check "
        "the files first."), "files"),
}
# ``no_files`` is the shared catalog's (safeguards.refusals): a study with no
# data files is refused in the same words wherever it is asked for one.
register(FILE_REFUSALS)

#: A name sent by a browser is never trusted as a path.
_MAX_NAME = 200


def _safe_name(name: str) -> str:
    """The bare file name a browser sent, with no path in it.  A name that
    cannot be used at all becomes one the plan will refuse in words."""
    bare = Path(str(name or "")).name.strip()
    bare = bare.replace("\x00", "")
    if not bare or bare in (".", ".."):
        return "unnamed"
    return bare[:_MAX_NAME]


def _scratch(session: Path) -> Path:
    """A folder for the batch, beside the study's own so the move into
    ``files/`` stays on one filesystem."""
    session.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="_intake_", dir=session))


def bring_in(dtxsid: str, uploads: list[tuple[str, BinaryIO]], *,
             answers: dict | None = None, files_token: str | None = None,
             dry_run: bool = False) -> dict:
    """Take a batch of files into the study, each one checked before it is
    written (``pipeline.intake`` through ``safeguards.guarded.bring_in_step``).

    ``uploads``: the browser's (name, bytes) pairs.  ``answers``: the names a
    person answered for, by what was asked (``replace``, ``copy_anyway``,
    ``without_units``).  ``dry_run``: plan and carry nothing out.

    Returns the plan — one row per file with its verdict and the words for it —
    with ``applied`` saying whether it was carried out.
    """
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _listing, _session, _token
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    if not uploads:
        raise StudyRefusal("no_files_sent", "no files in the request", 400, {})

    if files_token:
        now = _token(_listing(session / "files"), session)
        if now != files_token:
            raise StudyRefusal("files_changed",
                               f"files_token {files_token} is not {now}", 409,
                               {"sent": files_token, "now": now})

    batch = _scratch(session)
    try:
        for name, stream in uploads:
            target = batch / _safe_name(name)
            with target.open("wb") as out:
                shutil.copyfileobj(stream, out)
        out = guarded.bring_in_step(dtxsid, batch, DiskPoolStore(),
                                    answers=answers, apply=not dry_run)
    finally:
        shutil.rmtree(batch, ignore_errors=True)

    counts = out["counts"]
    clears = out.get("clears")
    if not dry_run and not out["applied"]:
        if clears and not clears["answered"] and not counts["needs_answer"]:
            # The files are fine; what waits is the answer about what they clear.
            raise StudyRefusal("clears_combined_data", "the batch would clear the combined "
                               "data and was not answered for", 409,
                               {"rows": out["rows"], "counts": counts, "clears": clears})
        raise StudyRefusal("answer_required",
                           f"{counts['needs_answer']} rows need an answer", 409,
                           {"count": counts["needs_answer"], "rows": out["rows"],
                            "counts": counts, "clears": clears})
    if not dry_run and not out["brought_in"] and not counts["unchanged"]:
        raise StudyRefusal("batch_refused", "nothing in the batch could be brought in",
                           400, {"count": len(out["rows"]), "rows": out["rows"],
                                 "counts": counts})

    # For the record of who did what (ADR-0044): a plan is not an act; an act
    # names the files it brought in or replaced.
    from common import actor
    if dry_run:
        actor.nothing_done()
    else:
        for field in ("brought_in", "replaced"):
            named = out.get(field)
            for item in named if isinstance(named, (list, tuple)) else []:
                actor.about("file", item.get("name") if isinstance(item, dict) else item)
    logger.info("%s: intake %s (%d rows)", dtxsid,
                "planned" if dry_run else "applied", len(out["rows"]))
    return {"id": dtxsid, "applied": out["applied"], "dry_run": dry_run,
            "rows": out["rows"], "counts": counts,
            "brought_in": out["brought_in"], "replaced": out["replaced"],
            "clears": clears,
            "files_token": _token(_listing(session / "files"), session)}


def answers_from(raw: str | None) -> dict:
    """The answers a browser sent as one JSON field, read back safely.  Only
    the three questions the plan asks are taken, and only lists of names."""
    try:
        sent = json.loads(raw) if raw else {}
    except ValueError:
        sent = {}
    if not isinstance(sent, dict):
        return {}
    out: dict = {key: [str(n) for n in sent.get(key) or [] if isinstance(n, str)]
                 for key in ("replace", "copy_anyway", "without_units")}
    # The batch's own answer: it clears the combined data, and a person said so.
    if sent.get("clear_combined") is True:
        out["clear_combined"] = True
    return out


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------

def start_check(dtxsid: str) -> Iterator[str]:
    """Check the study's files against each other and against its workbook:
    one long act, told as it goes (``ui_api.long_acts``).  A large BMDExpress
    project takes about half a minute the first time it is read.

    Refused, before anything is run or answered: on the finished side of a
    demo pair, when the act is not legal in the study's phase, and while
    another long act runs on the study.
    """
    from safeguards import guarded
    from ui_api import long_acts
    from ui_api.demo import require_not_reference
    from ui_api.files import _listing, _session
    from workflow import file_issues
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    if not _listing(session / "files"):
        # A check of nothing would write a report saying so, and the page
        # would then read the study as checked.
        raise StudyRefusal("no_files", f"{dtxsid} has no files", 404, {})
    store = DiskPoolStore()

    def work(report) -> dict:
        with long_acts.timed_step(report, "check", "Checking the study's files"):
            report_dict = guarded.validate_step(dtxsid, store)
        names = {fid: fp.get("filename", fid)
                 for fid, fp in (report_dict.get("fingerprints") or {}).items()
                 if isinstance(fp, dict)}
        said = [file_issues.say(one, names) for one in report_dict.get("issues") or []]
        counts = file_issues.counts(said)
        return {"files": len(report_dict.get("fingerprints") or {}),
                "fix": counts.get("fix", 0), "look": counts.get("look", 0),
                "expected": counts.get("expected", 0),
                "guess": _guess_with_the_check(dtxsid, store, report)}

    return long_acts.start(dtxsid, "checking the study's files", work,
                           path=f"/api/v2/studies/{dtxsid}/check")


# ---------------------------------------------------------------------------
# A language model's guess of what each file is
# ---------------------------------------------------------------------------

_GUESS_SAY = "Asking a language model what each file is"


def _guess_with_the_check(dtxsid: str, store, report) -> dict:
    """The guess, asked for as the check's second step.  It never fails the
    check: a model that cannot be asked leaves the check's own reading, and
    the step says so instead of failing."""
    import time

    from safeguards import guarded

    report("guess", "computing", _GUESS_SAY)
    began = time.monotonic()
    try:
        out = guarded.guess_classifications_step(dtxsid, store)
        made = {"made": True, "guessed": out["guessed"], "no_guess": out["no_guess"],
                "say": f"A language model gave a guess for {_count(out['guessed'], 'file')}."}
    except Exception as exc:       # the check stands whatever became of the guess
        logger.warning("%s: no classification guess (%s)", dtxsid, exc)
        from ui_api.refusals import explain
        made = {"made": False, "guessed": 0, "no_guess": 0,
                "say": explain(exc)["error"]["say"]}
    report("guess", "done",
           _GUESS_SAY if made["made"] else "No guess from a language model",
           (time.monotonic() - began) * 1000)
    return made


def guess_classifications(dtxsid: str) -> dict:
    """Ask a language model what each data file is, again
    (``pipeline.classification_guess``).  The guess changes nothing about the
    study; a person confirms it or corrects it.  Refused in the catalog's
    words when the model cannot be asked (``classification_guess_failed``)."""
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _listing, _session, _token
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    out = guarded.guess_classifications_step(dtxsid, DiskPoolStore())
    return {"id": dtxsid, "guessed": out["guessed"], "no_guess": out["no_guess"],
            "model": out["model"],
            "say": f"A language model gave a guess for {_count(out['guessed'], 'file')}. "
                   f"Each one stands for nothing until a person confirms or corrects it.",
            "files_token": _token(_listing(session / "files"), session)}


# ---------------------------------------------------------------------------
# Removing one file
# ---------------------------------------------------------------------------

def removal_dry_run(dtxsid: str, name: str) -> dict:
    """What removing this file would take with it — read before the act.

    The same listing the act itself uses
    (``pipeline.pool_state.would_remove``), so the two cannot promise
    different things.  Guarded like the act: a dry run of something that
    would be refused must be refused in the same words, or it reads as an
    offer.
    """
    from safeguards import guarded
    from ui_api.files import _session

    _session(dtxsid)
    said = guarded.would_remove(dtxsid, name)
    said["say"] = (
        f"{name} and {_count(len(said['companions']), 'file')} written beside it "
        f"would be taken out of the study."
        if said["companions"] else
        f"{name} would be taken out of the study."
    )
    said["kept_say"] = ("Nothing is deleted: the files are kept among the study's "
                        "removed files, where they can be found again.")
    said["invalidates_say"] = (
        "The files have already been combined, so the dataset and what was built "
        "from it are cleared. The files must be combined again."
        if said["invalidates"] else None)
    return {"id": dtxsid, **said}


def remove_file(dtxsid: str, name: str, *, files_token: str | None = None) -> dict:
    """Take one file out of the study, with everything that rides on it.

    Reversible on disk: the files move to ``_removed/<time>/`` rather than
    being deleted. Refused on the finished side of a demo pair, when the act
    is not legal in the study's phase, and when the study's files changed
    after the page read them.
    """
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _listing, _session, _token

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    if files_token:
        now = _token(_listing(session / "files"), session)
        if now != files_token:
            raise StudyRefusal("files_changed", f"files_token {files_token} is not {now}",
                               409, {"sent": files_token, "now": now})

    gone = guarded.remove_pool_file(dtxsid, name)
    removed = list(gone.get("removed") or [])
    logger.info("%s: %s removed (%d files)", dtxsid, name, len(removed))
    return {"id": dtxsid, "removed": removed, "file": name,
            "say": f"{name} was taken out of the study, with "
                   f"{_count(len(removed) - 1, 'file')} written beside it."
                   if len(removed) > 1 else f"{name} was taken out of the study.",
            "kept_say": "The files are kept among the study's removed files.",
            "files_token": _token(_listing(session / "files"), session)}


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


# ---------------------------------------------------------------------------
# Saying what a file is
# ---------------------------------------------------------------------------

def _file_in(session: Path, name: str) -> dict:
    """The fingerprint of one data file of this study.

    Refused when the study has no such file, and when it has one the check
    does not know as data — a units file or the check's own note beside a
    table has no classification to make, and a statement about one would be
    written and never read.
    """
    from ui_api.dataset import _fingerprints
    from ui_api.files import _listing

    if name not in _listing(session / "files"):
        raise StudyRefusal("classification_unknown_file", f"no file {name!r}", 404,
                           {"name": name})
    fp = _fingerprints(session).get(name)
    if not fp:
        raise StudyRefusal("classification_not_a_data_file",
                           f"{name!r} has no fingerprint", 400, {"name": name})
    return fp


def _guard_token(session: Path, files_token: str | None) -> None:
    from ui_api.files import _listing, _token

    if not files_token:
        return
    now = _token(_listing(session / "files"), session)
    if now != files_token:
        raise StudyRefusal("files_changed", f"files_token {files_token} is not {now}",
                           409, {"sent": files_token, "now": now})


def state_classification(dtxsid: str, name: str, platform: str | None,
                         data_type: str, *, files_token: str | None = None) -> dict:
    """Keep what a person says this file is.

    The statement is the study's, not the check's: it is written with the
    study (``pipeline.classifications``) and applied on every later check, so
    a correction is never quietly reverted.  A value outside the vocabulary,
    or one the kind of file cannot hold (a workbook of gene expression, a
    BMDExpress project of the study's own measurements), is refused in the
    core's own words rather than written and found later.
    """
    from pipeline.classifications import kind_of, problem
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _session
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    _guard_token(session, files_token)
    fp = _file_in(session, name)

    kind = kind_of(str(fp.get("file_type") or Path(name).suffix.lstrip(".")).lower())
    why = problem(platform, data_type, kind)
    if why:
        raise StudyRefusal("classification_not_allowed", why, 400,
                           {"why": why, "name": name, "kind": kind,
                            "platform": platform, "data_type": data_type})

    guarded.confirm_metadata_step(
        dtxsid, {name: {"platform": platform, "data_type": data_type}}, DiskPoolStore())
    logger.info("%s: %s stated as %s/%s", dtxsid, name, platform, data_type)
    return _said(dtxsid, session, [name],
                 f"{name} is recorded as what a person says it is.")


def state_analyses_study(dtxsid: str, name: str, study_number: str | None, *,
                         files_token: str | None = None) -> dict:
    """Keep a person's choice of which study's analyses a project of
    benchmark dose analyses holds for this study (None takes it back).

    Such a project often holds several studies' analyses
    (``pipeline.bmd_analyses``). The study's own workbooks usually say which
    are this study's; when they do not, a person chooses here. The project's
    analyses of this study are combined with the study's data, so the choice
    takes effect at the next file check, which records it.
    """
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _session
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    _guard_token(session, files_token)
    _file_in(session, name)
    number = (study_number or "").strip() or None
    guarded.state_bmd_analyses(dtxsid, name, number, DiskPoolStore())
    logger.info("%s: the analyses of %s stated as study %s", dtxsid, name, number)
    return _said(dtxsid, session, [name],
                 (f"The analyses under {number} in {name} are recorded as this study's. "
                  "Check the files again for the choice to take effect."
                  if number else
                  f"The choice about {name} was taken back. Check the files again."))


def clear_classification(dtxsid: str, name: str, *,
                         files_token: str | None = None) -> dict:
    """Drop the statement about this file, leaving what the check read.

    The check's own reading is not restored here — it is read again the next
    time the files are checked, which is the only thing that reads a file.
    """
    from pipeline.classifications import clear
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _session

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    _guard_token(session, files_token)
    _file_in(session, name)
    guarded.require_classify(dtxsid)

    dropped = clear(session, name)
    logger.info("%s: the statement about %s was dropped (%s)", dtxsid, name, dropped)
    return _said(dtxsid, session, [name],
                 f"The statement about {name} was dropped. What the check read from "
                 f"its name stands until the files are checked again."
                 if dropped else f"Nobody had said what {name} is.")


def confirm_classifications(dtxsid: str, names: list[str] | None = None, *,
                            files_token: str | None = None) -> dict:
    """Confirm what the check read, for files a person has not spoken for.

    Confirming is a person's word that the check read the file right — it
    states exactly what was detected, so nothing changes but who says it.
    With no ``names``, every file still waiting is taken; a name that is not
    waiting is passed over rather than refused, since two people confirming
    at once must not make the second one an error.
    """
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _session, files_view
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    _guard_token(session, files_token)

    view = files_view(dtxsid)
    if view.get("check") is None:
        raise StudyRefusal("not_checked_yet", f"{dtxsid} has no validation report",
                           409, {})
    waiting = {row["name"]: row["classification"] for row in view["files"]
               if row["classification"]["status"] == "unconfirmed"}
    # Confirming every file at once is a person's word that the check read
    # them right.  Where a language model read a file otherwise, that word is
    # not given in bulk: the file is left for a person to look at.  Naming a
    # file confirms it whatever the guess, since that IS looking at it.
    differing = [n for n, c in waiting.items()
                 if (c.get("guess") or {}).get("agrees_with_check") is False]
    taking = [n for n in names if n in waiting] if names else \
        [n for n in waiting if n not in differing]
    if not taking:
        if not names and differing:
            raise StudyRefusal("guess_differs", "every waiting file's guess differs",
                               409, {"count": len(differing), "files": differing})
        raise StudyRefusal("nothing_to_confirm", "no file is waiting to be confirmed",
                           409, {"asked": names or []})
    left = [] if names else differing

    guarded.confirm_metadata_step(
        dtxsid,
        {n: {"platform": waiting[n]["platform"], "data_type": waiting[n]["data_type"]}
         for n in taking},
        DiskPoolStore())
    logger.info("%s: %d files confirmed as read", dtxsid, len(taking))
    return _said(dtxsid, session, taking,
                 f"{_count(len(taking), 'file')} confirmed as the check read "
                 f"{'it' if len(taking) == 1 else 'them'}."
                 + (f" {_count(len(left), 'file')} left to be looked at: the language "
                    f"model's guess differs from what the check read." if left else ""))


# ---------------------------------------------------------------------------
# Starting the files over
# ---------------------------------------------------------------------------

def reset_dry_run(dtxsid: str) -> dict:
    """What starting the files over would take, and what it would keep.

    Read from the same lists the act walks (``workflow.steps.would_reset``).
    The one thing a person must not misread: **the study's data files are
    deleted**, not kept the way one removed file is.  Someone with no other
    copy of the data cannot get it back, so the page asks them to type the
    study's id, and says plainly what cannot be undone.
    """
    from safeguards import guarded
    from ui_api.files import _session
    from workflow.store import DiskPoolStore

    _session(dtxsid)
    said = guarded.would_reset(dtxsid, DiskPoolStore())
    files, sections = said["data_files"], said["sections"]
    return {
        "id": dtxsid,
        **said,
        "say": (f"{_count(len(files), 'data file')} and everything made from "
                f"{'it' if len(files) == 1 else 'them'} would be taken out of "
                f"this study." if files else
                "This study has no data files to take out."),
        "deleted_say": ("The data files are DELETED, not kept: unlike removing one "
                        "file, starting over does not put them anywhere. A person "
                        "with no other copy of them cannot get them back."),
        "kept_say": (f"Kept: what people stated about this study (its chemical, its "
                     f"design, its pinned choices), the Background, the history of "
                     f"every written section"
                     + (f", and {_count(said['kept_removed'], 'file')} removed earlier."
                        if said["kept_removed"] else ".")),
        "sections_say": (f"{_count(len(sections), 'written section')} built from the "
                         f"data would go, each archived first so it can be restored."
                         if sections else None),
        "type_to_confirm": dtxsid,
    }


def reset_files(dtxsid: str, *, confirm_id: str = "",
                files_token: str | None = None) -> dict:
    """Take every data file out of the study, and all that was made from them.

    The study's id must be typed back.  It is the one act of this page that
    destroys data outright, so it asks for more than a click — and it is
    refused outright on the finished side of a demo pair.
    """
    from safeguards import guarded
    from ui_api.demo import require_not_reference
    from ui_api.files import _listing, _session, _token
    from workflow.store import DiskPoolStore

    session = _session(dtxsid)
    require_not_reference(dtxsid)
    if (confirm_id or "").strip() != dtxsid:
        raise StudyRefusal("confirm_mismatch",
                           f"typed {confirm_id!r}, the study is {dtxsid}", 400, {})
    _guard_token(session, files_token)

    gone = guarded.reset_files_step(dtxsid, DiskPoolStore())
    deleted = list(gone.get("deleted") or [])
    logger.info("%s: the files were started over (%d items)", dtxsid, len(deleted))
    return {"id": dtxsid, "deleted": deleted,
            "say": f"Every data file was taken out of {dtxsid}, with "
                   f"{_count(len(deleted), 'thing')} made from them.",
            "files_token": _token(_listing(session / "files"), session)}


def _said(dtxsid: str, session: Path, names: list[str], say: str) -> dict:
    from ui_api.files import _listing, _token
    return {"id": dtxsid, "files": names, "say": say,
            "files_token": _token(_listing(session / "files"), session)}


__all__ = ["bring_in", "answers_from", "start_check", "remove_file",
           "removal_dry_run", "state_classification", "clear_classification",
           "confirm_classifications", "guess_classifications", "reset_files",
           "reset_dry_run",
           "FILE_REFUSALS"]
