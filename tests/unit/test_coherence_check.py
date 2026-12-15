"""The check that a report's sections agree with each other
(narrative.coherence_check, rendering.printed_text, ui_api.coherence): a model
lists the statements that contradict each other, only what is found word for
word in the report is kept, a person answers each finding, and publishing
waits for the ones with no answer."""

import json
import re

import pytest

from narrative import coherence_check as cc

ID = "DTXSID7000002"

SECTIONS = [
    {"heading": "Summary", "level": 2,
     "text": "Liver weight increased in males at 150 ppm.\nNo effect was seen in the kidney."},
    {"heading": "Organ Weights", "level": 2,
     "text": "Absolute liver weight was decreased in males at 150 ppm.\n"
             "Kidney weights were unchanged."},
]

UP = "Liver weight increased in males at 150 ppm."
DOWN = "Absolute liver weight was decreased in males at 150 ppm."


def _model(findings):
    return lambda dtxsid, prompt: {"findings": findings}


def _pair(a=(1, UP), b=(2, DOWN), why="One says increased, the other decreased."):
    return {"a": {"section": a[0], "quote": a[1]}, "b": {"section": b[0], "quote": b[1]},
            "why": why}


# ---------------------------------------------------------------------------
# The report's prose, by section
# ---------------------------------------------------------------------------

def test_the_report_is_cut_at_its_headings_and_tables_are_left_out():
    from rendering.printed_text import sections_of

    html = ("<h1>A Report</h1><p>Front matter.</p>"
            "<h2>Results</h2><p>Body weights were   unaffected.</p>"
            "<table><caption>Table 1</caption><tr><td>12.3 ± 0.4**</td></tr></table>"
            "<p>Liver weight &amp; kidney weight rose.</p>"
            "<h3>Empty</h3>"
            "<h2>References</h2><p>1. Smith 2020.</p>")
    got = sections_of(html)
    assert [(s["heading"], s["level"]) for s in got] == [("A Report", 1), ("Results", 2)]
    assert got[1]["text"] == "Body weights were unaffected.\nLiver weight & kidney weight rose."
    assert "12.3" not in json.dumps(got) and "Smith" not in json.dumps(got)


def test_a_report_is_read_as_it_is_presented():
    from rendering.printed_text import printed_sections
    from tests.unit.test_citations_validate import _report

    got = printed_sections(_report(["The chemical is a solvent.", "It is used widely."]), None)
    background = next(s for s in got if "solvent" in s["text"])
    assert "It is used widely." in background["text"]


# ---------------------------------------------------------------------------
# What the model finds, and what is kept of it
# ---------------------------------------------------------------------------

def test_a_contradiction_is_kept_with_the_section_of_each_statement(monkeypatch):
    monkeypatch.setattr(cc, "_ask", _model([_pair()]))
    found = cc.examine(ID, SECTIONS)
    assert found["sections"] == 2 and found["dropped"] == 0
    [finding] = found["findings"]
    assert finding["a"] == {"section": "Summary", "quote": UP}
    assert finding["b"] == {"section": "Organ Weights", "quote": DOWN}
    assert finding["id"] == cc.finding_id(DOWN, UP)          # the pair, in either order


def test_a_statement_that_is_not_in_its_section_word_for_word_is_dropped(monkeypatch):
    monkeypatch.setattr(cc, "_ask", _model([
        _pair(a=(1, "Liver weight rose in males at 150 ppm.")),      # reworded by the model
        _pair(a=(2, UP)),                                             # the wrong section
        _pair(a=(9, UP)),                                             # no such section
        _pair(a=(1, UP), b=(1, UP)),                                  # one statement twice
        {"a": "nonsense"},
        _pair(),                                                      # the real one
        _pair(a=(2, DOWN), b=(1, UP)),                                # the same pair again
    ]))
    found = cc.examine(ID, SECTIONS)
    assert len(found["findings"]) == 1 and found["dropped"] == 5


def test_what_is_sent_is_the_sections_as_printed(monkeypatch):
    sent = {}

    def model(dtxsid, prompt):
        sent["prompt"] = prompt
        return {"findings": []}
    monkeypatch.setattr(cc, "_ask", model)
    assert cc.examine(ID, SECTIONS)["findings"] == []
    assert "=== SECTION 2: Organ Weights ===" in sent["prompt"] and DOWN in sent["prompt"]
    assert cc.examine(ID, []) == {"sections": 0, "findings": [], "dropped": 0}


def test_an_answer_that_cannot_be_used_is_said(monkeypatch):
    monkeypatch.setattr(cc, "_ask", lambda *a: {"nothing": 1})
    with pytest.raises(cc.CheckUnavailable):
        cc.examine(ID, SECTIONS)

    def fails(*a):
        raise RuntimeError("no gateway")
    monkeypatch.setattr(cc, "_ask", fails)
    with pytest.raises(cc.CheckUnavailable, match="no gateway"):
        cc.examine(ID, SECTIONS)


# ---------------------------------------------------------------------------
# The record, the answers, and what publishing waits for
# ---------------------------------------------------------------------------

@pytest.fixture
def study(sessions_dir, monkeypatch):
    folder = sessions_dir / ID
    folder.mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps({"name": "X"}))
    monkeypatch.setattr("rendering.printed_text.printed_sections", lambda data, tree: SECTIONS)
    monkeypatch.setattr(cc, "_ask", _model([_pair()]))
    # the study has a report that can be shown (the interface asks before it reads)
    monkeypatch.setattr("ui_api.studies.has_generated_report", lambda dtxsid: True)
    return folder


def _check():
    return cc.check(ID, checked_by="A. Person", inputs=({}, None))


def test_the_check_is_recorded_with_the_state_of_the_report_it_was_made_on(study):
    assert cc.status(ID) == {"state": "not_checked"}
    record = _check()
    assert record["checked_by"] == "A. Person" and record["model"] == cc.MODEL
    stand = cc.status(ID)
    assert (stand["state"], stand["findings"], stand["unanswered"]) == ("disagrees", 1, 1)
    # the report changes: what was found may no longer hold
    (study / "background.json").write_text(json.dumps({"paragraphs": ["new text"]}))
    assert cc.status(ID)["state"] == "out_of_date"
    # publishing waits for a check of the report as it stands
    assert cc.unanswered(ID, cc.read_record(ID), {}) == [
        {"section_key": "coherence", "reason": "coherence_out_of_date"}]
    assert cc.unanswered(ID, None, {}) == [
        {"section_key": "coherence", "reason": "coherence_not_checked"}]


def test_publishing_waits_for_a_finding_until_a_person_answers_it(study):
    record = _check()
    fid = record["findings"][0]["id"]
    assert cc.unanswered(ID, record, cc.answers(ID)) == [
        {"section_key": "coherence", "reason": "contradictions_unanswered", "count": 1, "of": 1}]
    with pytest.raises(cc.AnswerError) as e:
        cc.answer(ID, fid, "  ")
    assert e.value.code == "coherence_answer_needs_reason"
    with pytest.raises(cc.AnswerError) as e:
        cc.answer(ID, "nope", "why")
    assert e.value.code == "coherence_finding_unknown"
    cc.answer(ID, fid, "The Summary speaks of relative weight, the table of absolute.")
    assert cc.unanswered(ID, record, cc.answers(ID)) == []
    assert cc.status(ID)["unanswered"] == 0
    # neither the record nor an answer puts the check out of date
    assert cc.status(ID)["state"] == "disagrees"
    cc.take_back(ID, fid)
    assert cc.status(ID)["unanswered"] == 1
    with pytest.raises(cc.AnswerError):
        cc.take_back(ID, fid)


def test_an_answer_stays_when_a_later_check_finds_the_same_pair(study, monkeypatch):
    record = _check()
    cc.answer(ID, record["findings"][0]["id"], "They stand: different measures.")
    monkeypatch.setattr(cc, "_ask", _model([_pair(a=(2, DOWN), b=(1, UP), why="again")]))
    again = _check()
    assert cc.findings(again, cc.answers(ID))[0]["answer"]["note"] == "They stand: different measures."


def test_a_check_that_finds_nothing_agrees(study, monkeypatch):
    monkeypatch.setattr(cc, "_ask", _model([]))
    _check()
    assert cc.status(ID)["state"] == "agrees"


def test_the_gate_lists_the_check_and_words_its_blocker():
    from safeguards.refusals import REFUSALS as CATALOG
    from ui_api.read_model import _publish_item
    from workflow.publish_checks import CHECKS, REASONS, check_of

    blocker = {"section_key": "coherence", "reason": "contradictions_unanswered", "count": 2,
               "of": 3}
    assert list(CHECKS)[-1] == "coherence" and set(CHECKS) == set(REASONS)
    assert check_of(blocker) == "coherence"
    item = _publish_item(blocker)
    assert (item["id"], item["fix"], item["level"]) == ("coherence.unanswered", "D1", "block")
    assert item["say"].startswith("2 pairs of statements that contradict each other")
    assert "contradictions_unanswered" in CATALOG
    assert not re.search(r"\b(you|your)\b", item["say"] + CATALOG["contradictions_unanswered"].say, re.I)


# ---------------------------------------------------------------------------
# The page's backend
# ---------------------------------------------------------------------------

def test_the_routes_check_show_and_take_an_answer(study, client):
    view = client.get(f"/api/v2/studies/{ID}/coherence").json()
    assert view["state"] == "not_checked" and view["act"]["allowed"]
    r = client.post(f"/api/v2/studies/{ID}/coherence/check")
    assert r.status_code == 200 and r.json()["findings"] == 1
    assert r.json()["say"] == "2 sections were read. 1 pair of statements contradict each other."
    view = client.get(f"/api/v2/studies/{ID}/coherence").json()
    assert view["state"] == "disagrees" and "1 has no answer" in view["say"]
    finding = view["findings"][0]
    assert finding["a"]["section"] == "Summary" and finding["answer"] is None
    assert not re.search(r"\b(you|your)\b", json.dumps(view), re.I)

    url = f"/api/v2/studies/{ID}/coherence/findings/{finding['id']}/answer"
    r = client.put(url, json={"note": ""})
    assert r.status_code == 422 and r.json()["error"]["code"] == "coherence_answer_needs_reason"
    assert client.put(url, json={"note": "Different measures."}).status_code == 200
    view = client.get(f"/api/v2/studies/{ID}/coherence").json()
    assert view["findings"][0]["answer"]["note"] == "Different measures."
    assert "Each is answered." in view["say"]
    assert client.delete(url).status_code == 200
    assert client.delete(url).status_code == 404


def test_a_model_the_data_may_not_go_to_is_not_asked(study, client, monkeypatch):
    from narrative import model_policy

    def refuse(dtxsid, prompt):
        raise model_policy.ModelNotAllowed("not for unpublished data")
    monkeypatch.setattr(cc, "_ask", refuse)
    r = client.post(f"/api/v2/studies/{ID}/coherence/check")
    assert r.status_code == 403 and r.json()["error"]["code"] == "model_not_allowed"
    assert cc.read_record(ID) is None


def test_a_section_is_placed_under_the_headings_above_it():
    from rendering.printed_text import sections_of

    out = sections_of("<h1>The report</h1><h2>Results</h2><h3>Rats</h3><p>Liver weight rose.</p>"
                      "<h2>Summary</h2><p>Liver weight fell.</p>")
    assert [s["where"] for s in out] == ["Results › Rats", "Summary"]
    assert [s["heading"] for s in out] == ["Rats", "Summary"]


def test_the_explanation_names_sections_by_heading_and_a_pair_is_listed_once(monkeypatch):
    from narrative import coherence_check as c

    sections = [
        {"heading": "Rats", "where": "Results › Rats", "level": 3,
         "text": "Liver weight rose at 100 ppm. It rose in females."},
        {"heading": "Summary", "where": "Summary", "level": 2,
         "text": "Liver weight fell at 100 ppm."}]
    monkeypatch.setattr(c, "_ask", lambda dtxsid, prompt: {"findings": [
        {"a": {"section": 1, "quote": "Liver weight rose at 100 ppm."},
         "b": {"section": 2, "quote": "Liver weight fell at 100 ppm."},
         "why": "Section 1 says it rose; Section 2 says it fell."},
        # the same two sentences again, one quoted longer
        {"a": {"section": 1, "quote": "Liver weight rose at 100 ppm. It rose in females."},
         "b": {"section": 2, "quote": "Liver weight fell at 100 ppm."},
         "why": "As above."}]})
    out = c.examine("DTXSID0000001", sections)
    assert len(out["findings"]) == 1
    found = out["findings"][0]
    assert found["a"]["section"] == "Results › Rats"
    assert found["why"] == "“Results › Rats” says it rose; “Summary” says it fell."


def test_a_report_that_cannot_be_shown_yet_is_not_checked(study, client, monkeypatch):
    """The citation check's rule: the check reads the report as presented, so
    a report whose studies are not all processed has nothing to read."""
    monkeypatch.setattr("ui_api.studies.has_generated_report", lambda dtxsid: False)
    view = client.get(f"/api/v2/studies/{ID}/coherence").json()
    assert view["act"]["allowed"] is False
    assert "there is no report to read" in view["act"]["say"]
    r = client.post(f"/api/v2/studies/{ID}/coherence/check")
    assert r.status_code == 409 and r.json()["error"]["code"] == "coherence_no_report_yet"
    assert cc.read_record(ID) is None
