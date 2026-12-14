"""
web_routes/v2_writing_routes.py — the Written sections page and its Citations
tab (the demo path, docs/ui-redesign/modules/demo/spec.md §4 S3 and S4).

  GET  /api/v2/studies/{id}/writing                    the written parts, each marked built from
                                                       the data or written by a model
  GET  /api/v2/studies/{id}/writing/{part}             one part: its text and what the model was given
  GET  /api/v2/studies/{id}/references                 where the citation check stands, the reference
                                                       list it derived, the sources not listed
  POST /api/v2/studies/{id}/citations/check            check the citations of the report as it is
                                                       presented and record the result (event stream)
  POST /api/v2/studies/{id}/writing/background         write the Background (a run's event stream)
  POST /api/v2/studies/{id}/writing/summary            have the model word the Summary (event stream)
  POST /api/v2/studies/{id}/writing/summary/runs/{run_id}/use
                                                       take a Summary run's text into the report

Thin drivers over ui_api.writing, ui_api.writing_references (the reads, free
of side effects) and ui_api.writing_acts (the acts). Every failure is the
§4.2 envelope. The two long acts answer NDJSON (MODULES.md §4.4): a refusal
known before the work starts is an ordinary error answer; after that the
stream ends with ``result`` or ``error``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi import APIRouter
from pydantic import BaseModel
from fastapi.responses import JSONResponse, StreamingResponse

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2", "writing"])


def _ndjson(events: Iterator[dict]) -> StreamingResponse:
    """A run's events, one JSON object per line."""
    def lines():
        for event in events:
            yield json.dumps(event, ensure_ascii=False, default=str) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/studies/{dtxsid}/writing")
def api_v2_writing(dtxsid: str):
    """The written parts of a report or a study (ui_api.writing.writing_overview)."""
    from ui_api.writing import writing_overview
    return JSONResponse(writing_overview(dtxsid))


@router.get("/studies/{dtxsid}/writing/{part}")
def api_v2_writing_part(dtxsid: str, part: str):
    """One written part in full (ui_api.writing.writing_part)."""
    from ui_api.writing import writing_part
    return JSONResponse(writing_part(dtxsid, part))


@router.get("/studies/{dtxsid}/writing/results/tables/{key}")
def api_v2_table_as_printed(dtxsid: str, key: str):
    """One results table as the report prints it, with the sentences printed
    with it (ui_api.writing_tables.table_as_printed)."""
    from ui_api.writing_tables import table_as_printed
    return JSONResponse(table_as_printed(dtxsid, key))


@router.get("/studies/{dtxsid}/references")
def api_v2_references(dtxsid: str):
    """Where the citation check stands, the reference list it derived and the
    recorded sources not listed (ui_api.writing_references.references)."""
    from ui_api.writing_references import references
    return JSONResponse(references(dtxsid))


@router.post("/studies/{dtxsid}/citations/check")
def api_v2_check_citations(dtxsid: str):
    """Check the report's citations as it is presented and record the result
    (ADR-0038); answers a run's events."""
    from ui_api.writing_acts import check_citations
    return _ndjson(check_citations(dtxsid))


class SourceToAdd(BaseModel):
    """A source a person adds: its kind and the parts of its entry."""
    kind: str
    authors: str | list[str] | None = None
    title: str | None = None
    container: str | None = None
    year: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    doi: str | None = None
    url: str | None = None
    text: str | None = None
    # the name text already cites it by, for a citation that named no source
    slug: str | None = None


@router.post("/studies/{dtxsid}/sources")
def api_v2_add_source(dtxsid: str, body: SourceToAdd):
    """Record a source a person adds, so that text can cite it."""
    from ui_api.writing_acts import add_source
    return JSONResponse(add_source(dtxsid, body.model_dump()))


class CitationToPlace(BaseModel):
    """A citation a person places: the part, one of its sentences, the source."""
    part: str
    sentence: str
    slug: str


@router.post("/studies/{dtxsid}/citations/placed")
def api_v2_place_citation(dtxsid: str, body: CitationToPlace):
    """Cite a source at a sentence of a written part."""
    from ui_api.writing_acts import place_citation
    return JSONResponse(place_citation(dtxsid, body.part, body.sentence, body.slug))


@router.delete("/studies/{dtxsid}/citations/placed/{placement_id}")
def api_v2_remove_placed_citation(dtxsid: str, placement_id: str):
    """Take back a citation a person placed."""
    from ui_api.writing_acts import remove_placed_citation
    return JSONResponse(remove_placed_citation(dtxsid, placement_id))


@router.get("/studies/{dtxsid}/references/validation")
def api_v2_reference_validation(dtxsid: str):
    """Where a person's validation of the report's references stands."""
    from ui_api.reference_validation import validation
    return JSONResponse(validation(dtxsid))


class ReferenceVerdict(BaseModel):
    """A person's verdict on a reference, or on one sentence that cites it."""
    slug: str
    verdict: str
    sentence: str | None = None
    note: str | None = None
    #: "chemical": the verdict is on whether a source that does not name the
    #: test article is rightly cited for this chemical
    question: str | None = None


@router.put("/studies/{dtxsid}/references/verdicts")
def api_v2_give_reference_verdict(dtxsid: str, body: ReferenceVerdict):
    """Record a verdict on a reference or on a sentence that cites it."""
    from ui_api.reference_validation import give_verdict
    return JSONResponse(give_verdict(dtxsid, body.slug, body.verdict,
                                     sentence=body.sentence, note=body.note,
                                     question=body.question))


@router.delete("/studies/{dtxsid}/references/verdicts/{slug}")
def api_v2_take_back_reference_verdict(dtxsid: str, slug: str, sentence: str | None = None,
                                       question: str | None = None):
    """Take back a verdict on a reference, or (``sentence``) on one sentence,
    or (``question``) on its use for this chemical."""
    from ui_api.reference_validation import take_back_verdict
    return JSONResponse(take_back_verdict(dtxsid, slug, sentence=sentence, question=question))


@router.get("/studies/{dtxsid}/coherence")
def api_v2_coherence(dtxsid: str):
    """Where the check that the report's sections agree with each other stands,
    and what it found."""
    from ui_api.coherence import coherence
    return JSONResponse(coherence(dtxsid))


@router.post("/studies/{dtxsid}/coherence/check")
def api_v2_check_coherence(dtxsid: str):
    """Have a model read the report as printed and list the statements that
    contradict each other."""
    from ui_api.coherence import run_check
    return JSONResponse(run_check(dtxsid))


class CoherenceAnswer(BaseModel):
    """Why the two statements of a finding stand as written."""
    note: str | None = None


@router.put("/studies/{dtxsid}/coherence/findings/{finding}/answer")
def api_v2_answer_coherence(dtxsid: str, finding: str, body: CoherenceAnswer):
    """Record a person's answer to a finding of the coherence check."""
    from ui_api.coherence import give_answer
    return JSONResponse(give_answer(dtxsid, finding, body.note))


@router.delete("/studies/{dtxsid}/coherence/findings/{finding}/answer")
def api_v2_take_back_coherence_answer(dtxsid: str, finding: str):
    """Take back an answer to a finding of the coherence check."""
    from ui_api.coherence import take_back_answer
    return JSONResponse(take_back_answer(dtxsid, finding))


@router.post("/studies/{dtxsid}/references/{slug}/reading")
def api_v2_ask_reference_reading(dtxsid: str, slug: str):
    """Ask a language model to read the sentences citing one reference against
    the source's text: a suggestion for the person validating, not a verdict."""
    from ui_api.reference_validation import ask_model
    return JSONResponse(ask_model(dtxsid, slug))


@router.post("/studies/{dtxsid}/writing/background")
def api_v2_write_background(dtxsid: str):
    """Write the Background and save it as a draft; answers a run's events."""
    from ui_api.writing_acts import write_background
    return _ndjson(write_background(dtxsid))


@router.post("/studies/{dtxsid}/writing/summary")
def api_v2_run_summary(dtxsid: str):
    """Have the model word the Summary; the run is kept, the report's Summary
    is not changed. Answers a run's events."""
    from ui_api.writing_acts import run_summary
    return _ndjson(run_summary(dtxsid))


@router.post("/studies/{dtxsid}/writing/summary/runs/{run_id}/use")
def api_v2_use_summary_run(dtxsid: str, run_id: str):
    """Make a recorded Summary run's text the report's Summary section."""
    from ui_api.writing_acts import use_summary_run
    return JSONResponse(use_summary_run(dtxsid, run_id))
