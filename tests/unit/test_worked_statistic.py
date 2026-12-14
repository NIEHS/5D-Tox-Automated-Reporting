"""The statistic of a table row, calculated again and written out
(tables.worked_statistic, tables.worked_steps, ui_api.calculation): the
calculation shown is the one the tables were made by, a cell that no longer
agrees is named, and a row that cannot be followed is said not to be."""

import json
import math
import re

import numpy as np
import pytest

ID = "DTXSID0000777"
DOSES = [0.0, 1.0, 3.0, 10.0, 30.0]


def _description(platform, sex):
    return {"platform": platform, "provider": "Apical", "sex": sex, "dataType": "tox_study",
            "testArticle": {"name": "Test Compound", "casrn": "123-45-6", "dsstox": ID}}


def _values(means, sd, seed, digits):
    rng = np.random.default_rng(seed)
    return [round(float(v), digits) for m in means for v in rng.normal(m, sd, 5)]


def _experiment(name, platform, sex, endpoints):
    return {"name": name,
            "treatments": [{"name": f"{name}-{i}", "dose": d}
                           for i, d in enumerate(d for d in DOSES for _ in range(5))],
            "probeResponses": [{"probe": {"id": k}, "responses": v} for k, v in endpoints.items()],
            "experimentDescription": _description(platform, sex)}


INTEGRATED = {
    "name": "integrated",
    "doseResponseExperiments": [
        _experiment("organ_weight_male", "Organ Weight", "male", {
            "Terminal Body Weight": _values([300, 301, 299, 300, 302], 4, 1, 1),
            "Liver": _values([10, 10.1, 10.6, 12.5, 15], 0.5, 2, 2),       # a clear trend
            "Kidney": _values([2, 2.02, 1.98, 2.01, 2.0], 0.1, 3, 2),      # none
        }),
        _experiment("clin_chem_male", "Clinical Chemistry", "male", {
            "Albumin": _values([4, 4, 4.1, 3.9, 4], 0.2, 4, 1),            # ties, no trend
            "Total protein": _values([6, 6.2, 6.6, 7.5, 8.5], 0.3, 5, 1),  # ties, a trend
        }),
    ],
    "_meta": {"dtxsid": ID, "integrated_at": "2026-12-14T00:00:00+00:00", "source_files": {}},
}


def _inputs():
    from bmdx_pipe.apical_report import collect_endpoints
    from bmdx_pipe.ntp_stats import DEFAULT_METHOD
    return collect_endpoints(INTEGRATED, None, DEFAULT_METHOD, None), DEFAULT_METHOD


def _printed_row(label, endpoint, decimals):
    """The row as the tables print it: mean ± SE and the mark, from the same
    statistics Process computes."""
    from bmdx_pipe.ntp_stats import ntp_pairwise

    endpoints, method = _inputs()
    e = next(x for x in endpoints if x["probe_name"] == endpoint)
    result = ntp_pairwise(e["groups_by_dose"], e["family"], method=method)
    values = {}
    for d in DOSES:
        v = e["groups_by_dose"][d]
        mean = sum(v) / len(v)
        se = math.sqrt(sum((x - mean) ** 2 for x in v) / (len(v) - 1) / len(v))
        mark = method.marker(result.jonckheere_p if d == 0 else result.pairwise_p.get(d))
        values[str(int(d))] = f"{mean:.{decimals}f} ± {se:.{decimals}f}{mark}"
    return {"label": label, "doses": DOSES, "values": values, "decimals": decimals}


def _tables():
    n = {"label": "n", "is_n_row": True, "doses": DOSES, "values": {str(int(d)): "5" for d in DOSES}}
    return {
        "bm2_organ-weight": {"platform": "Organ Weight", "title": "Organ Weights", "tables_json": {
            "Male": [n, _printed_row("Terminal Body Weight (g)", "Terminal Body Weight", 1),
                     _printed_row("Liver Absolute (g)", "Liver", 2),
                     _printed_row("Liver Relative (mg/g)", "Liver Relative", 2),
                     _printed_row("Kidney Absolute (g)", "Kidney", 2)]}},
        "bm2_clinical-chemistry": {
            "platform": "Clinical Chemistry", "title": "Clinical Chemistry", "tables_json": {
                "Male": [n, _printed_row("Albumin", "Albumin", 2),
                         _printed_row("Total protein", "Total protein", 2),
                         _printed_row("Globulin", "Globulin", 2),
                         {"label": "Something Else", "doses": DOSES, "values": {}}]}},
    }


def _work(key, label):
    from tables.worked_statistic import work_row
    endpoints, method = _inputs()
    return work_row(endpoints, INTEGRATED, method, _tables()[key], "Male", label)


# ---------------------------------------------------------------------------
# One row
# ---------------------------------------------------------------------------

def test_a_row_is_followed_to_its_endpoint_and_agrees_with_the_table_as_printed():
    worked = _work("bm2_organ-weight", "Liver Absolute (g)")
    assert worked["followed"] and worked["agrees"]
    assert (worked["experiment"], worked["endpoint"]) == ("organ_weight_male", "Liver")
    assert worked["test"] == "Williams' test" and worked["direction"] == "UP"
    assert [c["dose"] for c in worked["cells"]] == DOSES
    assert worked["cells"][0]["test"] == "Jonckheere's test"
    assert worked["cells"][-1]["printed_mark"] == worked["cells"][-1]["computed_mark"] == "**"
    assert [s["heading"] for s in worked["steps"]] == [
        "The values that entered the tests", "The trend: Jonckheere's test",
        "Which pairwise test is used", "Each dose against the control: Williams' test",
        "What the table marks"]


def test_a_derived_row_is_computed_on_the_derived_endpoint():
    assert _work("bm2_organ-weight", "Liver Relative (mg/g)")["endpoint"] == "Liver Relative"
    globulin = _work("bm2_clinical-chemistry", "Globulin")
    assert globulin["endpoint"] == "Globulin" and globulin["agrees"]


@pytest.mark.parametrize("key,label,test", [
    ("bm2_organ-weight", "Kidney Absolute (g)", "Dunnett's test"),
    ("bm2_clinical-chemistry", "Albumin", "Dunn's test"),
    ("bm2_clinical-chemistry", "Total protein", "Shirley's test"),
])
def test_each_test_is_written_out_with_its_own_steps(key, label, test):
    worked = _work(key, label)
    assert worked["test"] == test and worked["agrees"]
    pairwise = worked["steps"][3]
    assert test.split("'")[0] in pairwise["heading"]
    assert pairwise["lines"], "the test's lines are written"
    for step in worked["steps"]:
        for line in step["lines"]:
            assert set(line) == {"label", "formula", "values", "result"}


def test_the_written_steps_address_nobody():
    for key, label in (("bm2_organ-weight", "Liver Absolute (g)"),
                       ("bm2_organ-weight", "Kidney Absolute (g)"),
                       ("bm2_clinical-chemistry", "Albumin"),
                       ("bm2_clinical-chemistry", "Total protein")):
        text = json.dumps(_work(key, label)["steps"], ensure_ascii=False)
        assert not re.search(r"\b(you|your|yours)\b", text, re.I)
        assert not re.search(r"\b\w+(ised|ising|isation|our)\b", text.replace("four", "")), text


def test_the_parts_of_the_trend_variance_combine_into_the_value_the_test_computed():
    from bmdx_pipe.ntp_stats import NONPARAMETRIC, ntp_pairwise
    from tables.worked_steps import jonckheere_parts

    endpoints, method = _inputs()
    e = next(x for x in endpoints if x["probe_name"] == "Albumin")
    trace: dict = {}
    ntp_pairwise(e["groups_by_dose"], NONPARAMETRIC, method=method, trace=trace)
    j = trace["jonckheere"]
    p, n = jonckheere_parts(j), j["n"]
    assert j["ties"], "the fixture has tied values"
    assert (p["n_term"] - p["group_term"] - p["tie_term"]) / 72 == pytest.approx(j["term_a"])
    assert p["group_3"] * p["tie_3"] / (36 * n * (n - 1) * (n - 2)) == pytest.approx(j["term_b"])
    assert p["group_2"] * p["tie_2"] / (8 * n * (n - 1)) == pytest.approx(j["term_c"])


def test_a_row_that_cannot_be_followed_says_why():
    from tables.worked_statistic import NOT_FOLLOWED, work_row

    unknown = _work("bm2_clinical-chemistry", "Something Else")
    assert (unknown["followed"], unknown["why"]) == (False, "no_rule")
    assert unknown["why_words"] == NOT_FOLLOWED["no_rule"]
    endpoints, method = _inputs()
    tissue = {"platform": "Tissue Concentration",
              "tables_json": {"Male": [{"label": "Plasma (ng/mL)", "values": {}}]}}
    # a concentration table laid out by hours prints means only
    assert work_row(endpoints, INTEGRATED, method, tissue, "Male",
                    "Plasma (ng/mL)")["why"] == "no_test_in_table"
    counted = {"platform": "Clinical Observations",
               "tables_json": {"Male": [{"label": "Lethargic", "values": {}}]}}
    assert work_row(endpoints, INTEGRATED, method, counted, "Male",
                    "Lethargic")["why"] == "no_experiment"
    with pytest.raises(KeyError):
        _work("bm2_organ-weight", "n")            # a count row has no statistic


# ---------------------------------------------------------------------------
# Every row: the tables as printed against the statistics computed now
# ---------------------------------------------------------------------------

def test_tables_made_by_the_same_statistics_agree_everywhere():
    from tables.worked_statistic import check_tables

    endpoints, method = _inputs()
    out = check_tables(endpoints, INTEGRATED, method, _tables())
    assert out["agrees"] and out["differing"] == []
    assert (out["rows_checked"], out["cells_checked"]) == (7, 35)
    assert [(n["label"], n["why"]) for n in out["not_followed"]] == [("Something Else", "no_rule")]


def test_a_mark_or_a_mean_that_is_not_what_is_computed_now_is_named():
    from tables.worked_statistic import check_tables

    endpoints, method = _inputs()
    tables = _tables()
    liver = tables["bm2_organ-weight"]["tables_json"]["Male"][2]
    liver["values"]["30"] = liver["values"]["30"].rstrip("*")           # the mark lost
    kidney = tables["bm2_organ-weight"]["tables_json"]["Male"][4]
    kidney["values"]["1"] = "9.99 ± 0.05"                      # another mean
    out = check_tables(endpoints, INTEGRATED, method, tables)
    assert not out["agrees"]
    assert [(d["label"], d["dose"], d["differs"]) for d in out["differing"]] == [
        ("Liver Absolute (g)", 30.0, ["mark"]), ("Kidney Absolute (g)", 1.0, ["mean"])]
    assert out["differing"][0]["computed_mark"] == "**"


def test_a_method_that_marks_differently_shows_as_differences():
    """The check is of the software and method as they are now: a stricter
    limit for a mark no longer gives the marks the tables print."""
    from bmdx_pipe.ntp_stats import StatsMethod
    from tables.worked_statistic import check_tables

    endpoints, _ = _inputs()
    out = check_tables(endpoints, INTEGRATED, StatsMethod(alpha=1e-9, alpha_strong=1e-12),
                       _tables())
    assert out["differing"] and all(d["differs"] == ["mark"] for d in out["differing"])


# ---------------------------------------------------------------------------
# The reads of the interface
# ---------------------------------------------------------------------------

@pytest.fixture
def study(sessions_dir):
    session = sessions_dir / ID
    session.mkdir(parents=True)
    (session / "identity.json").write_text(json.dumps({"name": "Test Compound", "dtxsid": ID}))
    (session / "integrated.json").write_text(json.dumps(INTEGRATED))
    for key, table in _tables().items():
        (session / f"{key}.json").write_text(json.dumps(table))
    return session


def test_the_routes_write_out_a_row_and_check_every_table(study, client):
    r = client.get(f"/api/v2/studies/{ID}/tables/bm2_organ-weight/calculation",
                   params={"sex": "Male", "row": "Liver Absolute (g)"})
    assert r.status_code == 200
    body = r.json()
    assert body["agrees"] and body["test"] == "Williams' test" and body["steps"]

    r = client.get(f"/api/v2/studies/{ID}/statistics-check")
    body = r.json()
    assert r.status_code == 200 and body["agrees"] and body["tables"] == 2
    assert body["say"].startswith("The statistics computed now are the ones the tables print")

    # a table changed by hand is caught
    table = json.loads((study / "bm2_organ-weight.json").read_text())
    table["tables_json"]["Male"][2]["values"]["30"] = "1.00 ± 0.10"
    (study / "bm2_organ-weight.json").write_text(json.dumps(table))
    body = client.get(f"/api/v2/studies/{ID}/statistics-check").json()
    assert not body["agrees"] and len(body["differing"]) == 1
    assert body["say"].startswith("1 cell of the tables as printed differs")
    assert not re.search(r"\b(you|your)\b", body["say"], re.I)


def test_the_routes_refuse_in_words(study, client):
    r = client.get(f"/api/v2/studies/{ID}/tables/bm2_nope/calculation",
                   params={"sex": "Male", "row": "x"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "table_not_found"
    r = client.get(f"/api/v2/studies/{ID}/tables/bm2_organ-weight/calculation",
                   params={"sex": "Male", "row": "No Such Row"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "table_row_not_found"
    assert "No Such Row" in r.json()["error"]["say"]
    (study / "integrated.json").unlink()
    r = client.get(f"/api/v2/studies/{ID}/statistics-check")
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_integrated"
