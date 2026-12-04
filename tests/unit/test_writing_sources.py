"""Every written part lists its sources, token citations are listed, and a
person can add a source (ui_api.writing_references.part_sources,
ui_api.writing_acts.add_source). 2026-12-04."""

import json

import pytest


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / "DTXSID9000001"
    folder.mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps({"name": "X", "dtxsid": "DTXSID9000001"}))
    return folder


TEXT = [{"heading": "Statistics", "paragraphs": [
    "Trends were tested by the Jonckheere test [[cite:jonckheere1954]]. Pairs were compared "
    "by the Shirley test [[cite:shirley1977]][[cite:nosuchthing]]."]}]


def test_a_part_lists_what_its_text_cites_by_token_and_then_what_it_could_cite(study):
    from ui_api.writing_references import part_sources

    out = part_sources("DTXSID9000001", study, "methods", TEXT, "Materials and Methods")
    by = {e["slug"]: e for e in out["entries"]}
    cited = [e["slug"] for e in out["entries"] if e["cited"]]
    assert cited == ["jonckheere1954", "shirley1977", "nosuchthing"]       # cited first
    assert by["jonckheere1954"]["kind"] == "boilerplate"
    assert "Jonckheere" in by["jonckheere1954"]["entry"]
    assert by["jonckheere1954"]["cited_in"][0]["sentences"][0].startswith("Trends were tested")
    assert by["jonckheere1954"]["cited_in"][0]["part_title"] == "Materials and Methods"
    # A token that names no source is listed as what it is.
    assert by["nosuchthing"]["kind"] == "unknown" and "No source is recorded" in by["nosuchthing"]["entry"]
    assert (out["cited"], out["unknown"]) == (3, 1)
    assert "1 citation names no recorded source" in out["say"]
    # The library's other sources follow, not cited here.
    assert any(e["cited"] == 0 and e["kind"] == "boilerplate" for e in out["entries"])


def test_a_part_that_cites_nothing_still_lists_the_sources_it_could_cite(study):
    from ui_api.writing_references import part_sources

    out = part_sources("DTXSID9000001", study, "summary",
                       [{"paragraphs": ["Nothing is cited here."]}], "Summary")
    assert out["cited"] == 0 and out["entries"]
    assert out["say"].startswith("This section cites no source.")
    assert all(e["cited"] == 0 for e in out["entries"])


def test_a_person_adds_a_source_and_it_is_listed_and_can_be_cited(study):
    from ui_api.studies import StudyRefusal
    from ui_api.writing_acts import add_source
    from ui_api.writing_references import part_sources

    with pytest.raises(StudyRefusal) as refused:
        add_source("DTXSID9000001", {"kind": "paper", "title": "A paper"})
    assert refused.value.code == "source_incomplete"
    assert "authors" in refused.value.details["missing"]

    paper = {"kind": "paper", "authors": "Doe J; Roe R", "title": "A paper", "year": "2020",
             "container": "J Tox", "doi": "10.1000/xyz"}
    added = add_source("DTXSID9000001", paper)
    assert added["added"] is True and added["token"] == f"[[cite:{added['slug']}]]"
    assert "Doe J" in added["entry"]
    kept = json.loads((study / "sources.json").read_text())["sources"][added["slug"]]
    assert kept["origin"]["from"] == "person" and kept["authors"] == ["Doe J", "Roe R"]

    again = add_source("DTXSID9000001", paper)                     # the same DOI: not twice
    assert again["added"] is False and again["slug"] == added["slug"]
    assert again["noop"]["code"] == "unchanged"

    text = [{"paragraphs": [f"As shown before {added['token']}."]}]
    out = part_sources("DTXSID9000001", study, "summary", text, "Summary")
    entry = next(e for e in out["entries"] if e["slug"] == added["slug"])
    assert (entry["kind"], entry["cited"]) == ("person_source", 1)
    assert out["entries"][0]["slug"] == added["slug"]              # cited first


# --- placing a citation at a sentence (2026-12-04) ---------------------------

def _with_summary(study, approved=False):
    (study / "summary.json").write_text(json.dumps({
        "paragraphs": ["The liver was the target. It was mild."],
        "approved": approved, "source": "model"}))


def test_a_person_places_a_citation_at_a_sentence_and_takes_it_back(study):
    from ui_api.studies import StudyRefusal
    from ui_api.writing import writing_part
    from ui_api.writing_acts import place_citation, remove_placed_citation

    _with_summary(study)
    before = writing_part("DTXSID9000001", "summary")
    placing = before["sources"]["placing"]
    assert placing["allowed"] is True and placing["placed"] == []
    assert placing["sentences"] == ["The liver was the target.", "It was mild."]
    assert "jonckheere1954" in [s["slug"] for s in placing["sources"]]

    with pytest.raises(StudyRefusal) as refused:
        place_citation("DTXSID9000001", "summary", "A sentence that is not there.",
                       "jonckheere1954")
    assert refused.value.code == "citation_sentence_not_found"
    with pytest.raises(StudyRefusal) as refused:
        place_citation("DTXSID9000001", "summary", "It was mild.", "nosuchsource")
    assert refused.value.code == "citation_source_unknown"

    made = place_citation("DTXSID9000001", "summary", "The liver was the target.",
                          "jonckheere1954")
    assert made["added"] is True
    again = place_citation("DTXSID9000001", "summary", "The liver was the target.",
                           "jonckheere1954")
    assert again["added"] is False and again["noop"]["code"] == "unchanged"

    after = writing_part("DTXSID9000001", "summary")
    assert after["text"][0]["paragraphs"][0].startswith(
        "The liver was the target [[cite:jonckheere1954]].")
    # The stored text is as it was.
    assert json.loads((study / "summary.json").read_text())["paragraphs"] == [
        "The liver was the target. It was mild."]
    sources = after["sources"]
    assert sources["cited"] == 1 and sources["entries"][0]["slug"] == "jonckheere1954"
    (placed,) = sources["placing"]["placed"]
    assert placed["applied"] is True and "Jonckheere" in placed["source"]

    # The sentence is rewritten: the placement stands, and says it is not printed.
    (study / "summary.json").write_text(json.dumps({
        "paragraphs": ["The liver was the main target."], "approved": False}))
    (stale,) = writing_part("DTXSID9000001", "summary")["sources"]["placing"]["placed"]
    assert stale["applied"] is False

    assert remove_placed_citation("DTXSID9000001", made["id"])["ok"] is True
    assert writing_part("DTXSID9000001", "summary")["sources"]["placing"]["placed"] == []
    with pytest.raises(StudyRefusal) as refused:
        remove_placed_citation("DTXSID9000001", made["id"])
    assert refused.value.code == "citation_placement_not_found"


def test_a_citation_placed_in_an_approved_section_leaves_it_approved(study):
    """A change a person makes to an approved section carries the approval."""
    from ui_api.writing import writing_part
    from ui_api.writing_acts import place_citation, remove_placed_citation

    _with_summary(study, approved=True)
    placing = writing_part("DTXSID9000001", "summary")["sources"]["placing"]
    assert placing["allowed"] is True and "stays approved" in placing["approved_say"]
    made = place_citation("DTXSID9000001", "summary", "It was mild.", "jonckheere1954")
    after = writing_part("DTXSID9000001", "summary")
    assert after["approved"] is True
    assert "It was mild [[cite:jonckheere1954]]." in after["text"][0]["paragraphs"][0]
    assert json.loads((study / "summary.json").read_text())["approved"] is True
    assert remove_placed_citation("DTXSID9000001", made["id"])["ok"] is True
    assert writing_part("DTXSID9000001", "summary")["approved"] is True


# --- "Add this source": a listed source becomes one a person can place --------

def test_an_unknown_citation_is_given_its_source_under_the_name_the_text_uses(study):
    from ui_api.studies import StudyRefusal
    from ui_api.writing_acts import add_source
    from ui_api.writing_references import part_sources

    out = part_sources("DTXSID9000001", study, "methods", TEXT, "Materials and Methods")
    unknown = next(e for e in out["entries"] if e["kind"] == "unknown")
    assert unknown["prefill"] == {"kind": "paper", "slug": "nosuchthing"}
    # The library's own are not offered: they can already be placed.
    assert next(e for e in out["entries"] if e["slug"] == "jonckheere1954")["prefill"] is None

    with pytest.raises(StudyRefusal):                      # a library name is not taken over
        add_source("DTXSID9000001", {"kind": "book", "authors": "Doe J", "title": "A book",
                                     "year": "1999", "slug": "jonckheere1954"})
    added = add_source("DTXSID9000001", {**unknown["prefill"], "kind": "book",
                                         "authors": "Doe J", "title": "A book", "year": "1999"})
    assert added["slug"] == "nosuchthing" and added["token"] == "[[cite:nosuchthing]]"

    after = part_sources("DTXSID9000001", study, "methods", TEXT, "Materials and Methods")
    now = next(e for e in after["entries"] if e["slug"] == "nosuchthing")
    assert (now["kind"], now["cited"], after["unknown"]) == ("person_source", 1, 0)
    assert "Doe J" in now["entry"] and now["prefill"] is None


def test_a_listed_source_is_offered_once_and_not_after_it_is_added(study):
    from ui_api.writing_acts import add_source
    from ui_api.writing_references import _addable, _blank

    fill = {"kind": "paper", "authors": "Doe J", "title": "A paper", "container": "J Tox",
            "year": "2020", "doi": "10.1000/xyz"}
    entry = {**_blank("DTXSID9000001", None), "kind": "paper", "slug": "abc", "prefill": dict(fill)}
    assert _addable(study, [entry])[0]["prefill"] == fill           # offered
    add_source("DTXSID9000001", fill)
    again = {**_blank("DTXSID9000001", None), "kind": "paper", "slug": "abc", "prefill": dict(fill)}
    (marked,) = _addable(study, [again])
    assert marked["prefill"] is None and marked["added_by_hand"] is True
