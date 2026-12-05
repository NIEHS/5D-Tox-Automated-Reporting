"""
web_routes/v2_crawl_routes.py — the new interface's "Crawl queries" pages: the
named crawl queries and the knowledge bases made from them (ADR-0034).

  GET  /api/v2/crawl-queries                         every query and every
                                                     knowledge base, and where
                                                     each stands
  GET  /api/v2/crawl-queries/{name}                  one query: its saved text,
                                                     what a run of it does, its
                                                     earlier texts, its
                                                     knowledge bases
  POST /api/v2/crawl-queries/{name}/check            whether a text can be saved
  PUT  /api/v2/crawl-queries/{name}                  save a text
  GET  /api/v2/crawl-queries/{name}/archived/{entry} one earlier text
  POST /api/v2/crawl-queries/{name}/proposal         the query agent's proposal
  POST /api/v2/crawl-queries/{name}/crawls           run the saved text into a
                                                     named knowledge base
  GET  /api/v2/knowledge-bases/{name}/default        what making it the default
                                                     changes
  PUT  /api/v2/knowledge-bases/default               make it the default

A thin driver over ui_api.crawl.  The crawls running in this process are the
same set the older routes keep (web_routes.knowledge_graph_routes), so a crawl
cannot be started twice through two front ends.
"""

from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ui_api import crawl
from web_routes import knowledge_graph_routes as _older
from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])

crawl.share_running(_older._running, _older._running_lock)


class QueryText(BaseModel):
    text: str


class QueryToSave(BaseModel):
    """A text to save: ``new`` for a query that does not exist yet, else
    ``read_hash``, the hash of the saved text the page read."""
    text: str
    read_hash: str | None = None
    new: bool = False


class EditRequest(BaseModel):
    """What a person asks the query agent: the request, the text in the
    editor, and the earlier turns ({request, explanation})."""
    request: str
    text: str
    earlier: list[dict] = []


class CrawlToStart(BaseModel):
    """A crawl to start: the knowledge base's name, whether it resumes an
    unfinished one, and the hash of the saved text the page shows."""
    name: str
    resume: bool = False
    read_hash: str | None = None


class DefaultToSet(BaseModel):
    name: str


@router.get("/crawl-queries")
def api_v2_crawl_queries():
    """Every crawl query and every knowledge base (ui_api.crawl.page_view)."""
    return JSONResponse(crawl.page_view())


@router.get("/crawl-queries/{name}")
def api_v2_crawl_query(name: str):
    """One crawl query, as its page reads it (ui_api.crawl.query_view)."""
    return JSONResponse(crawl.query_view(name))


@router.post("/crawl-queries/{name}/check")
def api_v2_check_crawl_query(name: str, body: QueryText):
    """Whether a text can be saved as this query, and what a run of it would
    do.  Nothing is saved."""
    return JSONResponse(crawl.check_text(name, body.text))


@router.put("/crawl-queries/{name}")
def api_v2_save_crawl_query(name: str, body: QueryToSave):
    """Save a text as this query; the text it replaces is archived."""
    return JSONResponse(crawl.save_text(name, body.text, read_hash=body.read_hash, new=body.new))


@router.get("/crawl-queries/{name}/archived/{entry}")
def api_v2_archived_crawl_query(name: str, entry: str):
    """One earlier text of a query, and how the saved text differs from it."""
    return JSONResponse(crawl.archived_text(name, entry))


@router.post("/crawl-queries/{name}/proposal")
def api_v2_propose_crawl_query_edit(name: str, body: EditRequest):
    """The query agent's proposed edit of the text in the editor.  Nothing is
    saved."""
    return JSONResponse(crawl.propose_edit(name, body.text, body.request, body.earlier))


@router.post("/crawl-queries/{name}/crawls")
def api_v2_start_crawl(name: str, body: CrawlToStart):
    """Run the saved text of this query into a named knowledge base, in the
    background."""
    return JSONResponse(crawl.start_crawl(name, body.name, resume=body.resume,
                                          read_hash=body.read_hash), status_code=202)


@router.get("/knowledge-bases/{name}/default")
def api_v2_default_preview(name: str):
    """What making this knowledge base the default changes."""
    return JSONResponse(crawl.default_preview(name))


@router.put("/knowledge-bases/default")
def api_v2_make_default(body: DefaultToSet):
    """Make a knowledge base the one a report reads when its definition names
    none."""
    return JSONResponse(crawl.make_default(body.name))


# ---------------------------------------------------------------------------
# Looking at a knowledge base (ui_api.kb_browse)
# ---------------------------------------------------------------------------

@router.get("/knowledge-bases/{name}/overview")
def api_v2_kb_overview(name: str):
    """What a finished knowledge base holds, and what to notice about it."""
    from ui_api.kb_browse import overview_view
    return JSONResponse(overview_view(name))


@router.get("/knowledge-bases/{name}/papers")
def api_v2_kb_papers(name: str, search: str = "", source: str | None = None,
                     year_from: int | None = None, year_to: int | None = None,
                     field: str | None = None, value: str | None = None,
                     also_field: str | None = None, also_value: str | None = None,
                     with_claims: bool | None = None, seeds: bool | None = None,
                     not_in: str | None = None, sort: str = "relevance",
                     descending: bool = True, offset: int = 0, limit: int = 50):
    """A page of a knowledge base's papers, filtered and sorted."""
    from ui_api.kb_browse import papers_view
    return JSONResponse(papers_view(
        name, search=search, source=source, year_from=year_from, year_to=year_to, field=field,
        value=value, also_field=also_field, also_value=also_value,
        with_claims=with_claims, seeds=seeds, not_in=not_in, sort=sort,
        descending=descending, offset=offset, limit=limit))


@router.get("/knowledge-bases/{name}/papers/{paper_id}")
def api_v2_kb_paper(name: str, paper_id: str):
    """One paper of a knowledge base: its claims, the values read out of it,
    and the papers of the knowledge base it cites and is cited by."""
    from ui_api.kb_browse import paper_view
    return JSONResponse(paper_view(name, paper_id))


@router.get("/knowledge-bases/{name}/compare/{other}")
def api_v2_kb_compare(name: str, other: str):
    """How the knowledge base ``other`` differs from ``name``."""
    from ui_api.kb_browse import compare_view
    return JSONResponse(compare_view(name, other))


@router.get("/knowledge-bases/{name}/facets")
def api_v2_kb_facets(name: str, search: str = "", source: str | None = None,
                     year_from: int | None = None, year_to: int | None = None,
                     field: str | None = None, value: str | None = None,
                     also_field: str | None = None, also_value: str | None = None,
                     with_claims: bool | None = None, seeds: bool | None = None,
                     not_in: str | None = None):
    """The counts beside the filters of a knowledge base's paper list."""
    from ui_api.kb_browse import facets_view
    return JSONResponse(facets_view(
        name, search=search, source=source, year_from=year_from, year_to=year_to, field=field,
        value=value, also_field=also_field, also_value=also_value,
        with_claims=with_claims, seeds=seeds, not_in=not_in))


@router.get("/knowledge-bases/{name}/claims")
def api_v2_kb_claims(name: str, search: str = "", source: str | None = None,
                     field: str | None = None, value: str | None = None,
                     offset: int = 0, limit: int = 50):
    """A page of the claims read out of a knowledge base's papers."""
    from ui_api.kb_browse import claims_view
    return JSONResponse(claims_view(name, search=search, source=source, field=field, value=value,
                                    offset=offset, limit=limit))


@router.get("/knowledge-bases/{name}/value")
def api_v2_kb_value(name: str, field: str, value: str):
    """One value read out of a knowledge base's papers."""
    from ui_api.kb_browse import value_view
    return JSONResponse(value_view(name, field, value))


@router.get("/knowledge-bases/{name}/grid")
def api_v2_kb_grid(name: str, rows_field: str | None = None, cols_field: str | None = None,
                   rows: int = 30, cols: int = 12, sort: str | None = None,
                   evidence: list[str] | None = Query(default=None)):
    """Two kinds of value read out of a knowledge base's papers, side by side."""
    from ui_api.kb_browse import grid_view
    return JSONResponse(grid_view(name, rows_field, cols_field, rows=rows, cols=cols, sort=sort,
                                  evidence=evidence))


@router.get("/knowledge-bases/{name}/go-map")
def api_v2_kb_go_map(name: str):
    """The GO terms of a knowledge base where it placed them, with how many
    genes of each the papers name."""
    from ui_api.kb_browse import go_map_view
    return JSONResponse(go_map_view(name))


@router.get("/knowledge-bases/{name}/go-terms/{go_id}")
def api_v2_kb_go_term(name: str, go_id: str):
    """One GO term of a knowledge base: its genes the papers name, its cluster."""
    from ui_api.kb_browse import go_term_view
    return JSONResponse(go_term_view(name, go_id))
