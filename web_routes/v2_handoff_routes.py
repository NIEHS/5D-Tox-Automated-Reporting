"""
web_routes/v2_handoff_routes.py — the new interface's "Word and Overleaf" page
(module D4, first version).

  GET  /api/v2/studies/{id}/handoff                    what can be handed out, the
                                                       hand-outs on record, what can
                                                       be brought back, what Overleaf
                                                       needs, what is not built
  POST /api/v2/studies/{id}/handoff/handouts           make the file (Word, or LaTeX
                                                       source for Overleaf) and record
                                                       the hand-out
  GET  /api/v2/studies/{id}/handoff/handouts/{n}/file  the file of a hand-out, while
                                                       the report is unchanged
  POST /api/v2/studies/{id}/handoff/returned           compare a returned report body
                                                       with the one handed out
                                                       (multipart; changes nothing)

A thin driver over ui_api.handoff.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


class HandOut(BaseModel):
    """Which file the report is handed out as: ``word`` or ``latex``."""
    kind: str | None = None


@router.get("/studies/{dtxsid}/handoff")
def api_v2_handoff(dtxsid: str):
    """Everything the Word and Overleaf page shows (ui_api.handoff.handoff_view).
    Writes nothing."""
    from ui_api.handoff import handoff_view
    return JSONResponse(handoff_view(dtxsid))


@router.post("/studies/{dtxsid}/handoff/handouts")
def api_v2_hand_out(dtxsid: str, body: HandOut):
    """Make the report's file and record the hand-out (ui_api.handoff.hand_out):
    when, which kind, and a fingerprint of the report it was made from. The
    report itself is not changed."""
    from ui_api.handoff import hand_out
    return JSONResponse(hand_out(dtxsid, body.kind))


@router.get("/studies/{dtxsid}/handoff/handouts/{n}/file")
def api_v2_handout_file(dtxsid: str, n: int):
    """The file of one hand-out, as it was handed out
    (ui_api.handoff.handout_file). Refused once the report has changed."""
    from ui_api.handoff import handout_file
    content, name, media = handout_file(dtxsid, n)
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/studies/{dtxsid}/handoff/returned")
def api_v2_compare_returned(dtxsid: str, file: UploadFile = File(...),
                            handout: int | None = Form(default=None)):
    """Compare a returned report body (report.tex, or the source archive from
    Overleaf) with the report as it was handed out
    (ui_api.handoff.compare_returned). Shown and nothing else: no section is
    written, no approval is touched, nothing is kept."""
    from ui_api.handoff import MAX_RETURNED_BYTES, compare_returned
    raw = file.file.read(MAX_RETURNED_BYTES + 1)
    return JSONResponse(compare_returned(dtxsid, file.filename or "unnamed", raw, handout))
