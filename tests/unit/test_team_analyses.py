"""The study team's own benchmark dose analyses, combined with the study's
data (bmdx_pipe.team_analyses): each analyzed endpoint is attached to the
study's own endpoint, a value the project filled in is counted as imputed, and
the readers of bMDResult see the record. 2026-12-03."""

from bmdx_pipe import team_analyses
from bmdx_pipe.apical_report import _build_bmd_result_lookup
from tables.apical_bmds import parse_bmd_configs, recorded_notes

ANIMALS = ["1", "2", "101", "102", "201", "202"]
DOSES = [0.0, 0.0, 10.0, 10.0, 100.0, 100.0]
NOTES = ["Benchmark Dose Analyses", "Data Source: null", "Models fit: hill, power",
         "Constant Variance: 1", "BMR Type: Standard Deviation", "BMR Factor: 1.0"]


def _project(endpoints, experiment="108020004_4D_Rat_Input", animals=ANIMALS):
    """A project as ExportBm2 writes it: one analysis of {endpoint: (category,
    values, bmd, bmdl)} over one experiment."""
    treatments = [{"@ref": 100 + i, "name": a, "dose": d}
                  for i, (a, d) in enumerate(zip(animals, DOSES))]
    rows, named, ref = [], [], 200
    for name, (category, values, bmd, bmdl) in endpoints.items():
        ref += 4
        rows.append({"probeResponse": {"@ref": ref, "probe": {"@ref": ref + 1, "id": name},
                                       "responses": values},
                     "bestBMD": bmd, "bestBMDL": bmdl, "bestBMDU": None,
                     "bestStatResult": {"@ref": ref + 2, "success": "true", "rSquared": 0.9}})
        named.append({"categoryIdentifier": {"@ref": ref + 3, "id": category, "title": name}})
    return {"bMDResult": [{"@ref": 1, "name": f"{experiment}_BMD",
                           "doseResponseExperiment": {"@ref": 2, "name": experiment,
                                                      "treatments": treatments},
                           "analysisInfo": {"notes": NOTES}, "probeStatResults": rows}],
            "categoryAnalysisResults": [{"bmdResult": 1, "categoryAnalsyisResults": named}]}


def _own(name, platform, probes, animals=ANIMALS):
    return {"@ref": hash(name) % 9000, "name": name,
            "experimentDescription": {"platform": platform, "sex": "female"},
            "treatments": [{"name": a, "dose": d} for a, d in zip(animals, DOSES)],
            "probeResponses": [{"probe": {"id": p}, "responses": v} for p, v in probes.items()]}


def _study():
    return {"doseResponseExperiments": [
        _own("clin_chem_truth_female", "Clinical Chemistry",
             {"Cholesterol": [80.0, 82.0, 90.0, None, 120.0, 125.0],
              "Albumin": [5.0] * 6}),
        _own("organ_weights_truth_female", "Organ Weight",
             {"Liver": [7.0, 7.1, 7.5, 7.6, 9.0, 9.2],
              "Terminal Body Weight": [190.0, 191.0, 192.0, 193.0, 194.0, 195.0]}),
    ], "_meta": {}}


TEAM = {
    # the team filled animal 102's missing value with its dose group's mean
    "Cholesterol": ("Clinical Chemistry 14", [80.0, 82.0, 90.0, 90.0, 120.0, 125.0], 50.0, 20.0),
    "Liver Weight Absolute": ("Organ Weight 76", [7.0, 7.1, 7.5, 7.6, 9.0, 9.9], 40.0, 30.0),
    "Liver Weight Relative": ("Organ Weight 23", [36.8, 37.2, 39.1, 39.4, 46.4, 47.2], 30.0, 10.0),
    "Glucose": ("Clinical Chemistry 20", [1.0] * 6, 5.0, 2.0),
    "A/G ratio": ("Clinical Chemistry 2", [3.0] * 6, 6.0, 3.0),
}


def test_each_analyzed_endpoint_is_attached_to_the_studys_own():
    study = _study()
    record = team_analyses.attach(study, _project(TEAM), filename="x_NonGenomic.bm2",
                                  study_number="108020004", basis="workbooks")
    by = {r["team_endpoint"]: r for r in record["results"]}
    assert (by["Cholesterol"]["experiment"], by["Cholesterol"]["endpoint"]) == (
        "clin_chem_truth_female", "Cholesterol")
    assert by["Liver Weight Absolute"]["endpoint"] == "Liver"             # the study's name
    assert by["Liver Weight Relative"]["endpoint"] == "Liver Relative"    # a derived endpoint
    assert by["Liver Weight Relative"]["experiment"] == "organ_weights_truth_female"
    assert by["Cholesterol"]["sex"] == "Female" and by["Cholesterol"]["bmd"] == 50.0
    # One the application derives from measured ones goes with what it is derived from.
    assert (by["A/G ratio"]["experiment"], by["A/G ratio"]["endpoint"]) == (
        "clin_chem_truth_female", "A/G Ratio")
    # One the study's data does not hold is kept aside, with why.
    assert [u["endpoint"] for u in record["unmatched"]] == ["Glucose"]
    assert "no endpoint of this name" in record["unmatched"][0]["why"]
    assert record["analyses"][0]["assays"] == [["Clinical Chemistry", "Female"],
                                               ["Organ Weight", "Female"]]
    assert study["_meta"]["team_analyses"] == [record]


def test_a_filled_in_value_is_imputed_and_a_changed_one_differs():
    study = _study()
    record = team_analyses.attach(study, _project(TEAM), filename="x.bm2",
                                  study_number="108020004")
    by = {r["team_endpoint"]: r for r in record["results"]}
    assert by["Cholesterol"]["imputed"] == {"10.0": 1} and by["Cholesterol"]["differing"] == 0
    assert by["Liver Weight Absolute"]["imputed"] == {}
    assert by["Liver Weight Absolute"]["differing"] == 1                  # 9.9 against 9.2
    assert study["_meta"]["imputed_cells"] == {"Clinical Chemistry": {"Female": {"10.0": 1}}}


def test_another_studys_analyses_and_other_animals_are_not_attached():
    study = _study()
    record = team_analyses.attach(study, _project(TEAM), filename="x.bm2",
                                  study_number="108020005")
    assert record["results"] == [] and record["analyses"] == []
    strangers = _project(TEAM, animals=["901", "902", "903", "904", "905", "906"])
    record = team_analyses.attach(_study(), strangers, filename="x.bm2",
                                  study_number="108020004")
    assert record["results"] == []
    assert {u["endpoint"] for u in record["unmatched"]} == set(TEAM)
    assert "animals" in record["unmatched"][0]["why"]


def test_the_readers_of_bmdresult_see_the_teams_analysis():
    study = _study()
    team_analyses.attach(study, _project(TEAM), filename="x.bm2", study_number="108020004")
    lookup = _build_bmd_result_lookup(study)
    assert lookup[("clin_chem_truth_female", "Cholesterol")]["bmd"] == 50.0
    assert lookup[("organ_weights_truth_female", "Liver Relative")]["status"] == "viable"
    assays = {sp for sp, _ in recorded_notes(study)}
    assert assays == {("Female", "clin_chem"), ("Female", "organ_weight")}
    config = parse_bmd_configs(study)[("Female", "clin_chem")]
    assert config["bmr_config"] == "bm2_config" and config["bmr_factor"] == 1.0
    assert config["is_ncv"] is False
    # A study without such a project reads as before.
    assert _build_bmd_result_lookup(_study()) == {} and recorded_notes(_study()) == []


# --- where a benchmark dose rests on filled-in values (pipeline.bmd_imputed) ---

class _Row:
    def __init__(self, label, **more):
        self.label = label
        for k, v in more.items():
            setattr(self, k, v)


def test_the_rows_whose_benchmark_dose_rests_on_filled_in_values_are_marked():
    from pipeline import bmd_imputed
    from tables.table_builder_common import imputation_footnote, mark_reviewed_bmd

    study = _study()
    team_analyses.attach(study, _project(TEAM), filename="x.bm2", study_number="108020004")
    cholesterol, albumin = _Row("Cholesterol"), _Row("Albumin")
    liver = _Row("Liver")                       # the team's values equal the study's
    tables = {"Clinical Chemistry": {"Female": [cholesterol, albumin]},
              "Organ Weight": {"Female": [liver]}}
    assert bmd_imputed.apply(tables, study) == 1
    assert cholesterol._imputed == {"count": 1, "doses": [10.0]}
    assert albumin._imputed is None and liver._imputed is None

    # A row the application's own fit filled is of the measured values: not marked.
    refit = _Row("Cholesterol", _bmd_fill={"source": "toxicr"})
    assert bmd_imputed.apply({"Clinical Chemistry": {"Female": [refit]}}, study) == 0

    # The row keeps it as data (for the pages); nothing is printed from it.
    entry, not_determined = {"bmd": "50.0", "bmdl": "20.0"}, {"bmd": "ND", "bmdl": "ND"}
    mark_reviewed_bmd(entry, cholesterol)
    mark_reviewed_bmd(not_determined, cholesterol)
    assert entry["imputed"] == {"count": 1, "doses": [10.0]} and "marker_refs" not in entry
    assert "imputed" not in not_determined

    # What prints is the customer's footnote, from the per-assay map, on any apical table.
    note = imputation_footnote(study["_meta"]["imputed_cells"]["Clinical Chemistry"], "mg/kg")
    assert note["text"] == ("Benchmark dose modeling used an inferred dataset in which 1 "
                            "missing individual value was replaced with the dose-group mean "
                            "(affected dose group: 10 mg/kg).")
    assert (note["id"], note["marker"]) == ("imputation", {"target": "none"})
    assert imputation_footnote(None, "mg/kg") is None
    assert imputation_footnote(study["_meta"]["imputed_cells"].get("Organ Weight"), "mg/kg") is None


def test_a_derived_endpoint_is_imputed_where_what_it_is_derived_from_is_missing():
    """A relative organ weight is the organ's weight over the terminal body
    weight: where the study's data has no organ weight for an animal, a
    relative weight the project holds for it was filled in."""
    study = _study()
    organ = study["doseResponseExperiments"][1]
    organ["probeResponses"][0]["responses"][5] = None            # animal 202's liver
    relative = [7.0 / 190.0 * 1000, 7.1 / 191.0 * 1000, 7.5 / 192.0 * 1000,
                7.6 / 193.0 * 1000, 9.0 / 194.0 * 1000, 46.5]
    team = {"Liver Weight Relative": ("Organ Weight 23", relative, 30.0, 10.0),
            # the same filled-in liver weight, analyzed as the absolute weight too
            "Liver Weight Absolute": ("Organ Weight 76", [7.0, 7.1, 7.5, 7.6, 9.0, 9.1], 40.0, 30.0),
            "A/G ratio": ("Clinical Chemistry 2", [3.0] * 6, 6.0, 3.0)}
    record = team_analyses.attach(study, _project(team), filename="x.bm2",
                                  study_number="108020004")
    by = {r["team_endpoint"]: r for r in record["results"]}
    assert by["Liver Weight Relative"]["imputed"] == {"100.0": 1}
    assert by["Liver Weight Relative"]["differing"] == 0         # the other five agree
    assert by["Liver Weight Absolute"]["imputed"] == {"100.0": 1}
    # One measured value was filled in, and the footnote counts it once.
    assert study["_meta"]["imputed_cells"]["Organ Weight"] == {"Female": {"100.0": 1}}
    # The ratio cannot be derived here (the study has no total protein): not compared.
    assert (by["A/G ratio"]["imputed"], by["A/G ratio"]["differing"]) == ({}, 0)
    assert by["A/G ratio"]["compared"] is False            # and it says so
    assert by["Liver Weight Relative"]["compared"] is True
