"""A person's validation of a report's references (ADR-0043): the work is the
citation check's, a verdict holds while what it was made on stands, and the
publish gate waits for all of them."""

import pytest

from rendering import reference_verdicts as rv

RECORD = {"references": [
    {"number": 1, "slug": "smith2020", "entry": "Smith J. A paper. J. 2020.", "cited": 2,
     "sentences": ["The liver was affected.", "The kidney was not."]},
    {"number": 2, "slug": "lee2019", "entry": "Lee K. Another. J. 2019.", "cited": 1,
     "sentences": ["The dose was low."]},
]}


@pytest.fixture
def session(sessions_dir):
    (sessions_dir / "DTXSID9000001").mkdir()
    return "DTXSID9000001"


def _sid(n=0, ref=0):
    return rv.sentence_id(RECORD["references"][ref]["sentences"][n])


def test_the_work_is_every_listed_reference_and_every_sentence_citing_it():
    got = rv.work(RECORD, None)
    assert [r["slug"] for r in got["references"]] == ["smith2020", "lee2019"]
    assert got["counts"] == {"references": 2, "references_settled": 0, "not_naming": 0,
                             "verdicts": 5,
                             "validated": 0, "rejected": 0, "to_give": 5}
    assert got["references"][0]["identity"] == {"state": "not_given"}
    assert rv.work(None, None)["references"] == []


def test_a_verdict_is_kept_and_counts(session):
    rv.give(session, RECORD, "smith2020", "validated", by="a person")
    rv.give(session, RECORD, "smith2020", "validated", sentence=_sid(0))
    got = rv.work(RECORD, rv.load(session))
    first = got["references"][0]
    assert first["identity"]["state"] == "validated" and first["identity"]["by"] == "a person"
    assert [s["state"] for s in first["sentences"]] == ["validated", "not_given"]
    assert not first["settled"]
    rv.give(session, RECORD, "smith2020", "validated", sentence=_sid(1))
    assert rv.work(RECORD, rv.load(session))["references"][0]["settled"]


def test_a_rejection_says_why(session):
    with pytest.raises(rv.VerdictError) as e:
        rv.give(session, RECORD, "lee2019", "rejected")
    assert e.value.code == "verdict_needs_reason"
    rv.give(session, RECORD, "lee2019", "rejected", sentence=_sid(0, 1), note="The paper is of mice.")
    ref = rv.work(RECORD, rv.load(session))["references"][1]
    assert ref["rejected"] and ref["sentences"][0]["note"] == "The paper is of mice."


def test_a_verdict_is_only_of_what_the_check_lists(session):
    for kwargs, code in (({"slug": "nobody"}, "verdict_reference_unknown"),
                         ({"slug": "lee2019", "sentence": "0" * 16}, "verdict_sentence_unknown")):
        with pytest.raises(rv.VerdictError) as e:
            rv.give(session, RECORD, kwargs.pop("slug"), "validated", **kwargs)
        assert e.value.code == code
    with pytest.raises(rv.VerdictError):
        rv.give(session, RECORD, "lee2019", "fine")


def test_a_reference_verdict_is_out_of_date_once_its_entry_reads_otherwise(session):
    rv.give(session, RECORD, "lee2019", "validated")
    changed = {"references": [{**RECORD["references"][1], "entry": "Lee K. Another. J. 2021."}]}
    assert rv.work(changed, rv.load(session))["references"][0]["identity"]["state"] == "out_of_date"


def test_a_sentence_written_again_has_no_verdict_and_the_old_one_is_kept(session):
    rv.give(session, RECORD, "lee2019", "validated", sentence=_sid(0, 1))
    changed = {"references": [{**RECORD["references"][1], "sentences": ["The dose was high."]}]}
    assert rv.work(changed, rv.load(session))["references"][0]["sentences"][0]["state"] == "not_given"
    # the same words again: the verdict holds again
    assert rv.work(RECORD, rv.load(session))["references"][1]["sentences"][0]["state"] == "validated"


def test_a_verdict_can_be_taken_back(session):
    rv.give(session, RECORD, "lee2019", "validated")
    rv.take_back(session, "lee2019")
    assert rv.work(RECORD, rv.load(session))["references"][1]["identity"]["state"] == "not_given"
    with pytest.raises(rv.VerdictError) as e:
        rv.take_back(session, "lee2019")
    assert e.value.code == "verdict_not_given"


def test_publishing_waits_for_every_verdict_and_for_no_rejection(session):
    assert rv.unsettled(RECORD, None) == [
        {"section_key": "references", "reason": "references_not_validated", "count": 5, "of": 5}]
    for ref in RECORD["references"]:
        rv.give(session, RECORD, ref["slug"], "validated")
        for text in ref["sentences"]:
            rv.give(session, RECORD, ref["slug"], "validated", sentence=rv.sentence_id(text))
    assert rv.unsettled(RECORD, rv.load(session)) == []
    rv.give(session, RECORD, "lee2019", "rejected", note="Not this work.")
    assert rv.unsettled(RECORD, rv.load(session)) == [
        {"section_key": "references", "reason": "references_rejected", "count": 1}]
    assert rv.unsettled(None, None) == []


def test_a_verdict_does_not_put_the_citation_check_out_of_date(session, sessions_dir):
    from rendering.kept_render import content_fingerprint

    (sessions_dir / session / "sections.json").write_text("{}")
    before = content_fingerprint(session)
    rv.give(session, RECORD, "lee2019", "validated")
    assert (sessions_dir / session / rv.FILE).exists()
    assert content_fingerprint(session) == before
