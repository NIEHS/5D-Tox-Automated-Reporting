"""A study reads its own files wherever its folder is, and what it cached is
found again when the same files are written again (2026-12-15).

Before: the combined dataset recorded the whole path of the clinical
observation tables as it was when the study was combined, and the caches
were keyed by the time a file was written.  A study copied, or its store
moved, stopped reading those tables; a study combined again from the same
files computed everything again and asked the model again."""

from __future__ import annotations

import os


def test_the_clinical_observation_tables_are_read_from_the_studys_own_folder(tmp_path):
    from pipeline.cache_plumbing import clinical_obs_paths

    here = str(tmp_path / "files" / "clinical_obs_truth_female.csv")
    # recorded by name (a dataset combined now)
    assert clinical_obs_paths({"_meta": {"clinical_obs_files": [
        "clinical_obs_truth_female.csv"]}}, tmp_path) == [here]
    # recorded as the whole path of a store that no longer exists (combined before)
    assert clinical_obs_paths({"_meta": {"clinical_obs_files": [
        "/somewhere/else/sessions/S/files/clinical_obs_truth_female.csv"]}}, tmp_path) == [here]
    assert clinical_obs_paths({}, tmp_path) == []


def test_files_written_again_with_the_same_content_are_the_same_input(tmp_path):
    from pipeline.cache_plumbing import _hash_sidecars, content_digest

    files = tmp_path / "files"
    files.mkdir()
    sidecar = files / "body_weight_truth_female.sidecar.json"
    sidecar.write_text('{"animals": {"1": 190.0}}')
    first = _hash_sidecars(str(tmp_path))
    digest = content_digest(sidecar)
    # written again, later, with the same content
    sidecar.write_text('{"animals": {"1": 190.0}}')
    os.utime(sidecar, (2_000_000_000, 2_000_000_000))
    assert _hash_sidecars(str(tmp_path)) == first and content_digest(sidecar) == digest
    # another value is another input
    sidecar.write_text('{"animals": {"1": 190.1}}')
    assert _hash_sidecars(str(tmp_path)) != first


def test_a_heading_says_what_is_missing_when_the_dose_has_no_name():
    from document_model.document_tree import dose_term_values

    terms = {"inhaled": {"dose": "Exposure Concentration",
                         "internal_dose": "Internal Concentration"}}
    assert dose_term_values({"dose_terms": terms, "study_design": {"route": "inhaled"}}) == {
        "dose_term": "Exposure Concentration", "internal_dose_term": "Internal Concentration"}
    # no one route: a study that states none, or a report whose studies differ
    none = dose_term_values({"dose_terms": terms, "study_design": {"route": None}})["dose_term"]
    assert "until the route of administration is stated" in none
    assert "the same for every study of the report" in none
    # a route the definition has no words for
    other = dose_term_values({"dose_terms": terms, "study_design": {"route": "dermal"}})
    assert other["dose_term"] == ("[Placeholder: the document definition names the dose for "
                                  "no route dermal]")
