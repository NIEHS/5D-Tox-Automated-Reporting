"""
web_routes/study_read_routes.py — read-only convenience routes over a study
(thin transport layer).

  GET /api/study/{dtxsid}/files          the raw study files in sessions/{dtxsid}/files/
  GET /api/study/{dtxsid}/processed      whether the study has been processed
  GET /api/study/{dtxsid}/identity       the test article's identifiers (identity.json)
  GET /api/study/{dtxsid}/fingerprints   each file's detected classification
                                         (filename, file_type, platform, data_type, sexes),
                                         backed by store.ensure_fingerprints
  GET, POST /api/document/{dtxsid}/front-matter   the report's authors and publication details

Every real step (validate / resolve / confirm-metadata / integrate / approve /
process / state / reset / upload) has a thin route elsewhere; these are the
reads that are not already a single clean call.

The four study reads were first served under /api/wizard/…, for an earlier
interface (retired 2026-12-11).  Those addresses still answer, unlisted, so a
script written against them keeps working; new code uses /api/study/….
"""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from web_routes.dtxsid_param import Dtxsid

from workflow.store import DiskPoolStore

logger = logging.getLogger(__name__)

router = APIRouter()


def _fp_get(fp, key, default=""):
    """Read a field from a fingerprint that may be a dataclass or a dict.

    Coerces an explicit None (present-but-unset) to the default so the JSON is
    predictable for the client.
    """
    val = getattr(fp, key, default) if hasattr(fp, key) else fp.get(key, default)
    return default if val is None else val


@router.get("/api/study/{dtxsid}/files")
@router.get("/api/wizard/{dtxsid}/files", include_in_schema=False)   # the earlier address
async def api_study_files(dtxsid: Dtxsid):
    """List uploaded study files in the session's files/ directory."""
    store = DiskPoolStore()
    files_dir = store.session_dir(dtxsid) / "files"
    files = []
    if files_dir.exists():
        for p in sorted(files_dir.iterdir()):
            if p.is_file():
                files.append({"name": p.name, "size": p.stat().st_size})
    return JSONResponse({"files": files, "count": len(files)})


@router.get("/api/study/{dtxsid}/processed")
@router.get("/api/wizard/{dtxsid}/processed", include_in_schema=False)   # the earlier address
async def api_study_processed(dtxsid: Dtxsid):
    """Whether this session has already been processed (its compute caches exist).

    A front end uses this to decide if it can REHYDRATE the Results payload from
    the cache on load (a ~2s cache-hit re-call of process-integrated) rather than
    forcing the user to re-run the multi-minute processing after a page refresh.
    Gated on the NTP cache — the first process stage — so we never auto-trigger a
    real recompute on an unprocessed (or re-integrated, cache-wiped) session.
    """
    store = DiskPoolStore()
    session_dir = store.session_dir(dtxsid)
    processed = bool(list(session_dir.glob("_cache_ntp_*.json"))) if session_dir.exists() else False
    return JSONResponse({"processed": processed})


@router.get("/api/study/{dtxsid}/identity")
@router.get("/api/wizard/{dtxsid}/identity", include_in_schema=False)   # the earlier address
async def api_study_identity(dtxsid: Dtxsid):
    """The compound's cross-identifiers from identity.json (name, CASRN, DTXSID,
    PubChem CID, EC number, IUPAC name — whichever are present).

    A cheap read for the identifiers box shown on the session picker and the
    Integrate & Approve step. Returns {} when the session has no identity file.
    """
    store = DiskPoolStore()
    identity = store.read_json(dtxsid, "identity.json")
    if not isinstance(identity, dict):
        identity = {}
    return JSONResponse({"identity": identity})


@router.get("/api/document/{dtxsid}/front-matter")
async def api_get_front_matter(dtxsid: Dtxsid):
    """Read the session's human-set front-matter (authors, contributors, publication
    overrides) for the Configure surface. Returns {} when none is saved yet.

    Shape: {authors|contributors|collaborators: [{name,affiliation,contribution,role}],
    publication:{report_number,doi,report_date}, strain_designation}.
    """
    store = DiskPoolStore()
    fm = store.read_json(dtxsid, "front_matter.json")
    if not isinstance(fm, dict):
        fm = {}
    return JSONResponse({"front_matter": fm})


@router.post("/api/document/{dtxsid}/front-matter")
async def api_save_front_matter(dtxsid: Dtxsid, request: Request):
    """Persist the session's front-matter. Validates the top-level shape (authors /
    contributors lists, publication object), drops junk, writes front_matter.json.
    The Authors, Contributors and Publication Details sections fill from this on next
    render."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid JSON body"}, status_code=400)
    fm = body.get("front_matter") if isinstance(body, dict) else None
    if not isinstance(fm, dict):
        return JSONResponse({"error": "front_matter object required"}, status_code=400)

    from rendering.front_matter import clean_front_matter

    clean = clean_front_matter(fm)
    DiskPoolStore().write_json(dtxsid, "front_matter.json", clean)
    return JSONResponse({"ok": True, "front_matter": clean})


@router.get("/api/study/{dtxsid}/fingerprints")
@router.get("/api/wizard/{dtxsid}/fingerprints", include_in_schema=False)   # the earlier address
async def api_study_fingerprints(dtxsid: Dtxsid):
    """Detected per-file classification for the confirm-metadata screen.

    Uses ensure_fingerprints (disk-safe): re-derives from files/ when the
    in-memory pool is cold, so the confirm screen is correct on a fresh process.
    """
    store = DiskPoolStore()
    fps = store.ensure_fingerprints(dtxsid)
    rows = []
    for fid, fp in fps.items():
        rows.append({
            "file_id": fid,
            "filename": _fp_get(fp, "filename", fid),
            "file_type": _fp_get(fp, "file_type", ""),
            "platform": _fp_get(fp, "platform", ""),
            "data_type": _fp_get(fp, "data_type", ""),
            "sexes": _fp_get(fp, "sexes", []) or [],
        })
    rows.sort(key=lambda r: r["filename"])
    return JSONResponse({"fingerprints": rows, "count": len(rows)})
