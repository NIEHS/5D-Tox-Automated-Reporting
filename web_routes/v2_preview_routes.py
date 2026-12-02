"""
web_routes/v2_preview_routes.py — the new interface's D3 page (preview). A thin
driver over ui_api.preview. (Stub: the routes are added by the page's builder.)
"""

from __future__ import annotations

from fastapi import APIRouter

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])
