"""Which source of an experiment's metadata wins (bmdx_pipe.metadata_authority):
a record over a person's statement over a guess (ADR-0019, 0032, 0048)."""

import pytest

from bmdx_pipe.metadata_authority import canonical_fields, lay_over, level


def test_a_statement_is_laid_over_a_guess_and_over_a_field_of_no_known_source():
    out = lay_over({"organ": "blood", "sex": "male"}, {"organ": "llm"},
                   {"organ": "heart", "sex": "female"}, "stated")
    assert out.description == {"organ": "heart", "sex": "female"}
    assert out.provenance == {"organ": "stated", "sex": "stated"}
    assert sorted(out.changed) == ["organ", "sex"] and not out.refused


def test_a_statement_that_differs_from_a_record_is_refused_and_changes_nothing():
    desc, prov = {"species": "rat", "organ": "liver"}, {"species": "file"}
    out = lay_over(desc, prov, {"species": "mouse", "organ": "kidney"}, "stated")
    assert out.refused and "the data file's header states 'rat'" in out.contradictions[0]
    assert out.description == desc and out.provenance == prov and out.changed == []


def test_a_statement_that_agrees_with_a_record_leaves_the_record_as_the_source():
    out = lay_over({"species": "rat"}, {"species": "workbook"}, {"species": "rat"}, "stated")
    assert not out.refused and out.provenance == {"species": "workbook"} and out.changed == []


def test_a_guess_never_replaces_a_statement_or_a_record():
    out = lay_over({"organ": "heart", "sex": "male"}, {"organ": "stated", "sex": "workbook"},
                   {"organ": "blood", "sex": "female", "strain": "Wistar"}, "llm")
    assert out.description == {"organ": "heart", "sex": "male", "strain": "Wistar"}
    assert sorted(out.kept) == ["organ", "sex"] and out.changed == ["strain"]


def test_a_record_replaces_a_statement_and_becomes_the_source():
    out = lay_over({"sex": "male"}, {"sex": "stated"}, {"sex": "female"}, "file")
    assert out.description == {"sex": "female"} and out.provenance == {"sex": "file"}


def test_a_record_that_confirms_a_statement_becomes_its_source():
    out = lay_over({"sex": "male"}, {"sex": "stated"}, {"sex": "male"}, "derived")
    assert out.provenance == {"sex": "derived"} and out.changed == ["sex"]


def test_two_records_that_disagree_contradict_each_other():
    out = lay_over({"species": "rat"}, {"species": "workbook"}, {"species": "mouse"}, "file")
    assert out.refused and "the study workbooks state 'rat'" in out.contradictions[0]


def test_only_a_statement_clears_a_value_and_never_a_recorded_one():
    desc, prov = {"organ": "liver", "sex": "male"}, {"organ": "stated", "sex": "file"}
    assert lay_over(desc, prov, {"organ": None}, "llm").description == desc      # a guess states nothing
    assert lay_over(desc, prov, {"organ": None}, "file").description == desc     # nor does a record
    cleared = lay_over(desc, prov, {"organ": ""}, "stated")
    assert cleared.description == {"sex": "male"} and cleared.provenance == {"sex": "file"}
    refused = lay_over(desc, prov, {"sex": None}, "stated")
    assert refused.refused and "cannot be cleared" in refused.contradictions[0]


def test_a_source_this_module_does_not_know_is_an_error_and_has_no_authority():
    with pytest.raises(ValueError):
        lay_over({}, {}, {"sex": "male"}, "hearsay")
    assert level("hearsay") == "unknown" and level(None) == "unknown"
    assert [level(s) for s in ("workbook", "file", "stated", "llm")] == \
        ["recorded", "recorded", "stated", "inferred"]


def test_values_take_the_vocabularys_spelling():
    fields, errors = canonical_fields({"species": "Rat", "strain": "sprague-dawley", "cellLine": "HepaRG"})
    assert errors == [] and fields == {"species": "rat", "strain": "Sprague-Dawley", "cellLine": "HepaRG"}


def test_a_new_value_outside_its_vocabulary_and_an_unknown_field_are_errors():
    _, errors = canonical_fields({"organ": "livr", "colour": "blue", "strain": "C57BL/6"},
                                 {"species": "rat"})
    assert errors == ["organ='livr' is not in the vocabulary",
                      "colour is not a field of an experiment's description",
                      "strain='C57BL/6' is not in the vocabulary for rat"]


def test_a_value_the_description_already_carries_passes_unchecked():
    # An organ-weight experiment's organ is a list the vocabulary has no term for.
    fields, errors = canonical_fields({"organ": "liver, kidney"}, {"organ": "liver, kidney"})
    assert errors == [] and fields == {"organ": "liver, kidney"}
