"""Data review (M6): is the data right, before anything is computed from it
(ui_api.data_review). Derived from what the file check and the combining
wrote; it informs and stops nothing."""

import json

import pytest

from safeguards.refusals import StudyRefusal
from tests.unit.test_demo_data_dataset import INTEGRATED
from ui_api.data_review import data_review

ID = "DTXSID0000905"


def _presence(*assays):
    return {a: {"xlsx": True, "txt_csv": True, "bm2": False} for a in assays}


def _animal(aid, dose, selection, *assays, sex="Female"):
    return {"animal_id": aid, "sex": sex, "dose": dose, "selection": selection,
            "domain_presence": _presence(*assays)}


def _sample(name, dose):
    return {"animal_id": name, "sex": None, "dose": dose, "selection": None,
            "domain_presence": {"Gene Expression": {"xlsx": False, "txt_csv": False, "bm2": True}}}


@pytest.fixture
def study(sessions_dir):
    """Four animals in two groups (core and biosample), clinical chemistry on
    the core animals alone, and three gene expression samples: two named by
    the sample sheet, one by nothing."""
    d = sessions_dir / ID
    (d / "files").mkdir(parents=True)
    (d / "meta.json").write_text("{}")
    (d / "identity.json").write_text(json.dumps({"name": "X"}))
    animals = {
        "1": _animal("1", 0.0, "Core Animals", "Body Weight", "Clinical Chemistry"),
        "2": _animal("2", 0.0, "Biosample Animals", "Body Weight"),
        "3": _animal("3", 10.0, "Core Animals", "Body Weight", "Clinical Chemistry"),
        "4": _animal("4", 10.0, "Biosample Animals", "Body Weight"),
        "LI_S1": _sample("LI_S1", 0.0), "LI_S2": _sample("LI_S2", 10.0),
        "LI_S9": _sample("LI_S9", 10.0),
    }
    (d / "animal_report.json").write_text(json.dumps({
        "study_number": "0905", "total_animals": 7, "core_count": 5, "biosampling_count": 2,
        "dose_groups": [0.0, 10.0], "dose_design": {}, "animals": animals,
        "domain_coverage": {"Body Weight": {"xlsx": 4, "txt_csv": 4, "bm2": 0},
                            "Clinical Chemistry": {"xlsx": 2, "txt_csv": 2, "bm2": 0},
                            "Gene Expression": {"xlsx": 0, "txt_csv": 0, "bm2": 3}},
        "consistency_issues": []}))
    structure = {
        "study_number": "0905", "dose_unit": "ppm",
        "animals": {k: {"sex": "Female", "dose": a["dose"], "selection": a["selection"],
                        "disposition": "Scheduled Removal (Terminal)", "removal_day": "SD5"}
                    for k, a in animals.items() if a["selection"]},
        "samples": {"li_s1": {"animal_id": "1", "tissue": "Liver"},
                    "li_s2": {"animal_id": "3", "tissue": "Liver"}}}
    (d / "validation_report.json").write_text(json.dumps({
        "fingerprints": {}, "issues": [], "study_structure": structure}))
    (d / "integrated.json").write_text(json.dumps(INTEGRATED))
    return d


def test_the_animals_are_the_workbooks_and_a_sample_is_a_sample(study):
    view = data_review(ID)
    assert view["accounted"] is True and view["dose_unit"] == "ppm"
    # The accounting's own total counts the samples as animals; the page does not.
    assert view["summary"] == {
        "animals": 4, "sets": [{"set": "Biosample", "animals": 2}, {"set": "Core", "animals": 2}],
        "samples": 3, "samples_traced": 2, "from_workbooks": True, "recorded_total": 7}
    assert [a["id"] for a in view["animals"]] == ["1", "2", "3", "4"]
    first = view["animals"][0]
    assert (first["set_say"], first["removal_day"], first["samples"]) == ("Core", "SD5", ["LI_S1"])
    assert first["assays"] == {"Body Weight": True, "Clinical Chemistry": True}
    assert view["samples_untraced"] == ["LI_S9"]


def test_the_groups_and_each_assays_coverage_by_group_and_by_set(study):
    view = data_review(ID)
    assert [(g["dose_key"], g["sex"], g["animals"], g["sets"]) for g in view["groups"]] == [
        ("0", "Female", 2, {"Core": 1, "Biosample": 1}),
        ("10", "Female", 2, {"Core": 1, "Biosample": 1})]
    assays = {a["title"]: a for a in view["assays"]}
    chem = assays["Clinical Chemistry"]
    assert (chem["animals"], chem["of"]) == (2, 4)
    assert [(g["with_data"], g["of"]) for g in chem["by_group"]] == [(1, 2), (1, 2)]
    # An assay run on one set alone reads as that, not as a hole.
    assert chem["say"] == "All 2 core animals; none of the 2 biosample animals."
    assert assays["Body Weight"]["say"] == "All 2 core animals; all 2 biosample animals."
    genes = assays["Gene Expression"]
    assert genes["note"] == "3 samples of 2 animals." and genes["animals"] == 2
    assert [k["say"] for k in genes["kinds"]] == ["BMDExpress project"]


def test_the_checklist_says_what_each_step_settled_and_where(study):
    view = data_review(ID)
    items = {c["id"]: c for c in view["checklist"]}
    assert (items["files"]["state"], items["files"]["fix"]) == ("ok", "M2")
    assert items["combined"]["state"] == "ok" and items["animals"]["state"] == "ok"
    assert items["samples"]["state"] == "attention"
    assert items["samples"]["say"].startswith(
        "1 of the 3 gene expression samples are not traced to an animal.")
    assert {"facts", "method"} <= set(items) and "left_out" not in items
    assert "to look at before the analysis is run" in view["say"]
    assert view["gate_say"].startswith("Nothing on this page stops the analysis.")


def test_an_animal_the_files_disagree_about_is_said_in_words(study):
    report = json.loads((study / "animal_report.json").read_text())
    report["consistency_issues"] = [
        {"type": "sex_mismatch", "animal_id": "3",
         "details": {"sexes_found": ["Female", "Male"], "sources": []}},
        {"type": "dose_mismatch", "animal_id": "4",
         "details": {"doses_found": [10.0, 30.0], "sources": []}}]
    (study / "animal_report.json").write_text(json.dumps(report))
    view = data_review(ID)
    assert view["problems"] == [
        "Animal 3 is given two sexes by the files: Female, Male.",
        "Animal 4 is given more than one dose by the files: 10, 30."]
    animals = next(c for c in view["checklist"] if c["id"] == "animals")
    assert animals["state"] == "attention" and animals["say"].startswith("2 animals")


def test_before_the_files_are_combined_the_page_says_so_and_lists_nothing(study):
    (study / "animal_report.json").unlink()
    (study / "integrated.json").unlink()
    view = data_review(ID)
    assert view["accounted"] is False and view["animals"] == [] and view["assays"] == []
    assert view["say"].startswith("The animals have not been accounted for yet.")
    items = {c["id"]: c["state"] for c in view["checklist"]}
    assert items["combined"] == "not_yet" and items["animals"] == "not_yet"


def test_without_the_workbooks_structure_an_animal_is_what_has_data_beyond_gene_expression(study):
    (study / "validation_report.json").write_text(json.dumps({"fingerprints": {}, "issues": []}))
    view = data_review(ID)
    assert view["summary"]["animals"] == 4 and view["summary"]["from_workbooks"] is False
    assert view["summary"]["samples"] == 3 and view["summary"]["samples_traced"] == 0


def test_the_read_writes_nothing_and_refuses_what_is_not_a_study(study, sessions_dir):
    before = sorted((p.name, p.stat().st_mtime_ns) for p in study.iterdir())
    data_review(ID)
    assert sorted((p.name, p.stat().st_mtime_ns) for p in study.iterdir()) == before
    with pytest.raises(StudyRefusal) as e:
        data_review("DTXSID0000999")
    assert e.value.code == "study_not_found" and not (sessions_dir / "DTXSID0000999").exists()
    report = sessions_dir / "DTXSID0000906"
    report.mkdir()
    (report / "studies.json").write_text(json.dumps({"rat": ID}))
    with pytest.raises(StudyRefusal) as e:
        data_review("DTXSID0000906")
    assert e.value.code == "report_has_no_data"


def test_a_record_that_keeps_samples_apart_reads_the_same(study):
    """The animal record now lists gene expression samples apart from the
    animals, each traced to its animal (bmdx_pipe.animal_report). The page
    reads the same animals and samples from it, and the record's own total
    is the animals'."""
    before = data_review(ID)
    path = study / "animal_report.json"
    record = json.loads(path.read_text())
    named = {a["id"] for a in before["animals"]}
    by_sample = {s: a["id"] for a in before["animals"] for s in a["samples"]}
    record["samples"] = {k: {"animal_id": by_sample.get(k), "tissue": None, "dose": r.get("dose"),
                             "tiers": ["bm2"]}
                         for k, r in record["animals"].items() if k not in named}
    record["animals"] = {k: r for k, r in record["animals"].items() if k in named}
    record["total_animals"] = len(record["animals"])
    path.write_text(json.dumps(record))

    after = data_review(ID)
    assert after["summary"] == {**before["summary"], "recorded_total": 4}
    assert after["animals"] == before["animals"]
    assert after["samples_untraced"] == before["samples_untraced"] == ["LI_S9"]
