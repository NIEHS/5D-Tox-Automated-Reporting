"""
web_routes/v2_bookshelf_page_routes.py — the new interface's "Bookshelf" page
(module D6).

  GET  /api/v2/studies/{id}/bookshelf-page   whether the session has a book,
                                             the draft notice with what blocks
                                             publishing, the downloads, and
                                             the published content beside it

A thin driver over ui_api.bookshelf_page. The read renders nothing and changes
nothing.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])


@router.get("/studies/{dtxsid}/bookshelf-page")
def api_v2_bookshelf_page(dtxsid: str):
    """What a person needs to read a study's Bookshelf view knowingly
    (ui_api.bookshelf_page.bookshelf_page): whether the session has a book
    and where it is, whether the view is a draft and what blocks publishing,
    how many sections are approved, the Word and PDF downloads labeled as
    the view is, and the published book's content beside it. It renders
    nothing (the Bookshelf does, when the view is opened) and changes
    nothing."""
    from ui_api.bookshelf_page import bookshelf_page
    return JSONResponse(bookshelf_page(dtxsid))
