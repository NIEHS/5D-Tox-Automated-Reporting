"""
metadata_service.app — the routes (see the package's docstring, ADR-0048).

    GET  /metadata/v1/health
    GET  /metadata/v1/vocabularies
    POST /metadata/v1/apply

A refusal is HTTP 422 with ``{"code", "message", "errors"}``; its words address
nobody.  The two codes are this project's: ``facts_invalid`` (a value outside
its vocabulary or format, an unknown field) and ``facts_contradict_record`` (a
statement that differs from what the data records; ``facts_contradict_workbook``
is the same refusal for a study workbook).  A refused call changes nothing: the
caller's description and provenance stand.
"""

from __future__ import annotations

import re

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

PREFIX = "/metadata/v1"
API_VERSION = 1

# The identifier a part of a test article is checked as (ui_api.vocabularies.id_patterns).
_TEST_ARTICLE_IDS = {"casrn": "casrn", "dsstox": "dtxsid"}
_TEST_ARTICLE_KEYS = ("name", "casrn", "dsstox", "synonyms")


class ApplyRequest(BaseModel):
    """One experiment's description, and fields from one source to lay over it."""

    description: dict = Field(default_factory=dict)
    provenance: dict = Field(default_factory=dict)
    fields: dict = Field(default_factory=dict)
    source: str
    # Check only: report what would happen, as for a call that is applied.
    dry_run: bool = False


def _refusal(code: str, message: str, errors: list[str]) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "errors": errors}, status_code=422)


def test_article_errors(value, current) -> list[str]:
    """Why a testArticle can't be stated: not an object of name/casrn/dsstox, or
    an identifier in another format.  A part the description already carries is
    not a new statement and is not checked."""
    from ui_api.vocabularies import id_patterns

    if value in (None, "", {}):
        return []
    if not isinstance(value, dict):
        return ["testArticle must be an object of name, casrn, dsstox"]
    errors = [f"testArticle.{k} is not a part of a test article"
              for k in sorted(set(value) - set(_TEST_ARTICLE_KEYS))]
    patterns = id_patterns()
    current = current if isinstance(current, dict) else {}
    for part, kind in _TEST_ARTICLE_IDS.items():
        given = value.get(part)
        if given in (None, "") or given == current.get(part):
            continue
        if not isinstance(given, str) or not re.fullmatch(patterns[kind]["pattern"], given):
            errors.append(f"testArticle.{part}={given!r}: {patterns[kind]['say']}")
    return errors


def vocabularies_payload() -> dict:
    """The vocabularies and identifier formats the interface serves, with what
    a caller needs to hold a description to them: the fields that are free
    text, and each provenance source's authority."""
    from bmdx_pipe import metadata_authority as authority
    from ui_api.vocabularies import vocabularies_payload as served

    return {
        "api_version": API_VERSION,
        **served(),
        "free_fields": list(authority.FREE_FIELDS),
        "sources": {name: authority.LEVEL_NAMES[rank] for name, rank in authority.SOURCES.items()},
        "authority_order": [authority.LEVEL_NAMES[r] for r in
                            (authority.RECORDED, authority.STATED, authority.INFERRED, authority.UNKNOWN)],
    }


def apply(request: ApplyRequest) -> dict | JSONResponse:
    """Check ``request.fields`` and lay them over the description under the
    authority order.  Returns the new description and provenance, or a refusal."""
    from bmdx_pipe import metadata_authority as authority

    if request.source not in authority.SOURCES:
        return _refusal("facts_invalid",
                        "The source of these values is not one this service knows, so nothing was changed.",
                        [f"source={request.source!r}; the sources are {sorted(authority.SOURCES)}"])

    fields, errors = authority.canonical_fields(request.fields, request.description)
    errors += test_article_errors(request.fields.get("testArticle"),
                                  request.description.get("testArticle"))
    if errors:
        return _refusal(
            "facts_invalid",
            "Some of what was given about the experiment can't be used, so nothing was changed. "
            "Each problem is listed: a value that isn't one of the choices offered, an identifier "
            "in another format, or a field an experiment's description doesn't have.",
            errors)

    outcome = authority.lay_over(request.description, request.provenance, fields, request.source)
    if outcome.refused:
        return _refusal(
            "facts_contradict_record",
            "Some of what was given about the experiment contradicts what its data records, so "
            "nothing was changed. The data's own record stands; each fact is listed with what "
            "the record says. Facts the data doesn't record can still be stated.",
            outcome.contradictions)

    return {
        "description": outcome.description,
        "provenance": outcome.provenance,
        "changed": outcome.changed,
        "kept": outcome.kept,
        "applied": not request.dry_run,
    }


def create_app() -> FastAPI:
    app = FastAPI(title="rlm-bmdx metadata service", version=str(API_VERSION),
                  docs_url=f"{PREFIX}/docs", openapi_url=f"{PREFIX}/openapi.json")

    @app.get(f"{PREFIX}/health")
    def health() -> dict:
        return {"ok": True, "service": "rlm-bmdx metadata", "api_version": API_VERSION}

    @app.get(f"{PREFIX}/vocabularies")
    def get_vocabularies() -> dict:
        return vocabularies_payload()

    @app.post(f"{PREFIX}/apply")
    def post_apply(request: ApplyRequest):
        return apply(request)

    return app


app = create_app()
