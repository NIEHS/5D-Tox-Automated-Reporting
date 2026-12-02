"""
web_routes/v2_impact_routes.py — the new interface's "What a change affects"
page (module P2).

  GET  /api/v2/studies/{id}/impact   for the study as it stands now, what each
                                     kind of change would redo or undo

A thin driver over ui_api.impact. The read changes nothing.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


@router.get("/studies/{dtxsid}/impact")
def api_v2_impact(dtxsid: str):
    """What each kind of change would redo or undo on the study as it stands
    now (ui_api.impact.impact_view): a file brought in, replaced or removed,
    the files started over, a study fact changed, another analysis method,
    the report definition fixed or followed, Process run again, the study
    deleted. For each: what is cleared, what must be run again, which
    approvals are to be given again, which written sections are marked out of
    date, what is kept, whether it can be undone, and the page where the
    change is made. Read from the derivations the acts themselves use; where
    there is none, it says the application cannot say in advance."""
    from ui_api.impact import impact_view
    return JSONResponse(impact_view(dtxsid))
