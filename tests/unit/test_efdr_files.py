"""The synthetic-null analyses behind the eFDR arrive as study files
(pipeline.efdr_files; the maintainer, 2026-11-25): recognized by what they
hold, kept out of the combined data, checked, and counted by Process."""

import json

import pytest

from bmdx_pipe.file_integrator import EFDR_NULL, fingerprint_bm2, is_synthetic_null
from pipeline import efdr_files

NULLS = [f"Imputed-Data_{i}" for i in range(1, 21)]


def _project(names):
    return {"doseResponseExperiments": [
        {"name": n, "treatments": [{"name": "a", "dose": 0.0}], "probeResponses": []}
        for n in names]}


def _fp(fid, name, data_type=EFDR_NULL, content_hash="h"):
    return {"file_id": fid, "filename": name, "file_type": "bm2", "platform": None,
            "data_type": data_type, "content_hash": content_hash}


def test_a_project_of_generated_null_experiments_is_a_synthetic_null_analysis():
    assert is_synthetic_null(NULLS)
    assert not is_synthetic_null(["Imputed-Data_1"])                 # one decides nothing
    assert not is_synthetic_null(["rat_2D_HE_No0", "Imputed-Data_2"])
    assert not is_synthetic_null([])


def test_the_fingerprint_reads_it_as_its_own_kind_whatever_its_name(tmp_path):
    path = tmp_path / "anything at all.bm2"
    path.write_bytes(b"x")
    fp = fingerprint_bm2("f1", path.name, str(path), "2026-11-25T00:00:00Z", _project(NULLS))
    # Never gene expression, which it looks like and would displace.
    assert (fp.platform, fp.data_type) == (None, EFDR_NULL)
    assert fp.experiment_names == NULLS and fp.test_articles == []


def test_it_takes_no_place_in_what_is_combined(tmp_path):
    from bmdx_pipe.file_integrator import _build_coverage_matrix
    path = tmp_path / "Rat Heart DCB Synthetic Null Analysis.bm2"
    path.write_bytes(b"x")
    fp = fingerprint_bm2("f1", path.name, str(path), "2026-11-25T00:00:00Z", _project(NULLS))
    assert _build_coverage_matrix({"f1": fp}) == {}


def test_the_name_gives_the_species_and_the_tissue():
    assert efdr_files.named("Rat Heart DCB Synthetic Null Analysis.bm2") == ("rat", "Heart")
    assert efdr_files.named("Rat LungDCB Synthetic Null Analysis.bm2") == ("rat", "Lung")
    assert efdr_files.named("Mouse Liver DCB Synthetic Null Analysis.bm2") == ("mouse", "Liver")
    assert efdr_files.named("null analysis 3.bm2") is None


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / "DTXSID9000088"
    (d / "files").mkdir(parents=True)
    (d / "study_design.json").write_text(json.dumps({"fields": {"species": "rat"}}))
    return d


def _types(issues):
    return sorted(i["issue_type"] for i in issues)


def test_the_check_says_which_tissues_the_study_has_an_analysis_for(study):
    fps = {"a": _fp("a", "Rat Heart DCB Synthetic Null Analysis.bm2"),
           "b": _fp("b", "Rat Liver DCB Synthetic Null Analysis.bm2"),
           "c": _fp("c", "genomic.bm2", data_type="gene_expression")}
    [found] = efdr_files.check(fps, "DTXSID9000088", study)
    assert found["issue_type"] == "efdr_null_found" and found["severity"] == "info"
    assert found["details"] == {"count": 2, "tissues": ["Heart", "Liver"]}
    assert "computed from them by Process" in found["message"]
    assert efdr_files.check({"c": fps["c"]}, "DTXSID9000088", study) == []


def test_an_analysis_of_another_species_blocks(study):
    issues = efdr_files.check({"a": _fp("a", "Mouse Heart DCB Synthetic Null Analysis.bm2")},
                              "DTXSID9000088", study)
    wrong = next(i for i in issues if i["issue_type"] == "efdr_null_other_species")
    assert wrong["severity"] == "error" and "this study's animals are rat" in wrong["message"]


def test_a_member_studys_species_is_its_place_in_the_report(sessions_dir):
    report, member = sessions_dir / "DTXSID9000099", sessions_dir / "DTXSID9000099_mouse"
    report.mkdir()
    (member / "files").mkdir(parents=True)
    (report / "studies.json").write_text(json.dumps({"rat": "DTXSID9000099_rat",
                                                     "mouse": "DTXSID9000099_mouse"}))
    assert efdr_files.study_species("DTXSID9000099_mouse", member) == "mouse"
    issues = efdr_files.check({"a": _fp("a", "Rat Heart DCB Synthetic Null Analysis.bm2")},
                              "DTXSID9000099_mouse", member)
    assert "efdr_null_other_species" in _types(issues)


def test_two_of_one_tissue_and_one_with_no_name_block(study):
    fps = {"a": _fp("a", "Rat Heart DCB Synthetic Null Analysis.bm2"),
           "b": _fp("b", "Rat Heart DCB Synthetic Null Analysis (2).bm2"),
           "c": _fp("c", "nulls.bm2")}
    issues = efdr_files.check(fps, "DTXSID9000088", study)
    assert {"efdr_null_twice", "efdr_null_unnamed"} <= set(_types(issues))
    assert all(i["severity"] == "error" for i in issues if i["issue_type"] != "efdr_null_found")


def test_every_finding_has_its_words(study):
    from workflow.file_issues import ISSUES as WORDS
    for name in ("efdr_null_found", "efdr_null_unnamed", "efdr_null_other_species",
                 "efdr_null_twice"):
        assert name in WORDS


class _Store:
    def __init__(self, root, fps):
        self.root, self.fps = root, fps

    def session_dir(self, dtxsid):
        return self.root / dtxsid

    def ensure_fingerprints(self, dtxsid):
        return self.fps

    def read_json(self, dtxsid, name):
        path = self.root / dtxsid / name
        return json.loads(path.read_text()) if path.exists() else None

    def write_json(self, dtxsid, name, data):
        (self.root / dtxsid / name).write_text(json.dumps(data))


def test_process_counts_the_efdr_once_per_set_of_files_and_withdraws_it_with_them(
        study, sessions_dir, monkeypatch):
    import genomics.efdr as efdr
    calls = []

    def fake(bm2, go_display, workdir):
        calls.append(bm2.name)
        return {"species": "rat", "tissue": bm2.name.split()[1], "source": bm2.name,
                "experiments": 20, "groups": {}, "gene_pct": [0.0], "go_active": [0],
                "go_pct": [0.0]}
    monkeypatch.setattr(efdr, "null_analysis", fake)
    fps = {"a": _fp("a", "Rat Liver DCB Synthetic Null Analysis.bm2", content_hash="h1"),
           "b": _fp("b", "Rat Heart DCB Synthetic Null Analysis.bm2", content_hash="h2")}
    store = _Store(sessions_dir, fps)

    out = efdr_files.apply("DTXSID9000088", store)
    assert [t["tissue"] for t in out["tissues"]] == ["Heart", "Liver"]
    assert out["source"] == {"files": {"Rat Heart DCB Synthetic Null Analysis.bm2": "h2",
                                       "Rat Liver DCB Synthetic Null Analysis.bm2": "h1"}}
    assert out["go_display"] and len(calls) == 2
    assert efdr.load_efdr("DTXSID9000088")["tissues"] == out["tissues"]

    efdr_files.apply("DTXSID9000088", store)                 # nothing changed: not counted again
    assert len(calls) == 2
    fps["a"]["content_hash"] = "h9"                          # a file replaced: counted again
    efdr_files.apply("DTXSID9000088", store)
    assert len(calls) == 4

    store.fps = {}                                           # the files gone: the result with them
    assert efdr_files.apply("DTXSID9000088", store) is None
    assert not (study / "efdr.json").exists()


def test_a_result_recorded_the_older_way_is_left(study, sessions_dir):
    (study / "efdr.json").write_text(json.dumps({"tissues": [{"species": "rat", "tissue": "Heart"}]}))
    assert efdr_files.apply("DTXSID9000088", _Store(sessions_dir, {})) is None
    assert (study / "efdr.json").exists()


def test_a_report_reads_its_studies_efdr(sessions_dir):
    import genomics.efdr as efdr
    for sid in ("DTXSID9000099", "DTXSID9000099_rat", "DTXSID9000099_mouse"):
        (sessions_dir / sid).mkdir()
    (sessions_dir / "DTXSID9000099" / "studies.json").write_text(json.dumps(
        {"rat": "DTXSID9000099_rat", "mouse": "DTXSID9000099_mouse"}))
    assert efdr.load_efdr("DTXSID9000099") is None
    for sid, species in (("DTXSID9000099_rat", "rat"), ("DTXSID9000099_mouse", "mouse")):
        (sessions_dir / sid / "efdr.json").write_text(json.dumps(
            {"tissues": [{"species": species, "tissue": "Liver"},
                         {"species": species, "tissue": "Heart"}], "go_display": {"pct": 5}}))
    got = efdr.load_efdr("DTXSID9000099")
    assert [(t["species"], t["tissue"]) for t in got["tissues"]] == [
        ("mouse", "Heart"), ("mouse", "Liver"), ("rat", "Heart"), ("rat", "Liver")]
    assert got["go_display"] == {"pct": 5}


def test_bringing_one_in_leaves_the_combined_dataset_current():
    from workflow.integration_basis import compute_basis
    data = {"f": {"filename": "bw.txt", "platform": "Body Weight", "data_type": "tox_study"}}
    report = {"fingerprints": dict(data), "coverage_matrix": {}}
    before = compute_basis(report, None)
    report["fingerprints"]["n"] = _fp("n", "Rat Heart DCB Synthetic Null Analysis.bm2")
    assert compute_basis(report, None) == before
    report["fingerprints"]["g"] = {"filename": "g.bm2", "data_type": "gene_expression"}
    assert compute_basis(report, None) != before


def test_the_studys_several_analyses_are_not_called_look_alikes(tmp_path):
    from bmdx_pipe.file_integrator import _check_redundancy
    fps = {}
    for fid, tissue in (("a", "Heart"), ("b", "Liver")):
        path = tmp_path / f"Rat {tissue} DCB Synthetic Null Analysis.bm2"
        path.write_bytes(tissue.encode())
        fps[fid] = fingerprint_bm2(fid, path.name, str(path), "2026-11-25T00:00:00Z",
                                   _project(NULLS))
    assert _check_redundancy(fps) == []
