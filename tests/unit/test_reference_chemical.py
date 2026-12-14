"""Does a cited source name the test article? (rendering.reference_chemical),
the third verdict it asks for (rendering.reference_verdicts), and a model's
reading of the citing sentences as a suggestion (narrative.citation_reading)."""

import json
import re

import pytest

from rendering import reference_chemical as rc
from rendering import reference_verdicts as rv

ID = "DTXSID7000001"
IDENTITY = {"name": "1,4-Dichlorobenzene", "casrn": "106-46-7", "dtxsid": ID}

# The Background's own list: the number its text cites each source by.
SOURCES = [
    {"n": 1, "kind": "report", "authors": ["ATSDR"], "title": "Toxicological Profile for Dichlorobenzenes",
     "year": 2006, "url": "https://example.org/atsdr"},
    {"n": 2, "kind": "report", "authors": ["EPA"], "title": "IRIS Summary: 1,2-Dichlorobenzene",
     "year": 1990, "url": "https://example.org/iris"},
    {"n": 3, "kind": "paper", "authors": ["Lake B"], "title": "Hepatic effects of para-dichlorobenzene",
     "year": 1997, "doi": "10.1000/lake"},
    {"n": 4, "kind": "website", "authors": ["PubChem"], "title": "Compound summary for CID 4685",
     "year": 2026, "url": "https://example.org/pubchem"},
]


def _slugs():
    from narrative.sources import background_sources
    return background_sources([], SOURCES)[1]


def _prompt():
    """The Background's prompt as the writer lays it out, from its own formatters."""
    from narrative import background_writer as bw

    data = bw.BackgroundData.__new__(bw.BackgroundData)
    data.documents = [
        {"n": 1, "label": "ATSDR profile", "text": "This profile covers 1,2-, 1,3- and "
         "1,4-dichlorobenzene (CAS 106-46-7).\nThe liver is a target of 1,4-dichlorobenzene."},
        {"n": 2, "label": "IRIS", "text": "1,2-Dichlorobenzene (CASRN 95-50-1). The critical "
         "effect is on the kidney."},
    ]
    data.mechanism_papers = [{"kind": "paper", "authors": ["Lake B"], "year": 1997,
                              "title": "Hepatic effects of para-dichlorobenzene",
                              "abstract": "Rats given p-dichlorobenzene (106-46-7) showed "
                                          "hepatocyte proliferation."}]
    return "\n".join([
        "=== REFERENCE SOURCES AVAILABLE ===", "(the inventory)", "",
        bw._format_documents(data),
        bw._format_mechanism_papers(data, start=3), "",
        "=== INSTRUCTIONS ===", "Write the Background."])


def _record(slugs, extra=()):
    refs = []
    for n, source in enumerate(SOURCES, 1):
        refs.append({"number": n, "slug": slugs[n], "origin": "background", "kind": source["kind"],
                     "entry": f"{source['authors'][0]}. {source['title']}. {source['year']}.",
                     "title": source["title"],
                     "sentences": [f"Sentence {n}a about the chemical.", f"Sentence {n}b."]})
    return {"references": [*refs, *extra]}


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / ID
    (folder / "narrative_runs" / "background").mkdir(parents=True)
    (folder / "identity.json").write_text(json.dumps(IDENTITY))
    (folder / "background.json").write_text(json.dumps({"references": [], "sources": SOURCES}))
    (folder / "narrative_runs" / "background" / "r20261214T000000-aaaaaa.json").write_text(
        json.dumps({"section": "background", "prompt": {"system": "s", "user": _prompt()}}))
    return folder


# ---------------------------------------------------------------------------
# What the writer was given, read back
# ---------------------------------------------------------------------------

def test_the_text_of_each_source_is_read_back_from_the_prompt_as_it_was_sent():
    from narrative.background_writer import documents_said

    said = documents_said(_prompt())
    assert set(said) == {1, 2, 3}
    assert said[1].endswith("The liver is a target of 1,4-dichlorobenzene.")   # every line of a block
    assert said[2].startswith("1,2-Dichlorobenzene (CASRN 95-50-1)")
    assert said[3].startswith("Rats given p-dichlorobenzene")                  # a paper's abstract
    assert "INSTRUCTIONS" not in "".join(said.values())
    assert documents_said("") == {} and documents_said(None) == {}


# ---------------------------------------------------------------------------
# The search for the chemical's names
# ---------------------------------------------------------------------------

def test_a_name_is_found_as_whole_words_whatever_its_punctuation():
    names = rc.terms(IDENTITY)
    assert [t["what"] for t in names] == ["name", "CAS number", "DTXSID"]
    assert rc.named_by("Exposure to 1,4 dichlorobenzene in air", names)[0]["what"] == "name"
    assert rc.named_by("CASRN: 106-46-7.", names)[0]["what"] == "CAS number"
    assert rc.named_by("1,2-dichlorobenzene; 2106-46-70", names) == []       # another isomer; part of a number
    assert rc.terms({"name": "X"}) == [] and rc.terms(None) == []


def test_each_background_source_is_said_to_name_the_test_article_or_not(study):
    slugs = _slugs()
    flags = rc.flags(study, _record(slugs))
    # 1: its title names the class, its text the chemical
    assert flags[slugs[1]]["named"] and flags[slugs[1]]["searched"] == [rc.ENTRY, rc.TEXT]
    assert {t["what"] for t in flags[slugs[1]]["by"]} == {"name", "CAS number"}
    # 2: a document about another isomer
    assert not flags[slugs[2]]["named"] and flags[slugs[2]]["text_on_record"]
    # 3: another name in the title, the CAS number in the abstract
    assert [t["what"] for t in flags[slugs[3]]["by"]] == ["CAS number"]
    # 4: nothing but its entry on record, and the entry does not name it
    assert not flags[slugs[4]]["named"] and flags[slugs[4]]["searched"] == [rc.ENTRY]
    assert rc.flagged(study, _record(slugs)) == {slugs[2], slugs[4]}


def test_the_question_is_asked_of_background_and_person_sources_only(study):
    extra = [{"number": 9, "slug": "kb", "origin": "knowledge_base", "entry": "A gene paper."},
             {"number": 10, "slug": "lib", "origin": "library", "entry": "Williams 1971."},
             {"number": 11, "slug": "file", "origin": "study_file", "entry": "A study file."},
             {"number": 12, "slug": "mine", "origin": "person", "entry": "A paper on benzene."},
             {"number": 13, "slug": "mine2", "origin": "person",
              "entry": "A paper on 1,4-dichlorobenzene."}]
    flags = rc.flags(study, _record(_slugs(), extra))
    assert {"kb", "lib", "file"}.isdisjoint(flags)
    assert not flags["mine"]["named"] and flags["mine2"]["named"]


def test_the_names_the_sources_were_gathered_by_are_searched_for_too(study):
    """A Background run records the names its sources were gathered by; a
    document that uses another name of the chemical then names it.  A short
    synonym is not searched for: it is found in texts that do not mean it."""
    slugs = _slugs()
    record = {"references": [{"number": 5, "slug": "iarc", "origin": "background",
                              "entry": "IARC. Some chemicals: para-dichlorobenzene. 1999."},
                             {"number": 6, "slug": "pdb", "origin": "background",
                              "entry": "The PDB archive of protein structures. 2020."}]}
    assert rc.flagged(study, record) == {"iarc", "pdb"}
    run = next((study / "narrative_runs" / "background").glob("r*.json"))
    kept = json.loads(run.read_text())
    kept["chemical_names"] = ["1,4-Dichlorobenzene", "para-Dichlorobenzene", "PDB"]
    run.write_text(json.dumps(kept))
    flags = rc.flags(study, record)
    assert flags["iarc"]["by"] == [{"what": "synonym", "term": "para-Dichlorobenzene"}]
    assert not flags["pdb"]["named"]
    assert slugs  # the Background's own sources are untouched by this


def test_a_background_run_keeps_the_names_its_sources_were_gathered_by():
    from types import SimpleNamespace

    from narrative.background_writer import _chemical_names, background_run_record

    data = SimpleNamespace(identity=SimpleNamespace(
        name="1,4-Dichlorobenzene", iupac_name="1,4-dichlorobenzene",
        synonyms=["p-Dichlorobenzene", "1,4-Dichlorobenzene", ""]))
    names = _chemical_names(data)
    assert names == ["1,4-Dichlorobenzene", "1,4-dichlorobenzene", "p-Dichlorobenzene"]
    assert background_run_record("X", {"chemical_names": names})["chemical_names"] == names
    assert background_run_record("X", {})["chemical_names"] == []


def test_a_study_with_no_name_of_its_test_article_asks_nothing(study):
    (study / "identity.json").write_text(json.dumps({"name": "X"}))
    assert rc.flags(study, _record(_slugs())) == {}


# ---------------------------------------------------------------------------
# The third verdict
# ---------------------------------------------------------------------------

def test_a_source_that_does_not_name_the_chemical_has_a_third_verdict_to_give(study):
    slugs = _slugs()
    record = _record(slugs)
    unnamed = rc.flagged(study, record)
    work = rv.work(record, rv.load(ID), unnamed)
    by_slug = {r["slug"]: r for r in work["references"]}
    assert by_slug[slugs[2]]["chemical"] == {"state": "not_given"}
    assert by_slug[slugs[1]]["chemical"] is None
    # 4 references, 2 sentences each, and the question of two of them
    assert work["counts"]["verdicts"] == 4 * 3 + 2 and work["counts"]["not_naming"] == 2

    # either answer says why
    with pytest.raises(rv.VerdictError) as e:
        rv.give(ID, record, slugs[2], rv.VALIDATED, question=rv.CHEMICAL)
    assert e.value.code == "verdict_needs_reason"
    rv.give(ID, record, slugs[4], rv.VALIDATED, question=rv.CHEMICAL,
            note="The compound summary is of CID 4685, which is this chemical.")
    rv.give(ID, record, slugs[2], rv.REJECTED, question=rv.CHEMICAL,
            note="This is the summary of the 1,2 isomer.")
    work = rv.work(record, rv.load(ID), unnamed)
    by_slug = {r["slug"]: r for r in work["references"]}
    assert by_slug[slugs[4]]["chemical"]["state"] == "validated"
    assert by_slug[slugs[2]]["rejected"] and work["counts"]["rejected"] == 1

    # the reference is not settled by its other verdicts alone
    for n in (4,):
        rv.give(ID, record, slugs[n], rv.VALIDATED)
        for sentence in record["references"][n - 1]["sentences"]:
            rv.give(ID, record, slugs[n], rv.VALIDATED, sentence=rv.sentence_id(sentence))
    assert {r["slug"]: r for r in rv.work(record, rv.load(ID), unnamed)["references"]}[
        slugs[4]]["settled"]
    rv.take_back(ID, slugs[4], question=rv.CHEMICAL)
    assert not {r["slug"]: r for r in rv.work(record, rv.load(ID), unnamed)["references"]}[
        slugs[4]]["settled"]


def test_publishing_waits_for_the_third_verdict(study):
    slugs = _slugs()
    record = {"references": [r for r in _record(slugs)["references"] if r["number"] == 4]}
    rv.give(ID, record, slugs[4], rv.VALIDATED)
    for sentence in record["references"][0]["sentences"]:
        rv.give(ID, record, slugs[4], rv.VALIDATED, sentence=rv.sentence_id(sentence))
    assert rv.unsettled(record, rv.load(ID)) == []                     # were it not flagged
    waits = rv.unsettled(record, rv.load(ID), rc.flagged(study, record))
    assert [(b["reason"], b["count"]) for b in waits] == [("references_not_validated", 1)]


# ---------------------------------------------------------------------------
# The page's backend, and a model's reading
# ---------------------------------------------------------------------------

def _hold(study, record):
    from rendering.kept_render import content_fingerprint

    (study / "citations_check.json").write_text(json.dumps(
        {"passed": True, **record, "content_fingerprint": content_fingerprint(ID)}))


def test_the_page_says_what_was_searched_and_asks_the_question(study, client):
    slugs = _slugs()
    _hold(study, _record(slugs))
    view = client.get(f"/api/v2/studies/{ID}/references/validation").json()
    by_slug = {r["slug"]: r for r in view["references"]}
    named, unnamed, bare = by_slug[slugs[1]], by_slug[slugs[2]], by_slug[slugs[4]]
    assert named["names_test_article"]["named"] and named["chemical"] is None
    assert "106-46-7" in named["names_test_article"]["say"]
    assert unnamed["names_test_article"]["say"].startswith("Does not name the test article.")
    assert "is not on record" in bare["names_test_article"]["say"]
    assert unnamed["chemical"] == {"state": "not_given"}
    assert view["counts"]["not_naming"] == 2 and "chemical_say" in view
    assert not re.search(r"\b(you|your)\b", json.dumps(view), re.I)

    put = lambda **body: client.put(f"/api/v2/studies/{ID}/references/verdicts", json=body)  # noqa: E731
    r = put(slug=slugs[2], verdict="rejected", question="chemical")
    assert r.status_code == 422 and r.json()["error"]["code"] == "verdict_needs_reason"
    r = put(slug=slugs[1], verdict="validated", question="chemical", note="it is")
    assert r.status_code == 422 and r.json()["error"]["code"] == "verdict_not_asked"
    r = put(slug=slugs[2], verdict="rejected", question="chemical", note="the 1,2 isomer")
    assert r.status_code == 200 and "use for this chemical is rejected" in r.json()["say"]
    r = client.delete(f"/api/v2/studies/{ID}/references/verdicts/{slugs[2]}",
                      params={"question": "chemical"})
    assert r.status_code == 200


def test_a_model_reads_the_sentences_against_the_source_as_a_suggestion(study, client, monkeypatch):
    from narrative import citation_reading as cr

    slugs = _slugs()
    record = _record(slugs)
    _hold(study, record)
    sent = {}

    def answer(dtxsid, prompt):
        sent["prompt"] = prompt
        return {"sentences": [
            {"n": 1, "about": "no", "why": "The source is of “1,2-Dichlorobenzene (CASRN 95-50-1)”."},
            {"n": 2, "about": "sideways", "why": "not one of the answers"}]}
    monkeypatch.setattr(cr, "_ask", answer)

    r = client.post(f"/api/v2/studies/{ID}/references/{slugs[2]}/reading")
    assert r.status_code == 200 and r.json()["answered"] == 1 and r.json()["asked"] == 2
    assert "It is a suggestion" in r.json()["say"]
    # what was sent: the chemical's names, the source's text, the sentences
    assert "106-46-7 (CAS number)" in sent["prompt"] and "CASRN 95-50-1" in sent["prompt"]
    assert "1. Sentence 2a about the chemical." in sent["prompt"]

    view = client.get(f"/api/v2/studies/{ID}/references/validation").json()
    ref = {r["slug"]: r for r in view["references"]}[slugs[2]]
    assert ref["sentences"][0]["reading"]["about"] == "no"
    assert ref["sentences"][1]["reading"] is None
    # a reading is no verdict: nothing is validated or rejected by it
    assert ref["sentences"][0]["state"] == "not_given" and view["counts"]["validated"] == 0
    assert view["counts"]["rejected"] == 0

    # no text on record: nothing to read against
    r = client.post(f"/api/v2/studies/{ID}/references/{slugs[4]}/reading")
    assert r.status_code == 409 and r.json()["error"]["code"] == "reading_not_possible"
    assert "not on record" in r.json()["error"]["say"]
    # the model gives nothing usable: said, and what is kept stays
    monkeypatch.setattr(cr, "_ask", lambda *a: {"nothing": True})
    r = client.post(f"/api/v2/studies/{ID}/references/{slugs[2]}/reading")
    assert r.status_code == 502 and r.json()["error"]["code"] == "reading_unavailable"
    assert cr.read(study)[slugs[2]]


def test_a_reading_holds_only_while_the_source_text_is_what_it_was_made_on(study, monkeypatch):
    from narrative import citation_reading as cr

    slugs = _slugs()
    reference = rv.work(_record(slugs), None)["references"][1]
    monkeypatch.setattr(cr, "_ask", lambda *a: {"sentences": [{"n": 1, "about": "yes", "why": "w"}]})
    cr.ask(ID, study, reference, rc.texts_given(study)[slugs[2]], rc.terms(IDENTITY))
    assert cr.readings_that_hold(study, [reference])
    run = next((study / "narrative_runs" / "background").glob("r*.json"))
    run.write_text(run.read_text().replace("The critical effect is on the kidney.",
                                           "The critical effect is on the liver."))
    assert cr.readings_that_hold(study, [reference]) == {}


def test_a_model_the_data_may_not_go_to_is_not_asked(study, client, monkeypatch):
    from narrative import model_policy

    slugs = _slugs()
    _hold(study, _record(slugs))

    def refuse(dtxsid, models):
        raise model_policy.ModelNotAllowed("not for unpublished data")
    monkeypatch.setattr(model_policy, "check", refuse)
    r = client.post(f"/api/v2/studies/{ID}/references/{slugs[2]}/reading")
    assert r.status_code == 403 and r.json()["error"]["code"] == "model_not_allowed"


def test_a_long_source_is_sent_as_its_beginning_and_the_passages_about_the_chemical():
    from narrative.citation_reading import excerpt

    names = rc.terms(IDENTITY)
    text = ("Preface. " + "x" * 40000 + " The 1,4-dichlorobenzene group showed liver effects. "
            + "y" * 40000 + " CAS 106-46-7 again. " + "z" * 5000)
    sent = excerpt(text, names)
    assert len(sent) < len(text) / 2 and sent.startswith("Preface.")
    assert "liver effects" in sent and "106-46-7 again" in sent and "[…]" in sent
    assert excerpt("short text", names) == "short text"
