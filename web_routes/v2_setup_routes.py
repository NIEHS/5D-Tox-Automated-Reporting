"""
web_routes/v2_setup_routes.py — the new interface's "Report setup" page
(module D5, first version: who wrote the report and how it is published).

  GET  /api/v2/studies/{id}/report-details   what is stated, whose it is to
                                             state, and what the report prints
  PUT  /api/v2/studies/{id}/report-details   a person states them

A thin driver over ui_api.setup.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


class ReportDetails(BaseModel):
    authors: list[dict] | None = None
    contributors: list[dict] | None = None
    publication: dict | None = None
    strain_designation: str | None = None


@router.get("/studies/{dtxsid}/report-details")
def api_v2_report_details(dtxsid: str):
    """The authors, contributors, publication details and strain designation
    on record, which of them this session states, and the lines the report
    prints from them (ui_api.setup.details_view)."""
    from ui_api.setup import details_view
    return JSONResponse(details_view(dtxsid))


@router.put("/studies/{dtxsid}/report-details")
def api_v2_save_report_details(dtxsid: str, body: ReportDetails):
    """A person states the report's details (ui_api.setup.save_details).
    Checked whole and written whole: with anything wrong, nothing is saved."""
    from ui_api.setup import save_details
    return JSONResponse(save_details(dtxsid, body.model_dump(exclude_none=True)))
