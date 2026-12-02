"""
Pool-state mutation: progression checks, file replacement, and artifact
invalidation.

These functions encode "what changes when a user uploads, replaces, or
re-integrates files after the pool has already progressed past the
UPLOADED phase."  They sit between the upload routes (which ask "should
I invalidate?") and the cache/disk layer (which the invalidator clears).

Three functions live here:

  - pool_has_progressed(dtxsid)        — true if the session has any
    server-authoritative downstream artifact (validation_report.json
    or integrated.json on disk).  Used by upload paths to decide
    whether a new file requires cascading invalidation.
  - remove_old_file_entries(dtxsid, filename) — when a re-upload uses
    the same filename, drop the stale fingerprint + upload-dict entry
    by filename (file_ids change each upload, so filename is the
    stable key).  Persists fingerprints back to disk.
  - invalidate_pool_artifacts(dtxsid)  — clear all downstream artifacts
    that depend on pool composition.  Surgical about what it keeps:
    BMDS caches survive (content-hash keyed, so unchanged endpoints
    still hit cache after re-integration) and approved-section
    narratives are marked stale rather than deleted (preserves user
    edits while flagging that the data may have shifted underneath).

All state lives in pool_globals (_pool_fingerprints, _data_uploads,
_integrated_pool, _session_dir, _get_bm2_uploads).  remove_old_file_entries
also calls _save_fingerprints_to_disk from pool_fingerprints to keep the
on-disk cache consistent.

pool_orchestrator.py re-exports the three names so the original API
(used by background_server, session_routes, upload_routes) keeps working.
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

import json
import os
import logging
from pathlib import Path

from pipeline.pool_globals import (
    _session_dir,
    _pool_fingerprints,
    _data_uploads,
    _integrated_pool,
    _get_bm2_uploads,
)
from pipeline.pool_fingerprints import _save_fingerprints_to_disk
from pipeline.session_store import _VERSION_EVENT_KEY


logger = logging.getLogger(__name__)


def _demote_section_facts(section_data: dict) -> None:
    """Currency-forced down-ratchet of a section's on-disk facts, in place.

    Drops the top maturity rung (FINAL) via workflow.currency.demote_for_currency
    and re-serializes — the involuntary reversal the fact ratchet permits with
    DemoteReason.CURRENCY_FORCED. PROTECTED (auto-set by FINAL) stays, so the
    content stops claiming finality but remains guarded. A no-op when the section
    holds no maturity fact, so older sections are byte-unaffected. Kept fail-soft
    by the caller's try/except (a demote failure must not abort invalidation)."""
    from workflow.currency import demote_for_currency
    from workflow.ownership import section_facts, store_content_facts

    store_content_facts(section_data, demote_for_currency(section_facts(section_data)))


# ---------------------------------------------------------------------------
# Pool progression check
# ---------------------------------------------------------------------------

def pool_has_progressed(dtxsid: str) -> bool:
    """Check whether the pool has progressed past UPLOADED.

    Uses the existence of validation_report.json or integrated.json on disk
    as a server-authoritative signal — no client trust required.  If either
    file exists, the pool has been validated or integrated and any new upload
    requires invalidation.

    Args:
        dtxsid: The DTXSID identifying the session.

    Returns:
        True if the pool has downstream artifacts that need invalidation.
    """
    d = _session_dir(dtxsid)
    return (d / "validation_report.json").exists() or (d / "integrated.json").exists()


# ---------------------------------------------------------------------------
# File-replacement cleanup
# ---------------------------------------------------------------------------

def remove_old_file_entries(dtxsid: str, filename: str) -> str | None:
    """Remove fingerprint and upload dict entry for a file being replaced.

    When the user uploads a file with the same name as an existing one,
    the old file's metadata is stale.  This function finds the old entry
    by filename (not file_id — IDs change across uploads) and removes:
      - The fingerprint from _pool_fingerprints[dtxsid]
      - The entry from _bm2_uploads or _data_uploads

    Args:
        dtxsid:   The DTXSID identifying the session.
        filename: The filename being replaced (e.g., "Body Weight.bm2").

    Returns:
        The old file_id if found and removed, None otherwise.
    """
    fps = _pool_fingerprints.get(dtxsid, {})
    old_file_id = None

    # Find the fingerprint entry that matches this filename
    for fid, fp in list(fps.items()):
        if fp.filename == filename:
            old_file_id = fid
            del fps[fid]
            logger.info("Removed old fingerprint for %s (file_id=%s)", filename, fid)
            break

    if not old_file_id:
        return None

    # Remove from the appropriate upload dict
    bm2_uploads = _get_bm2_uploads()
    if old_file_id in bm2_uploads:
        del bm2_uploads[old_file_id]
        logger.info("Removed old bm2_upload entry for %s", filename)
    elif old_file_id in _data_uploads:
        del _data_uploads[old_file_id]
        logger.info("Removed old data_upload entry for %s", filename)

    # Persist updated fingerprints to disk so session restore stays consistent
    _save_fingerprints_to_disk(dtxsid)

    return old_file_id


# ---------------------------------------------------------------------------
# Cascading invalidation
# ---------------------------------------------------------------------------

#: What a change to the pool's composition deletes, by name, in the order the
#: summary lists it.  animal_report.json is included because it was generated
#: from the integrated data that is now stale — the user must re-approve after
#: re-integrating.  One list, read by ``would_invalidate`` (what is said before
#: the act) and so by ``invalidate_pool_artifacts`` (the act).
_INVALIDATED_FILES = ("validation_report.json", "precedence.json",
                      "integrated.json", "_category_lookup.json",
                      "genomics.sidecar.json", "animal_report.json",
                      "integration_basis.json")

#: Deleted after the processing caches: the query substrate (ADR-0016) —
#: derived from the now-deleted integrated.json + caches, so it is stale;
#: rebuilt on next process — then its skip-guard fingerprint (derived from the
#: now-deleted inputs: dropped so it can't survive to falsely skip the next
#: rebuild), then the content skip-guard (ADR-0021 Phase C): its fingerprint +
#: cached outputs are derived from the now-deleted caches, so both go or a
#: stale fingerprint could falsely skip content preparation next process.
#: A name ending in "/" is a folder.
_INVALIDATED_DERIVED = ("session.duckdb", "session_parquet/", ".session_db.fingerprint",
                        ".prepare_content.fingerprint", ".prepare_content.outputs.json")


def _invalidated_paths(d: Path) -> list[tuple[str, Path]]:
    """(name as the summary lists it, path) of everything in session folder
    ``d`` that invalidation deletes, in the order it deletes it.

    Processing caches go, except BMDS: those survive because their hash is
    computed from actual data content (doses, means, stdevs), not from pool
    identity.  After re-integration, endpoints whose data didn't change will
    produce the same hash and hit the existing cache.
    """
    found = [(name, d / name) for name in _INVALIDATED_FILES if (d / name).exists()]
    if d.is_dir():
        found += [(c.name, c) for c in d.glob("_cache_*.json")
                  if not c.name.startswith("_cache_bmds_")]
    found += [(name, d / name.rstrip("/")) for name in _INVALIDATED_DERIVED
              if (d / name.rstrip("/")).exists()]
    return found


def _sections_to_stale(d: Path, applies) -> list[tuple[str, Path, dict]]:
    """(stem, file, content) of every section in ``d`` that ``applies`` selects
    and that is not stale already: the ones a staling would mark.  Reads only."""
    from pipeline.session_store import iter_section_files

    found = []
    # Iterate EVERY report-section file — the four singletons (background/methods/
    # bmd_summary/summary) as well as the bm2_*/genomics_* instances. The old
    # bm2_*/genomics_*-only glob silently skipped the singleton LLM sections, so a
    # reprocess never demoted summary/background/methods/bmd_summary even though
    # they are LLM-origin and must be re-blessed (F4).
    for section_stem, section_file in iter_section_files(d):
        try:
            section_data = json.loads(section_file.read_text(encoding="utf-8"))
            if not applies(section_stem, section_data):
                continue  # programmatic (or nothing to act on) — refresh, don't stale
            if not section_data.get("stale"):
                found.append((section_stem, section_file, section_data))
        except Exception as e:
            logger.warning("Failed to read %s for staling: %s", section_file.name, e)
    return found


def would_invalidate(dtxsid: str) -> dict:
    """What ``invalidate_pool_artifacts`` would delete and mark stale, as it
    would report it: ``{"deleted": [names], "marked_stale": [section files]}``.

    The dry run a person is shown before an act that changes the pool's
    composition (bringing a file in).  It walks the lists the act itself
    walks, so what is announced and what is cleared cannot disagree.  Reads
    only: nothing is deleted, no session folder is created.
    """
    from pipeline.session_store import session_path
    from workflow.reprocess import should_stale_on_reprocess

    d = session_path(dtxsid)
    return {
        "deleted": [name for name, _ in _invalidated_paths(d)],
        "marked_stale": [f.name for _, f, _ in
                         _sections_to_stale(d, should_stale_on_reprocess)],
    }


def invalidate_pool_artifacts(dtxsid: str) -> dict:
    """Clear all downstream artifacts that depend on the file pool composition.

    Called when a file is added or replaced after the pool has already been
    validated, integrated, or approved.  Preserves:
      - Fingerprints for unchanged files (still valid)
      - BMDS caches (_cache_bmds_*.json) — content-hash keyed, so unchanged
        endpoints still hit cache after re-integration
      - Approved section narrative text — marked stale but not deleted, so
        user edits are preserved

    What it deletes and marks is what ``would_invalidate`` lists: both walk
    ``_invalidated_paths`` and ``_sections_to_stale``.

    Args:
        dtxsid: The DTXSID identifying the session.

    Returns:
        A summary dict of what was cleared/marked, suitable for logging
        or including in the API response.
    """
    import shutil

    d = _session_dir(dtxsid)
    summary = {"deleted": [], "marked_stale": []}

    # --- Delete validation, integration, and approval artifacts, the
    # processing caches (except BMDS) and the query substrate from disk ---
    for name, p in _invalidated_paths(d):
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink()
        summary["deleted"].append(name)
        logger.info("Deleted %s for %s", name, dtxsid)

    # --- Clear in-memory integrated pool ---
    if dtxsid in _integrated_pool:
        del _integrated_pool[dtxsid]
        logger.info("Cleared in-memory integrated pool for %s", dtxsid)

    # --- Mark sections stale by CONTENT ORIGIN (Phase 3a) ---
    # The old behavior staled EVERY bm2_*/genomics_* section uniformly. That is
    # too blunt: workflow.reprocess routes by how the content was authored —
    #   * programmatic (bm2_*): a deterministic data projection whose numbers just
    #     refresh on the next render (Phase 2 templates) — NOT staled, so the user
    #     is not forced to re-approve numbers that recompute themselves;
    #   * LLM (genomics_*): model-authored narrative that must be rewritten-with-
    #     reason and re-blessed — still staled, and stamped with a `regenerated`
    #     intent so the next genomics pass rewrites visibly + attributed and the
    #     publish gate can block until a human re-accepts.
    # should_stale_on_reprocess is the single predicate (fail-safe: unknown -> LLM
    # -> staled). See docs/plans/phase3-reprocess-currency.md.
    from workflow.reprocess import should_stale_on_reprocess

    summary["marked_stale"] = stale_sections(dtxsid, should_stale_on_reprocess, "data_changed")
    return summary


def stale_sections(dtxsid: str, applies, reason: str) -> list[str]:
    """Mark stale every section ``applies(stem, section)`` selects, with
    ``reason`` (``data_changed``; ``knowledge_base_changed``, pipeline.kb_currency):
    the text kept, its maturity withdrawn, a version event minted.  Returns the
    files marked."""
    from pipeline.session_store import save_section

    marked: list[str] = []
    for section_stem, section_file, section_data in _sections_to_stale(
            _session_dir(dtxsid), applies):
        try:
            section_data["stale"] = True
            # Record WHY it went stale so the LLM rewrite is attributed and
            # the publish gate can require a human re-accept (fail-soft:
            # absent on programmatic/older sections).
            section_data["regenerated"] = {"reason": reason}
            # Involuntary down-ratchet (ADR-0015): the SYSTEM withdraws the
            # FINAL maturity claim (currency-forced) while leaving PROTECTED
            # standing, so the section stops asserting "editorially done"
            # but stays guarded until a human re-accepts. No-op on a section
            # holding no maturity fact (older/never-finalized).
            _demote_section_facts(section_data)
            # Phase 4: a reprocess that changes what the report says must
            # leave an AUDITABLE mark on the timeline before re-acceptance.
            # Route the write through save_section (not a bare write_text)
            # so the prior blessed version is archived and a cause-tagged
            # version is minted, born "needs-re-bless" (publish-blocked
            # until a human re-accepts — see accept_section_step). The
            # marker is transient: save_section pops it, so it never
            # persists in the section JSON.
            section_data[_VERSION_EVENT_KEY] = invalidation_event(
                section_stem, section_data, reason)
            save_section(dtxsid, section_stem, section_data)
            marked.append(section_file.name)
            logger.info("Marked %s as stale for %s (%s)", section_file.name, dtxsid, reason)
        except Exception as e:
            logger.warning("Failed to mark %s as stale: %s", section_file.name, e)
    return marked


def invalidation_event(section_key: str, section: dict, reason: str = "data_changed") -> dict:
    """The version event of a section staled by a change to the pool (format 2,
    C2 spec §5): a state change by the system, not a content write; the text
    is archived and kept as it was, and the reason is the currency reason."""
    from workflow.ownership import content_hash
    from workflow.section_writes import EVENT_FORMAT, author_of
    return {
        "v": EVENT_FORMAT, "section": section_key, "cause": "reprocess",
        "status": "needs-re-bless", "act": "invalidate", "actor": "system", "user": None,
        "author": author_of(section), "changed": False,
        "content_hash": content_hash(section), "applied": True, "reason": reason,
    }


# ---------------------------------------------------------------------------
# Per-file removal
# ---------------------------------------------------------------------------

class PoolFileError(ValueError):
    """A per-file removal request that cannot be honored (bad name, missing
    file, or a companion file that must be removed via its data file)."""


_SIDECAR_SUFFIX = ".sidecar.json"
_UNITS_SUFFIX = ".units.json"


def _companion_stem(name: str) -> str:
    """The name a file shares with its companions.

    A units file is ``<stem>.units.json``, so plain ``splitext`` would leave
    ``<stem>.units`` and miss it — which is how a removed table used to leave
    its units file behind, for the next check to find with no table.
    """
    for suffix in (_UNITS_SUFFIX, _SIDECAR_SUFFIX):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return os.path.splitext(name)[0]


def _would_move(dtxsid: str, name: str) -> tuple[Path, list[Path]]:
    """The file itself and everything that rides on it: its sidecar, its
    units, and the long-format original conversion parked in `_originals/`.

    Raises PoolFileError when there is no such file in the pool.
    """
    d = _session_dir(dtxsid)
    files_dir = d / "files"
    target = files_dir / name
    if not target.is_file():
        raise PoolFileError(f"No file {name!r} in the pool for {dtxsid}")

    stem = _companion_stem(name)
    companions = [files_dir / f"{stem}{_SIDECAR_SUFFIX}",
                  files_dir / f"{stem}{_UNITS_SUFFIX}"]
    originals = d / "_originals"
    if originals.is_dir():
        companions += [p for p in originals.iterdir()
                       if p.is_file() and _companion_stem(p.name) == stem]
    return target, [p for p in companions if p.is_file()]


def would_remove(dtxsid: str, filename: str) -> dict:
    """What removing this file would take with it, and what it would cost.

    The dry run a person is shown before the act. It calls the same listing
    the act itself uses, so the two can never disagree — a dry run that
    promises something other than what happens is worse than none.

    Raises PoolFileError for a name that is not a plain file in `files/`, or
    for a sidecar (it belongs to its data file).
    """
    name = _checked_name(filename)
    target, companions = _would_move(dtxsid, name)
    return {
        "file": name,
        "companions": [{"name": p.name,
                        "say": _COMPANION_SAY.get(_companion_role(p.name, name),
                                                  "written beside it")}
                       for p in companions],
        "size": sum(p.stat().st_size for p in [target, *companions] if p.is_file()),
        "invalidates": pool_has_progressed(dtxsid),
        "kept": True,
    }


#: What a file riding on another is, as a person reads it.
_COMPANION_SAY = {
    "sidecar": "what the check recorded about it",
    "units": "the units of its measurements",
    "original": "the long-format file it was converted from",
}


def _companion_role(name: str, of: str) -> str:
    if name.endswith(_SIDECAR_SUFFIX):
        return "sidecar"
    if name.endswith(_UNITS_SUFFIX):
        return "units"
    return "original"


def _checked_name(filename: str) -> str:
    """The bare file name, refused when it is not one a pool file can have."""
    name = os.path.basename(filename or "")
    if not name or name != filename or name.startswith("."):
        raise PoolFileError(f"Not a pool file name: {filename!r}")
    if name.endswith(_SIDECAR_SUFFIX):
        raise PoolFileError(
            f"{name} is companion metadata for a data file; remove the data file instead")
    return name


def remove_pool_file(dtxsid: str, filename: str) -> dict:
    """Remove ONE file from a session's pool, with everything that rides on it.

    Removes the file plus its companions — the `.sidecar.json` written next to a
    pivoted data file, the `.units.json` that carries its measurements' units,
    and the long-format original that conversion parked in `_originals/` —
    drops its fingerprint (in memory AND the filename-keyed
    `_fingerprints.json` cache that session restore reuses) and what a person
    said it is (`classifications.json`), and invalidates downstream artifacts
    when the pool had already progressed (the pool's composition changed, so
    validation/integration must be redone).

    Reversible: files are MOVED to `_removed/<timestamp>/` rather than deleted.

    Raises PoolFileError for a name that is not a plain file in `files/`, or for
    a sidecar (it belongs to its data file — remove that instead).
    """
    import shutil
    from datetime import datetime, timezone

    name = os.path.basename(filename or "")
    if not name or name != filename or name.startswith("."):
        raise PoolFileError(f"Not a pool file name: {filename!r}")
    if name.endswith(_SIDECAR_SUFFIX):
        raise PoolFileError(
            f"{name} is companion metadata for a data file; remove the data file instead")

    d = _session_dir(dtxsid)
    files_dir = d / "files"
    target, companions = _would_move(dtxsid, name)
    progressed = pool_has_progressed(dtxsid)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    trash = d / "_removed" / stamp
    trash.mkdir(parents=True, exist_ok=True)
    moved = []
    for p in [target, *companions]:
        if p.is_file():
            shutil.move(str(p), str(trash / p.name))
            moved.append(p.name)

    # In-memory fingerprints + upload registries (persists the cache when the
    # pool is loaded in memory) …
    remove_old_file_entries(dtxsid, name)
    # … and the on-disk filename-keyed cache directly, so a COLD process (empty
    # in-memory pool) can't later restore the removed file's stale fingerprint.
    cache_path = d / "_fingerprints.json"
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            cache = None
        if isinstance(cache, dict) and any(k in cache for k in moved):
            for k in moved:
                cache.pop(k, None)
            cache_path.write_text(json.dumps(cache, indent=2, default=str), encoding="utf-8")

    # What a person said this file is goes with it: a different file brought in
    # later under the same name must not inherit a stranger's statement.
    from pipeline.classifications import clear as clear_statement
    from pipeline.classification_guess import clear as clear_guess
    for gone in moved:
        clear_statement(d, gone)
        clear_guess(d, gone)      # a guess about a file that is gone is about nothing

    invalidated = invalidate_pool_artifacts(dtxsid) if progressed else None
    logger.info("Removed %s from pool %s → %s (invalidated=%s)",
                name, dtxsid, trash.name, bool(invalidated))
    return {"removed": moved, "moved_to": f"_removed/{stamp}",
            "pool_invalidated": bool(invalidated), "invalidated": invalidated}
