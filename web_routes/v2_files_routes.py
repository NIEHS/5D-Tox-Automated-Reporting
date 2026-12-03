"""
web_routes/v2_files_routes.py — the new interface's "Study files" page
(module M2, docs/ui-redesign/modules/m2/).

  GET  /api/v2/studies/{id}/files   the study's files, what each one is, what
                                    the file check found, and which acts are
                                    allowed now
  POST /api/v2/studies/{id}/files   bring a batch of files in (multipart)
  POST /api/v2/studies/{id}/check   check the study's files (a stream of events)

A thin driver over ui_api.files (the read) and ui_api.files_acts (the acts).
The read changes nothing: it locates the study's folder without creating it,
re-scans nothing and writes nothing.

A published book's companion and a report over several studies are not
refused here.  Their data is not their own (R6), so the page answers with
``takes_files.allowed: false`` and the reason, and offers no act — a person
who opened the page needs to read why, and where the files belong instead.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from web_routes.v2_routes import V2Route

router = APIRouter(prefix="/api/v2", route_class=V2Route, tags=["v2"])

NDJSON = "application/x-ndjson"


@router.get("/studies/{dtxsid}/files")
def api_v2_files(dtxsid: str):
    """Everything the Study files page shows (ui_api.files.files_view): one row
    per file a person brought in with what it is taken to be, the file check's
    state and its findings in plain words, what the report would be built from,
    and each act with the reason when it is not allowed."""
    from ui_api.files import files_view
    return JSONResponse(files_view(dtxsid))


@router.post("/studies/{dtxsid}/files")
def api_v2_bring_in_files(dtxsid: str,
                          files: list[UploadFile] = File(default_factory=list),
                          answers: str | None = Form(default=None),
                          files_token: str | None = Form(default=None),
                          dry_run: bool = Form(default=False)):
    """Bring a batch of files into the study (ui_api.files_acts.bring_in).

    The batch is one act: every file is planned against the study as it stands,
    and while any of them waits on a person's answer nothing is written and the
    plan comes back (``answer_required``) with what each file would do.
    ``dry_run`` plans and carries nothing out.  ``answers`` is a JSON object of
    ``replace`` / ``copy_anyway`` / ``without_units`` to the names answered for;
    ``files_token`` is the study's files as the page last read them."""
    from ui_api.files_acts import answers_from, bring_in
    uploads = [(f.filename or "unnamed", f.file) for f in files]
    return JSONResponse(bring_in(dtxsid, uploads, answers=answers_from(answers),
                                 files_token=files_token, dry_run=dry_run))


class Classification(BaseModel):
    """What a person says one file is."""
    platform: str | None = None
    data_type: str = ""
    files_token: str | None = None


class Confirmation(BaseModel):
    """The files confirmed as the check read them; all of them when absent."""
    names: list[str] | None = None
    files_token: str | None = None


@router.put("/studies/{dtxsid}/files/{name}/classification")
def api_v2_state_classification(dtxsid: str, name: str, body: Classification):
    """Say what one file is (ui_api.files_acts.state_classification).

    The statement is kept with the study and applied on every later check, so
    a correction is never quietly reverted. A value the kind of file cannot
    hold — a study workbook of gene expression, a BMDExpress project of the
    study's own measurements — is refused with the reason."""
    from ui_api.files_acts import state_classification
    return JSONResponse(state_classification(
        dtxsid, name, body.platform, body.data_type, files_token=body.files_token))


class AnalysesStudy(BaseModel):
    study_number: str | None = None
    files_token: str | None = None


@router.put("/studies/{dtxsid}/files/{name}/analyses-study")
def api_v2_state_analyses_study(dtxsid: str, name: str, body: AnalysesStudy):
    """Choose which study's analyses a project of benchmark dose analyses
    holds for this study (ui_api.files_acts.state_analyses_study); a null
    study number takes the choice back."""
    from ui_api.files_acts import state_analyses_study
    return JSONResponse(state_analyses_study(dtxsid, name, body.study_number,
                                             files_token=body.files_token))


@router.delete("/studies/{dtxsid}/files/{name}/classification")
def api_v2_clear_classification(dtxsid: str, name: str, files_token: str | None = None):
    """Take back what a person said this file is
    (ui_api.files_acts.clear_classification). What the check read from the
    file's name stands until the files are checked again."""
    from ui_api.files_acts import clear_classification
    return JSONResponse(clear_classification(dtxsid, name, files_token=files_token))


@router.post("/studies/{dtxsid}/files/classification/confirm")
def api_v2_confirm_classifications(dtxsid: str, body: Confirmation):
    """Confirm what the check read, for the files nobody has spoken for
    (ui_api.files_acts.confirm_classifications). Nothing changes but who says
    it: the detected values are recorded as a person's word."""
    from ui_api.files_acts import confirm_classifications
    return JSONResponse(confirm_classifications(
        dtxsid, body.names, files_token=body.files_token))


@router.post("/studies/{dtxsid}/files/classification/guess")
def api_v2_guess_classifications(dtxsid: str):
    """Ask a language model what each data file is
    (ui_api.files_acts.guess_classifications). The guess is kept beside what
    the file check read and changes nothing about the study: a person confirms
    it or corrects it. Only names are sent — never a value, an animal or a
    dose. The file check asks for the guess itself; this asks again."""
    from ui_api.files_acts import guess_classifications
    return JSONResponse(guess_classifications(dtxsid))


@router.get("/studies/{dtxsid}/files/{name}/removal-preview")
def api_v2_removal_preview(dtxsid: str, name: str):
    """What removing this file would take with it (ui_api.files_acts.
    removal_dry_run): the file, everything written beside it, whether the
    dataset would be cleared, and that nothing is deleted. Reads the same
    listing the act uses, so the two cannot promise different things."""
    from ui_api.files_acts import removal_dry_run
    return JSONResponse(removal_dry_run(dtxsid, name))


@router.post("/studies/{dtxsid}/files/{name}/remove")
def api_v2_remove_file(dtxsid: str, name: str, files_token: str | None = Form(default=None)):
    """Take one file out of the study, with its companions
    (ui_api.files_acts.remove_file). Reversible on disk: the files move to
    `_removed/<time>/` rather than being deleted. This is the way out of a
    check that blocks — a duplicate, a project of two test articles, a file
    whose contents belong to another assay."""
    from ui_api.files_acts import remove_file
    return JSONResponse(remove_file(dtxsid, name, files_token=files_token))


class StartOver(BaseModel):
    """Starting the files over: the study's id, typed back."""
    confirm_id: str = ""
    files_token: str | None = None


@router.get("/studies/{dtxsid}/files/reset-preview")
def api_v2_reset_preview(dtxsid: str):
    """What starting the files over would take and what it would keep
    (ui_api.files_acts.reset_dry_run). Read from the same lists the act
    walks. Unlike removing one file, the data files are DELETED rather than
    kept, which the answer says in those words."""
    from ui_api.files_acts import reset_dry_run
    return JSONResponse(reset_dry_run(dtxsid))


@router.post("/studies/{dtxsid}/files/reset")
def api_v2_reset_files(dtxsid: str, body: StartOver):
    """Take every data file out of the study, and all that was made from them
    (ui_api.files_acts.reset_files). The study's id must be typed back: this
    is the one act of this page that destroys data outright."""
    from ui_api.files_acts import reset_files
    return JSONResponse(reset_files(dtxsid, confirm_id=body.confirm_id,
                                    files_token=body.files_token))


@router.post("/studies/{dtxsid}/check")
def api_v2_check_files(dtxsid: str):
    """Check the study's files against each other and against its workbook
    (ui_api.files_acts.start_check); a stream of events, since a large
    BMDExpress project takes about half a minute the first time it is read."""
    from ui_api.files_acts import start_check
    return StreamingResponse(start_check(dtxsid), media_type=NDJSON)
