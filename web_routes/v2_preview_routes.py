"""
web_routes/v2_preview_routes.py — the new interface's "Preview and downloads"
page (module D3).

  GET /api/v2/studies/{id}/deliverables              each form the report is
                                                     delivered in: what it is,
                                                     draft or final, whether a
                                                     rendered copy is kept
  GET /api/v2/studies/{id}/deliverables/{key}/file   one of them as a file,
                                                     rendered when no current
                                                     copy is kept

A thin driver over ui_api.preview. The first renders nothing and changes
nothing; the second renders (a minute or more for a report over several
studies) and writes only the kept copy, outside the session.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


@router.get("/studies/{dtxsid}/deliverables")
def api_v2_deliverables(dtxsid: str):
    """Is this what goes out (ui_api.preview.deliverables_view): the Word
    document, its PDF, the Bookshelf page, the content view and the Bookshelf
    files of the report; each labeled a draft or final by what stops
    publishing; and whether a rendered copy of each is kept and still matches
    the report. A study of a report is sent to its report; a study not
    processed yet is told what it waits for."""
    from ui_api.preview import deliverables_view
    return JSONResponse(deliverables_view(dtxsid))


@router.get("/studies/{dtxsid}/deliverables/{key}/file")
def api_v2_deliverable_file(dtxsid: str, key: str, inline: bool = False):
    """One deliverable as a file (ui_api.preview.deliverable_file): the kept
    copy while the report is unchanged, else rendered now. Downloaded under a
    name that carries the draft or final label; ``?inline=1`` shows a PDF or
    a web page in the browser instead."""
    from ui_api.preview import deliverable_file
    out = deliverable_file(dtxsid, key)
    how = "inline" if inline and out["inline"] else "attachment"
    return Response(out["content"], media_type=out["media"], headers={
        "Content-Disposition": f'{how}; filename="{out["filename"]}"',
        # The address is the same for every state of the report.
        "Cache-Control": "no-store",
    })
