"""
web_routes/v2_facts_routes.py — the new interface's "Study facts" page
(module M4).

  GET /api/v2/studies/{id}/facts            every fact a report asserts, with
                                            its value and where it comes from
  PUT /api/v2/studies/{id}/facts            the facts a person filled in,
                                            taken as the study's statement
  GET /api/v2/studies/{id}/facts/workbook   the study facts workbook, filled
                                            (for a study team that provides
                                            the facts as a file, later)

A thin driver over ui_api.facts.  The facts are filled in on the page (the
maintainer, 2026-12-02); a study facts workbook among the study's files is
still taken by the file check, and is then the statement.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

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


class StudyFacts(BaseModel):
    fields: dict | None = None
    details: dict | None = None
    # The strain's supplier designation (the title's); absent: left as it is.
    designation: str | None = None


@router.put("/studies/{dtxsid}/facts")
def api_v2_save_facts(dtxsid: str, body: StudyFacts):
    """A person fills in the study facts (ui_api.facts.save_facts): what no
    data file records, and the details the Materials and Methods print.
    Checked whole and written whole: with anything wrong, nothing is saved."""
    from ui_api.facts import save_facts
    return JSONResponse(save_facts(dtxsid, body.model_dump(exclude_unset=True)))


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
