"""
web_routes/v2_pins_routes.py — the new interface's "Method and report
definition" page (module M5).

  GET  /api/v2/studies/{id}/pins              the two choices, and what each
                                              offers
  POST /api/v2/studies/{id}/pins/method       a person chooses the analysis
                                              method
  POST /api/v2/studies/{id}/pins/definition   a person fixes the report
                                              definition, or lets it follow

A thin driver over ui_api.pins.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


class MethodChoice(BaseModel):
    name: str | None = None


class DefinitionChoice(BaseModel):
    mode: str | None = None


class DefinitionSections(BaseModel):
    sections: list[str]


@router.get("/studies/{dtxsid}/pins")
def api_v2_pins(dtxsid: str):
    """The analysis method and the report definition the study is under
    (ui_api.pins.pins_view): what is chosen, what the application proposes and
    why, and every method on offer with how it compares with the analyses the
    study's own files record."""
    from ui_api.pins import pins_view
    return JSONResponse(pins_view(dtxsid))


@router.post("/studies/{dtxsid}/pins/method")
def api_v2_choose_method(dtxsid: str, body: MethodChoice):
    """A person's choice of the analysis method (ui_api.pins.choose_method):
    a method's name fixes the study on it; ``newest`` makes it follow the
    newest of its series."""
    from ui_api.pins import choose_method
    return JSONResponse(choose_method(dtxsid, body.name))


@router.post("/studies/{dtxsid}/pins/definition")
def api_v2_pin_definition(dtxsid: str, body: DefinitionChoice):
    """A person's choice of how the study follows its report definition
    (ui_api.pins.pin_definition): ``fixed`` or ``track``."""
    from ui_api.pins import pin_definition
    return JSONResponse(pin_definition(dtxsid, body.mode))


@router.get("/studies/{dtxsid}/pins/definition/workbook")
def api_v2_definition_workbook(dtxsid: str):
    """The report definition workbook, already answered
    (ui_api.pins.definition_workbook): one row per section a report may have,
    answered yes or no. A study team answers it and provides it with the
    study's files; the file check takes it as the report's statement."""
    from urllib.parse import quote

    from fastapi.responses import Response

    from ui_api.pins import definition_workbook
    content, name = definition_workbook(dtxsid)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.put("/studies/{dtxsid}/pins/definition/sections")
def api_v2_state_sections(dtxsid: str, body: DefinitionSections):
    """A person's statement of which sections the report has
    (ui_api.pins.state_sections): the report's definition is the basic layout
    with those sections."""
    from ui_api.pins import state_sections
    return JSONResponse(state_sections(dtxsid, body.sections))
