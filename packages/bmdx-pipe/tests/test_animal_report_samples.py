"""A gene expression file's columns are samples, not animals.

The animal record counted each one as an animal (NIEHS-12 rats: 259 "animals"
= 61 animals + 198 samples, 238 of them "core").  A sample is traced to its
animal by the study's sample sheet, else by a name ending in the number of one
of the study's animals; traced or not, it is never an animal.
"""
import json

from bmdx_pipe.animal_report import build_animal_report, report_to_dict


def _session(tmp_path, samples_header):
    files = tmp_path / "files"
    files.mkdir()
    (files / "female_body_weight.txt").write_text(
        "Animal\t1\t2\t3\t4\nDose\t0\t0\t10\t10\nSD1\t20\t21\t22\t23\n")
    (files / "liver_expression.txt").write_text(
        "Probe\t" + "\t".join(samples_header) + "\nDose\t" +
        "\t".join("0" if i < 2 else "10" for i in range(len(samples_header))) +
        "\nGENE1\t" + "\t".join("5" for _ in samples_header) + "\n")
    fps = {
        "bw": {"filename": "female_body_weight.txt", "file_type": "txt",
               "platform": "Body Weight", "data_type": "apical"},
        "ge": {"filename": "liver_expression.txt", "file_type": "txt",
               "platform": None, "data_type": "gene_expression"},
    }
    return str(tmp_path), fps


def test_samples_traced_by_the_sheet_are_their_animals(tmp_path):
    session, fps = _session(tmp_path, ["L_a", "K_a", "L_c"])
    sheet = {"l_a": {"animal_id": "1", "tissue": "Liver"},
             "l_c": {"animal_id": "3", "tissue": "Liver"},
             "k_a": {"animal_id": "1", "tissue": "Kidney"}}
    r = report_to_dict(build_animal_report(session, fps, sheet))

    assert r["total_animals"] == 4                      # the animals, not 4 + 3 samples
    assert sorted(r["animals"]) == ["1", "2", "3", "4"]
    assert r["core_count"] + r["biosampling_count"] == 4
    # two samples of animal 1 are one animal with gene expression data
    assert r["domain_coverage"]["Gene Expression"] == {"xlsx": 0, "txt_csv": 2, "bm2": 0}
    assert r["animals"]["1"]["domain_presence"]["Gene Expression"]["txt_csv"] is True
    assert "Gene Expression" not in r["animals"]["4"]["domain_presence"]
    assert r["animals"]["1"]["sex"] == "Female"         # the animal's, from its own files
    assert r["samples"]["K_a"] == {"animal_id": "1", "tissue": "Kidney", "dose": 0.0,
                                   "tiers": ["txt_csv"]}
    assert len(r["samples"]) == 3
    assert r["completeness"]["Gene Expression"] == 1.0  # a fraction, never a count
    assert r["consistency_issues"] == []
    json.dumps(r)


def test_without_a_sheet_a_name_ending_in_an_animals_number_is_traced(tmp_path):
    session, fps = _session(tmp_path, ["Plate1-1", "Plate5-1", "Plate1-3", "S1P3_G06"])
    r = report_to_dict(build_animal_report(session, fps))

    assert r["total_animals"] == 4
    assert r["samples"]["Plate5-1"]["animal_id"] == "1"
    assert r["samples"]["S1P3_G06"] == {"animal_id": None, "tissue": None, "dose": 10.0,
                                        "tiers": ["txt_csv"]}
    assert "S1P3_G06" not in r["animals"]               # reported, not an animal
    assert r["domain_coverage"]["Gene Expression"]["txt_csv"] == 2


def test_samples_traced_to_no_animal_add_no_animal_and_no_assay(tmp_path):
    session, fps = _session(tmp_path, ["a_x", "b_x"])
    r = report_to_dict(build_animal_report(session, fps))

    assert r["total_animals"] == 4
    assert "Gene Expression" not in r["domain_coverage"]
    assert [s["animal_id"] for s in r["samples"].values()] == [None, None]


def test_a_sample_whose_dose_is_not_its_animals_is_an_issue(tmp_path):
    session, fps = _session(tmp_path, ["x1", "x2", "x3"])       # doses 0, 0, 10
    sheet = {"x1": {"animal_id": "1", "tissue": "Liver"},
             "x2": {"animal_id": "3", "tissue": "Liver"},       # animal 3 is a 10 animal
             "x3": {"animal_id": "4", "tissue": "Liver"}}
    r = report_to_dict(build_animal_report(session, fps, sheet))

    assert [i["animal_id"] for i in r["consistency_issues"]] == ["3"]
    assert r["consistency_issues"][0]["type"] == "dose_mismatch"
