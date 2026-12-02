"""
workflow.store — the injectable state seam for the workflow engine (ADR-0014 Q2).

A `PoolStore` abstracts *where pool state lives* away from *what the step does*.
Step functions in `workflow/steps.py` take a store and become pure logic over an
interface: they never reach `pipeline.pool_globals` module dicts, never touch the
filesystem directly, and never know whether they're driven by the web UI, a TUI,
or a test.

Decision (ADR-0014 Q2, 2026-08-16): use an injectable store rather than
disk-reading-with-accessors. Disk remains the actual source of truth — the
in-memory `pool_globals` dicts are a per-process cache, exactly as
`integrated_io._load_integrated` already treats them. The store just makes that
seam explicit and swappable.

`DiskPoolStore` is the production implementation: a thin adapter over the existing
`pipeline` functions and `pool_globals` accessors, so it is behavior-identical to
the pre-unwrap handlers. Tests may inject a fake implementing `PoolStore` to run
steps with no disk or Java.

Scope: the store abstracts STATE (fingerprints, the integrated cache, session-
scoped file reads/writes, section persistence). It deliberately does NOT wrap the
pure compute functions `validate_pool` / `integrate_pool` / `build_animal_report`
— those are stateless transforms the steps call directly (and tests already mock
via conftest's `mock_bmdx_pipe`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class PoolStore(Protocol):
    """The state surface a workflow step needs. Implementations back this with
    disk + process cache (production) or in-memory fakes (tests)."""

    # --- session location ------------------------------------------------
    def session_dir(self, dtxsid: str) -> Path:
        """Return (creating if needed) the session directory for a DTXSID."""
        ...

    # --- fingerprints ----------------------------------------------------
    def ensure_fingerprints(self, dtxsid: str, force: bool = False) -> dict:
        """Populate (or force a fresh re-scan of) the session's fingerprints
        and return {file_id: FileFingerprint}."""

    def get_fingerprints(self, dtxsid: str) -> dict:
        """Return the cached fingerprints for a session ({} if none)."""

    def set_fingerprints(self, dtxsid: str, fps: dict) -> None:
        """Replace the cached fingerprints for a session."""

    # --- integrated project ---------------------------------------------
    def get_integrated(self, dtxsid: str) -> dict | None:
        """Return the integrated BMDProject (schema-validated, cache-or-disk),
        or None if the session has never been integrated."""

    def set_integrated(self, dtxsid: str, data: dict) -> None:
        """Cache an integrated BMDProject for the session in the process cache."""

    # --- artifact presence (cheap — no large reads) ---------------------
    def has_files(self, dtxsid: str) -> bool:
        """Whether the session's files/ directory exists and is non-empty."""

    def artifact_exists(self, dtxsid: str, name: str) -> bool:
        """Whether sessions/{dtxsid}/{name} exists (without reading it — the
        integrated project can be 60MB+, so phase derivation must not load it)."""

    def has_stale_sections(self, dtxsid: str) -> bool:
        """Whether any approved section JSON is flagged stale (pool mutated after
        approval — set by invalidate_pool_artifacts, cleared on re-approval)."""

    # --- session-scoped JSON documents ----------------------------------
    def read_json(self, dtxsid: str, name: str) -> dict | list | None:
        """Read sessions/{dtxsid}/{name} as JSON, or None if absent/unreadable."""

    def write_json(self, dtxsid: str, name: str, data) -> None:
        """Write `data` as pretty JSON to sessions/{dtxsid}/{name}."""

    # --- sections --------------------------------------------------------
    def save_section(self, dtxsid: str, key: str, data: dict, archive: bool = True) -> None:
        """Persist a report section (versioned, archived-before-overwrite).
        `data` is mutated in place with its `version` (see session_store)."""

    # --- section history (C2: workflow.section_writes) ------------------
    def archive_section(self, dtxsid: str, key: str) -> str | None:
        """Copy the section's current file into its history; the archive's
        name, or None when there is no current file."""

    def delete_section(self, dtxsid: str, key: str) -> None:
        """Delete the section's current file (history is kept). Called only
        after archive_section (discard, pool reset)."""

    def read_version_history(self, dtxsid: str, key: str) -> list:
        """The section's version events (history/<key>/index.jsonl), oldest
        first; [] when there are none."""

    def record_version_event(self, dtxsid: str, key: str, version: int, event: dict) -> None:
        """Append one version event without writing the section."""

    def list_archived(self, dtxsid: str, key: str) -> list:
        """Every archived version as (archive name, content), by version."""

    def read_archived(self, dtxsid: str, key: str, version: int) -> dict | None:
        """The archived content of one version, or None."""

    def read_section_states(self, dtxsid: str) -> dict[str, bool]:
        """Map every report-section file present on disk to its `approved` flag.

        Keys are the on-disk section stems (`background`, `methods`,
        `bmd_summary`, `summary`, `bm2_<slug>`, `genomics_<organ>_<sex>`); values
        are the `approved` boolean read from each file. Non-section JSON (meta,
        identity, validation_report, caches, fingerprints, animal_report) is
        excluded. This is the cheap, DERIVED read `derive_section_readiness`
        consumes — it never loads the integrated project."""

    def read_section_dicts(self, dtxsid: str) -> dict[str, dict]:
        """Like read_section_states but returns each section's FULL dict.

        The publish gate (workflow.reprocess.can_publish_report) needs more than
        the `approved` flag — it reads `stale` to know which LLM sections were
        knocked down by a reprocess and not yet re-blessed. Same key set as
        read_section_states; small section JSONs only (never the integrated
        project)."""


class DiskPoolStore:
    """Production `PoolStore`: disk is canonical, `pool_globals` is the cache.

    A thin adapter — every method delegates to the same `pipeline` function the
    pre-unwrap handler called, so wrapping a handler in this store is
    behavior-preserving by construction.
    """

    def session_dir(self, dtxsid: str) -> Path:
        from pipeline.pool_globals import _session_dir
        return _session_dir(dtxsid)

    def session_exists(self, dtxsid: str) -> bool:
        """Whether the session's folder exists, without creating it
        (``session_dir`` creates what it is asked for): what the publish gate
        asks of a study a report lists (workflow.publish_gate)."""
        from pipeline.session_store import session_path
        try:
            return session_path(dtxsid).is_dir()
        except ValueError:
            return False

    def ensure_fingerprints(self, dtxsid: str, force: bool = False) -> dict:
        from pipeline.pool_fingerprints import ensure_fingerprints
        return ensure_fingerprints(dtxsid, force=force)

    def get_fingerprints(self, dtxsid: str) -> dict:
        from pipeline.pool_globals import get_pool_fingerprints
        return get_pool_fingerprints().get(dtxsid, {})

    def set_fingerprints(self, dtxsid: str, fps: dict) -> None:
        from pipeline.pool_globals import get_pool_fingerprints
        get_pool_fingerprints()[dtxsid] = fps

    def get_integrated(self, dtxsid: str) -> dict | None:
        from pipeline.integrated_io import _load_integrated
        return _load_integrated(dtxsid)

    def set_integrated(self, dtxsid: str, data: dict) -> None:
        from pipeline.pool_globals import get_integrated_pool
        get_integrated_pool()[dtxsid] = data

    def has_files(self, dtxsid: str) -> bool:
        files_dir = self.session_dir(dtxsid) / "files"
        if not files_dir.exists():
            return False
        return any(files_dir.iterdir())

    def artifact_exists(self, dtxsid: str, name: str) -> bool:
        return (self.session_dir(dtxsid) / name).exists()

    def has_stale_sections(self, dtxsid: str) -> bool:
        d = self.session_dir(dtxsid)
        for pattern in ("bm2_*.json", "genomics_*.json"):
            for section_file in d.glob(pattern):
                try:
                    data = json.loads(section_file.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError, ValueError):
                    continue
                if isinstance(data, dict) and data.get("stale"):
                    return True
        return False

    def read_json(self, dtxsid: str, name: str):
        path = self.session_dir(dtxsid) / name
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, ValueError):
            return None

    def write_json(self, dtxsid: str, name: str, data) -> None:
        path = self.session_dir(dtxsid) / name
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    def save_section(self, dtxsid: str, key: str, data: dict, archive: bool = True) -> None:
        from pipeline.session_store import save_section
        save_section(dtxsid, key, data, archive=archive)

    def archive_section(self, dtxsid: str, key: str) -> str | None:
        from pipeline.session_store import archive_current
        return archive_current(dtxsid, key)

    def delete_section(self, dtxsid: str, key: str) -> None:
        from pipeline.session_store import delete_section
        delete_section(dtxsid, key)

    def read_version_history(self, dtxsid: str, key: str) -> list:
        from pipeline.session_store import read_version_history
        return read_version_history(dtxsid, key)

    def record_version_event(self, dtxsid: str, key: str, version: int, event: dict) -> None:
        from pipeline.session_store import append_version_event
        append_version_event(dtxsid, key, version, event)

    def list_archived(self, dtxsid: str, key: str) -> list:
        from pipeline.session_store import list_archived
        return list_archived(dtxsid, key)

    def read_archived(self, dtxsid: str, key: str, version: int) -> dict | None:
        from pipeline.session_store import read_archived
        found = read_archived(dtxsid, key, version)
        return found[1] if found else None

    def _iter_section_dicts(self, dtxsid: str):
        """Yield (stem, dict) for every report-section file on disk. Shared by
        read_section_states + read_section_dicts so the "which files are sections"
        rule lives in one place. Unreadable / non-dict files are skipped."""
        d = self.session_dir(dtxsid)

        def _load(path: Path) -> dict | None:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError, ValueError):
                return None
            return data if isinstance(data, dict) else None

        # One "which files are sections" rule for the whole app: the session
        # store's iterator (singletons from the catalog + the glob families).
        from pipeline.session_store import iter_section_files
        for stem, section_file in iter_section_files(d):
            data = _load(section_file)
            if data is not None:
                yield stem, data

    def read_section_states(self, dtxsid: str) -> dict[str, bool]:
        return {
            stem: bool(data.get("approved"))
            for stem, data in self._iter_section_dicts(dtxsid)
        }

    def read_section_dicts(self, dtxsid: str) -> dict[str, dict]:
        return {stem: data for stem, data in self._iter_section_dicts(dtxsid)}
