"""The data a package deposits only as a PDF arrives as study files
(pipeline.pdf_data; the maintainer, 2026-11-30: "part of the file
verification system"): recognized by what the file says, read whole or not
at all, held against the study, and kept for the readers that need it."""

import json
from types import SimpleNamespace

import pytest

from bmdx_pipe import pdf_data as reader
from bmdx_pipe.pdf_data import (DOCUMENT, INHALED_DOSE, SAMPLE_SHEET,
                                TISSUE_CONCENTRATION, PdfData)
from pipeline import pdf_data

SID = "DTXSID9000077"
HEAD = {"dtxsid": SID, "study_number": "108020004", "species": "rat",
        "test_article": "Testane"}


def _sheet(rows=None, **head):
    rows = rows or [
        {"animal": "1", "selection": "Core Animals", "group": "Vehicle Control", "dose": 0.0,
         "survived": True, "tissue": "Liver", "fastq": "A1LI_S1_R1_001.fastq.gz"},
        {"animal": "2", "selection": "Core Animals", "group": "Testane", "dose": 10.0,
         "survived": True, "tissue": "Liver", "fastq": "A2LI_S2_R1_001.fastq.gz"},
        {"animal": "9", "selection": "Biosample Animals", "group": "Testane", "dose": 10.0,
         "survived": True, "tissue": None, "fastq": None},
    ]
    return PdfData(SAMPLE_SHEET, header={**HEAD, **head}, data={
        "rows": rows, "sexes": ["Female"], "dose_unit": "ppm",
        "dose_groups": sorted({r["dose"] for r in rows})})


def _dose(by_species=None, article="Testane"):
    return PdfData(INHALED_DOSE, header={"test_article": article}, data={
        "caption": "Table 1.", "unit": "mg/kg/day", "group_unit": "ppm",
        "dose_groups": [0.0, 10.0],
        "by_species": by_species or {"rat": {0.0: 0.0, 10.0: 16.0},
                                     "mouse": {0.0: 0.0, 10.0: 24.0}},
        "text": []})


def _conc(per_dose=100.0, inhaled=16.0, **head):
    cell = lambda mean: {"mean": mean, "sem": mean / 10, "n": 3, "sig": "", "text": ""}  # noqa: E731
    return PdfData(TISSUE_CONCENTRATION, header={**HEAD, **head}, data={
        "tables": [{"sex": "Female", "study_day": 4, "dose_groups": [0.0, 10.0], "rows": [
            {"label": "Blood Concentration (ng/mL)", "matrix": "Blood", "unit": "ng/mL",
             "basis": "measured", "cells": [{"code": "BD"}, cell(1600.0)]},
            {"label": "Normalized Blood Concentration ((ng/mL)/(mg/kg))", "matrix": "Blood",
             "unit": "(ng/mL)/(mg/kg)", "basis": "per_dose",
             "cells": [{"code": "NA"}, cell(per_dose)]},
        ]}],
        "group_unit": "ppm", "dose_groups": [0.0, 10.0], "sexes": ["Female"],
        "study_days": [4], "matrices": ["Blood"], "inhaled_dose": {10.0: inhaled}, "notes": []})


STRUCTURE = SimpleNamespace(
    study_number="108020004", dose_groups=[0.0, 10.0],
    animals={"1": {"dose": 0.0, "selection": "Core Animals"},
             "2": {"dose": 10.0, "selection": "Core Animals"},
             "9": {"dose": 10.0, "selection": "Biosampling Animals"}})


@pytest.fixture
def study(sessions_dir, monkeypatch):
    """A study whose PDFs read as the given PdfData, by file name."""
    d = sessions_dir / SID
    (d / "files").mkdir(parents=True)
    (d / "study_design.json").write_text(json.dumps({"fields": {"species": "rat"}}))
    (d / "identity.json").write_text(json.dumps({"name": "Testane"}))
    holds: dict[str, PdfData] = {}
    monkeypatch.setattr(reader, "read", lambda path: holds[path.rsplit("/", 1)[-1]])

    def check(structure=STRUCTURE, sid=SID, **files):
        holds.clear()
        fps = {}
        for i, (name, got) in enumerate(files.items()):
            name = name.replace("_pdf", ".pdf")
            holds[name] = got
            fps[f"f{i}"] = {"file_id": f"f{i}", "filename": name, "file_type": "pdf",
                            "platform": None, "data_type": got.kind, "content_hash": f"h{i}"}
        return fps, pdf_data.check(fps, sid, d, structure)
    check.dir = d
    return check


def _types(issues, severity=None):
    return sorted(i["issue_type"] for i in issues if severity in (None, i["severity"]))


def test_a_study_with_no_pdf_has_no_finding(study):
    assert pdf_data.check({"a": {"filename": "a.txt", "file_type": "txt"}}, SID, study.dir) == []


def test_the_three_kinds_are_read_and_the_rest_are_said_not_to_be(study):
    _, issues = study(sheet_pdf=_sheet(), dose_pdf=_dose(), conc_pdf=_conc(),
                      table_pdf=PdfData(DOCUMENT), figure_pdf=PdfData(DOCUMENT))
    assert _types(issues) == ["pdf_not_read", "pdf_read", "pdf_read", "pdf_read"]
    assert all(i["severity"] == "info" for i in issues)
    said = {i["details"].get("read_as"): i["message"] for i in issues}
    assert "2 sample(s) of 2 animals (liver)" in said[SAMPLE_SHEET]
    assert "(mg/kg/day) of each of the rat exposure groups (0, 10)" in said[INHALED_DOSE]
    assert "not combined with them" in said[TISSUE_CONCENTRATION]
    assert "2 PDF(s) are not read" in said[None]
    short = {i["details"].get("read_as"): i["details"].get("read") for i in issues}
    assert short[SAMPLE_SHEET] == "2 samples of 2 animals"
    assert short[TISSUE_CONCENTRATION] == "Blood; study day(s) 4"


def test_a_kind_not_read_whole_blocks_and_gives_nothing(study):
    broken = _sheet()
    broken.problems = ["a row could not be read: '7 Core Animals …'"]
    _, issues = study(sheet_pdf=broken)
    [found] = issues
    assert (found["severity"], found["issue_type"]) == ("error", "pdf_unreadable")
    assert "could not be read whole" in found["message"] and "Nothing was taken" in found["message"]


def test_a_file_named_pdf_that_is_none_blocks(study):
    _, issues = study(x_pdf=PdfData(DOCUMENT, problems=["it cannot be opened as a PDF (no)"]))
    assert _types(issues, "error") == ["pdf_unreadable"]


@pytest.mark.parametrize("head, finding, says", [
    ({"dtxsid": "DTXSID6020430", "test_article": "Otherane"}, "pdf_other_substance",
     "says it is of Otherane (DTXSID6020430); this study is of DTXSID9000077"),
    ({"study_number": "108020005"}, "pdf_other_study", "says it is of study 108020005"),
    ({"species": "mouse"}, "pdf_other_species", "is of mouse animals; this study's animals are rat"),
])
def test_another_studys_file_is_one_finding_and_is_held_against_nothing(study, head, finding, says):
    # The other study's summary would also "disagree" with this one's inhaled
    # dose and be a second of its kind: neither is said of a file that is not
    # this study's in the first place.
    _, issues = study(conc_pdf=_conc(), other_pdf=_conc(inhaled=24.0, per_dose=66.7, **head),
                      dose_pdf=_dose())
    assert _types(issues, "error") == [finding]
    assert says in next(i["message"] for i in issues if i["issue_type"] == finding)


def test_a_member_study_is_of_its_reports_substance(study):
    # The rat study of a report over two studies is "<substance>_rat".
    _, issues = study(sid=f"{SID}_rat", conc_pdf=_conc())
    assert _types(issues, "error") == []
    _, issues = study(sid="DTXSID6020430_rat", conc_pdf=_conc())
    assert _types(issues, "error") == ["pdf_other_substance"]


def test_two_of_one_kind_block(study):
    _, issues = study(a_pdf=_dose(), b_pdf=_dose())
    assert "pdf_twice" in _types(issues, "error")


def test_a_group_the_study_does_not_have_blocks(study):
    rows = _sheet().data["rows"] + [
        {"animal": "3", "selection": "Core Animals", "group": "Testane", "dose": 50.0,
         "survived": True, "tissue": "Liver", "fastq": "A3LI_S3_R1_001.fastq.gz"}]
    structure = SimpleNamespace(**{**vars(STRUCTURE), "animals": {
        **STRUCTURE.animals, "3": {"dose": 50.0, "selection": "Core Animals"}}})
    _, issues = study(structure, sheet_pdf=_sheet(rows))
    [found] = [i for i in issues if i["severity"] == "error"]
    assert found["issue_type"] == "pdf_other_groups" and "group(s) 50" in found["message"]


def test_the_sample_sheet_is_held_against_the_workbooks_animals(study):
    rows = _sheet().data["rows"]
    rows[1] = {**rows[1], "dose": 0.0}                       # animal 2: another dose
    rows[2] = {**rows[2], "selection": "Core Animals"}       # animal 9: another selection
    rows.append({"animal": "77", "selection": "Core Animals", "group": "Testane", "dose": 10.0,
                 "survived": True, "tissue": "Liver", "fastq": "A77LI_S7_R1_001.fastq.gz"})
    _, issues = study(sheet_pdf=_sheet(rows))
    found = {i["issue_type"]: i for i in issues if i["severity"] == "error"}
    assert sorted(found) == ["sample_sheet_animal_unknown", "sample_sheet_group_mismatch"]
    assert found["sample_sheet_animal_unknown"]["details"]["animals"] == ["77"]
    moved = found["sample_sheet_group_mismatch"]["details"]["animals"]
    assert moved == ["animal 2 (0 here, 10 in the workbooks)",
                     "animal 9 (Core Animals here, Biosampling Animals in the workbooks)"]


def test_an_inhaled_dose_without_this_studys_species_or_groups_blocks(study):
    _, issues = study(dose_pdf=_dose({"mouse": {0.0: 0.0, 10.0: 24.0}}))
    [found] = [i for i in issues if i["severity"] == "error"]
    assert found["issue_type"] == "inhaled_dose_incomplete" and "not for rat" in found["message"]
    _, issues = study(dose_pdf=_dose({"rat": {0.0: 0.0, 10.0: None}}))
    [found] = [i for i in issues if i["severity"] == "error"]
    assert "exposure group(s) 10" in found["message"]


def test_an_inhaled_dose_headed_with_another_name_is_worth_a_look(study):
    _, issues = study(dose_pdf=_dose(article="Otherane"))
    assert _types(issues, "warning") == ["inhaled_dose_named_otherwise"]
    _, issues = study(dose_pdf=_dose(article="TESTANE "))    # the same name, written otherwise
    assert _types(issues, "warning") == []


def test_a_summary_whose_arithmetic_does_not_hold_blocks(study):
    _, issues = study(conc_pdf=_conc(per_dose=10.0))
    [found] = [i for i in issues if i["severity"] == "error"]
    assert found["issue_type"] == "concentration_arithmetic"
    assert "prints 10 where 1600 ÷ 16 is 100" in found["message"]


def test_a_summary_normalized_by_another_inhaled_dose_blocks(study):
    _, issues = study(conc_pdf=_conc(inhaled=20.0, per_dose=80.0), dose_pdf=_dose())
    [found] = [i for i in issues if i["severity"] == "error"]
    assert found["issue_type"] == "inhaled_dose_disagrees"
    assert "10: 20 here, 16 in the inhaled dose table" in found["message"]


def test_every_finding_has_its_words():
    from workflow.file_issues import ISSUES
    import inspect
    import re
    kinds = set(re.findall(r'add\("\w+", "(\w+)"', inspect.getsource(pdf_data.check)))
    assert len(kinds) >= 13 and kinds <= set(ISSUES)


# --- what was read, kept ------------------------------------------------------

class _Store:
    def __init__(self, d):
        self.d = d

    def session_dir(self, _):
        return self.d

    def read_json(self, _, name):
        try:
            return json.loads((self.d / name).read_text())
        except OSError:
            return None

    def write_json(self, _, name, value):
        (self.d / name).write_text(json.dumps(value))


def test_the_inhaled_dose_and_the_summary_are_kept_and_withdrawn_with_their_files(study):
    fps, _ = study(sheet_pdf=_sheet(), dose_pdf=_dose(), conc_pdf=_conc(), doc_pdf=PdfData(DOCUMENT))
    store = _Store(study.dir)
    kept = pdf_data.apply(SID, fps, store)
    # The sample sheet is read where sample sheets are; a document is not read.
    assert sorted(kept["files"]) == ["conc.pdf", "dose.pdf"]
    assert kept["files"]["dose.pdf"]["content_hash"] == "h1"
    assert pdf_data.inhaled_dose(study.dir, "rat") == {0.0: 0.0, 10.0: 16.0}
    assert pdf_data.inhaled_dose(study.dir, "Mouse") == {0.0: 0.0, 10.0: 24.0}
    assert pdf_data.inhaled_dose(study.dir, "dog") is None
    summary = pdf_data.load(study.dir, TISSUE_CONCENTRATION)
    assert summary["data"]["inhaled_dose"] == {"10": 16.0}
    assert summary["data"]["tables"][0]["dose_groups"] == [0.0, 10.0]

    fps, _ = study(sheet_pdf=_sheet())
    assert pdf_data.apply(SID, fps, store) is None
    assert not (study.dir / pdf_data.DATA_FILE).exists()


def test_a_file_not_read_whole_is_not_kept(study):
    broken = _dose()
    broken.problems = ["its table has no row of values"]
    fps, _ = study(dose_pdf=broken)
    assert pdf_data.apply(SID, fps, _Store(study.dir)) is None


# --- the door, and what the dataset is built from -----------------------------

def test_the_dataset_is_not_built_from_a_pdf_except_the_sample_sheet():
    from workflow.integration_basis import compute_basis

    def report(*fps):
        return {"fingerprints": {f["file_id"]: f for f in fps}, "coverage_matrix": {}}

    table = {"file_id": "t", "filename": "bw.txt", "file_type": "txt", "data_type": "tox_study"}
    conc = {"file_id": "c", "filename": "PA48.pdf", "file_type": "pdf",
            "data_type": TISSUE_CONCENTRATION}
    doc = {"file_id": "d", "filename": "table.pdf", "file_type": "pdf", "data_type": DOCUMENT}
    sheet = {"file_id": "s", "filename": "animals.pdf", "file_type": "pdf",
             "data_type": SAMPLE_SHEET}
    alone = compute_basis(report(table), None)
    assert alone and compute_basis(report(table, conc, doc), None) == alone
    assert compute_basis(report(table, sheet), None) != alone


def test_nobody_states_what_a_pdf_is():
    from pipeline import classifications
    assert classifications.kind_of("pdf") == "pdf"
    assert "cannot be stated" in classifications.problem(None, "tox_study", "pdf")
    for kind in (SAMPLE_SHEET, INHALED_DOSE, TISSUE_CONCENTRATION, DOCUMENT):
        assert kind in classifications.READ_FOR_ITSELF


# --- the inhaled dose, computed from the study's body weights ------------------

BLOCKS = [
    {"kind": "indented", "text": "Dose (mg/kg/day) = C [(mg/m³)/1,000)] × Mv (L/min) × 360 "
                                 "min/day exposure ÷ BW (kg)"},
    {"kind": "indented", "text": "C (mg/m³) = 0.0409 × C (ppm) × molecular weight of test article"},
    {"kind": "indented", "text": "Mv (L/min) is estimated as LnMv = b0 + b1 × Ln(BW) where b0 and "
                                 "b1 are −0.578 and 0.821 for rats and 0.326 and 1.050 for mice, "
                                 "respectively."},
]


def _weights(d, by_group, unit="grams", sex="female"):
    """A body weight sidecar: {group: {selection: [day-0 weights]}}."""
    animals, n = {}, 0
    for group, sets in by_group.items():
        for selection, weights in sets.items():
            for w in weights:
                n += 1
                animals[str(n)] = {"dose": group, "selection": selection, "observations": [
                    {"day": "SD0", "endpoint": "Body Weight", "value": str(w)},
                    {"day": "SD5", "endpoint": "Body Weight", "value": str(w + 9)}]}
    (d / "files").mkdir(parents=True, exist_ok=True)
    (d / "files" / f"body_weight_truth_{sex}.sidecar.json").write_text(json.dumps({
        "platform": "Body Weight", "sex": sex.capitalize(), "animals": animals,
        "units": {"Body Weight": unit} if unit else {}}))


GROUPS = {0.0: {"Core Animals": [190.0, 191.0], "Biosample Animals": [189.0]},
          10.0: {"Core Animals": [188.0, 187.96], "Biosample Animals": [190.77]},
          800.0: {"Core Animals": [186.9, 186.9], "Biosample Animals": [196.23]}}


def _document(d, molecular_weight=147.01, change=None):
    """The document a laboratory would write from these weights."""
    from statistics import mean
    method = reader.inhaled_dose_method(BLOCKS)
    row = {0.0: 0.0}
    for group, sets in GROUPS.items():
        if group:
            row[group] = round(mean(reader.theoretical_inhaled_dose(
                group, round(mean(w), 2) / 1000, molecular_weight, method, "rat")
                for w in sets.values()), 2)
    row.update(change or {})
    return {"blocks": BLOCKS, "by_species": {"rat": row},
            "printed": {"rat": {g: f"{v:.2f}" if g else "0" for g, v in row.items()}}}


def test_the_documents_numbers_are_read_from_its_text():
    assert reader.inhaled_dose_method(BLOCKS) == {
        "ppm_to_mg_m3": 0.0409, "per": 1000.0, "minutes": 360.0,
        "coefficients": {"rat": (-0.578, 0.821), "mouse": (0.326, 1.05)}}
    assert reader.inhaled_dose_method(BLOCKS[:2]) is None      # no coefficients: not read


def test_the_dose_is_computed_from_the_day_0_weights_of_each_set_of_animals(tmp_path):
    _weights(tmp_path, GROUPS)
    doc = _document(tmp_path)
    done = pdf_data.compute_inhaled_dose(tmp_path, "rat", doc)
    assert done["status"] == "computed"
    # The one input no file states, solved from the document's own doses.
    assert done["molecular_weight"] == 147.01
    assert done["sets"] == {"Biosample Animals": 1, "Core Animals": 2}
    stated = doc["by_species"]["rat"]
    assert {g: round(v, 2) for g, v in done["doses"].items()} == stated
    # More figures than the document prints: what the division needs.
    assert done["doses"][800.0] != stated[800.0]


def test_doses_the_weights_cannot_give_are_not_reproduced(tmp_path):
    _weights(tmp_path, GROUPS)
    doc = _document(tmp_path, change={10.0: 17.5})                  # no weight gives both groups
    done = pdf_data.compute_inhaled_dose(tmp_path, "rat", doc)
    assert done["status"] == "not_reproduced" and "no molecular weight" in done["why"]


@pytest.mark.parametrize("setup, why", [
    (lambda d: None, "no body weights yet"),
    (lambda d: _weights(d, GROUPS, unit=None), "unit of the study's body weights"),
    (lambda d: (_weights(d, GROUPS), _weights(d, GROUPS, sex="male")), "both sexes"),
    (lambda d: _weights(d, {g: s for g, s in GROUPS.items() if g != 800.0}), "800 group"),
])
def test_what_cannot_be_computed_says_why(tmp_path, setup, why):
    setup(tmp_path)
    done = pdf_data.compute_inhaled_dose(tmp_path, "rat", _document(tmp_path))
    assert done["status"] == "not_computed" and why in done["why"]


def test_a_document_that_does_not_state_its_calculation_is_not_computed(tmp_path):
    _weights(tmp_path, GROUPS)
    doc = {**_document(tmp_path), "blocks": []}
    assert pdf_data.compute_inhaled_dose(tmp_path, "rat", doc)["status"] == "not_computed"
    assert pdf_data.compute_inhaled_dose(tmp_path, "dog", _document(tmp_path))["status"] == "not_computed"


def test_the_check_says_which_doses_are_used_and_the_tables_take_the_computed(study):
    _weights(study.dir, GROUPS)
    doc = _document(study.dir)
    stated = PdfData(INHALED_DOSE, header={"test_article": "Testane"}, data={
        "caption": "Table 1.", "unit": "mg/kg/day", "group_unit": "ppm",
        "dose_groups": [0.0, 10.0, 800.0], "text": [], **doc})
    structure = SimpleNamespace(study_number="108020004", dose_groups=[0.0, 10.0, 800.0], animals={})
    fps, issues = study(structure, dose_pdf=stated)
    [found] = issues
    assert found["severity"] == "info" and found["details"]["computed"] == "computed"
    assert "computed the same doses from the study-day-0 body weights" in found["message"]
    assert "molecular weight of 147.01, which no file states" in found["message"]
    # What a row of the files shows: a few words, the study's own groups, and
    # the molecular weight the application solved.
    assert found["details"]["read"].startswith("Doses computed from the study-day-0")
    assert found["details"]["groups"] == [0.0, 10.0, 800.0]
    assert found["details"]["molecular_weight"] == 147.01

    pdf_data.apply(SID, fps, _Store(study.dir))
    used = pdf_data.inhaled_dose_for(SID, study.dir)
    assert used["computed"] is True and used["unit"] == "mg/kg/day"
    assert round(used["doses"][800.0], 2) == doc["by_species"]["rat"][800.0]
    assert used["doses"][800.0] != doc["by_species"]["rat"][800.0]
    assert used["printed"][800.0] == doc["printed"]["rat"][800.0]     # the footnote's

    # Doses the weights cannot give: worth a look, and the stated ones are used.
    wrong = PdfData(INHALED_DOSE, header=stated.header, data={
        **stated.data, **_document(study.dir, change={10.0: 17.5})})
    fps, issues = study(structure, dose_pdf=wrong)
    assert _types(issues, "warning") == ["inhaled_dose_not_reproduced"]
    pdf_data.apply(SID, fps, _Store(study.dir))
    used = pdf_data.inhaled_dose_for(SID, study.dir)
    assert used["computed"] is False and used["doses"][10.0] == 17.5
