"""tooling/tggates/webapp/server.py: pages for looking at the Open TG-GATEs work.

Four sets of pages, each a module of its own with its own folder of static files:

    catreg/    the categorical regression of the histopathology (CatReg): at a glance, and one fit in depth
    clinpath/  the benchmark dose analysis of the clinical pathology and organ weights (BMDExpress)
    expression/  the benchmark dose analysis of the gene expression (BMDExpress), as the runs stand
    explore/   the data itself: compounds, tests, animals, endpoints, findings, gene expression

Run it by itself (from the repository root):

    .venv/bin/python -m uvicorn tooling.tggates.webapp.server:app --host 0.0.0.0 --port 9100

No address in a page starts with "/": a page asks for "api/..." beside itself and for
"../static/..." one level up, so the pages can be served under any prefix.

Everything is read from TGGATES_OUT (default <repo>/assets/open-tggates); nothing is written
by a request.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = Path(os.environ.get("TGGATES_OUT", REPO / "assets" / "open-tggates"))

app = FastAPI(title="Open TG-GATEs", docs_url=None, redoc_url=None, openapi_url=None)
# the lists these pages ask for are large and compress to a fifth or less
app.add_middleware(GZipMiddleware, minimum_size=20000)


@app.get("/")
def landing():
    return FileResponse(HERE / "static" / "landing.html")


ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
        '<rect width="16" height="16" rx="3" fill="#0b6e99"/>'
        '<path d="M3 12 L6 8 L9 9.5 L13 4" stroke="#fff" stroke-width="1.8" fill="none" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>')


@app.get("/favicon.ico")
def favicon():
    """A dose-response line, so every page does not ask for an icon that is not there."""
    return Response(ICON, media_type="image/svg+xml")


@app.get("/static/plotly.min.js")
def plotly_js():
    """The charting library, from the Python package already installed: no outside address is asked."""
    import plotly

    return FileResponse(Path(plotly.__file__).parent / "package_data" / "plotly.min.js", media_type="text/javascript")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

for name in ("catreg", "clinpath", "expression", "explore", "bmdexpress"):
    try:
        module = __import__(f"tooling.tggates.webapp.{name}_app", fromlist=["router"])
    except ModuleNotFoundError:
        continue
    app.include_router(module.router, prefix=f"/{name}")

    def page(name=name):
        return FileResponse(HERE / name / "index.html")

    def to_page(name=name):
        return RedirectResponse(f"{name}/")

    app.add_api_route(f"/{name}/", page, include_in_schema=False)
    app.add_api_route(f"/{name}", to_page, include_in_schema=False)
    app.mount(f"/{name}/files", StaticFiles(directory=HERE / name), name=f"{name}-files")
