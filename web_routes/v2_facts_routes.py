"""
web_routes/v2_facts_routes.py — the new interface's "Study facts" page
(module M4).

  GET /api/v2/studies/{id}/facts            every fact a report asserts, with
                                            its value and where it comes from
  GET /api/v2/studies/{id}/facts/workbook   the study facts workbook, filled,
                                            to edit and bring back as a file

A thin driver over ui_api.facts.  Both only read: a study fact is data and
arrives as a file through the Study files step, never by typing here.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/studies/{dtxsid}/facts")
def api_v2_facts(dtxsid: str):
    """What the report says about the study itself (ui_api.facts.facts_view):
    species, strain, route, vehicle, duration, dosing days and schedule, dose
    unit — each with its value and its source: recorded by the study's own
    files, stated in the study facts workbook, or missing."""
    from ui_api.facts import facts_view
    return JSONResponse(facts_view(dtxsid))


@router.get("/studies/{dtxsid}/facts/workbook")
def api_v2_facts_workbook(dtxsid: str):
    """The study facts workbook, already filled (ui_api.facts.facts_workbook):
    one row per fact with its allowed values as a drop-down. A person edits it
    and brings it into the study with its other files; the file check takes it
    as the study's statement."""
    from urllib.parse import quote

    from ui_api.facts import facts_workbook
    content, name = facts_workbook(dtxsid)
    return Response(content, media_type=XLSX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
