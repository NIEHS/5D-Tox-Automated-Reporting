"""
web_routes/v2_review_data_routes.py — the new interface's "Data review" page
(module M6).

  GET  /api/v2/studies/{id}/data-review   the animals, the samples, each
                                          assay's coverage, what the files
                                          disagree about, and a checklist

A thin driver over ui_api.data_review. The read changes nothing.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


@router.get("/studies/{dtxsid}/data-review")
def api_v2_data_review(dtxsid: str):
    """Is the data right, before anything is computed from it
    (ui_api.data_review.data_review): every animal with its group, its set
    and the assays that hold data for it; the gene expression samples traced
    to their animals; each assay's coverage by group; an animal the files
    give two sexes or doses; the values the package left out; and what the
    earlier steps settled. It informs and stops nothing."""
    from ui_api.data_review import data_review
    return JSONResponse(data_review(dtxsid))
