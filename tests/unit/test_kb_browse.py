"""Looking at a knowledge base (knowledge_base.browse): what it holds, its
papers by page, one paper, and how two differ.  Read off the tables that are
there; a table a database lacks is left out, never assumed; nothing is
written."""

from __future__ import annotations

import duckdb
import pytest

from knowledge_base import browse, registry
from knowledge_base.build_db import GENERIC_SQL, TOX_SQL

QUERY = "format: 1\ncrawler: {relevance_threshold: 0.3}\ncrawls: [{name: main, seeds: ['DOI:1']}]\n"

PAPERS = [  # id, title, year, source, score, seed
    ("p1", "Liver transcriptomics of a solvent", 2021, "main", 0.92, True),
    ("p2", "Kidney transporters and toxicity", 2019, "main", 0.55, False),
    ("p3", "A review of dose response", 2023, "organ", 0.31, False),
    ("p4", "An old paper", None, "organ", None, False),
]
CLAIMS = [("p1", "The solvent induces Cyp1a1 in liver."), ("p1", "Effects are dose dependent."),
          ("p2", "Transporters mediate renal injury.")]
EDGES = [("p1", "p2"), ("p3", "p1")]


def _make(name, *, papers=PAPERS, claims=CLAIMS, edges=EDGES, entities=(), genes=(),
          paper_genes=(), paper_organs=(), tox=False, text=QUERY, sources=("main", "organ")):
    d = registry.kb_dir(name)
    d.mkdir(parents=True)
    con = duckdb.connect(str(d / registry.DB_FILE))
    for stmt in (GENERIC_SQL + (TOX_SQL if tox else "")).split(";"):
        if stmt.strip():
            con.execute(stmt)
    for pid, title, year, source, score, seed in papers:
        con.execute("INSERT INTO papers VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    [pid, title, year, "abstract" if pid != "p4" else None, "J Tox",
                     f"10.1/{pid}" if pid != "p4" else None, 5, 9, score, seed, pid == "p3", source])
    con.executemany("INSERT INTO paper_claims VALUES (?,?)", list(claims)) if claims else None
    con.executemany("INSERT INTO citation_edges VALUES (?,?)", list(edges)) if edges else None
    con.executemany("INSERT INTO paper_entities VALUES (?,?,?)", list(entities)) if entities else None
    if tox:
        con.executemany("INSERT INTO genes VALUES (?,?,?,?)", list(genes)) if genes else None
        con.executemany("INSERT INTO paper_genes VALUES (?,?)", list(paper_genes)) if paper_genes else None
        con.executemany("INSERT INTO paper_organs VALUES (?,?)", list(paper_organs)) if paper_organs else None
    con.close()
    registry.write_manifest(name, {"query": {"name": "q", "text": text}, "complete": True,
                                   "stages": [], "sources": list(sources)})


@pytest.fixture()
def kbs(tmp_path, monkeypatch):
    root = tmp_path / "knowledge_bases"
    root.mkdir()
    monkeypatch.setattr(registry, "KB_ROOT", root)
    return root


def _digest(root) -> dict:
    return {p.name: registry.sha256_of(p) for p in root.glob("*/kb.duckdb")}


# ---------------------------------------------------------------------------

def test_the_overview_counts_what_is_there(kbs):
    _make("generic", entities=[("p1", "rivers", "nile"), ("p2", "rivers", "nile"),
                               ("p2", "rivers", "amazon"), ("p1", "methods", "rna-seq")])
    before = _digest(kbs)
    view = browse.overview("generic")
    assert view["counts"] == {"papers": 4, "seeds": 1, "reviews": 1, "with_abstract": 3,
                              "without_doi": 1, "with_claims": 2, "claims": 3, "citation_edges": 2}
    assert view["by_source"] == [{"source": "main", "papers": 2, "seeds": 1, "with_claims": 2},
                                 {"source": "organ", "papers": 2, "seeds": 0, "with_claims": 0}]
    assert view["by_year"] == [{"year": 2019, "papers": 1}, {"year": 2021, "papers": 1},
                               {"year": 2023, "papers": 1}] and view["year_unknown"] == 1
    bins = {round(b["from"], 1): b["papers"] for b in view["relevance"]["bins"]}
    assert bins[0.9] == 1 and bins[0.5] == 1 and bins[0.3] == 1 and sum(bins.values()) == 3
    assert view["relevance"]["unknown"] == 1 and view["relevance"]["threshold"] == 0.3
    fields = {f["field"]: f for f in view["fields"]}
    assert set(fields) == {"methods", "rivers"}
    assert fields["rivers"]["distinct"] == 2 and fields["rivers"]["papers"] == 2
    assert fields["rivers"]["top"] == [{"value": "nile", "papers": 2}, {"value": "amazon", "papers": 1}]
    assert view["evidence"] == []                       # no consensus table: left out
    assert _digest(kbs) == before                       # read, never written


def test_a_database_of_the_older_contract_reads_its_gene_and_organ_tables(kbs):
    _make("tox", tox=True, paper_genes=[("p1", "CYP1A1"), ("p2", "CYP1A1"), ("p2", "SLC22A6")],
          paper_organs=[("p1", "liver"), ("p2", "kidney")],
          genes=[("CYP1A1", "consensus", 4, ["liver"]), ("SLC22A6", "single", 1, ["kidney"]),
                 ("ACTB", None, None, [])])
    view = browse.overview("tox")
    fields = {f["field"]: f for f in view["fields"]}
    assert fields["genes"]["top"][0] == {"value": "CYP1A1", "papers": 2}
    assert fields["organs"]["distinct"] == 2
    assert view["evidence"] == [{"evidence": "consensus", "values": 1}, {"evidence": "single", "values": 1}]


def test_a_field_kept_in_both_places_is_counted_once(kbs):
    _make("both", tox=True, entities=[("p1", "genes", "CYP1A1")], paper_genes=[("p1", "CYP1A1")])
    fields = {f["field"]: f for f in browse.overview("both")["fields"]}
    assert fields["genes"]["top"] == [{"value": "CYP1A1", "papers": 1}]


def test_an_unfinished_knowledge_base_is_not_browsed(kbs):
    d = registry.kb_dir("half")
    d.mkdir()
    registry.write_manifest("half", {"query": {"name": "q", "text": ""}, "complete": False, "stages": []})
    for read in (lambda: browse.overview("half"), lambda: browse.papers("half"),
                 lambda: browse.paper("half", "p1")):
        with pytest.raises(registry.KnowledgeBaseError):
            read()


def test_the_papers_are_filtered_sorted_and_paged(kbs):
    _make("kb", entities=[("p1", "rivers", "nile"), ("p2", "rivers", "nile")])
    page = browse.papers("kb")
    assert page["total"] == 4 and [r["paper_id"] for r in page["rows"]] == ["p1", "p2", "p3", "p4"]
    assert page["rows"][0]["claims"] == 2 and page["rows"][0]["is_seed"] is True
    assert page["rows"][3]["relevance_score"] is None        # a paper without a score comes last

    assert [r["paper_id"] for r in browse.papers("kb", sort="year", descending=False)["rows"]] == \
        ["p2", "p1", "p3", "p4"]
    assert [r["paper_id"] for r in browse.papers("kb", search="renal")["rows"]] == ["p2"]   # a claim
    assert [r["paper_id"] for r in browse.papers("kb", search="REVIEW")["rows"]] == ["p3"]  # a title
    assert browse.papers("kb", source="organ")["total"] == 2
    assert [r["paper_id"] for r in browse.papers("kb", year_from=2020, year_to=2022)["rows"]] == ["p1"]
    assert browse.papers("kb", field="rivers", value="nile")["total"] == 2
    assert browse.papers("kb", field="rivers", value="volga")["total"] == 0
    assert browse.papers("kb", with_claims=False)["total"] == 2
    assert [r["paper_id"] for r in browse.papers("kb", seeds=True)["rows"]] == ["p1"]

    second = browse.papers("kb", offset=1, limit=2)
    assert second["total"] == 4 and [r["paper_id"] for r in second["rows"]] == ["p2", "p3"]
    assert browse.papers("kb", limit=10_000)["limit"] == browse.PAGE_MAX


def test_a_sort_or_a_filter_that_is_not_one_is_refused(kbs):
    _make("kb")
    with pytest.raises(ValueError, match="sorted by"):
        browse.papers("kb", sort="title; DROP TABLE papers")
    with pytest.raises(ValueError, match="together"):
        browse.papers("kb", field="rivers")
    assert browse.papers("kb", search="'; DROP TABLE papers; --")["total"] == 0
    assert browse.papers("kb")["total"] == 4


def test_one_paper_shows_its_claims_values_and_citations_within_the_knowledge_base(kbs):
    _make("kb", entities=[("p1", "rivers", "nile"), ("p1", "methods", "rna-seq")])
    p = browse.paper("kb", "p1")
    assert p["title"].startswith("Liver") and p["doi"] == "10.1/p1" and p["source"] == "main"
    assert p["claims"] == [c for i, c in CLAIMS if i == "p1"]
    assert p["values"] == [{"field": "methods", "values": ["rna-seq"]},
                           {"field": "rivers", "values": ["nile"]}]
    assert [c["paper_id"] for c in p["cites"]] == ["p2"]
    assert [c["paper_id"] for c in p["cited_by"]] == ["p3"]
    with pytest.raises(browse.NoSuchPaper):
        browse.paper("kb", "p9")


def test_two_knowledge_bases_are_compared_paper_by_paper_and_value_by_value(kbs):
    _make("old", tox=True, paper_genes=[("p1", "CYP1A1"), ("p2", "SLC22A6")],
          paper_organs=[("p1", "liver")],
          genes=[("CYP1A1", "moderate", 2, []), ("SLC22A6", "consensus", 3, []), ("TNF", "single", 1, [])])
    new_papers = [p for p in PAPERS if p[0] != "p4"] + [
        ("p5", "A new paper", 2025, "kidney", 0.7, False), ("p6", "Another", 2025, "kidney", 0.6, False)]
    _make("new", tox=True, papers=new_papers, text=QUERY + "# edited\n",
          sources=("main", "organ", "kidney"),
          paper_genes=[("p1", "CYP1A1"), ("p5", "HAVCR1"), ("p6", "HAVCR1"), ("p5", "LCN2")],
          paper_organs=[("p1", "liver"), ("p5", "kidney")],
          genes=[("CYP1A1", "consensus", 4, []), ("HAVCR1", "moderate", 2, []), ("TNF", "single", 1, [])])
    before = _digest(kbs)
    out = browse.compare("old", "new")
    assert out["papers"] == {"a": 4, "b": 5, "shared": 3, "only_a": 1, "only_b": 2}
    assert out["by_source"] == [
        {"source": "main", "a": {"papers": 2, "shared": 2}, "b": {"papers": 2, "shared": 2}},
        {"source": "organ", "a": {"papers": 2, "shared": 1}, "b": {"papers": 1, "shared": 1}},
        {"source": "kidney", "a": None, "b": {"papers": 2, "shared": 0}}]
    genes = next(f for f in out["fields"] if f["field"] == "genes")
    assert (genes["a"], genes["b"], genes["shared"]) == (2, 3, 1)
    assert genes["only_b"] == [{"value": "HAVCR1", "papers": 2}, {"value": "LCN2", "papers": 1}]
    assert genes["only_a"] == [{"value": "SLC22A6", "papers": 1}]
    moves = {(e["from"], e["to"]): e for e in out["evidence"]}
    assert moves[("moderate", "consensus")]["examples"] == ["CYP1A1"]
    assert moves[("consensus", None)]["examples"] == ["SLC22A6"]
    assert moves[(None, "moderate")]["examples"] == ["HAVCR1"]
    assert ("single", "single") not in moves
    assert {t["table"]: (t["a"], t["b"]) for t in out["tables"]}["papers"] == (4, 5)
    assert out["query"]["same_text"] is False and "+# edited" in out["query"]["diff"]
    assert _digest(kbs) == before

    # the papers only one of them holds can be paged like any others
    assert [r["paper_id"] for r in browse.papers("new", not_in="old")["rows"]] == ["p5", "p6"]
    assert [r["paper_id"] for r in browse.papers("old", not_in="new")["rows"]] == ["p4"]
    with pytest.raises(ValueError):
        browse.compare("old", "old")


def test_a_comparison_lists_the_crawls_in_the_first_ones_order(kbs):
    _make("first", sources=("main", "organ"))
    _make("second", papers=PAPERS[:2] + [("p9", "Later", 2025, "extra", 0.5, False)],
          sources=("main", "extra"))
    assert [s["source"] for s in browse.compare("first", "second")["by_source"]] == \
        ["main", "organ", "extra"]


def test_the_baseline_knowledge_base_reads(monkeypatch):
    """The May 2026 knowledge base, where it is on disk: the overview agrees
    with its manifest."""
    try:
        manifest = registry.usable("baseline-2026-05")
    except registry.KnowledgeBaseError:
        pytest.skip("the baseline knowledge base is not on this machine")
    view = browse.overview("baseline-2026-05")
    assert view["counts"]["papers"] == manifest["tables"]["papers"]
    assert view["counts"]["claims"] == manifest["tables"]["paper_claims"]
    assert sum(s["papers"] for s in view["by_source"]) == view["counts"]["papers"]
    assert [s["source"] for s in view["by_source"]] == manifest["sources"]
    assert {"genes", "organs"} <= {f["field"] for f in view["fields"]}
    page = browse.papers("baseline-2026-05", limit=5)
    assert page["total"] == view["counts"]["papers"] and len(page["rows"]) == 5
    assert browse.paper("baseline-2026-05", page["rows"][0]["paper_id"])["title"]


# ---------------------------------------------------------------------------
# The counts beside the filters, the claims, one value
# ---------------------------------------------------------------------------

ENTS = [("p1", "rivers", "nile"), ("p2", "rivers", "nile"), ("p2", "rivers", "amazon"),
        ("p3", "rivers", "volga"), ("p1", "methods", "rna-seq"), ("p2", "methods", "rna-seq")]


def test_the_counts_beside_the_filters_follow_the_other_filters(kbs):
    _make("kb", entities=ENTS)
    f = browse.facets("kb")
    assert f["total"] == 4
    assert f["sources"] == [{"source": "main", "papers": 2}, {"source": "organ", "papers": 2}]
    assert f["claims"] == {"with": 2, "without": 2} and f["seeds"] == 1
    assert f["years"] == {"from": 2019, "to": 2023}
    rivers = next(x for x in f["fields"] if x["field"] == "rivers")
    assert rivers["values"][0] == {"value": "nile", "papers": 2}

    # a filter's own counts are taken with that filter lifted; the others follow it
    f = browse.facets("kb", source="main", field="rivers", value="amazon")
    assert f["total"] == 1
    assert f["sources"] == [{"source": "main", "papers": 1}]            # where amazon is
    rivers = next(x for x in f["fields"] if x["field"] == "rivers")
    assert {v["value"]: v["papers"] for v in rivers["values"]} == {"nile": 2, "amazon": 1}  # within main
    assert f["claims"] == {"with": 1, "without": 0}
    assert browse.facets("kb", with_claims=False)["claims"] == {"with": 2, "without": 2}


def test_the_claims_are_searched_by_their_own_words_and_paged(kbs):
    _make("kb", entities=ENTS)
    page = browse.claims("kb")
    assert page["total"] == 3 and page["papers"] == 2
    assert page["rows"][0]["paper_id"] == "p1" and page["rows"][0]["title"].startswith("Liver")
    found = browse.claims("kb", search="RENAL")
    assert [r["claim"] for r in found["rows"]] == ["Transporters mediate renal injury."]
    assert browse.claims("kb", search="liver transcriptomics")["total"] == 0     # a title is not a claim
    assert browse.claims("kb", field="rivers", value="amazon")["total"] == 1
    assert browse.claims("kb", source="organ")["total"] == 0
    second = browse.claims("kb", offset=2, limit=1)
    assert second["total"] == 3 and len(second["rows"]) == 1
    _make("bare", claims=())
    assert browse.claims("bare")["total"] == 0


def test_one_value_shows_its_papers_and_what_is_read_out_with_it(kbs):
    _make("kb", entities=ENTS)
    v = browse.value("kb", "rivers", "nile")
    assert v["papers"] == 2 and v["claims"] == 3
    assert v["by_source"] == [{"source": "main", "papers": 2}]
    assert v["by_year"] == [{"year": 2019, "papers": 1}, {"year": 2021, "papers": 1}]
    together = {t["field"]: t["top"] for t in v["together"]}
    assert together["methods"] == [{"value": "rna-seq", "papers": 2}]
    assert together["rivers"] == [{"value": "amazon", "papers": 1}]          # not itself
    assert v["consensus"] is None and v["go_terms"] is None and v["pathways"] is None
    for field, value in (("rivers", "danube"), ("lakes", "nile")):
        with pytest.raises(browse.NoSuchValue):
            browse.value("kb", field, value)


def test_a_gene_shows_its_consensus_go_terms_and_pathways(kbs):
    _make("tox", tox=True, paper_genes=[("p1", "CYP1A1"), ("p2", "CYP1A1"), ("p2", "AHR")],
          paper_organs=[("p1", "liver"), ("p2", "kidney")],
          genes=[("CYP1A1", "consensus", 4, ["liver", "kidney"])])
    con = duckdb.connect(str(registry.kb_dir("tox") / registry.DB_FILE))
    con.execute("INSERT INTO go_terms VALUES ('GO:1', 'xenobiotic metabolic process', 1, 0, 0)")
    con.execute("INSERT INTO gene_go_terms VALUES ('CYP1A1', 'GO:1', 'rat', 'Cyp1a1'), "
                "('CYP1A1', 'GO:1', 'human', NULL)")
    con.execute("INSERT INTO pathways VALUES ('CYP1A1', 'kegg', 'hsa00980', 'Xenobiotics', 'human')")
    con.close()
    v = browse.value("tox", "genes", "CYP1A1")
    assert v["papers"] == 2
    assert v["consensus"] == {"evidence": "consensus", "count": 4, "by": ["liver", "kidney"]}
    assert v["go_terms"] == [{"go_id": "GO:1", "go_term": "xenobiotic metabolic process"}]
    assert v["pathways"] == [{"db": "kegg", "id": "hsa00980", "name": "Xenobiotics", "species": "human"}]
    assert {t["field"] for t in v["together"]} == {"genes", "organs"}
    organ = browse.value("tox", "organs", "liver")
    assert organ["consensus"] is None and organ["go_terms"] is None       # a gene's, not an organ's


# ---------------------------------------------------------------------------
# Two fields side by side
# ---------------------------------------------------------------------------

GRID_GENES = [("p1", "CYP1A1"), ("p2", "CYP1A1"), ("p3", "CYP1A1"), ("p2", "AHR"), ("p3", "AHR"),
              ("p4", "TNF")]
GRID_ORGANS = [("p1", "liver"), ("p2", "liver"), ("p2", "kidney"), ("p3", "kidney"), ("p4", "lung")]
TOX_QUERY = QUERY + "consensus: {field: genes, by: organs, strong: 3, moderate: 2}\n"


def _grid_kb(name="tox"):
    _make(name, tox=True, text=TOX_QUERY, paper_genes=GRID_GENES, paper_organs=GRID_ORGANS,
          genes=[("CYP1A1", "consensus", 3, ["liver", "kidney"]), ("AHR", "moderate", 2, ["kidney"]),
                 ("TNF", "single", 1, ["lung"]), ("ACTB", None, None, [])])


def test_the_grid_counts_the_papers_two_values_were_read_out_of_together(kbs):
    _grid_kb()
    g = browse.grid("tox")
    assert (g["rows_field"], g["cols_field"]) == ("genes", "organs")        # the query's consensus
    assert g["cols"] == [{"value": "kidney", "papers": 2}, {"value": "liver", "papers": 2},
                         {"value": "lung", "papers": 1}]
    rows = {r["value"]: r for r in g["rows"]}
    assert [r["value"] for r in g["rows"]] == ["CYP1A1", "AHR", "TNF"]      # by papers
    assert rows["CYP1A1"]["cells"] == [2, 2, 0] and rows["CYP1A1"]["papers"] == 3
    assert rows["AHR"]["cells"] == [2, 1, 0] and rows["TNF"]["cells"] == [0, 0, 1]
    assert rows["CYP1A1"]["evidence"] == "consensus" and rows["TNF"]["evidence"] == "single"
    assert g["max"] == 2 and g["rows_available"] == 3
    assert g["levels"] == ["consensus", "moderate", "single"]


def test_the_grid_is_sorted_by_a_column_kept_by_level_and_cut_to_size(kbs):
    _grid_kb()
    by_lung = browse.grid("tox", sort="lung")
    assert [r["value"] for r in by_lung["rows"]][0] == "TNF" and by_lung["sort"] == "lung"
    strong = browse.grid("tox", evidence=["consensus", "moderate"])
    assert [r["value"] for r in strong["rows"]] == ["CYP1A1", "AHR"] and strong["rows_available"] == 2
    small = browse.grid("tox", rows=1, cols=2)
    assert len(small["rows"]) == 1 and len(small["cols"]) == 2 and small["rows_available"] == 3
    turned = browse.grid("tox", "organs", "genes")
    assert turned["rows"][0]["value"] in ("kidney", "liver") and turned["levels"] == []
    for bad in (dict(sort="spleen"), dict(rows_field="genes", cols_field="genes"),
                dict(rows_field="rivers"), dict(rows_field="organs", cols_field="genes",
                                                evidence=["consensus"])):
        with pytest.raises(ValueError):
            browse.grid("tox", **bad)


def test_a_knowledge_base_with_fewer_than_two_fields_has_no_grid(kbs):
    _make("one", entities=[("p1", "rivers", "nile")])
    assert browse.grid_fields("one")["rows_field"] is None
    with pytest.raises(ValueError, match="fewer than two"):
        browse.grid("one")
    _make("two", entities=ENTS)                      # no consensus stated: the first two fields
    assert (browse.grid("two")["rows_field"], browse.grid("two")["cols_field"]) == ("methods", "rivers")


def test_the_papers_of_one_cell_are_those_with_both_values(kbs):
    _grid_kb()
    cell = dict(field="genes", value="CYP1A1", also_field="organs", also_value="kidney")
    assert [r["paper_id"] for r in browse.papers("tox", **cell)["rows"]] == ["p2", "p3"]
    assert browse.facets("tox", **cell)["total"] == 2
    with pytest.raises(ValueError, match="together"):
        browse.papers("tox", also_field="organs")


# ---------------------------------------------------------------------------
# The GO terms as a map
# ---------------------------------------------------------------------------

def _go_kb(name="tox"):
    _grid_kb(name)
    con = duckdb.connect(str(registry.kb_dir(name) / registry.DB_FILE))
    con.execute("""INSERT INTO go_terms VALUES
        ('GO:1', 'xenobiotic metabolic process', 0, 1.0, 1.0),
        ('GO:2', 'response to toxic substance', 0, 1.2, 1.4),
        ('GO:3', 'inflammatory response', 1, 5.0, 5.0),
        ('GO:4', 'a term apart', -1, 9.0, 2.0),
        ('GO:5', 'a term with no place', 0, NULL, NULL)""")
    con.execute("""INSERT INTO gene_go_terms VALUES
        ('CYP1A1', 'GO:1', 'rat', 'Cyp1a1'), ('CYP1A1', 'GO:1', 'human', NULL),
        ('AHR', 'GO:1', 'human', NULL), ('ACTB', 'GO:1', 'human', NULL),
        ('AHR', 'GO:2', 'human', NULL), ('TNF', 'GO:3', 'human', NULL)""")
    con.close()


def test_the_go_map_places_each_term_and_counts_the_genes_the_papers_name(kbs):
    _go_kb()
    m = browse.go_map("tox")
    terms = {t["go_id"]: t for t in m["terms"]}
    assert set(terms) == {"GO:1", "GO:2", "GO:3", "GO:4"}                 # one has no place
    assert terms["GO:1"] == {"go_id": "GO:1", "term": "xenobiotic metabolic process", "cluster": 0,
                             "x": 1.0, "y": 1.0, "genes": 3, "named": 2}   # a gene of two species once
    assert terms["GO:4"]["cluster"] is None and terms["GO:4"]["genes"] == 0
    assert m["unclustered"] == 1 and m["max_named"] == 2
    assert m["extent"] == {"x": [1.0, 9.0], "y": [1.0, 5.0]}
    first = m["clusters"][0]
    assert first["cluster"] == 0 and first["terms"] == 2 and first["x"] == pytest.approx(1.1)
    assert first["top"] == ["xenobiotic metabolic process", "response to toxic substance"]
    assert [c["cluster"] for c in m["clusters"]] == [0, 1]


def test_one_go_term_lists_the_genes_the_papers_name_and_its_cluster(kbs):
    _go_kb()
    t = browse.go_term("tox", "GO:1")
    assert t["term"] == "xenobiotic metabolic process" and t["cluster"] == 0
    assert t["genes_annotated"] == 3 and t["genes_named"] == 2
    assert t["genes"] == [{"gene": "CYP1A1", "papers": 3, "evidence": "consensus"},
                          {"gene": "AHR", "papers": 2, "evidence": "moderate"}]
    assert t["nearby"] == [{"go_id": "GO:2", "term": "response to toxic substance", "named": 1}]
    apart = browse.go_term("tox", "GO:4")
    assert apart["cluster"] is None and apart["genes"] == [] and apart["nearby"] == []
    with pytest.raises(browse.NoGoMap):
        browse.go_term("tox", "GO:9")


def test_a_knowledge_base_without_go_terms_has_no_map(kbs):
    _make("generic", entities=ENTS)
    for read in (lambda: browse.go_map("generic"), lambda: browse.go_term("generic", "GO:1")):
        with pytest.raises(browse.NoGoMap):
            read()
    _grid_kb("empty")                                    # the tables, with nothing in them
    with pytest.raises(browse.NoGoMap):
        browse.go_map("empty")
