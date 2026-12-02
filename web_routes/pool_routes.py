"""
File-pool lifecycle route handlers (thin transport layer).

Four POST endpoints that together drive the upload → validate →
confirm-metadata → integrate flow that the UI moves through before the
(expensive) processing step:

  POST /api/pool/validate/{dtxsid}
      Re-fingerprints every file and runs full cross-validation (coverage
      matrix, dose consistency, animal counts, sex coverage, redundancy).
      Persists the ValidationReport to validation_report.json.

  POST /api/pool/resolve
      Persists a single user decision when validation surfaces a conflict
      (append-only to precedence.json).

  POST /api/pool/confirm-metadata/{dtxsid}
      Accepts reviewed platform/data-type assignments, updates the in-memory
      fingerprints, and (for txt/csv) writes header lines into the file so
      Java's ExperimentDescriptionParser picks them up at integration.

  POST /api/pool/integrate/{dtxsid}
      The merge step. Hands off to bmdx-pipe's integrate_pool, caches the
      result, and returns a lightweight summary (not the full integrated JSON —
      it can exceed Cloud Run's 32 MiB response cap).

ADR-0014 (step 2): these handlers are now a THIN transport layer. All logic
lives in `workflow/steps.py` as HTTP-free, store-driven functions that a TUI or
test can call identically. Each handler here does: construct a DiskPoolStore,
parse the request, call the step (blocking steps run in an executor to keep the
event loop free), translate StepError → status code, serialize the result.

`_write_metadata_headers` moved to workflow.steps with its only caller; it is
re-exported here because pool_orchestrator's compatibility shim imports it by
name from this module.
"""

# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

import asyncio
import logging

import orjson
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from web_routes.dtxsid_param import Dtxsid

# This module owns its router (moved here from pipeline.pool_globals on
# 2026-09-18 so pipeline/ no longer imports FastAPI); background_server mounts it.
router = APIRouter()
from workflow.engine import WorkflowEngine
from workflow.errors import StepError
from web_routes.refusal_response import refusal_response
from workflow.store import DiskPoolStore
# The acts a person asks for, through the safeguards (R6, the phase, C2).
from safeguards.guarded import (
    confirm_metadata_step,
    integrate_step,
    materialize_result_sections,
    resolve_step,
    validate_step,
)

# Re-exported for pool_orchestrator's back-compat shim (imports it by name here).
from workflow.steps import _write_metadata_headers  # noqa: F401


logger = logging.getLogger(__name__)


def _step_error_response(exc: StepError) -> JSONResponse:
    """A step's refusal: the {'error': msg} shape the UI expects, with its
    explanation beside it (web_routes.refusal_response)."""
    return refusal_response(exc)


# ---------------------------------------------------------------------------
# Workflow-state route (ADR-0014 step 3) — server-derived phase + legal actions
# ---------------------------------------------------------------------------

@router.get("/api/workflow/{dtxsid}/state")
async def api_workflow_state(dtxsid: Dtxsid):
    """Return the server-derived pool workflow state.

    This is the seam that lets a UI stop deriving phase itself: it reports the
    settled Phase, the Actions legal in it, the raw artifact flags, and per-
    platform completeness. Phase is derived from disk on every call (never
    cached — CONTEXT.md invariant 3). The `hasIntegrated`/`hasAnimalReport`
    flags are de-conflated here (see WorkflowEngine), unlike the JS caller.
    """
    return JSONResponse(WorkflowEngine(dtxsid, DiskPoolStore()).state().to_dict())


@router.get("/api/workflow/{dtxsid}/section-readiness")
async def api_workflow_section_readiness(dtxsid: Dtxsid):
    """Return server-DERIVED per-section readiness (Phase 1).

    Replaces the imperative `ready.methods` / `ready.summary` flags the JS
    front-end sets by hand: readiness is derived from which sections are
    approved on disk plus the declared dependency table, recomputed every call
    (never stored — CONTEXT.md invariant 3). Shape:
    `{section_key: {enabled, blocked_by, approved}}`. Read-only; the browser
    cutover to consume this is deliberately NOT wired here.
    """
    return JSONResponse(WorkflowEngine(dtxsid, DiskPoolStore()).derive_section_readiness())


@router.get("/api/workflow/{dtxsid}/sections")
async def api_workflow_sections(dtxsid: Dtxsid):
    """Return the tree-DERIVED section catalog merged with live readiness.

    The single seam the Sections screen consumes instead of its hardcoded row
    lists (the FRONT_MATTER constant + the approvable-type allowlist). Each entry
    carries the catalog's declared identity (`kind`, `approvable`, `instance_of`,
    `region`) plus the per-key readiness (`enabled`, `approved`, `blocked_by`). The
    UI derives each row's filled-vs-pending state from the section CONTENT (the
    session payload), not from whether an on-disk artifact exists — so no `present`
    flag is emitted (it only ever meant "has a file on disk", which is false for the
    derived/cache-only rows despite their having content).

    Instance families (`bm2`, `genomics`) are returned as their concrete on-disk
    instances (`bm2_<slug>`, `genomics_<organ>_<sex>`), inheriting the family's
    catalog metadata — the instances stay disk-discovered. Read-only; derived on
    every call (CONTEXT.md invariant 3), never stored.
    """
    from workflow.section_catalog import catalog_for_session

    store = DiskPoolStore()
    engine = WorkflowEngine(dtxsid, store)
    # One tree build and one pass over the section files per request: the
    # states (key → approved) double as the "present on disk" set.
    catalog = catalog_for_session(dtxsid)
    on_disk = store.read_section_states(dtxsid)
    readiness = engine.derive_section_readiness(section_states=on_disk, catalog=catalog)

    def _family_for(key: str) -> str:
        if key.startswith("bm2_"):
            return "bm2"
        if key.startswith("genomics_"):
            return "genomics"
        return key

    by_family = {spec.key: spec for spec in catalog}

    entries: list[dict] = []
    seen: set[str] = set()

    def _emit(key: str, spec) -> None:
        if key in seen:
            return
        seen.add(key)
        r = readiness.get(key, {})
        entries.append({
            "key": key,
            "kind": spec.kind,
            "approvable": spec.approvable,
            "instance_of": spec.instance_of,
            "region": spec.region,
            "enabled": r.get("enabled", True),
            "approved": r.get("approved", False),
            "blocked_by": r.get("blocked_by", []),
        })

    # Singletons and group narratives, in catalog (document) order.
    for spec in catalog:
        if spec.instance_of is None:
            _emit(spec.key, spec)

    # Concrete instances discovered on disk, inheriting their family's spec.
    for key in sorted(on_disk):
        fam = _family_for(key)
        spec = by_family.get(fam)
        if spec is not None and spec.instance_of is not None:
            _emit(key, spec)

    # Genomics interpretation sections are deterministic + READ-ONLY, so (unlike the
    # approvable bm2 results) they are never approved and never written as
    # genomics_<organ>_<sex>.json. Their content lives in the process cache
    # (_cache_interpretation_<organ>_<sex>_*.json). Discover the organ×sex instances
    # from those caches so the Sections screen lists them — the genomics analogue of
    # surfacing the group narratives from the sections cache.
    genomics_spec = by_family.get("genomics")
    if genomics_spec is not None:
        from pipeline.session_store import session_dir as _session_dir
        sdir = _session_dir(dtxsid)
        for p in sorted(sdir.glob("_cache_interpretation_*.json")):
            # _cache_interpretation_<organ>_<sex>_<hash>.json → organ_sex (drop hash).
            organ_sex = p.stem.removeprefix("_cache_interpretation_").rsplit("_", 1)[0]
            if organ_sex:
                _emit(f"genomics_{organ_sex}", genomics_spec)

    return JSONResponse({"sections": entries})


@router.get("/api/workflow/{dtxsid}/publish-readiness")
async def api_workflow_publish_readiness(dtxsid: Dtxsid):
    """Return server-DERIVED publish readiness (Phase 3a currency BLOCK).

    A data reprocess stales the report's LLM sections (workflow.reprocess) and
    stamps a `regenerated` reason; publishing is BLOCKED until a human re-accepts
    each. Shape: `{can_publish: bool, blocking: [{section_key, reason}, ...]}`,
    recomputed every call (never stored). Read-only; surfaces both the publish
    gate and the per-section rewrite attribution.

    The verdict is the whole gate (workflow.publish_checks.CHECKS): also the
    studies a report covers, the method and the definition, what is still
    pending, unapproved sections, apical BMDs awaiting review, the citation
    check and a table that differs from the laboratory's summary.
    """
    return JSONResponse(WorkflowEngine(dtxsid, DiskPoolStore()).publish_readiness())


@router.get("/api/workflow/{dtxsid}/study-parameters")
async def api_workflow_study_parameters(dtxsid: Dtxsid):
    """Return the study's DERIVED parameters (pipeline.study_parameters): each
    value with its source (recorded / stated / inferred), the missing and the
    conflicting ones, and ``complete``.  Process is refused until complete; a
    front end shows what to state before anyone presses it.  Read-only."""
    return JSONResponse(WorkflowEngine(dtxsid, DiskPoolStore()).study_parameters())


# ---------------------------------------------------------------------------
# Validation route
# ---------------------------------------------------------------------------

@router.post("/api/pool/validate/{dtxsid}")
async def api_pool_validate(dtxsid: Dtxsid):
    """Run full cross-validation on a session's file pool."""
    try:
        report_dict = validate_step(dtxsid, DiskPoolStore())
    except StepError as e:
        return _step_error_response(e)
    return Response(content=orjson.dumps(report_dict), media_type="application/json")


# ---------------------------------------------------------------------------
# Conflict-resolution route
# ---------------------------------------------------------------------------

@router.post("/api/pool/resolve")
async def api_pool_resolve(request: Request):
    """Record a user's precedence decision for a specific validation conflict."""
    body = await request.json()
    try:
        result = resolve_step(
            body.get("dtxsid", ""),
            body.get("issue_index"),
            body.get("chosen_file_id", ""),
            DiskPoolStore(),
        )
    except StepError as e:
        return _step_error_response(e)
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# Metadata-confirmation route
# ---------------------------------------------------------------------------

@router.post("/api/pool/confirm-metadata/{dtxsid}")
async def api_pool_confirm_metadata(dtxsid: Dtxsid, request: Request):
    """Confirm file metadata and write headers into txt/csv file copies."""
    body = await request.json()
    try:
        result = confirm_metadata_step(dtxsid, body.get("metadata", {}), DiskPoolStore())
    except StepError as e:
        return _step_error_response(e)
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# Integration route
# ---------------------------------------------------------------------------

@router.post("/api/pool/integrate/{dtxsid}")
async def api_pool_integrate(dtxsid: Dtxsid, request: Request):
    """Merge all pool files into a unified BMDProject JSON.

    integrate_step is CPU/IO-heavy (xlsx parsing via openpyxl is blocking), so it
    runs in a thread pool to keep the event loop responsive.
    """
    try:
        body = await request.json()
    except Exception:
        body = {}
    identity = body.get("identity")

    store = DiskPoolStore()
    loop = asyncio.get_running_loop()
    try:
        summary = await loop.run_in_executor(
            None, lambda: integrate_step(dtxsid, identity, store)
        )
    except StepError as e:
        return _step_error_response(e)
    return JSONResponse(summary)


@router.post("/api/pool/materialize-sections/{dtxsid}")
async def api_pool_materialize_sections(dtxsid: Dtxsid):
    """Materialize the apical result sections from the Process cache to disk as
    provisional (unapproved) section files, so the document surface shows them and
    the deliverable renders complete. Idempotent; genomics is not materialized
    (deterministic/read-only). See workflow.steps.materialize_result_sections."""
    store = DiskPoolStore()
    try:
        result = materialize_result_sections(dtxsid, store)
    except StepError as e:
        return _step_error_response(e)
    return JSONResponse(result)
