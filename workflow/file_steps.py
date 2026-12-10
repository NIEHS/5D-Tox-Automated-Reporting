"""
workflow/file_steps.py — the steps on a study's files, before they are checked
and combined: bringing a batch in, starting the files over, a language model's
guess of what each file is, and a person's statement of it.

Each is a core step in the sense of ``workflow.steps`` (which re-exports
them): it takes the store it works on, refuses with ``StepError``, and is not
guarded here; a front end reaches it through ``safeguards.guarded``.  They sit
apart from ``workflow.steps`` because they are one concern, what is in the
study's ``files/`` folder and what each file is taken to be, and that module
had grown past what one reading holds.

The check of the files (``validate_step``) and everything after it stay in
``workflow.steps``.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import asdict
from pathlib import Path

from common.provenance import step_provenance
from common.session_files import previous_of
from pipeline.file_kinds import fp_get
from pipeline.intake import BRINGS_IN
from workflow.errors import StepError
from workflow.store import PoolStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# bring files in
# ---------------------------------------------------------------------------

@step_provenance
def bring_in_step(dtxsid: str, batch_dir, store: PoolStore, *,
                  answers: dict | None = None, apply: bool = True) -> dict:
    """Bring a batch of files waiting in `batch_dir` into the study.

    What each file is and what would happen to it is `pipeline.intake.plan`;
    this step carries it out. Nothing is brought in while any row still waits
    on a person's answer — the plan comes back with `applied: False` and the
    rows that wait, so the answer is given against what was actually found
    rather than against a guess. `apply=False` plans and carries out nothing,
    which is the dry run the page shows first.

    A file that replaces one already in the study goes through
    `remove_pool_file`, so the old one is kept among the removed files with
    everything that rode on it, and what a person said it was goes with it.

    Bringing a file into a study whose files were already checked, or checked
    and combined, clears what was made from the files as they were: the result
    of the check and the conflicts settled between the files, and for a
    combined study the combined data and what was computed from it. The plan
    says so (`clears`), and nothing is brought in until
    `answers["clear_combined"]` is true. What is said is what is done: `clears`
    comes from the rule and the lists the clearing itself uses
    (`pipeline.pool_state.pool_has_progressed`, `would_invalidate`).

    Returns `{ok, applied, rows, counts, brought_in, replaced}` and, when
    something would be cleared, `clears: {say, answered, combined, deleted,
    marked_stale}`.
    """
    from pipeline.intake import counts as intake_counts
    from pipeline.intake import plan as intake_plan
    from pipeline.pool_state import (
        invalidate_pool_artifacts, pool_has_progressed, remove_pool_file,
        would_invalidate,
    )

    from pipeline.session_store import session_path

    # `store.session_dir` creates the folder; bringing files in must not
    # conjure a study that was never created.
    if not session_path(dtxsid).is_dir():
        raise StepError(f"No session found for {dtxsid}", status_code=404)
    session_dir = store.session_dir(dtxsid)

    # The plan's answers are per file; the answer about clearing is the batch's.
    per_file = {k: v for k, v in (answers or {}).items() if k != "clear_combined"}
    rows = intake_plan(session_dir, batch_dir, per_file)
    counts = intake_counts(rows)
    out = {"ok": True, "applied": False,
           "rows": [r.as_dict() for r in rows], "counts": counts,
           "brought_in": [], "replaced": []}
    # A study whose files were already checked or combined: any file brought
    # in clears what was made from the files as they were (they must be checked,
    # and combined and processed, again).  That is said before it is done, and
    # done only on a person's answer — as removing a file says it.  Whether
    # anything is cleared is the rule the clearing below goes by
    # (pool_has_progressed), and what is cleared is its own list.
    comes_in = any(r.verdict in BRINGS_IN and r.path is not None for r in rows)
    progressed = pool_has_progressed(dtxsid)
    if comes_in and progressed:
        out["clears"] = {
            **_clears_words(would_invalidate(dtxsid)),
            "answered": bool((answers or {}).get("clear_combined")),
        }
    if not apply or counts["needs_answer"]:
        return out
    if out.get("clears") and not out["clears"]["answered"]:
        return out

    files_dir = session_dir / "files"
    files_dir.mkdir(parents=True, exist_ok=True)
    brought_in, replaced = [], []
    for row in rows:
        if row.verdict not in BRINGS_IN or row.needs_answer or row.path is None:
            continue
        if row.verdict == "replace":
            remove_pool_file(dtxsid, row.name)
            replaced.append(row.name)
        shutil.move(str(row.path), str(files_dir / row.name))
        brought_in.append(row.name)

    if brought_in:
        # The next check reads the study's files as they are now.
        from pipeline.pool_globals import get_pool_fingerprints
        get_pool_fingerprints().pop(dtxsid, None)
        if progressed:
            invalidate_pool_artifacts(dtxsid)

    logger.info("%s: %d files brought in, %d replaced", dtxsid, len(brought_in), len(replaced))
    out.update(applied=True, brought_in=brought_in, replaced=replaced)
    return out


def _clears_words(would: dict) -> dict:
    """What bringing a file in clears, for the person asked to agree to it:
    `would` (pipeline.pool_state.would_invalidate) with the sentence that says
    it (`say`) and whether a combined dataset is among it (`combined`)."""
    deleted, stale = would["deleted"], would["marked_stale"]
    combined = "integrated.json" in deleted
    if combined:
        say = ("This study's files are already combined into one dataset. Bringing a "
               "file in clears the combined data and everything computed from it: "
               "the files must be checked, combined and processed again. Approved "
               "sections keep their text.")
    else:
        settled = (" and the conflicts settled between the files"
                   if "precedence.json" in deleted else "")
        say = ("This study's files were already checked. Bringing a file in clears "
               f"the result of that check{settled}: the files must be checked again.")
        if stale:
            say += (" Written sections are marked out of date and keep their text "
                    f"({len(stale)}).")
    return {"say": say, "combined": combined, "deleted": list(deleted),
            "marked_stale": list(stale)}


# ---------------------------------------------------------------------------
# start the files over
# ---------------------------------------------------------------------------

#: What a reset deletes beside the files: the dataset and everything derived
#: from the files.  `_fingerprints.json` and `classifications.json` matter most
#: — both are keyed by file name, so leaving them would hand a later file of
#: the same name what was recorded about a file that is gone.
RESET_ARTIFACTS = (
    "integrated.json", "integrated.bm2", "metadata_approved.json",
    "validation_report.json", "precedence.json", "animal_report.json",
    "integration_basis.json", "_fingerprints.json", "classifications.json",
    "classification_guesses.json",
    "_category_lookup.json", "genomics.sidecar.json", "session.duckdb",
    ".session_db.fingerprint", ".prepare_content.fingerprint",
    ".prepare_content.outputs.json",
)

#: Directories a reset deletes.  `_removed/` is NOT among them: a file removed
#: earlier is kept there, and it is the only copy left of it.
RESET_DIRECTORIES = ("_originals", "session_parquet", "preview")


def would_reset(dtxsid: str, store: PoolStore) -> dict:
    """What starting the files over would take, and what it would keep.

    The dry run a person is shown before the act, read from the same lists
    the act itself walks, so the two cannot promise different things.

    The distinction that matters: the study's DATA FILES ARE DELETED, not
    kept. Removing one file moves it to `_removed/`; this does not, because
    it is the whole pool. Files removed earlier stay where they are — they
    are the only copy left of themselves — and so does everything a person
    stated. A person who has no other copy of the data cannot get it back,
    so the act is the strongest kind the interface has.
    """
    from workflow.section_catalog import singleton_section_files

    session_dir = store.session_dir(dtxsid)
    if not session_dir.exists():
        raise StepError(f"No session found for {dtxsid}", status_code=404)

    files_dir = session_dir / "files"
    data_files = sorted(p.name for p in files_dir.iterdir()
                        if p.is_file()) if files_dir.is_dir() else []
    size = sum(p.stat().st_size for p in files_dir.rglob("*")
               if p.is_file()) if files_dir.is_dir() else 0

    derived = [a for a in RESET_ARTIFACTS if (session_dir / a).exists()]
    derived += [f.name for f in sorted(session_dir.glob("_cache_*.json"))]
    derived += [f"{sub}/" for sub in RESET_DIRECTORIES if (session_dir / sub).is_dir()]

    sections = []
    for pattern in ("bm2_*.json", "genomics_*.json"):
        sections += [f.stem for f in sorted(session_dir.glob(pattern))]
    sections += [s[:-5] for s in singleton_section_files()
                 if s != "background.json" and (session_dir / s).exists()]

    removed_dir = session_dir / "_removed"
    kept_removed = len([p for p in removed_dir.rglob("*") if p.is_file()]) \
        if removed_dir.is_dir() else 0

    return {
        "data_files": data_files,
        "size": size,
        "derived": derived,
        "sections": sorted(sections),
        "kept_removed": kept_removed,
        "data_files_are_deleted": True,
    }


@step_provenance
def reset_files_step(dtxsid: str, store: PoolStore) -> dict:
    """Take every data file out of the study and delete what was made from them.

    Kept: what people stated (the identity, the design, the pins), the
    Background, the section history, and the files removed earlier
    (`_removed/`). Every section derived from the data is archived with a
    `discard` event before it goes, so it can be restored (C2).

    Returns `{ok, deleted}`; `deleted` names what went, for the record and for
    the dry run that shows it beforehand.
    """
    session_dir = store.session_dir(dtxsid)
    if not session_dir.exists():
        raise StepError(f"No session found for {dtxsid}", status_code=404)

    deleted: list[str] = []

    files_dir = session_dir / "files"
    if files_dir.exists():
        shutil.rmtree(files_dir)
        deleted.append("files/")

    for artifact in RESET_ARTIFACTS:
        p = session_dir / artifact
        if p.exists():
            p.unlink()
            deleted.append(artifact)
        previous_of(p).unlink(missing_ok=True)        # its kept version goes with it
    for cache_file in sorted(session_dir.glob("_cache_*.json")):
        cache_file.unlink()
        deleted.append(cache_file.name)
    for sub in RESET_DIRECTORIES:
        p = session_dir / sub
        if p.is_dir():
            shutil.rmtree(p)
            deleted.append(f"{sub}/")

    # The sections the data produced.  Background is left alone on purpose: it
    # is written from the chemical's identity, which a reset keeps.
    from workflow.section_catalog import singleton_section_files
    from workflow.section_writes import discard as discard_section

    def drop(stem: str) -> None:
        discard_section(dtxsid, stem, store, act="pool_reset", actor="person",
                        reason="pool reset")
        deleted.append(f"{stem}.json")

    for pattern in ("bm2_*.json", "genomics_*.json"):
        for f in sorted(session_dir.glob(pattern)):
            drop(f.stem)
    for section_file in singleton_section_files():
        if section_file != "background.json" and (session_dir / section_file).exists():
            drop(section_file[:-5])

    _forget_pool(dtxsid, files_dir)
    logger.info("Files of %s started over: %d items deleted", dtxsid, len(deleted))
    return {"ok": True, "deleted": deleted}


def _forget_pool(dtxsid: str, files_dir: Path) -> None:
    """Drop what the running server holds of this study's old files.

    Only the registries the core owns (`pipeline.pool_globals`). The gene-level
    CSV registry belongs to the HTTP layer, which clears its own.
    """
    from pipeline.pool_globals import (
        _bm2_uploads, get_data_uploads, get_integrated_pool, get_pool_fingerprints,
    )
    prefix = str(files_dir)
    for uploads in (_bm2_uploads, get_data_uploads()):
        stale = [fid for fid, info in uploads.items()
                 if info.get("temp_path", "").startswith(prefix)
                 or not os.path.exists(info.get("temp_path", ""))]
        for fid in stale:
            del uploads[fid]
    get_pool_fingerprints().pop(dtxsid, None)
    get_integrated_pool().pop(dtxsid, None)


# ---------------------------------------------------------------------------
# a language model's guess of what each file is
# ---------------------------------------------------------------------------

@step_provenance
def guess_classifications_step(dtxsid: str, store: PoolStore) -> dict:
    """Ask a language model what each data file is, and keep its answers beside
    the file check's own reading (`pipeline.classification_guess`).

    A guess changes nothing about the study: no fingerprint, no check, no
    dataset. It is offered to the person who says what each file is, who
    confirms it or corrects it (`confirm_metadata_step`).

    Returns `{ok, asked, guessed, no_guess, model}`. Raises StepError(400) when
    the files have not been checked, and StepError(502) when the model could
    not be asked — nothing already kept is lost.
    """
    from pipeline import classification_guess

    fps = store.ensure_fingerprints(dtxsid)
    if not fps:
        raise StepError("No fingerprints found -- run validation first", status_code=400)
    try:
        out = classification_guess.guess(dtxsid, store.session_dir(dtxsid), fps)
    except classification_guess.GuessUnavailable as exc:
        raise StepError(f"Classification guess failed: {exc}", status_code=502) from exc
    return {"ok": True, **out}


# ---------------------------------------------------------------------------
# confirm-metadata
# ---------------------------------------------------------------------------

@step_provenance
def confirm_metadata_step(dtxsid: str, confirmed: dict, store: PoolStore) -> dict:
    """Keep what a person says each file is, and write the txt/csv headers.

    `confirmed` maps a file NAME -> {platform, data_type}; a file_id is still
    accepted, for the older routes. Returns {ok, updated} where `updated`
    counts files whose headers were rewritten.

    The statement is kept with the study (`pipeline.classifications`), so the
    next file check honors it instead of putting the detected value back. A
    correction made after integration takes effect at the next integration.
    """
    from pipeline import classifications

    session_dir = store.session_dir(dtxsid)
    files_dir = session_dir / "files"

    # The pool is LOADED, not read from memory.  This step rewrites
    # `_fingerprints.json` from what it holds, so running it against an empty
    # in-memory pool — any time the server has restarted since the check —
    # wrote an empty cache over what the check had found, and the study read
    # as though nothing in it had ever been recognized.
    fps = store.ensure_fingerprints(dtxsid)
    if not fps:
        raise StepError("No fingerprints found -- run validation first", status_code=400)
    by_name = {fp_get(fp, "filename", ""): fp for fp in fps.values()}
    updated = 0

    for key, corrections in (confirmed or {}).items():
        # a file is named by its name; an older caller names it by its id
        fp = by_name.get(key) or fps.get(key)
        if not fp:
            continue

        new_platform = corrections.get("platform")
        new_data_type = corrections.get("data_type")
        if new_platform and hasattr(fp, "platform"):
            fp.platform = new_platform
        elif new_platform and isinstance(fp, dict):
            fp["platform"] = new_platform
        if new_data_type and hasattr(fp, "data_type"):
            fp.data_type = new_data_type
        elif new_data_type and isinstance(fp, dict):
            fp["data_type"] = new_data_type

        fname = fp.filename if hasattr(fp, "filename") else fp.get("filename", "")
        ftype = fp.file_type if hasattr(fp, "file_type") else fp.get("file_type", "")

        # Keep the statement, so the next check does not revert it.  A value
        # the kind of file cannot hold is refused, naming why.
        said_type = new_data_type or (fp.data_type if hasattr(fp, "data_type") else fp.get("data_type"))
        if said_type == "gene_expression":
            # Gene expression has no assay of its own, by rule — not by taking
            # whatever the file's name happened to suggest.
            said_platform = new_platform
        else:
            said_platform = new_platform or (
                fp.platform if hasattr(fp, "platform") else fp.get("platform"))
        # A value the kind of file cannot hold is refused before anything is
        # written, naming why.
        if said_type in classifications.DATA_TYPES:
            why = classifications.problem(said_platform, said_type,
                                          classifications.kind_of(ftype))
            if why:
                raise StepError(why, status_code=400)

        # The headers are rewritten FIRST, then the statement is kept.  The
        # statement records the file as it was when it was made, and this act
        # changes the file: keeping it first would leave every correction
        # looking stale the moment it was made.
        if ftype in ("txt", "csv"):
            file_path = files_dir / fname
            if file_path.exists():
                _write_metadata_headers(
                    file_path,
                    platform=new_platform or (fp.platform if hasattr(fp, "platform") else fp.get("platform")),
                    data_type=new_data_type or (fp.data_type if hasattr(fp, "data_type") else fp.get("data_type")),
                )
                updated += 1

        if said_type in classifications.DATA_TYPES:
            try:
                classifications.state(session_dir, fname, said_platform, said_type,
                                      classifications.kind_of(ftype))
            except ValueError as exc:
                raise StepError(str(exc), status_code=400) from exc

    # Re-persist fingerprints with corrections — same format as _persist_fingerprints
    cache: dict[str, dict] = {}
    for fp_obj in fps.values():
        fname = fp_obj.filename if hasattr(fp_obj, "filename") else fp_obj.get("filename", "")
        cache[fname] = asdict(fp_obj) if hasattr(fp_obj, "filename") else fp_obj
    store.write_json(dtxsid, "_fingerprints.json", cache)

    logger.info("Confirmed metadata for %d files in %s", updated, dtxsid)
    return {"ok": True, "updated": updated}


def _write_metadata_headers(file_path, platform: str, data_type: str) -> None:
    """
    Prepend # Provider / # Platform / # Data Type headers to a txt/csv file.

    If the file already has metadata headers (lines starting with #),
    replaces them.  Otherwise prepends before the first data line.

    These headers are parsed by ExperimentDescriptionParser in Java
    so that ExperimentDescription fields are set during import.
    """
    path = Path(file_path)
    content = path.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines(keepends=True)

    headers = []
    headers.append("# Provider: Apical\n")
    if platform:
        headers.append(f"# Platform: {platform}\n")
    if data_type:
        headers.append(f"# Data Type: {data_type}\n")

    # Strip any existing metadata header lines (start with #)
    data_start = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            data_start = i
            break

    path.write_text("".join(headers + lines[data_start:]), encoding="utf-8")
