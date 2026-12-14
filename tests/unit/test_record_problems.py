"""A study's damaged records: read from the version before their last save,
and said so in the study's state (ui_api.record_problems)."""

from common.session_files import write_json_file
from ui_api.record_problems import record_problems


def test_a_damaged_record_is_listed_with_what_it_holds(tmp_path):
    record = tmp_path / "reference_verdicts.json"
    write_json_file(record, {"verdicts": {"a": "validated"}})
    write_json_file(record, {"verdicts": {"a": "validated", "b": "validated"}})
    assert record_problems(tmp_path) == []

    record.write_text('{"verdicts": {"a"', encoding="utf-8")       # a save that did not finish
    (found,) = record_problems(tmp_path)
    assert found["file"] == "reference_verdicts.json"
    assert found["holds"] == "the verdicts on the references"
    assert found["say"].startswith("The verdicts on the references could not be read")
    assert "version from before its last save is in use" in found["say"]
    assert found["previous_saved_at"].endswith("Z")

    write_json_file(record, {"verdicts": {}})                       # saved again: settled
    assert record_problems(tmp_path) == []


def test_a_record_this_module_does_not_know_is_named_by_its_file(tmp_path):
    record = tmp_path / "something_new.json"
    write_json_file(record, {"n": 1})
    write_json_file(record, {"n": 2})
    record.write_text("{", encoding="utf-8")
    (found,) = record_problems(tmp_path)
    assert found["holds"] == "the record something_new.json"


def test_the_words_address_nobody(tmp_path):
    import re

    from ui_api.record_problems import _SAY
    assert not re.search(r"\b(you|your)\b", _SAY, re.IGNORECASE)


def test_every_record_named_here_is_one_the_core_writes():
    from narrative import citation_reading, coherence_check, placed_citations, sources
    from pipeline import (bmd_analyses, classification_guess, classifications, kb_currency,
                          pdf_compare, pdf_data, report_details)
    from rendering import citations_validate, reference_verdicts
    from ui_api.record_problems import HOLDS
    from workflow import people

    written = {placed_citations.FILE, sources.SESSION_FILE, bmd_analyses.FILE,
               citation_reading.FILE, coherence_check.RECORD_FILE,
               coherence_check.ANSWERS_FILE,
               classification_guess.FILE_NAME, classifications.FILE_NAME,
               kb_currency.RECORD_FILE, pdf_compare.RECORD_FILE, pdf_data.DATA_FILE,
               report_details.FILE, citations_validate.RECORD_FILE, reference_verdicts.FILE,
               people.ASSIGNMENTS_FILE}
    assert set(HOLDS) == written
