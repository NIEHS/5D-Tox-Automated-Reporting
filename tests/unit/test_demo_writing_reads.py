"""ui_api.writing and ui_api.writing_references: the written parts of a
report, who wrote each, what the model was given, and the reference list (the
demo path, spec §4 S3 and S4).

Small fake sessions in a scratch SESSIONS_DIR: a report over one study, with
a Background, and the study with its Process results. No model and no network:
the knowledge base is a small database made here.
"""

import json
import os
import re

import pytest

REPORT = "DTXSID0000555"
STUDY = f"{REPORT}_rat"
PAPER_A, PAPER_B = "a" * 40, "b" * 40


def _write(folder, name, content="{}", mtime=None):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _pool():
    return [{"token": "P1", "paper_id": PAPER_A, "title": "Nrf2 in the liver", "year": 2021,
             "venue": "Tox Sci", "doi": "10.1000/a", "citation_count": 12, "genes": ["NFE2L2"]},
            {"token": "P2", "paper_id": PAPER_B, "title": "Heme oxygenase", "year": 2019,
             "venue": "Redox", "doi": "10.1000/b", "citation_count": 3, "genes": ["HMOX1"]}]


@pytest.fixture
def store(sessions_dir):
    report = sessions_dir / REPORT
    _write(report, "studies.json", {"rat": STUDY})
    _write(report, "identity.json", {"name": "Testane", "casrn": "50-00-0"})
    _write(report, "background.json", {
        "paragraphs": ["Testane is a solvent [1]. It is a liver toxicant [1, 2].",
                       "Its limit is 5 ppm [7]."],
        "references": ["[1] PubChem Compound 1 (database). https://pubchem.example/1",
                       "[2] ATSDR Profile for Testane (government report). https://atsdr.example/t"],
        "citation_report": {"inventory_size": 2, "cited": [1, 2], "unresolved_count": 1,
                            "issues": [{"where": "background", "token": "[7]",
                                        "issue": "unresolved_citation",
                                        "sentence": "Its limit is 5 ppm [7]."}]},
        "abstract_background": "Testane is a solvent.", "model_used": "model-x",
        "approved": False, "version": 1})

    study = sessions_dir / STUDY
    _write(study, "identity.json", {"name": "Testane", "casrn": "50-00-0", "abbreviation": "TST"})
    _write(study, "_cache_methods_h1.json", {
        "sections": [
            {"key": "study_design", "heading": "Study Design", "level": 2, "paragraphs": ["Built."]},
            {"key": "clinical_obs", "heading": "Clinical Observations", "level": 2,
             "paragraphs": ["Worded."]}],
        "context": {"chemical_name": "Testane", "species": "rat", "dose_unit": "ppm"},
        "model_used": "model-m"})
    _write(study, "_cache_apical_narrative_h1.json",
           {"paragraphs": ["The liver was the target."], "model_used": "model-a"})
    _write(study, "bm2_body-weight.json", {
        "title": "Body Weight", "caption": "Body weights", "narrative": ["Weights fell."],
        "approved": False, "source": "generated", "version": 1})
    _write(study, "summary.json", {"paragraphs": ["Facts by rule."], "source": "generated",
                                   "approved": False, "version": 1})
    _write(study, "_cache_genomics_h1.json", {"liver_male": {}})
    # An older interpretation of the same organ and sex: the newer one is current.
    _write(study, "_cache_interpretation_liver_male_zzz.json", {
        "context_text": "OLD", "reference_pool": _pool(), "gene_set_narrative": ["Old text."],
        "gene_narrative": [], "model_used": "model-old"}, mtime=1_000_000_000)
    _write(study, "_cache_interpretation_liver_male_aaa.json", {
        "context_text": "=== DOSE-RESPONSE SUMMARY ===\n12 responsive genes",
        "reference_pool": _pool(),
        "knowledge_base": {"name": "kb-test", "sha256": "f" * 64},
        "gene_set_narrative": ["Nrf2 was activated [P1]. Oxidative stress followed [P1, P2]. "
                               "An invented claim [P9]."],
        "gene_narrative": ["HMOX1 rose [P2]."],
        "model_used": "model-g",
        "unresolved_citations": [{"kind": "gene_set", "organ": "liver", "sex": "male",
                                  "issue": "unresolved_citation", "tokens": ["P9"],
                                  "sentences": ["An invented claim [P9]."]}]},
        mtime=2_000_000_000)
    _write(study, "knowledge_base.json", {"name": "kb-test", "sha256": "f" * 64})
    return sessions_dir


@pytest.fixture
def kb(tmp_path, monkeypatch):
    """A knowledge base with the statements extracted from one of the papers."""
    import duckdb
    from knowledge_base import registry

    path = tmp_path / "kb.duckdb"
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE paper_claims (paper_id VARCHAR, claim VARCHAR)")
    con.execute("INSERT INTO paper_claims VALUES (?, ?), (?, ?)",
                [PAPER_A, "Nrf2 protects the liver.", PAPER_A, "Nrf2 induces NQO1."])
    con.close()
    monkeypatch.setattr(registry, "kb_or_none", lambda dtxsid, needs=None: {
        "name": "kb-test", "path": path, "sha256": "f" * 64})
    monkeypatch.setattr(registry, "db_path", lambda name: path)
    return path


def _checked(store, passed=True):
    """The record of a citation check made on the report as it stands
    (rendering.citations_validate), as the check writes it."""
    from rendering.citations_validate import NOT_JUDGED, RECORD_FILE
    from rendering.kept_render import content_fingerprint

    record = {
        "dtxsid": REPORT, "view": "bookshelf", "checked_at": "2026-11-20T18:00:00Z",
        "checked_by": None, "network": True, "tracked": True, "passed": passed,
        "content_fingerprint": content_fingerprint(REPORT), "print_fingerprint": "p" * 32,
        "counts": {"citations": 3, "cited_sources": 2, "listed": 2, "recorded_sources": 3,
                   "errors": 0 if passed else 1, "warnings": 1, "notes": 1},
        "findings": ([] if passed else [{
            "severity": "error", "code": "no_source",
            "message": "The text cites number 7, which its writer's list does not have.",
            "slug": "unknown-7", "sentences": ["Its limit is 5 ppm."]}]) + [
            {"severity": "warning", "code": "address_not_checked",
             "message": "The address of [1] PubChem Compound 1 (database) could not be reached "
                        "from this machine, so it was not checked: https://pubchem.example/1",
             "slug": "sbg"},
            {"severity": "note", "code": "cited_by_unprinted_text",
             "message": "1 recorded source is cited only by text this report does not print.",
             "slugs": ["spb"]}],
        "references": [
            {"number": 1, "slug": "sbg", "kind": "website", "origin": "background",
             "entry": "PubChem Compound 1 (database). https://pubchem.example/1",
             "text": "PubChem Compound 1 (database).", "url": "https://pubchem.example/1",
             "cited": 2, "sentences": ["Testane is a solvent.", "It is a liver toxicant."],
             "address_state": "not_reached"},
            {"number": 2, "slug": "spa", "kind": "paper", "origin": "knowledge_base",
             "knowledge_base": "kb-test", "paper_id": PAPER_A,
             "entry": "Able B. Nrf2 in the liver. Tox Sci. 2021. https://doi.org/10.1000/a",
             "title": "Nrf2 in the liver", "container": "Tox Sci", "year": 2021,
             "doi": "10.1000/a", "url": "https://doi.org/10.1000/a", "genes": ["NFE2L2"],
             "cited": 1, "sentences": ["Nrf2 was activated."], "doi_state": "registered"}],
        "not_listed": [
            {"slug": "spb", "kind": "paper", "origin": "knowledge_base",
             "knowledge_base": "kb-test", "paper_id": PAPER_B,
             "entry": "Heme oxygenase. Redox. 2019. https://doi.org/10.1000/b",
             "title": "Heme oxygenase", "container": "Redox", "year": 2019,
             "doi": "10.1000/b", "url": "https://doi.org/10.1000/b", "genes": ["HMOX1"],
             "reason": "unprinted_text"}],
        "not_judged": list(NOT_JUDGED),
    }
    _write(store / REPORT, RECORD_FILE, record)
    return record


def _snapshot(root):
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*"))}


# ---------------------------------------------------------------------------
# The overview
# ---------------------------------------------------------------------------

def test_a_report_lists_its_background_and_each_studys_parts(store):
    from ui_api.writing import writing_overview

    before = _snapshot(store)
    out = writing_overview(REPORT)
    assert _snapshot(store) == before                       # reading changes nothing

    assert out["kind"] == "report"
    assert [(p["key"], p["written_by"], p["model"]) for p in out["parts"]] == [
        ("background", "model", "model-x")]
    [study] = out["studies"]
    assert (study["key"], study["id"], study["exists"]) == ("rat", STUDY, True)
    assert [(p["key"], p["written_by"]) for p in study["parts"]] == [
        ("methods", "mixed"), ("results", "data"), ("bmd_summary", "model"),
        ("genomics_liver_male", "model"), ("summary", "data")]
    methods = study["parts"][0]
    assert [(s["key"], s["written_by"]) for s in methods["subsections"]] == [
        ("study_design", "data"), ("clinical_obs", "model")]
    assert [g["title"] for g in out["api_page"]] == [
        "Written sections and their prompts", "Citations and the literature behind them"]
    assert all(g["href"].startswith("/docs#/") for g in out["api_page"])
    assert out["check_says"].startswith("The check establishes that a citation points at a source.")


def test_what_is_recorded_is_flagged_per_part(store):
    from ui_api.writing import writing_overview

    out = writing_overview(REPORT)
    parts = {p["key"]: p for p in out["studies"][0]["parts"]}
    assert out["parts"][0]["recorded"]["prompt"] == "not_recorded"       # no run kept
    assert parts["methods"]["recorded"] == {
        "prompt": "rebuilt", "inputs": "recorded", "say": parts["methods"]["recorded"]["say"]}
    assert parts["bmd_summary"]["recorded"]["prompt"] == "not_recorded"
    assert parts["bmd_summary"]["recorded"]["inputs"] == "not_recorded"
    assert parts["genomics_liver_male"]["recorded"]["inputs"] == "recorded"
    assert parts["results"]["recorded"] is None and parts["summary"]["recorded"] is None


def test_a_study_of_a_report_points_at_the_report_for_the_background(store):
    from ui_api.writing import writing_overview

    out = writing_overview(STUDY)
    assert out["kind"] == "member"
    assert "background" not in [p["key"] for p in out["parts"]]
    assert out["report"] == {"id": REPORT, "part": {"key": "background", "title": "Background"}}


def test_acts_are_offered_wherever_the_act_would_be_done(store):
    """Until 2026-11-25 the page offered them only on a demo pair's live copy;
    every step is now done in the interface on a real study."""
    from ui_api.writing import writing_overview

    acts = writing_overview(REPORT)["acts"]
    assert acts["background"] == {"allowed": True, "say": None}
    # A Summary is each study's, never the report's: refused for that reason alone.
    assert acts["summary"]["allowed"] is False and "each study" in acts["summary"]["say"]


# ---------------------------------------------------------------------------
# One part
# ---------------------------------------------------------------------------

def test_a_background_with_no_recorded_run_says_not_recorded(store):
    from ui_api.writing import writing_part

    part = writing_part(REPORT, "background")
    [prompt] = part["given"]
    assert (prompt["record"], prompt["text"]) == ("not_recorded", None)
    assert part["text"][0]["paragraphs"][0].startswith("Testane is a solvent")
    assert part["citation_check"]["untraced"] == 1 and part["citation_check"]["removed"] is False
    assert part["citation_check"]["items"][0]["token"] == "[7]"


def test_a_background_written_by_a_recorded_run_shows_the_prompt_as_sent(store):
    from ui_api.writing import writing_overview, writing_part

    section = json.loads((store / REPORT / "background.json").read_text())
    _write(store / REPORT, "narrative_runs/background/r20261118T120000-abc123.json", {
        "run_id": "r20261118T120000-abc123", "at": "2026-11-18T12:00:00Z",
        "prompt": {"system": "Be exact.", "user": "Write about Testane."},
        "paragraphs": section["paragraphs"], "section_version": 1})
    part = writing_part(REPORT, "background")
    [prompt] = part["given"]
    assert prompt["record"] == "as_sent"
    assert "Be exact." in prompt["text"] and "Write about Testane." in prompt["text"]
    assert part["run"]["run_id"] == "r20261118T120000-abc123"
    assert writing_overview(REPORT)["parts"][0]["recorded"]["prompt"] == "as_sent"
    # A run whose text is not the section's text is not its record.
    section["paragraphs"] = ["Edited since."]
    _write(store / REPORT, "background.json", section)
    assert writing_part(REPORT, "background")["given"][0]["record"] == "not_recorded"


def test_methods_show_the_facts_as_recorded_and_the_prompt_as_rebuilt(store, monkeypatch):
    import narrative.methods_prompt as methods_prompt
    from ui_api.writing import writing_part

    monkeypatch.setattr(methods_prompt, "build_methods_prompt", lambda ctx: ("SYS", f"USER {ctx.species}"))
    part = writing_part(STUDY, "methods")
    assert [(b["key"], b["written_by"]) for b in part["text"]] == [
        ("study_design", "data"), ("clinical_obs", "model")]
    facts, prompt = part["given"]
    assert facts["record"] == "recorded" and "species: rat" in facts["text"]
    assert prompt["record"] == "rebuilt" and "USER rat" in prompt["text"]
    assert "not recorded" in prompt["say"]

    def broken(ctx):
        raise RuntimeError("no profile")
    monkeypatch.setattr(methods_prompt, "build_methods_prompt", broken)
    prompt = writing_part(STUDY, "methods")["given"][1]
    assert (prompt["record"], prompt["text"]) == ("not_recorded", None)


def test_the_interpretation_served_is_the_current_one_with_its_inputs(store):
    from ui_api.writing import writing_part

    part = writing_part(STUDY, "genomics_liver_male")
    assert part["model"] == "model-g"                       # the newer file, not the older
    context, whole = part["given"]
    assert context["record"] == "as_sent" and context["text"].startswith("=== DOSE-RESPONSE")
    assert (whole["record"], whole["text"]) == ("not_recorded", None)
    assert part["knowledge_base"] == {"name": "kb-test", "sha256": "f" * 64}
    assert [(p["token"], p["cited"]) for p in part["papers_offered"]] == [("P1", True), ("P2", True)]
    assert part["text"][0]["paragraphs"][0].count("[P1") == 2   # as the model wrote it
    check = part["citation_check"]
    assert (check["untraced"], check["removed"]) == (1, True)
    assert check["items"][0] == {"token": "[P9]", "sentence": "An invented claim [P9].",
                                 "what": check["items"][0]["what"]}


def test_the_model_paragraphs_of_the_bmd_summary_have_no_recorded_prompt(store):
    from ui_api.writing import writing_part

    part = writing_part(STUDY, "bmd_summary")
    assert part["model"] == "model-a" and part["text"][0]["paragraphs"] == ["The liver was the target."]
    assert [(g["record"], g["text"]) for g in part["given"]] == [("not_recorded", None)]


def test_results_are_built_from_the_data(store):
    from ui_api.writing import writing_part

    part = writing_part(STUDY, "results")
    assert part["written_by"] == "data" and part["given"] == [] and part["model"] is None
    assert part["text"] == [{"key": "bm2_body-weight", "heading": "Body Weight",
                             "written_by": "data", "caption": "Body weights",
                             "paragraphs": ["Weights fell."]}]


def test_a_summary_built_by_rule_is_not_called_the_models(store):
    from ui_api.writing import writing_part

    part = writing_part(STUDY, "summary")
    assert part["written_by"] == "data" and part["runs"] == []
    assert part["given"][0]["record"] == "not_recorded"
    assert part["unmatched_numbers"] is None
    template = part["given"][-1]
    assert template["record"] == "recorded" and template["text"].startswith("---")
    assert part["template"]["version"] == 1


def test_a_summary_taken_from_a_run_shows_that_runs_prompt_and_numbers(store):
    from ui_api.writing import writing_part

    run = {"run_id": "r20261118T130000-def456", "at": "2026-11-18T13:00:00Z",
           "template_version": 1,
           "prompt": {"system": "S", "user": "U", "model": "model-s"},
           "paragraphs": ["Worded by the model, 12.5 ppm."], "unmatched_numbers": ["12.5"]}
    _write(store / STUDY, f"narrative_runs/summary/{run['run_id']}.json", run)
    _write(store / STUDY, "summary.json", {
        "paragraphs": run["paragraphs"], "source": "model", "approved": False, "version": 2,
        "run_id": run["run_id"], "template_version": 1, "model_used": "model-s"})
    part = writing_part(STUDY, "summary")
    assert part["written_by"] == "model" and part["recorded"]["prompt"] == "as_sent"
    assert part["given"][0]["record"] == "as_sent" and "U" in part["given"][0]["text"]
    assert part["unmatched_numbers"] == ["12.5"]
    [served] = part["runs"]
    assert served["in_use"] is True and served["model"] == "model-s"


def test_an_unknown_part_and_a_part_of_the_wrong_session_are_refused(store):
    from ui_api.refusals import explain
    from ui_api.studies import StudyRefusal
    from ui_api.writing import writing_part

    for session, part in ((STUDY, "background"), (REPORT, "methods"), (STUDY, "nothing")):
        with pytest.raises(StudyRefusal) as e:
            writing_part(session, part)
        assert explain(e.value)["error"]["code"] == "writing_part_not_found"
    with pytest.raises(StudyRefusal) as e:
        writing_part("DTXSID0000999", "background")
    assert e.value.code == "study_not_found"


# ---------------------------------------------------------------------------
# The reference list
# ---------------------------------------------------------------------------

def test_before_a_check_there_is_no_list_and_the_writers_check_is_served(store, kb):
    from ui_api.writing_references import CHECK_SAYS, references

    before = _snapshot(store)
    out = references(REPORT)
    assert _snapshot(store) == before

    assert out["check_says"] == CHECK_SAYS == (
        "The check establishes that a citation points at a source. It does not judge "
        "whether the source supports the sentence.")
    # The list is derived from what the report prints: nothing is shown
    # before the citations are checked, and the answer says so.
    printed = out["printed"]
    assert printed["state"] == "not_checked" and "have not been checked" in printed["say"]
    # The check reads the report as presented: it is not offered before the
    # report can be shown (its study has not been processed), and says so.
    assert printed["act"]["allowed"] is False
    assert "has not been processed" in printed["act"]["say"]
    assert printed["findings"] == [] and len(printed["not_judged"]) == 4
    assert out["entries"] == [] and out["not_listed"] == []

    # What the models cited against the sources supplied to them is recorded
    # with the texts, so it is served whether or not the report was checked.
    check = out["check"]
    assert (check["untraced"], check["removed"]) == (2, 1)
    by_where = {p["where"]: p for p in check["parts"]}
    assert by_where["background"]["removed"] is False and by_where["background"]["untraced"] == 1
    assert by_where["interpretations"]["items"][0]["token"] == "[P9]"
    assert out["knowledge_bases"] == [{"study": "rat", "study_id": STUDY, "name": "kb-test",
                                       "recorded_name": "kb-test", "same": True, "usable": True}]


def test_the_list_is_the_last_checks_with_what_cites_each_entry(store, kb):
    from ui_api.writing_references import references

    _checked(store)
    before = _snapshot(store)
    out = references(REPORT)
    assert _snapshot(store) == before

    printed = out["printed"]
    assert printed["state"] == "passed"
    assert "checked on the report as it stands (2026-11-20 at 18:00): no error." in printed["say"]
    assert "1 check could not be made or needs a look" in printed["say"]
    assert [(f["severity"], f["code"]) for f in printed["findings"]] == [
        ("warning", "address_not_checked"), ("note", "cited_by_unprinted_text")]
    assert all(f["say"] for f in printed["findings"])

    assert [(e["n"], e["kind"], e["listed"]) for e in out["entries"]] == [
        (1, "background_source", True), (2, "paper", True)]
    first = out["entries"][0]
    assert first["text"] == "PubChem Compound 1 (database)." and first["url"] == "https://pubchem.example/1"
    assert first["entry"] == "PubChem Compound 1 (database). https://pubchem.example/1"
    assert first["cited"] == 2 and first["checked"] == "not_reached"
    assert first["cited_in"][0]["sentences"] == ["Testane is a solvent.", "It is a liver toxicant."]
    assert first["statements"] is None                     # not a paper of the knowledge base
    paper = out["entries"][1]
    assert (paper["title"], paper["doi"], paper["genes"]) == ("Nrf2 in the liver", "10.1000/a", ["NFE2L2"])
    assert paper["url"] == "https://doi.org/10.1000/a" and paper["knowledge_base"] == "kb-test"
    assert paper["statements"] == ["Nrf2 protects the liver.", "Nrf2 induces NQO1."]
    assert paper["checked"] == "registered" and paper["why_not_listed"] is None

    # A recorded source the report does not list, with the reason.
    idle = out["not_listed"]
    assert [(e["n"], e["listed"], e["title"]) for e in idle] == [(None, False, "Heme oxygenase")]
    assert idle[0]["why_not_listed"].startswith("Cited only by text this report does not print")
    assert idle[0]["statements"] == []                     # a paper with no statement extracted


def test_a_change_after_the_check_shows_it_out_of_date_and_a_failed_check_says_so(store, kb):
    from ui_api.writing_references import references

    _checked(store, passed=False)
    failed = references(REPORT)["printed"]
    assert failed["state"] == "failed" and "found 1 error" in failed["say"]
    assert failed["findings"][0]["sentences"] == ["Its limit is 5 ppm."]

    _checked(store)
    _write(store / STUDY, "summary.json", {"paragraphs": ["Changed."], "approved": False})
    out = references(REPORT)
    assert out["printed"]["state"] == "out_of_date"
    assert "changed after its citations were checked" in out["printed"]["say"]
    # What is shown is the result as it was then.
    assert [e["n"] for e in out["entries"]] == [1, 2]


def test_a_study_of_a_report_is_pointed_at_the_reports_list(store, kb):
    from ui_api.writing_references import references

    out = references(STUDY)
    assert out["report"] == {"id": REPORT}
    assert out["printed"] is None and out["entries"] == [] and out["not_listed"] == []
    assert [p["where"] for p in out["check"]["parts"]] == ["interpretations"]


def test_without_a_knowledge_base_the_statements_are_absent_not_empty(store, monkeypatch):
    from knowledge_base import registry
    from ui_api.writing_references import references

    def unreadable(name):
        raise registry.KnowledgeBaseError(f"no knowledge base named {name!r}")

    monkeypatch.setattr(registry, "kb_or_none", lambda dtxsid, needs=None: None)
    monkeypatch.setattr(registry, "db_path", unreadable)
    _checked(store)
    out = references(REPORT)
    assert out["entries"][1]["statements"] is None
    assert out["knowledge_bases"][0]["usable"] is False


def test_the_check_is_offered_on_a_report_and_refused_on_a_study_of_one(store, kb):
    from ui_api.studies import StudyRefusal
    from ui_api.writing_acts import check_citations

    with pytest.raises(StudyRefusal) as refused:
        check_citations(STUDY)
    assert refused.value.code == "citations_are_the_reports"
    with pytest.raises(StudyRefusal) as refused:
        check_citations(REPORT)                      # its study has not been processed
    assert refused.value.code == "citations_no_report_yet"


# ---------------------------------------------------------------------------
# The routes, and the wording
# ---------------------------------------------------------------------------

def test_the_routes_answer_and_refuse_in_the_envelope(store, kb):
    from fastapi.testclient import TestClient
    from web_routes.background_server import app

    client = TestClient(app)
    assert client.get(f"/api/v2/studies/{REPORT}/writing").json()["kind"] == "report"
    assert client.get(f"/api/v2/studies/{STUDY}/writing/summary").json()["key"] == "summary"
    assert client.get(f"/api/v2/studies/{REPORT}/references").json()["printed"]["state"] == "not_checked"
    not_here = client.post(f"/api/v2/studies/{STUDY}/citations/check")
    assert not_here.status_code == 409
    assert not_here.json()["error"]["code"] == "citations_are_the_reports"
    missing = client.get(f"/api/v2/studies/{STUDY}/writing/nothing")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "writing_part_not_found"
    gone = client.get("/api/v2/studies/DTXSID0000999/references")
    assert gone.status_code == 404 and gone.json()["error"]["code"] == "study_not_found"


SECOND_PERSON = re.compile(r"\b(you|your|yours|yourself)\b", re.I)


def _says(node, found=None):
    """Every text the interface shows as its own words (not the report's)."""
    found = [] if found is None else found
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str) and (key.endswith(("say", "says")) or key in ("title", "what")):
                found.append(value)
            else:
                _says(value, found)
    elif isinstance(node, list):
        for item in node:
            _says(item, found)
    return found


def test_the_wording_addresses_nobody(store, kb):
    from ui_api.refusals import STUDY_REFUSALS
    from ui_api.writing import writing_overview, writing_part
    from ui_api.writing_references import references

    _checked(store, passed=False)
    served = [writing_overview(REPORT), writing_overview(STUDY), references(REPORT),
              references(STUDY), writing_part(REPORT, "background")]
    served += [writing_part(STUDY, p) for p in
               ("methods", "results", "bmd_summary", "genomics_liver_male", "summary")]
    texts = _says(served)
    assert len(texts) > 40
    texts += [STUDY_REFUSALS[code].say for code in (
        "writing_part_not_found", "background_is_the_reports", "citations_are_the_reports",
        "citations_no_report_yet",
        "summary_is_a_studys",
        "summary_not_ready", "summary_run_not_found", "model_not_allowed", "writing_failed")]
    assert [t for t in texts if SECOND_PERSON.search(t) or "wizard" in t.lower()] == []


# -- the prompt is kept with the text (2026-12-03) ---------------------------

def _keep_prompt(store, name, words):
    """Add the prompt, as a generator now keeps it, to a recorded text."""
    path = store / STUDY / name
    kept = json.loads(path.read_text())
    kept["prompt"] = {"system": "SYS", "user": words}
    mtime = path.stat().st_mtime
    path.write_text(json.dumps(kept))
    os.utime(path, (mtime, mtime))


def test_a_text_written_with_its_prompt_kept_shows_it_as_sent(store):
    from ui_api.writing import writing_overview, writing_part

    _keep_prompt(store, "_cache_methods_h1.json", "Write the Methods of Testane.")
    _keep_prompt(store, "_cache_apical_narrative_h1.json", "Interpret these benchmark doses.")
    _keep_prompt(store, "_cache_interpretation_liver_male_aaa.json", "Interpret these genes.")

    facts, prompt = writing_part(STUDY, "methods")["given"]
    assert facts["record"] == "recorded"
    assert prompt["record"] == "as_sent" and "Write the Methods of Testane." in prompt["text"]
    assert prompt["text"].startswith("SYSTEM INSTRUCTIONS\n\nSYS")

    (given,) = writing_part(STUDY, "bmd_summary")["given"]
    assert given["record"] == "as_sent" and "Interpret these benchmark doses." in given["text"]

    whole = writing_part(STUDY, "genomics_liver_male")["given"][-1]
    assert whole["record"] == "as_sent" and "Interpret these genes." in whole["text"]

    parts = {p["key"]: p for p in writing_overview(REPORT)["studies"][0]["parts"]}
    for key in ("methods", "bmd_summary", "genomics_liver_male"):
        assert parts[key]["recorded"]["prompt"] == "as_sent", key


# -- the sources recorded with the written parts (2026-12-03) ----------------

def test_the_recorded_sources_are_served_before_any_check(store, kb):
    from ui_api.writing_references import references

    out = references(REPORT)
    assert out["printed"]["state"] == "not_checked" and out["entries"] == []
    recorded = out["recorded"]
    background, papers = recorded["groups"][:2]
    assert len(background["entries"]) + len(papers["entries"]) == 4
    assert background["key"] == "background"
    # Every other section of the study is listed too, with what its text
    # cites by a token; then, once, the sources that can be cited and are not.
    keys = [g["key"] for g in recorded["groups"]]
    assert f"methods-{STUDY}" in keys and f"summary-{STUDY}" in keys
    assert keys[-1] == "can-be-cited"
    assert all(e["cited"] == 0 for e in recorded["groups"][-1]["entries"])
    # A section that has text is said to be written; one that was never
    # written is not said to cite nothing (the demo of 2026-12-09).
    by_key = {g["key"]: g for g in recorded["groups"]}
    assert by_key[f"methods-{STUDY}"]["written"] is True
    (store / STUDY / "_cache_methods_h1.json").unlink()
    again = {g["key"]: g for g in references(REPORT)["recorded"]["groups"]}
    assert again[f"methods-{STUDY}"]["written"] is False
    assert again[f"methods-{STUDY}"]["entries"] == []
    one, two = background["entries"]
    assert one["entry"].startswith("PubChem Compound 1") and one["n"] is None
    assert one["cited_in"][0]["part"] == "background"
    assert one["cited_in"][0]["sentences"] == [
        "Testane is a solvent [1].", "It is a liver toxicant [1, 2]."]
    assert two["cited_in"][0]["sentences"] == ["It is a liver toxicant [1, 2]."]

    assert papers["title"].endswith("rat study") and papers["cited"] == 2
    a, b = papers["entries"]
    assert a["title"] == "Nrf2 in the liver" and a["genes"] == ["NFE2L2"]
    assert a["statements"] == ["Nrf2 protects the liver.", "Nrf2 induces NQO1."]
    assert a["cited_in"] == [{
        "part": "genomics_liver_male", "part_title": "Gene-level interpretation: liver, male",
        "study": "rat", "study_id": STUDY,
        "sentences": ["Nrf2 was activated [P1].", "Oxidative stress followed [P1, P2]."]}]
    assert b["statements"] == [] and b["cited"] == 2          # a paper with nothing extracted

    # A study of the report has its own papers, and no Background of its own.
    own = references(STUDY)["recorded"]
    assert own["groups"][0]["key"] == f"papers-{STUDY}"
    assert "background" not in [g["key"] for g in own["groups"]]


def test_a_part_shows_its_own_sources_with_where_it_cites_each(store, kb):
    from ui_api.writing import writing_part

    background = writing_part(REPORT, "background")["sources"]
    own = [e for e in background["entries"] if e["kind"] == "background_source"]
    assert background["cited"] == 2 and len(own) == 2
    assert background["entries"][0]["cited_in"][0]["sentences"][0] == "Testane is a solvent [1]."
    # After its own sources, the ones it could cite and does not.
    assert all(e["cited"] == 0 for e in background["entries"][2:])

    papers = writing_part(STUDY, "genomics_liver_male")["sources"]
    assert [e["title"] for e in papers["entries"][:2]] == ["Nrf2 in the liver", "Heme oxygenase"]
    # Each carries the name this interpretation's text cites it by.
    assert [e["token"] for e in papers["entries"][:2]] == ["P1", "P2"]
    assert papers["entries"][0]["statements"] == ["Nrf2 protects the liver.", "Nrf2 induces NQO1."]
    assert papers["entries"][1]["cited_in"][0]["sentences"] == [
        "Oxidative stress followed [P1, P2].", "HMOX1 rose [P2]."]
    # A part with no sources of its own has a list too: what it cites by a
    # token, then what it could cite.
    methods = writing_part(STUDY, "methods")["sources"]
    assert methods["title"] == "The sources of this section" and methods["entries"]


# -- a results table as the report prints it (2026-12-03) --------------------

_BOOK = """<!doctype html><html><head><style>.bk-object{display:none}</style></head><body>
<div class="iconblock table-wrap" id="T-table-body-weight">thumb</div>
<div class="bk-object" id="obj-T-table-body-weight"><h3><span class="label">Table 2</span>
<span class="title">Body weights</span></h3><div class="large_tbl"><table><tr><td>190.0</td></tr>
</table></div><p class="no_margin">A footnote.</p></div>
<div class="bk-object" id="obj-T-table-organ-weight"><table><tr><td>other</td></tr></table></div>
</body></html>"""


def test_a_results_table_is_served_as_the_report_prints_it(store, monkeypatch):
    from safeguards.refusals import StudyRefusal
    from ui_api import writing_tables

    path = store / STUDY / "bm2_body-weight.json"
    section = json.loads(path.read_text())
    path.write_text(json.dumps({**section, "platform": "Body Weight"}))
    monkeypatch.setattr(writing_tables, "_book_page", lambda dtxsid: _BOOK)
    monkeypatch.setattr(
        writing_tables, "_node_ids",
        lambda dtxsid, platform: ["table-body-weight"] if platform == "Body Weight" else [])

    out = writing_tables.table_as_printed(STUDY, "bm2_body-weight")
    assert out["tables"] == 1 and out["title"] == "Body Weight"
    page = out["html"]
    assert "Table 2" in page and "190.0" in page and "A footnote." in page
    assert "<p>Weights fell.</p>" in page                 # the sentences printed with it
    assert "other" not in page                            # another section's table
    assert ".bk-object{display:block" in page             # shown, not the hidden lightbox object

    with pytest.raises(StudyRefusal) as none:
        writing_tables.table_as_printed(STUDY, "bm2_nope")
    assert none.value.code == "results_table_not_found"
    monkeypatch.setattr(writing_tables, "_node_ids", lambda dtxsid, platform: [])
    with pytest.raises(StudyRefusal) as unprinted:
        writing_tables.table_as_printed(STUDY, "bm2_body-weight")
    assert unprinted.value.code == "results_table_not_printed"


# -- the results text grouped as the report prints it (2026-12-03) -----------

def test_results_show_the_paragraphs_the_report_prints_over_its_tables(store, monkeypatch):
    from types import SimpleNamespace as Node

    import document_model.view_config as view_config
    from ui_api.writing import sentences_printed_with, writing_part

    study = store / STUDY
    body = json.loads((study / "bm2_body-weight.json").read_text())
    _write(study, "bm2_body-weight.json", {**body, "platform": "Body Weight", "narrative": []})
    _write(study, "bm2_clinical-observations.json", {
        "title": "Clinical Observations", "platform": "Clinical Observations",
        "narrative": [], "approved": False, "source": "generated", "version": 1})
    _write(study, "bm2_hematology.json", {
        "title": "Hematology", "platform": "Hematology", "caption": "Hematology data",
        "narrative": ["Reticulocytes rose."], "approved": False, "source": "generated",
        "version": 1})
    _write(study, "_cache_sections_h1.json", {"sections": [], "unified_narratives": {
        "apical": {"title": "Animal Condition, Body Weights, and Organ Weights",
                   "paragraphs": ["Signs were seen.", "No change in body weight (Table 2)."]}}})
    group = Node(id="animal-condition-study", node_type="narrative+tables", title="",
                 narrative_key="animal_condition",
                 children=[Node(id="table-body-weight", node_type="table",
                                platform="Body Weight", children=[], title="")])
    monkeypatch.setattr(view_config, "build_view_tree", lambda dtxsid, view: [group])

    part = writing_part(STUDY, "results")
    grouped, alone = part["text"]
    assert grouped["heading"] == "Animal Condition, Body Weights, and Organ Weights"
    assert grouped["paragraphs"] == ["Signs were seen.", "No change in body weight (Table 2)."]
    assert grouped["tables"] == [{"key": "bm2_body-weight", "heading": "Body Weight",
                                  "caption": "Body weights"}]
    assert [a["heading"] for a in grouped["also"]] == ["Clinical Observations"]
    assert "prints no table" in grouped["also"][0]["say"]
    # A table no group words keeps its own sentences.
    assert (alone["key"], alone["paragraphs"]) == ("bm2_hematology", ["Reticulocytes rose."])
    assert "as the report prints them" in part["text_say"]
    assert sentences_printed_with(STUDY, "bm2_body-weight") == grouped["paragraphs"]
    assert sentences_printed_with(STUDY, "bm2_hematology") == ["Reticulocytes rose."]
