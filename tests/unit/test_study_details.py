"""What the Materials and Methods say that no data file records is stated in
the study facts workbook (pipeline.study_details), printed as written, and a
detail not stated stays a visible placeholder."""
from pipeline import study_details as sd


def test_every_detail_has_its_words_and_a_placeholder_names_it():
    assert len(set(sd.KEYS)) == len(sd.DETAILS) == len({d.phrase for d in sd.DETAILS})
    for d in sd.DETAILS:
        assert d.label and d.section and d.help
        assert sd.named_in(sd.marker(d.key)) == [d.key]
    # a phrase inside a longer one is not found there
    assert sd.named_in("[Placeholder: the array normalization method is not in the study data]") \
        == ["arrayNormalization"]
    several = sd.placeholder([sd.BY_KEY[k].phrase for k in ("animalSource", "quarantine")])
    assert sd.named_in(f"Text. {several} More.") == ["animalSource", "quarantine"]
    assert sd.named_in("[Placeholder: gene definition]") == []


def test_stated_details_are_placed_as_written_and_the_rest_stay_missing():
    details = {"animalSource": "Animals came from the supplier", "quarantine": "  "}
    said, missing = sd.place(details, ["animalSource", "ageAtReceipt", "quarantine"])
    assert said == ["Animals came from the supplier."]            # ends as a sentence
    assert missing == ["age at receipt", "quarantine"]
    assert sd.place(None, ["doseRationale"]) == ([], [sd.BY_KEY["doseRationale"].phrase])


def test_a_written_subsection_has_its_placeholder_replaced():
    text = ("Clinical observations were recorded for each animal. "
            "[Placeholder: the clinical observation schedule is not in the study data].")
    assert sd.fill(text, {}) == text
    assert sd.fill(text, {"bloodCollection": "Blood was drawn."}) == text
    out = sd.fill(text, {"clinicalObservationSchedule": "Animals were observed twice daily."})
    assert out == ("Clinical observations were recorded for each animal. "
                   "Animals were observed twice daily.")
    # a placeholder for two details, one stated: the other stays asked for
    both = sd.placeholder([sd.BY_KEY[k].phrase for k in ("animalSource", "quarantine")])
    out = sd.fill(f"Design. {both}", {"quarantine": "Animals were quarantined for 11 days."})
    assert out == ("Design. Animals were quarantined for 11 days. "
                   "[Placeholder: the animal source is not in the study data]")
    # a placeholder that is no stated detail's is left alone
    other = "Text [Placeholder: gene definition]."
    assert sd.fill(other, {"quarantine": "Animals were quarantined."}) == other


def test_what_cannot_be_taken_as_a_detail():
    assert sd.errors({"animalSource": "Animals came from the supplier."}) == []
    problems = sd.errors({"animalSource": 6, "quarantine": "x" * (sd.MAX_LENGTH + 1),
                          "nope": "Text here.",
                          "doseRationale": "See [Placeholder: the rationale]."})
    assert len(problems) == 4
    assert problems[0].startswith("Animal source: 6 is not a sentence")
    assert "characters long" in problems[1]
    assert "'nope' is not a detail" in problems[2]
    assert "holds a placeholder" in problems[3]


def test_the_stated_details_are_read_from_the_statement(tmp_path, monkeypatch):
    import json

    import common.paths
    monkeypatch.setattr(common.paths, "SESSIONS_DIR", tmp_path)
    (tmp_path / "DTXSID1").mkdir()
    assert sd.stated("DTXSID1") == {}
    (tmp_path / "DTXSID1" / "study_design.json").write_text(json.dumps({
        "fields": {"dosingDays": 5},
        "details": {"quarantine": " Animals were quarantined. ", "unknown": "x", "randomization": ""}}))
    assert sd.stated("DTXSID1") == {"quarantine": "Animals were quarantined."}


# ── the workbook carries them ───────────────────────────────────────────────

def test_the_workbook_lists_the_details_and_brings_them_back(tmp_path):
    from pipeline import study_facts

    path = study_facts.template(tmp_path / "facts.xlsx", study="DTXSID1",
                                stated={"dosingDays": 5},
                                details={"quarantine": "Animals were quarantined for 11 days."})
    fields, details, problems = study_facts.read_all(path)
    assert problems == []
    assert fields == {"dosingDays": 5}
    assert details == {"quarantine": "Animals were quarantined for 11 days."}
    assert study_facts.read(path) == ({"dosingDays": 5}, [])

    import openpyxl
    wb = openpyxl.load_workbook(path)
    keys = [row[3].value for row in wb["Study facts"].iter_rows()]
    assert [k for k in keys if k in sd.BY_KEY] == list(sd.KEYS)      # every detail has its row
    sheet = wb["Study facts"]
    at = keys.index("doseRationale") + 1
    assert sheet.cell(row=at, column=1).value == "Methods: Dose selection rationale"
    sheet.cell(row=at, column=2).value = 12                           # not a sentence
    wb.save(path)
    fields, details, problems = study_facts.read_all(path)
    assert (fields, details) == ({}, {}) and "is not a sentence" in problems[0]


def test_the_file_check_takes_the_details_as_the_studys_statement(tmp_path):
    import json

    from pipeline import study_facts
    from workflow.store import DiskPoolStore
    import common.paths

    session = tmp_path / "DTXSID1"
    (session / "files").mkdir(parents=True)
    study_facts.template(session / "files" / "facts.xlsx", study="DTXSID1",
                         details={"animalSource": "Animals were obtained from the supplier."})
    fps = {"facts.xlsx": {"filename": "facts.xlsx", "data_type": "study_facts"}}
    issue, = study_facts.check(fps, session)
    assert issue["severity"] == "info"
    assert "1 detail(s) of the Materials and Methods: Animal source." in issue["message"]

    class Store(DiskPoolStore):
        def session_dir(self, dtxsid):
            return tmp_path / dtxsid

    study_facts.apply("DTXSID1", fps, Store())
    doc = json.loads((session / "study_design.json").read_text())
    assert doc["details"] == {"animalSource": "Animals were obtained from the supplier."}
    assert doc["source"] == {"file": "facts.xlsx"} and doc["fields"] == {}


# ── the Methods print them ─────────────────────────────────────────────────

def _ctx(**kw):
    from narrative.methods_models import MethodsContext
    return MethodsContext(chemical_name="Test article", dose_groups=[0, 1, 10], dose_unit="ppm",
                          species="rat", strain="Sprague Dawley", route="inhaled",
                          dosing_days=5, dosing_schedule="6 hours plus T90 per day",
                          duration_days=5, sexes=["Female"], **kw)


def test_a_data_built_subsection_prints_what_is_stated_and_asks_for_the_rest():
    from narrative.methods_design import build_chemistry, build_dose_selection, build_study_design

    bare, = build_study_design(_ctx())
    assert bare.endswith("[Placeholder: the animal source, age at receipt, quarantine, and "
                         "the randomization procedure are not in the study data]")
    some, = build_study_design(_ctx(details={"quarantine": "Animals were quarantined for 11 days",
                                             "animalSource": "Animals came from the supplier."}))
    assert some.endswith("Animals came from the supplier. Animals were quarantined for 11 days. "
                         "[Placeholder: age at receipt and the randomization procedure are "
                         "not in the study data]")
    whole, = build_dose_selection(_ctx(details={"doseRationale": "The top concentration was the limit."}))
    assert whole.endswith("The top concentration was the limit.") and "Placeholder" not in whole
    # an inhalation study is asked for the exposure generation, never the formulations
    chem, = build_chemistry(_ctx())
    assert sd.named_in(chem) == ["articleSourceLot", "identityPurity", "storageConditions",
                                 "exposureGeneration"]


def test_a_written_subsection_prints_what_is_stated_and_the_context_keeps_it():
    from narrative.methods_design import assemble_methods_sections
    from narrative.methods_models import MethodsContext

    details = {"clinicalObservationSchedule": "Animals were observed twice daily."}
    ctx = _ctx(details=details)
    written = {"clinical_obs": ("Clinical observations were recorded for each animal. "
                                + sd.marker("clinicalObservationSchedule") + "."),
               "txomics_qc": sd.marker("sequencingQuality")}
    skeleton = [("clinical_obs", "Clinical Observations", 2), ("txomics_qc", "Quality", 3)]
    obs, qc = assemble_methods_sections(ctx, skeleton, written)
    assert obs.paragraphs == ["Clinical observations were recorded for each animal. "
                              "Animals were observed twice daily."]
    assert qc.paragraphs == [sd.marker("sequencingQuality")]         # not stated: still asked for
    assert MethodsContext.from_dict(ctx.to_dict()).details == details


def test_the_publish_gate_names_the_details_that_clear_a_placeholder(tmp_path):
    import json

    from workflow import publish_gate
    from workflow.store import DiskPoolStore

    class Store(DiskPoolStore):
        def session_dir(self, dtxsid):
            return tmp_path / dtxsid

    (tmp_path / "DTXSID1").mkdir()
    blockers = publish_gate.text_pending(Store(), "DTXSID1", {
        "summary": {"text": "Done " + sd.placeholder(
            [sd.BY_KEY["animalSource"].phrase, sd.BY_KEY["quarantine"].phrase])
            + " and [Placeholder: gene definition]"}})
    by_marker = {b["marker"]: b.get("details", []) for b in blockers}
    assert list(by_marker.values()) == [
        [{"key": "animalSource", "label": "Animal source"},
         {"key": "quarantine", "label": "Quarantine"}], []]
