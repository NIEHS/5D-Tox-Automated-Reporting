"""The new interface's pages for looking at a knowledge base (ui_api.kb_browse):
the core's reads, refused and worded for a person."""

from __future__ import annotations

import pytest

from knowledge_base import registry
from safeguards.refusals import Refused
from tests.unit.test_kb_browse import PAPERS, QUERY, _make, kbs  # noqa: F401 — the toy knowledge bases
from ui_api import kb_browse
from ui_api.refusals import explain


def _code(exc) -> str:
    return explain(exc.value)["error"]["code"]


def test_the_overview_says_what_it_holds_and_what_to_notice(kbs):
    _make("kb", entities=[("p1", "rivers", "nile")])
    _make("other")
    view = kb_browse.overview_view("kb")
    assert view["say"] == ("kb holds 4 papers from 2 crawls of the query q, and 3 claims read out "
                           "of 2 papers.")
    assert {t["key"]: t["value"] for t in view["tiles"]} == {
        "papers": 4, "with_claims": 2, "claims": 3, "citation_edges": 2}
    assert view["notice"] == [
        "2 papers (50%) have no claim: nothing was read out of them.",
        "1 paper has no abstract on record.",
        "1 paper has no DOI, so a reference to it cannot be checked by DOI.",
        "1 paper has no year on record."]
    assert view["relevance"]["say"].startswith(
        "A crawl keeps a paper whose relevance score is at least 0.3, the query's threshold. "
        "1 paper (33%) scored within 0.1 of it")
    assert view["by_source"][0]["say"] == "2 papers, 1 seed; 2 papers with claims."
    assert "1 different value of “rivers”, read out of 1 paper" in view["fields"][0]["say"]
    assert view["others"] == ["other"] and view["default"] is False


def test_what_cannot_be_looked_at_is_refused_in_plain_words(kbs):
    _make("kb")
    registry.kb_dir("half").mkdir()
    registry.write_manifest("half", {"query": {"name": "q", "text": ""}, "complete": False,
                                     "stages": [{"stage": "crawl", "status": "failed"}]})
    for name, code in (("nothing", "knowledge_base_unknown"), ("half", "knowledge_base_unfinished"),
                       ("not a name", "knowledge_base_unknown")):
        for read in (lambda n=name: kb_browse.overview_view(n), lambda n=name: kb_browse.papers_view(n),
                     lambda n=name: kb_browse.paper_view(n, "p1"),
                     lambda n=name: kb_browse.compare_view("kb", n)):
            with pytest.raises(Refused) as e:
                read()
            assert _code(e) == code, name
    with pytest.raises(Refused) as e:
        kb_browse.paper_view("kb", "p9")
    assert _code(e) == "kb_paper_not_found"
    with pytest.raises(Refused) as e:
        kb_browse.compare_view("kb", "kb")
    assert _code(e) == "kb_compare_same"
    with pytest.raises(Refused) as e:
        kb_browse.papers_view("kb", sort="nonsense")
    assert _code(e) == "kb_papers_request_invalid"
    with pytest.raises(Refused) as e:
        kb_browse.papers_view("kb", not_in="kb")
    assert _code(e) == "kb_compare_same"


def test_a_page_of_papers_and_one_paper_are_worded(kbs):
    _make("kb")
    assert kb_browse.papers_view("kb")["say"] == "4 papers fit."
    assert kb_browse.papers_view("kb", search="renal")["say"] == "1 paper fits."
    assert kb_browse.papers_view("kb", search="zzz")["say"] == "No paper fits."
    p = kb_browse.paper_view("kb", "p1")
    assert p["doi_url"] == "https://doi.org/10.1/p1"
    assert p["claims_say"] == "2 claims read out of this paper."
    assert p["links_say"] == "Among the papers of kb: it cites 1 paper and is cited by 1 paper."
    old = kb_browse.paper_view("kb", "p4")
    assert old["doi_url"] is None and old["claims_say"] == "No claim was read out of this paper."


def test_a_comparison_says_what_one_holds_that_the_other_does_not(kbs):
    _make("old", tox=True, paper_genes=[("p1", "CYP1A1")], genes=[("CYP1A1", "moderate", 2, [])])
    _make("new", tox=True, papers=PAPERS[:3] + [("p5", "New", 2025, "main", 0.7, False)],
          text=QUERY + "# edited\n", paper_genes=[("p1", "CYP1A1"), ("p5", "HAVCR1")],
          genes=[("CYP1A1", "consensus", 4, []), ("HAVCR1", "single", 1, [])])
    out = kb_browse.compare_view("old", "new")
    assert out["say"] == ("new holds 1 paper that old does not, and lacks 1 paper that old holds. "
                          "3 papers are in both.")
    assert out["query"]["say"] == "They were made from different texts of the query q."
    assert out["fields"][0]["say"] == "“genes”: 2 values in new against 1 in old; 1 in both."
    assert {e["say"] for e in out["evidence"]} == {
        "Moderate agreement → Strong agreement", "Not counted in old → Named in one paper"}
    assert kb_browse.papers_view("new", not_in="old")["say"] == "1 paper fits; it is not in old."


def test_the_routes_answer(kbs, client):
    _make("kb")
    _make("other", papers=PAPERS[:2], claims=(), edges=())
    assert client.get("/api/v2/knowledge-bases/kb/overview").json()["counts"]["papers"] == 4
    r = client.get("/api/v2/knowledge-bases/kb/papers", params={
        "search": "kidney", "sort": "year", "descending": "false", "limit": 1})
    assert r.status_code == 200 and r.json()["rows"][0]["paper_id"] == "p2"
    assert client.get("/api/v2/knowledge-bases/kb/papers", params={"not_in": "other"}).json()["total"] == 2
    assert client.get("/api/v2/knowledge-bases/kb/papers/p1").json()["claims"]
    assert client.get("/api/v2/knowledge-bases/kb/compare/other").json()["papers"]["only_a"] == 2
    r = client.get("/api/v2/knowledge-bases/nothing/overview")
    assert r.status_code == 404 and r.json()["error"]["code"] == "knowledge_base_unknown"
    r = client.get("/api/v2/knowledge-bases/kb/papers/p9")
    assert r.status_code == 404 and r.json()["error"]["code"] == "kb_paper_not_found"


def test_the_counts_the_claims_and_a_value_are_worded_and_refused(kbs, client):
    from tests.unit.test_kb_browse import ENTS
    _make("kb", entities=ENTS)
    assert kb_browse.facets_view("kb", source="main")["total"] == 2
    page = kb_browse.claims_view("kb", search="renal")
    assert page["say"] == ("1 claim fits, read out of 1 paper. The claims of the most relevant "
                           "papers come first.")
    assert kb_browse.claims_view("kb", search="zzz")["say"] == "No claim fits."
    v = kb_browse.value_view("kb", "rivers", "nile")
    assert v["say"] == ("“nile” was read out of 2 papers of kb as one of the “rivers”. Those "
                        "papers carry 3 claims.")
    assert {t["say"] for t in v["together"]} == {
        "Other values of “rivers” read out of the same papers",
        "Values of “methods” read out of the same papers"}
    with pytest.raises(Refused) as e:
        kb_browse.value_view("kb", "rivers", "danube")
    assert _code(e) == "kb_value_not_found"
    assert "spelled another way" in explain(e.value)["error"]["say"]
    for read in (lambda: kb_browse.facets_view("nothing"), lambda: kb_browse.claims_view("nothing"),
                 lambda: kb_browse.value_view("nothing", "rivers", "nile")):
        with pytest.raises(Refused) as e:
            read()
        assert _code(e) == "knowledge_base_unknown"

    assert client.get("/api/v2/knowledge-bases/kb/facets", params={"with_claims": "true"}).json()["total"] == 2
    assert client.get("/api/v2/knowledge-bases/kb/claims", params={"field": "rivers", "value": "amazon"}).json()["total"] == 1
    r = client.get("/api/v2/knowledge-bases/kb/value", params={"field": "rivers", "value": "a/b c"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "kb_value_not_found"
    assert client.get("/api/v2/knowledge-bases/kb/value", params={"field": "rivers", "value": "nile"}).json()["papers"] == 2


def test_a_gene_page_says_its_consensus_and_annotations(kbs):
    _make("tox", tox=True, paper_genes=[("p1", "CYP1A1")], genes=[("CYP1A1", "consensus", 4, ["liver"])])
    v = kb_browse.value_view("tox", "genes", "CYP1A1")
    assert v["consensus"]["say"] == ("Strong agreement: counted 4 times across the papers, with "
                                     "1 different value of what the consensus groups by.")
    assert v["go_say"] == "No GO term is annotated to it in this knowledge base."
    assert v["pathways_say"] == "It is in no pathway of this knowledge base."


def test_the_grid_is_worded_and_refused(kbs, client):
    from tests.unit.test_kb_browse import _grid_kb
    _grid_kb()
    g = kb_browse.grid_view("tox")
    assert g["say"] == ("Each cell is the number of papers a value of “genes” and a value of "
                        "“organs” were both read out of. The rows are the 3 read out of the most "
                        "papers; the columns are the 3 most frequent values of “organs”.")
    assert g["rows"][0]["label"] == "Strong agreement"
    assert g["level_options"][0] == {"evidence": "consensus", "label": "Strong agreement"}
    cut = kb_browse.grid_view("tox", rows=2, sort="kidney")
    assert "the 2 read out of the most papers that also have “kidney”, of 3;" in cut["say"]
    _make("one", entities=[("p1", "rivers", "nile")])
    for read, code in ((lambda: kb_browse.grid_view("one"), "kb_grid_unavailable"),
                       (lambda: kb_browse.grid_view("tox", sort="spleen"), "kb_grid_request_invalid"),
                       (lambda: kb_browse.grid_view("nothing"), "knowledge_base_unknown")):
        with pytest.raises(Refused) as e:
            read()
        assert _code(e) == code

    r = client.get("/api/v2/knowledge-bases/tox/grid",
                   params=[("evidence", "consensus"), ("evidence", "moderate"), ("rows", "5")])
    assert r.status_code == 200 and [x["value"] for x in r.json()["rows"]] == ["CYP1A1", "AHR"]
    cell = {"field": "genes", "value": "CYP1A1", "also_field": "organs", "also_value": "kidney"}
    assert client.get("/api/v2/knowledge-bases/tox/papers", params=cell).json()["total"] == 2
    assert client.get("/api/v2/knowledge-bases/tox/facets", params=cell).json()["total"] == 2


def test_the_go_map_is_worded_and_refused(kbs, client):
    from tests.unit.test_kb_browse import ENTS, _go_kb
    _go_kb()
    m = kb_browse.go_map_view("tox")
    assert m["say"] == ("4 GO terms in 2 clusters, and 1 term outside every cluster. The papers "
                        "name a gene of 3 terms.")
    assert m["clusters"][0]["say"] == ("2 terms, among them: xenobiotic metabolic process; "
                                       "response to toxic substance.")
    assert "only the shading is this knowledge base's" in m["read_say"]
    t = kb_browse.go_term_view("tox", "GO:1")
    assert t["say"] == "3 genes annotated to it; the papers name 2 of them."
    assert t["cluster_say"] == "In cluster 0." and t["genes"][0]["label"] == "Strong agreement"
    assert kb_browse.go_term_view("tox", "GO:4")["cluster_say"] == "Outside every cluster."
    _make("generic", entities=ENTS)
    for read, code in ((lambda: kb_browse.go_map_view("generic"), "kb_go_unavailable"),
                       (lambda: kb_browse.go_term_view("generic", "GO:1"), "kb_go_unavailable"),
                       (lambda: kb_browse.go_term_view("tox", "GO:9"), "kb_go_term_not_found"),
                       (lambda: kb_browse.go_map_view("nothing"), "knowledge_base_unknown")):
        with pytest.raises(Refused) as e:
            read()
        assert _code(e) == code
    assert len(client.get("/api/v2/knowledge-bases/tox/go-map").json()["terms"]) == 4
    assert client.get("/api/v2/knowledge-bases/tox/go-terms/GO:1").json()["genes_named"] == 2
    r = client.get("/api/v2/knowledge-bases/generic/go-map")
    assert r.status_code == 409 and r.json()["error"]["code"] == "kb_go_unavailable"
