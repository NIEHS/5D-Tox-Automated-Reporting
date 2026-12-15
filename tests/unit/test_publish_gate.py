"""
The publish gate is complete (workflow.publish_gate, workflow.publish_checks):
beyond sections out of date, apical BMDs awaiting review, the citation check
and a table that differs from the laboratory's summary, publishing waits for
the studies a report covers, the method and the definition, nothing printed
being pending, and every section approved one by one being approved.

Each test starts from a study (or a report over two) that nothing blocks
(tests/unit/publishable.py) and takes one thing away. Before the gate was
complete every one of these read ``can_publish: True``.
"""

from __future__ import annotations

import json

import pytest

from tests.unit.publishable import (chosen_method, publishable_docs, record_citation_check,
                                    write_publishable)
from workflow.engine import WorkflowEngine
from workflow.store import DiskPoolStore

ID = "DTXSID9000301"
RAT, MOUSE = f"{ID}_rat", f"{ID}_mouse"


def _verdict(dtxsid=ID):
    return WorkflowEngine(dtxsid, DiskPoolStore()).publish_readiness()


def _blocking(dtxsid=ID):
    """The blockers other than the two checks made last, on the report as it
    stands (the citations, the sections against each other): a test that
    changes the report would only make them out of date."""
    return [b for b in _verdict(dtxsid)["blocking"]
            if b["section_key"] not in ("citations", "coherence")]


def _write(path, doc):
    path.write_text(json.dumps(doc), encoding="utf-8")


@pytest.fixture
def study(sessions_dir):
    """A study that is a report by itself, with nothing blocking."""
    return write_publishable(sessions_dir / ID)


@pytest.fixture
def report(sessions_dir):
    """A report over a rat and a mouse study, with nothing blocking: the
    report states its test article, its authors and the Background; each
    study holds its data, its method and its own sections."""
    d = sessions_dir / ID
    d.mkdir()
    docs = publishable_docs()
    _write(d / "identity.json", docs["identity.json"])
    _write(d / "front_matter.json", docs["front_matter.json"])
    _write(d / "background.json", {"paragraphs": ["Background."], "approved": True})
    _write(d / "studies.json", {"rat": RAT, "mouse": MOUSE})
    for member in (RAT, MOUSE):
        m = write_publishable(sessions_dir / member)
        for not_the_studys in ("background.json", "front_matter.json"):
            (m / not_the_studys).unlink()
    return d


# --- nothing blocks: the verdict a report may be called final on ------------

def test_a_complete_study_and_a_complete_report_may_be_published(study, sessions_dir):
    record_citation_check(study)
    assert _verdict() == {"can_publish": True, "blocking": []}


def test_a_complete_report_over_two_studies_may_be_published(report):
    record_citation_check(report)
    assert _verdict() == {"can_publish": True, "blocking": []}


def test_publishing_waits_for_a_check_that_the_sections_agree(study):
    """The maintainer's decision of 2026-12-15 (ADR-0046): a report never
    checked, or changed since its check, is not published; the check is the
    report's, so a study of a report has none of its own."""
    from narrative.coherence_check import RECORD_FILE
    from safeguards.publish import require_publishable
    from safeguards.refusals import Refused

    record_citation_check(study)                 # both checks made last
    (study / RECORD_FILE).unlink()
    assert _verdict()["blocking"] == [
        {"section_key": "coherence", "reason": "coherence_not_checked"}]
    with pytest.raises(Refused) as refused:
        require_publishable(ID, DiskPoolStore())
    assert refused.value.code == "coherence_not_checked"
    _write(study / RECORD_FILE, {"findings": [], "content_fingerprint": "another state"})
    assert _verdict()["blocking"] == [
        {"section_key": "coherence", "reason": "coherence_out_of_date"}]


def test_the_check_that_the_sections_agree_is_the_reports_not_a_studys(report):
    assert [b for b in _verdict()["blocking"] if b["section_key"] == "coherence"] == [
        {"section_key": "coherence", "reason": "coherence_not_checked"}]
    assert not [b for b in _verdict(RAT)["blocking"] if b["section_key"] == "coherence"]


def test_the_checks_are_named_in_the_core_and_said_complete():
    from workflow import publish_checks, publish_gate
    assert publish_checks.COMPLETE is True
    assert list(publish_checks.CHECKS) == [
        "studies", "method", "definition", "comparisons", "pending",
        "stale_llm_sections", "approvals", "bmd_review", "citations", "references",
        "coherence"]
    assert set(publish_checks.REASONS) == set(publish_checks.CHECKS)
    assert all(say.startswith("Whether ") for say in publish_checks.CHECKS.values())
    # A section out of date carries the recorded cause as its reason.
    assert publish_checks.check_of({"reason": "data_changed"}) == "stale_llm_sections"
    assert publish_checks.check_of({"reason": "pending"}) == "pending"
    # What a render alone can show is stated, not forgotten.
    assert publish_gate.NOT_DERIVABLE


# --- 1. every section approved one by one is approved ------------------------

def test_a_section_approved_one_by_one_that_is_not_approved_blocks(study):
    _write(study / "summary.json", {"paragraphs": ["Summary."], "approved": False})
    _write(study / "bm2_body-weight.json", {"platform": "Body Weight", "approved": False})
    assert _blocking() == [
        {"section_key": "approval:bm2_body-weight", "reason": "not_approved",
         "section": "bm2_body-weight"},
        {"section_key": "approval:summary", "reason": "not_approved", "section": "summary"}]


def test_an_approval_of_what_has_changed_since_is_not_an_approval(study):
    _write(study / "bm2_body-weight.json", {
        "platform": "Body Weight", "approved": True,
        "review": {"why": "numbers_changed", "since_version": 1}})
    assert _blocking() == [{"section_key": "approval:bm2_body-weight", "reason": "not_approved",
                            "section": "bm2_body-weight", "why": "changed_since_approval"}]


def test_a_section_out_of_date_is_listed_once_not_also_as_unapproved(study):
    _write(study / "summary.json", {"paragraphs": ["S."], "approved": False, "stale": True,
                                    "regenerated": {"reason": "data_changed"}})
    assert _blocking() == [{"section_key": "summary", "reason": "data_changed"}]


def test_which_sections_a_person_approves_one_by_one_is_the_catalogs_rule():
    from document_model.view_config import build_view_tree
    from workflow.section_catalog import approved_one_by_one, catalog_for_tree

    catalog = catalog_for_tree(build_view_tree(ID, ""))
    saved = {"background", "summary", "bm2_organ-weight", "bm2_body-weight",
             "genomics_liver_male"}
    # Saved sections the catalog says are approved; not the gene-level
    # interpretation (not approvable), nor the Methods and the apical BMD
    # summary, which have no section file to accept.
    assert approved_one_by_one(catalog, saved) == [
        "background", "bm2_body-weight", "bm2_organ-weight", "summary"]
    assert approved_one_by_one(catalog, saved, lambda s: not s.data_dependent) == ["background"]
    assert approved_one_by_one(catalog, set()) == []


# --- 2. nothing the report prints is pending ---------------------------------

def test_authors_and_contributors_not_stated_are_pending(study):
    _write(study / "front_matter.json", {"authors": [], "publication": {"doi": ""}})
    assert _blocking() == [
        {"section_key": "pending:report_details:authors", "reason": "pending",
         "where": "report_details", "part": "authors", "what": "The Authors are not stated."},
        {"section_key": "pending:report_details:contributors", "reason": "pending",
         "where": "report_details", "part": "contributors",
         "what": "The Contributors are not stated."}]


def test_the_report_number_and_the_doi_are_assigned_at_publication_and_never_block(study):
    _write(study / "front_matter.json", {**publishable_docs()["front_matter.json"],
                                         "publication": {}})
    assert _blocking() == []


def test_a_test_article_without_a_name_or_a_casrn_is_pending(study):
    _write(study / "identity.json", {"dtxsid": ID, "name": " "})
    assert [(b["section_key"], b["where"], b["field"]) for b in _blocking()] == [
        ("pending:identity:name", "identity", "name"),
        ("pending:identity:casrn", "identity", "casrn")]


def test_a_section_the_definition_prints_that_has_no_text_is_pending(study):
    (study / "background.json").unlink()
    for kept_by_process in study.glob("_cache_methods_*.json"):
        kept_by_process.unlink()
    assert [(b["section_key"], b["reason"], b["section"]) for b in _blocking()] == [
        ("pending:section:background", "pending", "background"),
        ("pending:section:methods", "pending", "methods")]


def test_a_placeholder_in_the_text_process_or_a_section_holds_is_pending(study):
    marker = "[Placeholder: the clinical observation schedule is not in the study data]"
    _write(next(study.glob("_cache_methods_*.json")), {
        "sections": [{"heading": "Clinical Observations", "paragraphs": [f"{marker} More."]},
                     {"heading": "Again", "paragraphs": [marker]}],
        "context": {"method_profile": chosen_method()["name"],
                    # What the model was given is not printed.
                    "context_text": "[Placeholder: never printed]"}})
    _write(study / "summary.json", {"paragraphs": ["[Section pending: Summary]"],
                                    "approved": True})
    assert _blocking() == [
        {"section_key": "pending:text:summary:1", "reason": "pending", "where": "text",
         "section": "summary", "marker": "[Section pending: Summary]",
         "what": "Section pending: Summary"},
        {"section_key": "pending:text:methods:1", "reason": "pending", "where": "text",
         "section": "methods", "marker": marker,
         "what": "the clinical observation schedule is not in the study data",
         # cleared by stating it in the study facts workbook (pipeline.study_details)
         "details": [{"key": "clinicalObservationSchedule",
                      "label": "Clinical observation schedule"}]}]


# --- 3. the studies a report covers ------------------------------------------

def test_a_report_that_covers_no_study_blocks(report):
    _write(report / "studies.json", {})
    assert _blocking() == [{"section_key": "studies", "reason": "no_study"}]


def test_a_listed_study_that_is_missing_or_not_processed_blocks(report, sessions_dir):
    import shutil
    shutil.rmtree(sessions_dir / RAT)
    for mark in (sessions_dir / MOUSE).glob("_cache_ntp_*.json"):
        mark.unlink()
    assert _blocking() == [
        {"section_key": f"study:{RAT}", "reason": "study_missing", "session": RAT,
         "study": "rat"},
        {"section_key": f"study:{MOUSE}", "reason": "study_not_processed", "session": MOUSE,
         "study": "mouse"}]
    # Asking about a study that does not exist leaves no folder behind.
    assert not (sessions_dir / RAT).exists()


def test_a_studys_blockers_fold_into_its_report_with_the_study_named(report, sessions_dir):
    mouse = sessions_dir / MOUSE
    _write(mouse / "summary.json", {"paragraphs": ["S."], "approved": True, "stale": True,
                                    "regenerated": {"reason": "data_changed"}})
    _write(mouse / "bm2_organ-weight.json", {"platform": "Organ Weight", "approved": False})
    _write(sessions_dir / RAT / "summary.json", {"paragraphs": ["[Placeholder: x]"],
                                                 "approved": True})
    assert _blocking() == [
        {"section_key": f"pending:{RAT}:text:summary:1", "reason": "pending", "where": "text",
         "section": "summary", "marker": "[Placeholder: x]", "what": "x", "session": RAT,
         "study": "rat"},
        {"section_key": f"section:{MOUSE}:summary", "section": "summary",
         "reason": "data_changed", "session": MOUSE, "study": "mouse"},
        {"section_key": f"approval:{MOUSE}:bm2_organ-weight", "reason": "not_approved",
         "section": "bm2_organ-weight", "session": MOUSE, "study": "mouse"}]


def test_the_report_answers_for_the_background_and_the_authors_a_study_for_its_own(
        report, sessions_dir):
    # A study of a report states no authors and holds no Background: neither is
    # asked of it. The report's own Background, unapproved, blocks the report.
    assert _blocking(RAT) == []
    _write(report / "background.json", {"paragraphs": ["B."], "approved": False})
    assert _blocking() == [{"section_key": "approval:background", "reason": "not_approved",
                            "section": "background"}]
    assert _blocking(RAT) == []


# --- 4. the method and the report definition ---------------------------------

def test_a_method_no_person_chose_blocks(study):
    _write(study / "method_profile.json", {**chosen_method(), "pinned_by": "default"})
    assert _blocking() == [{"section_key": "method", "reason": "method_not_chosen",
                            "chosen": chosen_method()["name"]}]
    (study / "method_profile.json").unlink()
    assert _blocking() == [{"section_key": "method", "reason": "method_not_chosen",
                            "chosen": None}]


def test_results_computed_under_another_method_than_the_one_chosen_block(study):
    name = chosen_method()["name"]
    _write(next(study.glob("_cache_methods_*.json")), {
        "sections": [], "context": {"method_profile": "ntp-5day-0000.0"}})
    assert _blocking() == [{"section_key": "method", "reason": "method_changed_since_process",
                            "chosen": name, "processed_with": "ntp-5day-0000.0"}]


def test_a_chosen_method_that_cannot_be_read_as_chosen_blocks(study):
    _write(study / "method_profile.json", {**chosen_method(), "hash": "not the profile's"})
    (only,) = _blocking()
    assert (only["section_key"], only["reason"]) == ("method", "method_unreadable")
    _write(study / "method_profile.json", {**chosen_method(), "name": "no-such-profile"})
    assert _blocking()[0]["reason"] == "method_unreadable"


def test_a_studys_method_is_asked_of_each_study_of_a_report(report, sessions_dir):
    (sessions_dir / MOUSE / "method_profile.json").unlink()
    assert _blocking() == [{"section_key": f"method:{MOUSE}", "reason": "method_not_chosen",
                            "chosen": None, "session": MOUSE, "study": "mouse"}]


def test_a_definition_snapshot_that_no_longer_matches_its_pin_blocks(study):
    from document_model import definition_pin
    definition_pin.pin_definition(ID, definition_pin.FIXED)
    assert _blocking() == []
    snapshot = study / definition_pin.SNAPSHOT_FILE
    snapshot.write_text(snapshot.read_text(encoding="utf-8") + "\nextra: 1\n", encoding="utf-8")
    (only,) = _blocking()
    assert (only["section_key"], only["reason"]) == ("definition", "definition_unreadable")
    assert "no longer matches its pin" in only["problem"]


# --- a published book's content is published by definition -------------------

def test_a_published_books_content_meets_none_of_the_further_checks(sessions_dir):
    from rendering.published_clone import CLONE_FILE
    d = sessions_dir / f"{ID}_published"
    d.mkdir()
    _write(d / CLONE_FILE, {"report": "NIEHS-00", "twin": ID})
    # No method, no authors on record, no Process: none of it is asked.
    assert _blocking(f"{ID}_published") == []
    # What it met before the gate was complete is unchanged.
    assert _verdict(f"{ID}_published")["blocking"] == [
        {"section_key": "citations", "reason": "citations_not_checked"}]


# --- the refusal: one, for the first kind that blocks, each in plain words ---

def test_the_refusal_names_the_first_kind_that_blocks_from_the_data_outward(study):
    from safeguards.publish import require_publishable
    from safeguards.refusals import Refused, explain

    def refused():
        with pytest.raises(Refused) as e:
            require_publishable(ID, DiskPoolStore())
        body = explain(e.value)["error"]
        assert body["say"] and "{" not in body["say"], body["say"]
        assert body["details"]["blocking"]
        return body["code"], body["fix"]

    # Everything wrong at once; then settled in the order the gate asks.
    name = chosen_method()["name"]
    ntp = next(study.glob("_cache_ntp_*.json"))
    ntp.rename(study / "held_ntp")
    (study / "method_profile.json").rename(study / "held_method")
    _write(study / "front_matter.json", {})
    _write(study / "summary.json", {"paragraphs": ["S."], "approved": False})
    assert refused() == ("publish_studies_not_ready", "study")
    (study / "held_ntp").rename(ntp)
    assert refused() == ("publish_method_not_settled", "method_and_document")
    (study / "held_method").rename(study / "method_profile.json")
    assert refused() == ("publish_pending", "publish")
    _write(study / "front_matter.json", publishable_docs()["front_matter.json"])
    assert refused() == ("publish_sections_not_approved", "sections")
    _write(study / "summary.json", {"paragraphs": ["S."], "approved": True})
    assert refused() == ("citations_not_checked", "citations")
    record_citation_check(study)
    assert require_publishable(ID, DiskPoolStore())["can_publish"] is True
    assert name  # the method was never changed, only withheld


def test_the_words_of_each_new_refusal_say_what_is_wrong(report, sessions_dir):
    from safeguards.publish import require_publishable
    from safeguards.refusals import Refused, explain
    import shutil

    shutil.rmtree(sessions_dir / RAT)
    with pytest.raises(Refused) as e:
        require_publishable(ID, DiskPoolStore())
    say = explain(e.value)["error"]["say"]
    assert f"{RAT} does not exist" in say and "you" not in say.lower().split()
    assert not (sessions_dir / RAT).exists()
