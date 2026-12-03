"""A study team's non-genomic BMDExpress project: several kinds of data and
often several studies in one file (bmdx_pipe.bm2_contents), read for itself
and kept for comparison (pipeline.bmd_analyses). 2026-12-03."""

import json

import pytest

from bmdx_pipe import bm2_contents
from pipeline import bmd_analyses


def _project(*runs):
    """A project as ExportBm2 writes it: each run is (experiment name,
    {endpoint: category})."""
    results, categories, ref = [], [], 0
    for experiment, endpoints in runs:
        ref += 1
        result_ref = ref
        rows, named = [], []
        for endpoint, category in endpoints.items():
            ref += 3
            rows.append({"probeResponse": {"@ref": ref, "probe": {"@ref": ref + 1, "id": endpoint}}})
            if category:
                named.append({"categoryIdentifier": {"@ref": ref + 2, "id": category,
                                                     "title": endpoint}})
        ref += 1
        results.append({"@ref": result_ref, "name": f"{experiment}_BMD",
                        "doseResponseExperiment": {"@ref": ref, "name": experiment},
                        "probeStatResults": rows})
        categories.append({"name": f"{experiment}_BMD_DEFINED", "bmdResult": result_ref,
                           "categoryAnalsyisResults": named})
    return {"bMDResult": results, "categoryAnalysisResults": categories}


RAT = ("108020004_4D_Rat_BMDExpress_Input_Fnl",
       {"Cholesterol": "Clinical Chemistry 14", "Liver Weight Relative": "Organ Weight 23",
        "Reticulocyte count": "Hemtology 47"})
MOUSE = ("108020005_4D_Mouse_BMDExpress_Input_BWG_OW_Fnl",
         {"Body Weight Gain": "Body Weight 7", "Liver Weight Absolute": "Organ Weight 76"})
OTHER = ("108020006_2D_Rat_BMDExpress_Input_Fnl2", {"Glucose": "Clinical Chemistry 20",
                                                    "SD4": "Body Weight 5", "Odd": None})


def test_each_analysis_is_read_with_its_study_and_the_kind_of_each_endpoint():
    rat, mouse, other = bm2_contents.analyses(_project(RAT, MOUSE, OTHER))
    assert rat["study_number"] == "108020004"
    assert rat["kinds"] == ["Organ Weight", "Clinical Chemistry", "Hematology"]   # "Hemtology"
    assert {e["name"]: e["kind"] for e in rat["endpoints"]}["Reticulocyte count"] == "Hematology"
    assert mouse["kinds"] == ["Body Weight", "Organ Weight"] and mouse["unnamed"] == 0
    assert other["unnamed"] == 1                         # an endpoint no category names
    found = [rat, mouse, other]
    assert bm2_contents.study_numbers(found) == ["108020004", "108020005", "108020006"]
    assert bm2_contents.is_several(found)


def test_one_kind_of_one_study_is_not_such_a_project_and_a_genomic_one_is_not_read():
    one = bm2_contents.analyses(_project(("C20022-01_ClinChem_Male",
                                          {"ALT": "Clinical Chemistry 3"})))
    assert one[0]["study_number"] == "C20022-01" and not bm2_contents.is_several(one)
    genes = {f"GENE_{i}": None for i in range(500)}
    assert bm2_contents.analyses(_project(("rat_4D_LI_No0", genes))) == []
    assert bm2_contents.analyses(None) == [] and bm2_contents.analyses({}) == []
    assert bm2_contents.kind_of("Favorite Color 3") is None


def _fps(own=("108020004",)):
    fps = {"p": {"filename": "x_NonGenomic.bm2", "file_type": "bm2",
                 "data_type": bm2_contents.DATA_TYPE,
                 "bm2_analyses": bm2_contents.analyses(_project(RAT, MOUSE, OTHER))}}
    for i, number in enumerate(own):
        fps[f"w{i}"] = {"filename": f"w{i}.xlsx", "file_type": "xlsx", "study_number": number,
                        "data_type": "tox_study"}
    return fps


def test_the_studys_own_workbooks_decide_which_analyses_are_its(tmp_path):
    (issue,) = bmd_analyses.check(_fps(), tmp_path)
    assert (issue["severity"], issue["issue_type"]) == ("info", "bmd_analyses_read")
    assert "1 analysis is of this study (108020004)" in issue["message"]
    assert "2 analyses of other studies (108020005, 108020006) are set aside" in issue["message"]
    assert "combined with the study's data" in issue["message"]
    assert bmd_analyses.to_combine(_fps(), tmp_path) == [{"filename": "x_NonGenomic.bm2", "study_number": "108020004", "basis": "workbooks"}]
    held = bmd_analyses.read(_fps()["p"], _fps(), tmp_path)
    assert held["basis"] == "workbooks"
    assert [a["belongs"] for a in held["analyses"]] == [True, False, False]


@pytest.mark.parametrize("own", [(), ("999999999",)])
def test_what_the_files_do_not_decide_is_asked_and_blocks_nothing(tmp_path, own):
    fps = _fps(own)
    (issue,) = bmd_analyses.check(fps, tmp_path)
    assert (issue["severity"], issue["issue_type"]) == ("error", "bmd_analyses_unsettled")
    assert issue["details"]["choices"] == ["108020004", "108020005", "108020006"]
    assert all(a["belongs"] is None for a in bmd_analyses.read(fps["p"], fps, tmp_path)["analyses"])

    held = bmd_analyses.state(tmp_path, "x_NonGenomic.bm2", "108020005", fps)
    assert (held["chosen"], held["basis"]) == ("108020005", "stated")
    assert json.loads((tmp_path / bmd_analyses.FILE).read_text())["files"] == {
        "x_NonGenomic.bm2": "108020005"}
    (issue,) = bmd_analyses.check(fps, tmp_path)
    assert issue["issue_type"] == "bmd_analyses_read" and "(108020005)" in issue["message"]
    # Taken back, it is asked again.
    bmd_analyses.state(tmp_path, "x_NonGenomic.bm2", None, fps)
    assert bmd_analyses.check(fps, tmp_path)[0]["issue_type"] == "bmd_analyses_unsettled"


def test_a_choice_the_project_cannot_bear_is_refused_in_words(tmp_path):
    fps = _fps()
    with pytest.raises(ValueError, match="has no analysis under 123456789"):
        bmd_analyses.state(tmp_path, "x_NonGenomic.bm2", "123456789", fps)
    with pytest.raises(ValueError, match="is not a project of benchmark dose analyses"):
        bmd_analyses.state(tmp_path, "w0.xlsx", "108020004", fps)
    assert not (tmp_path / bmd_analyses.FILE).exists()


def test_every_finding_has_words():
    from workflow.file_issues import ISSUES
    assert {"bmd_analyses_read", "bmd_analyses_unsettled"} <= set(ISSUES)
