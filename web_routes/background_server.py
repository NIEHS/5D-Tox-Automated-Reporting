"""
FastAPI application shell for 5dToxReport.

This file is the entry point and wiring layer — it creates the FastAPI app,
applies the user-gate middleware, mounts all endpoint routers, and serves
the web UI.  All actual endpoint logic lives in dedicated router modules:

  pool_orchestrator.py  — file pool lifecycle (/api/pool/*, /api/integrated/*, etc.)
  session_routes.py     — session load, approve, unapprove, history, restore, BMD summary
  upload_routes.py      — upload-bm2, upload-csv, upload-zip, process-bm2, process-genomics, preview
  llm_routes.py         — generate (SSE), generate-methods, methods-context, generate-summary, generate-genomics-narrative
  export_routes.py      — export-overleaf-bundle, preview-latex-html, sync/commit/push/pull-document, export-bm2
  prompt_routes.py      — prompt workshop: section prompt templates, versions, runs, chat

Shared mutable state (upload dicts, pool fingerprints) lives in server_state.py.
Pure-function modules: session_store.py, llm_helpers.py.

Usage:
    python background_server.py                   # start on port 9000
    python background_server.py --port 8080       # custom port
    python background_server.py --host 0.0.0.0    # listen on all interfaces
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.staticfiles import StaticFiles

from narrative.chem_resolver import resolve_chemical
from pipeline.session_store import SESSIONS_DIR

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="5dToxReport",
    description=(
        "Generate toxicology reports for 5-day genomic dose-response studies. "
        "Includes background sections and NTP-style apical endpoint tables."
    ),
    version="2.0.0",
)

# The API page (/docs) is drawn from a declared guide: operations grouped by
# workflow step, each under a plain title with what it reads, writes and where
# its code is (web_routes/api_guide.py).  The routes themselves are unchanged.
from web_routes import api_guide
api_guide.install(app)


# ---------------------------------------------------------------------------
# Schema-validation error handler — ADR-0001 (BMDProject load barrier).
#
# Any endpoint that calls `load_integrated()` may raise
# `BMDProjectValidationError` when the integrated.json on disk fails
# schema validation.  Without this handler that exception would bubble
# up as a 500 Internal Server Error; with it, we return a structured
# 422 (Unprocessable Entity) so the UI can surface a useful message
# instead of a generic crash.
#
# 422 is the right status because the *content* of integrated.json is
# what's wrong — the request itself was well-formed and authenticated.
# It signals "I understood the request, but the underlying data is
# semantically invalid for this operation."
# ---------------------------------------------------------------------------

from pipeline.bmd_project_schema import BMDProjectValidationError
from common.dtxsid import InvalidDtxsid
from common.session_files import UnreadableSessionFile


from workflow.errors import GuardViolation, StepError
from pipeline.method_profile import MethodProfileError
from document_model.definition_pin import DefinitionPinError
from styling_export.llm_endpoints import LLMEgressBlocked


@app.exception_handler(StepError)
@app.exception_handler(GuardViolation)
@app.exception_handler(MethodProfileError)
@app.exception_handler(DefinitionPinError)
@app.exception_handler(LLMEgressBlocked)
async def refusal_handler(request: Request, exc: Exception):
    """A refusal no route caught — a step's, a guard's, a pin's, the LLM egress
    guard's — answered with its status and its explanation (the {"error": …}
    body plus code, say, fix: safeguards.refusals), not a bare 500."""
    from web_routes.refusal_response import refusal_response
    logger.warning("Refused %s: %s", request.url.path, exc)
    return refusal_response(exc)


@app.exception_handler(InvalidDtxsid)
async def invalid_dtxsid_handler(request: Request, exc: InvalidDtxsid):
    """
    A malformed session id — from the `{dtxsid}` path dependency
    (web_routes/dtxsid_param) or from the sink-level check when an id arrives
    in a JSON body — is client error, not a crash: 400 with the app's usual
    {"error": ...} shape. This is what stops "../.." from ever reaching
    session_dir() / shutil.rmtree.
    """
    return JSONResponse({"error": str(exc)}, status_code=400)


@app.exception_handler(UnreadableSessionFile)
async def unreadable_session_file_handler(request: Request, exc: UnreadableSessionFile):
    """
    A session JSON document that exists but cannot be parsed (truncated write,
    hand edit) — 422 naming the file, rather than a bare 500 or, as the readers
    used to do, carrying on as if the file were empty.
    """
    logger.error("Unreadable session file: %s", exc)
    return JSONResponse({"error": str(exc)}, status_code=422)


@app.exception_handler(BMDProjectValidationError)
async def bmdproject_validation_error_handler(
    request: Request, exc: BMDProjectValidationError,
):
    """
    Translate a load-barrier validation failure to a 422 with structured
    detail.  The session id (carried on `exc.source`) and the first
    Pydantic error are included so the UI can show the user something
    more useful than "server error."
    """
    # Pull the first per-field error out of the wrapped pydantic.ValidationError
    # for a tight summary.  Full structured details are also available
    # if the UI ever wants them.
    errors = exc.pydantic_error.errors()
    first = errors[0] if errors else {}
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Integrated dataset failed schema validation.",
            "source": exc.source,
            "first_error": {
                "loc": ".".join(str(x) for x in first.get("loc", ())),
                "msg": first.get("msg", ""),
                "type": first.get("type", ""),
            },
            "error_count": len(errors),
        },
    )


# ---------------------------------------------------------------------------
# User gate — lightweight access control via ?user= query parameter.
#
# If ALLOWED_USERS is set (comma-separated list), every /api/ request must
# include ?user=<name> matching one of the allowed values.  Static assets
# (HTML, CSS, JS) are served without the check — the app shell loads but
# all API calls fail with 403 if the user is invalid.
#
# This is security-through-obscurity, not real auth.  Good enough to keep
# random visitors out of a Cloud Run deployment without adding login flows.
#
# If ALLOWED_USERS is unset or empty, the gate is disabled (open mode for
# local dev).
# ---------------------------------------------------------------------------

_ALLOWED_USERS_RAW = os.environ.get("ALLOWED_USERS", "")
ALLOWED_USERS: set[str] = {
    u.strip().lower() for u in _ALLOWED_USERS_RAW.split(",") if u.strip()
}

if ALLOWED_USERS:
    logger.info("User gate enabled — %d allowed user(s)", len(ALLOWED_USERS))
else:
    logger.info("User gate disabled (ALLOWED_USERS not set) — open mode")


@app.middleware("http")
async def user_gate_middleware(request: Request, call_next):
    """
    Check ?user= on every /api/ request against the allowed users list.

    Skips the check for:
      - Non-API routes (static assets, the root HTML page)
      - Open mode (ALLOWED_USERS is empty)
    """
    path = request.url.path

    # Only gate /api/ endpoints — let static assets through
    if ALLOWED_USERS and path.startswith("/api/"):
        user = request.query_params.get("user", "").strip().lower()
        if not user:
            return JSONResponse(
                status_code=403,
                content={"detail": "Missing ?user= parameter."},
            )
        if user not in ALLOWED_USERS:
            return JSONResponse(
                status_code=403,
                content={"detail": f"User '{user}' is not authorized."},
            )

    return await call_next(request)


def _dtxsid_from_path(path: str) -> str | None:
    """Pull the DTXSID out of an /api/ path, whatever the route shape.

    dtxsid appears as a path segment in every instrumented route
    (/api/session/{dtxsid}, /api/workflow/{dtxsid}/..., /api/process-integrated/
    {dtxsid}, /api/pool/materialize-sections/{dtxsid}). We scan segments rather than
    match each route so a new route is covered for free."""
    for seg in path.split("/"):
        if seg.startswith("DTXSID"):
            return seg
    return None


@app.middleware("http")
async def provenance_middleware(request: Request, call_next):
    """Open a per-request provenance context (a fresh request_id) and flush the
    collected section-fate events to the session's .provenance.jsonl at request end.

    Observability side channel only — wraps every /api/ request so any instrumented
    seam reached during it records under one correlated id; a non-/api/ request (static
    assets) is passed straight through. Fail-soft by construction (provenance.record /
    flush swallow their own errors), and the timing/flush is best-effort — it must never
    change the response."""
    import time
    import uuid

    from common import provenance

    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)

    request_id = uuid.uuid4().hex[:12]
    dtxsid = _dtxsid_from_path(path)
    started = time.monotonic()
    with provenance.request_context(request_id):
        try:
            return await call_next(request)
        finally:
            if dtxsid:
                total_ms = round((time.monotonic() - started) * 1000, 1)
                provenance.flush(dtxsid, path=path, total_ms=total_ms)


@app.middleware("http")
async def people_middleware(request: Request, call_next):
    """Who is acting, and the record of what they did (workflow.people, ADR-0044).

    The person the request names (the ``X-Bmdx-Person`` header: an id of the list) is the
    person acting for the length of the request, and a changing request on a
    study that succeeded is appended to that study's list of acts. A name
    that is not on the list is nobody. Recording never changes the answer."""
    from common import actor

    path = request.url.path
    if not path.startswith("/api/"):
        return await call_next(request)
    from workflow import people

    who = people.person(request.headers.get("x-bmdx-person"), active_only=True)
    with actor.acting_as(who):
        response = await call_next(request)
        dtxsid = _dtxsid_from_path(path)
        if (dtxsid and request.method in ("POST", "PUT", "PATCH", "DELETE")
                and response.status_code < 400):
            try:
                tail = path.split(dtxsid, 1)[1]
                if (not tail.strip("/").startswith("responsibilities")
                        and not actor.was_nothing_done()):
                    endpoint = getattr(request.scope.get("route"), "endpoint", None)
                    said = ((getattr(endpoint, "__doc__", None) or "").strip().splitlines()
                            or [f"{request.method} {tail}"])[0]
                    # what it was about: what its address names, then what the act said
                    about = people.about_of(tail, request.scope.get("path_params"))
                    about += [a for a in actor.said_about() if a not in about]
                    people.record_act(dtxsid, step=people.step_of(tail), act=said.rstrip("."),
                                      about=about, method=request.method, path=path)
            except Exception:  # noqa: BLE001 — the record must not break the act
                logger.exception("people: the act on %s was not recorded", path)
        return response


# ---------------------------------------------------------------------------
# Router mounts — each module defines an APIRouter with its endpoints
# ---------------------------------------------------------------------------

# File pool lifecycle: /api/pool/* (validate, resolve, confirm-metadata, integrate)
import web_routes.pool_routes as pool_routes
app.include_router(pool_routes.router)

# Integrated dataset + processing: /api/integrated*, /api/process-integrated/*,
# /api/generate-animal-report/*
import web_routes.integrated_routes as integrated_routes
app.include_router(integrated_routes.router)

# Session persistence: load, approve, unapprove, history, restore, BMD summary
import web_routes.session_routes as session_routes
app.include_router(session_routes.router)

# Upload and processing: upload-bm2, upload-csv, upload-zip, process-bm2,
# process-genomics, preview
import web_routes.upload_routes as upload_routes
app.include_router(upload_routes.router)

# LLM generation: generate (SSE), generate-methods, methods-context,
# generate-summary, generate-genomics-narrative
import web_routes.llm_routes as llm_routes
app.include_router(llm_routes.router)

# Export and style: export-overleaf-bundle, preview-latex-html,
# sync/commit/push/pull-document, export-bm2
import web_routes.export_routes as export_routes
app.include_router(export_routes.router)

# Genomics visualization: clustering endpoints and server-side chart rendering
import web_routes.genomics_routes as genomics_routes
app.include_router(genomics_routes.router)

# Visual document-structure editor helpers: catalog, YAML parse/dump, dry-run
# validation (Configure step). Read-only; saving still goes through
# /api/document-config/{dtxsid}.
import web_routes.structure_routes as structure_routes
app.include_router(structure_routes.router)

# Session interpretation chat (ADR-0022): tool-using, knowledge-graph-grounded
# Q&A over one session's data and generated report; exploratory only.
import web_routes.chat_routes as chat_routes
app.include_router(chat_routes.router)

# Prompt workshop: a model-written section's prompt template, its versions and
# runs, and the chat that improves it (Summary first).
import web_routes.prompt_routes as prompt_routes
app.include_router(prompt_routes.router)

# Wizard UI convenience routes: /api/wizard/{dtxsid}/files, /fingerprints
import web_routes.wizard_routes as wizard_routes
app.include_router(wizard_routes.router)

# Query substrate (ADR-0016 Phase B): read-only SQL over sessions/<dtxsid>/session.duckdb
# POST /api/query/{dtxsid}, GET /api/query/{dtxsid}/schema
import web_routes.query_routes as query_routes
app.include_router(query_routes.router)

# Materialized, history-retaining, docx-default preview (project_integrated_wizard_versioned_preview
# Decision 5): POST /api/preview/{dtxsid}/materialize, GET …/view, GET …/download
import web_routes.preview_routes as preview_routes
app.include_router(preview_routes.router)

import web_routes.knowledge_graph_routes as knowledge_graph_routes
app.include_router(knowledge_graph_routes.router)

import web_routes.corpus_routes as corpus_routes
app.include_router(corpus_routes.router)

# Bookshelf facsimile pages: GET /Bookshelf and /Bookshelf/{dtxsid} — the report
# rendered through the `bookshelf` preview surface as a standalone page (not /api/).
import web_routes.bookshelf_routes as bookshelf_routes
app.include_router(bookshelf_routes.router)

# Published vs generated: GET /Compare and /Compare/{dtxsid} — a published study's
# Bookshelf book beside ours, side by side / unified / .diff (rendering.bits_compare).
import web_routes.compare_routes as compare_routes
app.include_router(compare_routes.router)

# A study's supplemental folder, the local url its Supplemental Data appendix
# names until the deposit has a DOI: GET /api/sessions/{dtxsid}/supplemental/…
import web_routes.supplemental_routes as supplemental_routes
app.include_router(supplemental_routes.router)

# The new interface (MODULES.md §4, §5): its shared routes under /api/v2/ (the
# study state read model, the vocabularies; every failure in the §4.2 error
# envelope), and its built bundle (ui/dist) served at /app. Nothing at / or
# /workflow changes.
import web_routes.v2_routes as v2_routes
app.include_router(v2_routes.router)
import web_routes.v2_section_routes as v2_section_routes  # C2
app.include_router(v2_section_routes.router)
import web_routes.studies_routes as studies_routes  # M1
app.include_router(studies_routes.router)

import web_routes.demo_routes as demo_routes  # a finished report and its live copy
app.include_router(demo_routes.router)
import web_routes.v2_files_routes as v2_files_routes  # Study files (M2)
app.include_router(v2_files_routes.router)

import web_routes.v2_facts_routes as v2_facts_routes  # Study facts (M4)
app.include_router(v2_facts_routes.router)
import web_routes.v2_pins_routes as v2_pins_routes  # Method and report definition (M5)
app.include_router(v2_pins_routes.router)
import web_routes.v2_setup_routes as v2_setup_routes  # Report setup (D5): the report's details
app.include_router(v2_setup_routes.router)
import web_routes.v2_review_data_routes as v2_review_data_routes  # Data review (M6)
app.include_router(v2_review_data_routes.router)
import web_routes.v2_impact_routes as v2_impact_routes  # P2 (impact)
app.include_router(v2_impact_routes.router)
import web_routes.v2_preview_routes as v2_preview_routes  # D3 (preview)
app.include_router(v2_preview_routes.router)
import web_routes.v2_handoff_routes as v2_handoff_routes  # D4 (handoff)
app.include_router(v2_handoff_routes.router)
import web_routes.v2_bookshelf_page_routes as v2_bookshelf_page_routes  # D6 (bookshelf)
app.include_router(v2_bookshelf_page_routes.router)

import web_routes.v2_data_routes as v2_data_routes  # Combined data and Process (the demo path)
app.include_router(v2_data_routes.router)

import web_routes.v2_writing_routes as v2_writing_routes  # the written sections, the citations
app.include_router(v2_writing_routes.router)
import web_routes.v2_people_routes as v2_people_routes  # people, assignments, acts (ADR-0044)
app.include_router(v2_people_routes.router)
import web_routes.v2_review_routes as v2_review_routes  # the review page: the book and its sections
app.include_router(v2_review_routes.router)
import web_routes.v2_crawl_routes as v2_crawl_routes  # the crawl queries and the knowledge bases
app.include_router(v2_crawl_routes.router)

import web_routes.app_mount as app_mount
app.include_router(app_mount.router)


# ---------------------------------------------------------------------------
# GET / — serve the web UI
# ---------------------------------------------------------------------------

# The root route (GET /) is registered further down, after the frontend-dir guard:
# it serves the new SPA landing (web_wizard/index.html). The retired Alpine root
# handler that served web/index.html was removed when the Alpine UI was retired.
# ---------------------------------------------------------------------------
# GET /api/document-tree — serialized document structure tree
# ---------------------------------------------------------------------------
# Returns the NIEHS report document structure as JSON so the frontend
# can derive the navigation panel, platform maps, and Results containers
# from the single source of truth (document_tree.py) instead of
# hardcoding them in HTML/JS.

from document_model.document_tree import serialize_tree, compute_table_numbers
from document_model.render_capabilities import annotate_capabilities

# Ensure table numbers are computed before serializing
compute_table_numbers()
# Annotate each node with its rendering capabilities (orientable / breakable
# / editable) from the single-source-of-truth dictionary, so the frontend
# reads capabilities straight off the served tree instead of duplicating the
# type→capability mapping in JavaScript.
_SERIALIZED_TREE = annotate_capabilities(serialize_tree())


def refresh_serialized_tree() -> None:
    """
    Recompute the served document-tree singleton from the (rebuilt) global
    DOCUMENT_TREE.  Called by the default-structure editor after
    document_tree.rebuild_document_tree() so GET /api/document-tree and the
    freshly-injected window.__DOCUMENT_TREE__ reflect the edited default without
    a server restart.  (Pages already loaded still hold the old injected copy —
    the client re-fetches via refreshDocumentTree() after a save.)

    Dual-import note: the server runs as ``python background_server.py`` (module
    ``__main__``), while callers reach it via ``import background_server`` — two
    distinct module objects, each with its own ``_SERIALIZED_TREE``.  The route
    that serves the tree lives in whichever module registered it, so we update
    the value on EVERY loaded copy of this module (identified by having both a
    ``_SERIALIZED_TREE`` and the ``get_document_tree`` endpoint), not just the
    one this call is bound to.
    """
    import sys
    fresh = annotate_capabilities(serialize_tree())
    for mod in list(sys.modules.values()):
        if mod is None:
            continue
        if hasattr(mod, "_SERIALIZED_TREE") and hasattr(mod, "get_document_tree"):
            mod._SERIALIZED_TREE = fresh

# Chart styling + chart-type registry, loaded once from the SAME active template
# as the document tree (contract C8).  __CHART_STYLE__ is the raw chart_style
# block; __CHART_REGISTRY__ is one entry per chart type ({name, type, spec?}).
# Both are injected into the served HTML so the JS chart surfaces resolve the
# same effective style the Python export path uses.
from document_model.document_tree import ACTIVE_TEMPLATE
from document_model.document_template import load_chart_style, load_chart_types
from genomics.chart_registry import registry_payload

_CHART_STYLE_CFG = load_chart_style(ACTIVE_TEMPLATE)
_CHART_REGISTRY_PAYLOAD = registry_payload(load_chart_types(ACTIVE_TEMPLATE))

# The visual style builder (web/js/layout_builder.js) renders its controls from
# the layout-style schema and offers a target per content type; inject both so
# the form is generated from the SAME source of truth the validator uses (no
# hand-duplicated key/type list in JS).  __LAYOUT_SCHEMA__ is {key: {kind,
# values?/units?}}; __CONTENT_TYPES__ is the catalog's node-type list.
from document_model.layout_style import style_schema_payload as _layout_style_schema_payload
from document_model.render_capabilities import COMPONENT_CATALOG as _COMPONENT_CATALOG

_LAYOUT_SCHEMA_PAYLOAD = _layout_style_schema_payload()
_CONTENT_TYPES_PAYLOAD = sorted(_COMPONENT_CATALOG)


@app.get("/api/document-tree")
async def get_document_tree(dtxsid: str | None = None):
    """
    Return the document structure tree as JSON.

    The tree includes node IDs, titles, levels, types, platform mappings,
    narrative keys, table numbers, and ready_key flags — everything the
    frontend needs to generate the navigation panel, Results containers, and
    platform routing without any hardcoded document structure.

    With no ``dtxsid`` this returns the frozen global default (_SERIALIZED_TREE,
    computed once at import).  With ``?dtxsid=…`` and a per-session structure
    override present (ADR-0007 follow-on), it serializes that session's own tree
    instead — so after editing the document config the client can re-fetch the
    new structure without a restart.  No override ⇒ the global default.
    """
    if dtxsid:
        try:
            from document_model.document_config import build_session_tree
            session_tree = build_session_tree(dtxsid)
            if session_tree is not None:
                return JSONResponse(
                    annotate_capabilities(serialize_tree(session_tree))
                )
        except Exception:
            logging.exception(
                "per-session document tree failed to build for %s; serving "
                "the global default", dtxsid,
            )
    return JSONResponse(_SERIALIZED_TREE)


# ---------------------------------------------------------------------------
# POST /api/resolve — chemical identity resolution
# ---------------------------------------------------------------------------

@app.post("/api/resolve")
async def api_resolve(request: Request):
    """
    Resolve a chemical identifier to all known identifiers.

    Input JSON:
      {"identifier": "95-50-1", "id_type": "auto"}

    Returns the full ChemicalIdentity as JSON, with all resolved fields
    (name, CASRN, DTXSID, CID, EC number, formula, etc.).
    """
    body = await request.json()
    identifier = body.get("identifier", "").strip()
    id_type = body.get("id_type", "auto")

    if not identifier:
        return JSONResponse(
            {"error": "No identifier provided"},
            status_code=400,
        )

    # Run resolution in a thread pool to avoid blocking the event loop
    # (it makes multiple HTTP requests to PubChem and CTX)
    loop = asyncio.get_running_loop()
    identity = await loop.run_in_executor(
        None, resolve_chemical, identifier, id_type, "",
    )

    return JSONResponse(identity.to_dict())


# ---------------------------------------------------------------------------
# Admin: session state export for sync workflow
# ---------------------------------------------------------------------------
# Used by sync.sh pull to download session data from the running Cloud Run
# instance back to the local machine.  Returns a .tar.gz of the sessions/
# directory (excluding _bm2_cache which is an ephemeral LMDB cache that
# rebuilds on demand and uses mmap — not suitable for transfer).

@app.get("/api/admin/sessions/export")
async def export_sessions_tar():
    """
    Stream the sessions/ directory as a .tar.gz download.

    Excludes _bm2_cache/ (LMDB — ephemeral, rebuilds on demand) and any
    __pycache__ directories.  The tarball preserves the directory structure
    so sync.sh can untar it directly into the project root.

    Returns:
        StreamingResponse with application/gzip content type.
    """
    import io
    import tarfile

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        if SESSIONS_DIR.exists():
            for item in SESSIONS_DIR.rglob("*"):
                # Skip the LMDB cache (mmap-based, not portable) and __pycache__
                rel = item.relative_to(SESSIONS_DIR)
                if "_bm2_cache" in rel.parts or "__pycache__" in rel.parts:
                    continue
                # Archive with the sessions/ prefix so untar restores correctly
                tar.add(str(item), arcname=f"sessions/{rel}")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/gzip",
        headers={"Content-Disposition": "attachment; filename=sessions.tar.gz"},
    )


@app.get("/api/admin/sessions/summary")
async def sessions_summary():
    """
    Return a quick summary of what's in the sessions/ directory.

    Lists each DTXSID session with its section count and last-modified time.
    Useful for verifying that a sync push/pull moved the expected data.

    A session of a published study also names its report, the member study of
    a report over several ("rat" / "mouse"), and when the report was published
    ("2023-03"); all three are null for a study still in progress.
    """
    from narrative.prompt_workshop import published_date, report_of

    summary = []
    try:
        if SESSIONS_DIR.exists():
            for d in sorted(SESSIONS_DIR.iterdir()):
                # Skip non-directories and internal dirs (underscore-prefixed)
                if not d.is_dir() or d.name.startswith("_"):
                    continue
                # session_dir() creates the folder on ANY access (a state probe
                # for a remembered id is enough), so an empty directory is not a
                # session — listing it resurrects sessions the user just reset.
                if not any(d.iterdir()):
                    continue
                section_files = list(d.glob("*.json"))
                # Exclude meta.json from the section count
                sections = [f.stem for f in section_files if f.stem != "meta"]
                report, study = report_of(d.name)
                summary.append({
                    "dtxsid": d.name,
                    "sections": len(sections),
                    "section_keys": sections,
                    "report": report,
                    "study": study,
                    "published": published_date(report),
                })
    except OSError:
        # GCS FUSE mount may not be ready or bucket may be empty —
        # treat as empty sessions dir rather than crashing the login probe.
        pass
    return {"sessions": summary, "count": len(summary)}


# ---------------------------------------------------------------------------
# Dev no-cache middleware — prevent stale JS/CSS during development.
# Forces the browser to re-fetch scripts on every load so you never
# have to manually bump ?v= query strings or hard-refresh.
# ---------------------------------------------------------------------------
@app.middleware("http")
async def no_cache_dev_assets(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.endswith((".js", ".css")):
        response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------------------
# The single-page front end (built from wizard-ui/). Three client-side surfaces:
# ---------------------------------------------------------------------------
#   /                 → LANDING (chooser + workstream pillars)
#   /workflow/        → DATA prep
#   /workflow/report  → DOCUMENT generation & review
# The Vite build (base="/workflow/") lands in web_wizard/. The static mount at
# /workflow serves its hashed assets; the landing at / and the client-side routes
# (/workflow/report) are served the SPA index directly. The legacy Alpine app
# under web/ is retired — the SPA now owns the root. Guarded so the server still
# starts before the frontend has been built.
_wizard_dir = Path(__file__).parent.parent / "web_wizard"
# The command-line manual (docs/headless-report-generation.html), re-read each
# call so an edited manual shows without a restart.
_MANUAL = Path(__file__).resolve().parent.parent / "docs" / "headless-report-generation.html"


@app.get("/manual")
async def _manual():
    if not _MANUAL.exists():
        return JSONResponse({"error": "manual not found"}, status_code=404)
    return HTMLResponse(_MANUAL.read_text(encoding="utf-8"))


if _wizard_dir.exists():
    def _index_response() -> HTMLResponse:
        # Re-read each call so a rebuilt bundle is picked up without a restart.
        return HTMLResponse((_wizard_dir / "index.html").read_text(encoding="utf-8"))

    # Landing surface at the root.
    @app.get("/")
    async def _spa_root():
        return _index_response()

    # Bare /workflow (no trailing slash) → /workflow/ so the SPA loads either way.
    @app.get("/workflow")
    async def _workflow_redirect():
        from starlette.responses import RedirectResponse
        return RedirectResponse(url="/workflow/")

    # Document mode is a client-side route of the same SPA. StaticFiles would 404
    # it (no such file on disk), so serve index.html and let the app switch modes
    # from the path. Registered before the mount so it wins.
    @app.get("/workflow/report")
    async def _workflow_report():
        return _index_response()

    # Configure mode — another client-side SPA route (authors/publication +
    # document structure). Same reason it needs an explicit index route.
    @app.get("/workflow/configure")
    async def _workflow_configure():
        return _index_response()

    # Knowledge-graph mode — client-side SPA route (literature-crawl config editor).
    @app.get("/workflow/knowledge-graph")
    async def _workflow_knowledge_graph():
        return _index_response()

    # Corpus mode — client-side SPA route (corpus curation editor).
    @app.get("/workflow/corpus")
    async def _workflow_corpus():
        return _index_response()

    # Prompts mode — client-side SPA route (prompt workshop, any study).
    @app.get("/workflow/prompts")
    async def _workflow_prompts():
        return _index_response()

    app.mount("/workflow", StaticFiles(directory=_wizard_dir, html=True), name="workflow")
else:
    logger.warning("Front end not built (%s missing) — / and /workflow disabled. "
                   "Run: cd wizard-ui && npm install && npm run build", _wizard_dir)

    # Where that front end is not served, / is the new interface's first page
    # (ui/src/modules/home), so the address of the server alone leads somewhere
    # and the Bookshelf's "app home" link works.
    @app.get("/", include_in_schema=False)
    async def _root_to_the_interface():
        from starlette.responses import RedirectResponse
        from web_routes.app_mount import PREFIX
        return RedirectResponse(url=f"{PREFIX}/")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    host = "127.0.0.1"
    port = 9000

    # Parse CLI args
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--host" and i + 1 < len(args):
            host = args[i + 1]
            i += 2
        elif args[i] == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
            i += 2
        else:
            i += 1

    import webbrowser

    print(f"Starting 5dToxReport on http://{host}:{port}")

    # Open the browser after a short delay so the server is ready
    import threading
    threading.Timer(1.0, webbrowser.open, args=[f"http://{host}:{port}"]).start()

    uvicorn.run(app, host=host, port=port)
