"""The Summary reads the gene sets the method keeps (2026-12-15).

Found by the check that the sections agree, on NIEHS-13: the Summary named
as the most sensitive lung gene set one the Results never print, because the
kept genomic results hold every gene set with the cutoffs off and the Summary
read them as kept."""

from __future__ import annotations


def _set(go_id, bmd, with_bmd, genes=40):
    return {"go_id": go_id, "go_term": go_id, "bmd": bmd, "bmdl": bmd / 2, "bmdu": bmd * 2,
            "n_genes": genes, "n_genes_with_bmd": with_bmd, "direction": "up",
            "n_up": with_bmd, "n_down": 0, "fishers_p": 0.5, "genes": "A;B"}


def test_a_gene_set_the_method_leaves_out_is_not_the_summarys_most_sensitive(monkeypatch):
    from narrative import summary_llm
    from pipeline import method_profile

    class Method:
        def get(self, key):
            assert key == "genomics.go_display"
            return {"pct": 5, "min_genes": 20, "max_genes": 500, "min_bmd": 3}

    monkeypatch.setattr(method_profile, "session_method", lambda dtxsid: Method())
    rows = [_set("GO:two-genes", 182.4, 2), _set("GO:nine-genes", 208.6, 9)]
    kept = {"lung_female": {"organ": "lung", "sex": "female", "stat_order": ["fifth_pct"],
                            "gene_sets_chart_by_stat": {"fifth_pct": rows},
                            "gene_sets_by_stat": {"fifth_pct": [
                                {**r, "rank": n} for n, r in enumerate(rows, 1)]}}}
    out = summary_llm._gene_sets_the_method_keeps("DTXSID0000001", kept)
    top = out["lung_female"]["gene_sets_by_stat"]["fifth_pct"]
    assert [(r["rank"], r["go_id"]) for r in top] == [(1, "GO:nine-genes")]
    # what is kept is not changed: other readers apply their own cutoffs
    assert len(kept["lung_female"]["gene_sets_by_stat"]["fifth_pct"]) == 2
    # a study with no genomic results asks nothing of the method
    assert summary_llm._gene_sets_the_method_keeps("DTXSID0000001", {}) == {}
