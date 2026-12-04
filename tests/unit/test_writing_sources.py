"""Every written part lists its sources, token citations are listed, and a
person can add a source (ui_api.writing_references.part_sources,
ui_api.writing_acts.add_source). 2026-12-04."""

import json

import pytest


@pytest.fixture
def study(tmp_path, monkeypatch):
    import common.paths
    monkeypatch.setattr(common.paths, "SESSIONS_DIR", tmp_path, raising=False)
    folder = tmp_path / "DTXSID9000001"
    folder.mkdir()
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
