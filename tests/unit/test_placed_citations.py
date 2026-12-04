"""A person places a citation at a sentence of the report's text
(narrative.placed_citations): the statement is kept and applied when the text
is loaded; the stored text is not changed. 2026-12-04."""

import pytest

from narrative import placed_citations as pc


def test_a_sentence_is_matched_by_its_words_whatever_citation_form_it_is_shown_in():
    assert pc.plain("It is a liver toxicant [1, 2].") == pc.plain(
        "It is a liver  toxicant [[cite:a]][[cite:b]].") == "It is a liver toxicant"
    assert pc.plain("Nrf2 was activated [P1].") == "Nrf2 was activated"


def test_a_placement_is_kept_once_and_can_be_taken_back(tmp_path):
    made = pc.place(tmp_path, "summary", "The liver was the target.", "s0123456789",
                    by="person", at="2026-12-04T00:00:00Z")
    assert made["new"] is True and made["id"].startswith("p")
    again = pc.place(tmp_path, "summary", "The liver was the target [3].", "s0123456789",
                     by="person", at="later")
    assert again["new"] is False and again["id"] == made["id"]
    assert [p["id"] for p in pc.load(tmp_path)] == [made["id"]]
    with pytest.raises(ValueError):
        pc.place(tmp_path, "summary", " [1].", "s0123456789", by="person", at="t")
    assert pc.remove(tmp_path, made["id"]) is True and pc.load(tmp_path) == []
    assert pc.remove(tmp_path, made["id"]) is False


def _placement(part, sentence, slug, ident="p1"):
    return {"id": ident, "part": part, "sentence": sentence, "slug": slug}


def test_the_token_goes_at_the_end_of_the_sentence_after_any_citation_already_there():
    text = ("Weights were tested by the Williams test [[cite:williams1971]]. The liver was "
            "the target. Nothing else changed.")
    applied: set[str] = set()
    out = pc.apply_to(text, [_placement("methods", "The liver was the target.", "doe2020"),
                             _placement("methods", "Weights were tested by the Williams test.",
                                        "roe2021", "p2")], applied)
    assert out == ("Weights were tested by the Williams test [[cite:williams1971]][[cite:roe2021]]. "
                   "The liver was the target [[cite:doe2020]]. Nothing else changed.")
    assert applied == {"p1", "p2"}
    # Applied again, nothing is added twice.
    assert pc.apply_to(out, [_placement("methods", "The liver was the target.", "doe2020")]) == out


def test_placements_are_applied_within_their_part_and_an_unmatched_one_is_not_applied():
    data = {"summary": {"paragraphs": ["The liver was the target. It was mild."]},
            "background": {"paragraphs": ["The liver was the target."]},
            "sources": {"doe2020": {"title": "The liver was the target."}}}
    applied = pc.apply_to_data(data, [
        _placement("summary", "The liver was the target.", "doe2020"),
        _placement("summary", "A sentence that is gone.", "doe2020", "p2")])
    assert data["summary"]["paragraphs"] == ["The liver was the target [[cite:doe2020]]. It was mild."]
    assert data["background"]["paragraphs"] == ["The liver was the target."]     # another part
    assert data["sources"]["doe2020"]["title"] == "The liver was the target."    # not text
    assert applied == {"p1"}                                                     # p2: not applied


def test_the_loaded_report_carries_a_placed_citation(tmp_path, monkeypatch):
    """Through the loader every surface reads (rendering.latex_export)."""
    import json

    import pipeline.session_store
    from rendering import latex_export

    monkeypatch.setattr(pipeline.session_store, "SESSIONS_DIR", tmp_path)
    session = tmp_path / "DTXSID9000002"
    session.mkdir()
    (session / "summary.json").write_text(json.dumps(
        {"paragraphs": ["The liver was the target. It was mild."], "approved": False}))
    pc.place(session, "summary", "The liver was the target.", "jonckheere1954",
             by="person", at="t")
    data = latex_export.load_session_data("DTXSID9000002", "X", "1-1-1")
    assert data["summary"]["paragraphs"][0].startswith(
        "The liver was the target [[cite:jonckheere1954]].")
    assert len(data["citations_placed"]) == 1
