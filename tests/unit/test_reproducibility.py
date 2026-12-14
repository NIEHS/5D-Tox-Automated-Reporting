"""The reproducibility run: every table and figure of a report read off the
page and two readings compared (rendering.printed_items); what a fresh store
is given of a study (tooling.reproducibility)."""

from __future__ import annotations

import base64
import json

PNG = base64.b64encode(b"\x89PNG one").decode()
OTHER = base64.b64encode(b"\x89PNG two").decode()


def _page(cell="190.0 ± 3.8", image=PNG, note="*Statistically significant at p ≤ 0.05.",
          extra=""):
    return (
        "<h2>Results</h2><p>Body weight was unchanged.</p>"
        '<table class="niehstable"><caption>Table 2. Summary of Body Weights of Female Rats'
        "</caption><thead><tr><th>Study Day<sup>a</sup></th><th>0 ppm</th><th>1 ppm</th></tr></thead>"
        f"<tbody><tr><td>n</td><td>10</td><td>5</td></tr><tr><td>0</td><td>{cell}</td>"
        "<td>186.5 ± 4.0</td></tr></tbody></table>"
        f'<div class="tablenotes"><ol><li>{note}</li></ol></div>'
        f'<figure class="report-figure"><img src="data:image/png;base64,{image}">'
        "<figcaption><p>Figure 1. Principal components of the liver samples.</p></figcaption></figure>"
        f"{extra}")


def test_every_table_and_figure_is_read_off_the_page():
    from rendering.printed_items import items

    table, figure = items(_page())
    assert table["kind"] == "table"
    assert table["caption"] == "Table 2. Summary of Body Weights of Female Rats"
    assert table["rows"] == [["Study Daya", "0 ppm", "1 ppm"], ["n", "10", "5"],
                             ["0", "190.0 ± 3.8", "186.5 ± 4.0"]]
    assert table["notes"] == ["*Statistically significant at p ≤ 0.05."]
    assert figure["kind"] == "figure" and len(figure["images"]) == 1
    assert figure["caption"].startswith("Figure 1. Principal components")


def test_two_readings_of_one_page_are_the_same():
    from rendering.printed_items import compare, items

    out = compare(items(_page()), items(_page()))
    assert out["same"] is True
    assert out["counts"] == {"table": {"same": 1}, "figure": {"same": 1}}
    assert out["items"][0]["cells"] == 9


def test_a_cell_that_differs_is_named_with_both_values():
    from rendering.printed_items import compare, items

    out = compare(items(_page()), items(_page(cell="190.1 ± 3.8")))
    assert out["same"] is False
    table = out["items"][0]
    assert table["state"] == "differs" and table["cells_differing"] == 1
    assert table["differences"] == [{"row": 3, "column": 2, "row_name": "0",
                                     "first": "190.0 ± 3.8", "second": "190.1 ± 3.8"}]
    assert out["items"][1]["state"] == "same"


def test_a_footnote_or_an_image_that_differs_is_a_difference():
    from rendering.printed_items import compare, items

    out = compare(items(_page()), items(_page(note="**p ≤ 0.01.", image=OTHER)))
    table, figure = out["items"]
    assert table["state"] == "differs" and table["notes_differ"] and table["cells_differing"] == 0
    assert figure["state"] == "differs" and figure["image_differs"]


def test_an_item_only_one_report_prints_is_said_and_a_number_is_not_its_name():
    from rendering.printed_items import compare, items

    more = ('<table><caption>Table 1. Sample Counts</caption><tr><td>1</td></tr></table>'
            + _page().replace("Table 2.", "Table 3."))
    out = compare(items(_page()), items(more))
    # the body weight table is matched whatever its number, and its new
    # number is a difference of what is printed, of the caption alone
    assert [r["state"] for r in out["items"]] == ["differs", "same", "only_second"]
    assert out["items"][0]["caption_differs"] and out["items"][0]["cells_differing"] == 0
    assert out["same"] is False


def test_a_report_with_nothing_printed_is_not_said_to_be_the_same():
    from rendering.printed_items import compare

    assert compare([], [])["same"] is False


def _study(folder, *, processed=True):
    files = folder / "files"
    files.mkdir(parents=True)
    (files / "weights.xlsx").write_bytes(b"workbook")
    (files / "genes.bm2").write_bytes(b"project")
    (files / "weights_truth_female.txt").write_text("converted")
    (files / "weights_truth_female.sidecar.json").write_text(json.dumps({"source": "weights.xlsx"}))
    (files / "obs_truth_female.csv").write_text("converted")
    (folder / "_fingerprints.json").write_text(json.dumps(
        {"obs_truth_female.csv": {"derived_from": "obs.xlsx"}, "weights.xlsx": {}}))
    (folder / "study_design.json").write_text("{}")
    (folder / "method_profile.json").write_text("{}")
    (folder / "_cache_methods_abc.json").write_text("{}")
    (folder / "_cache_ntp_abc.json").write_text("{}")
    (folder / "bm2_body-weight.json").write_text("{}")
    if processed:
        (folder / "integrated.json").write_text("{}")


def test_the_files_brought_in_are_not_the_tables_converted_from_them(tmp_path):
    from tooling.reproducibility import brought_in

    _study(tmp_path / "S")
    assert [p.name for p in brought_in(tmp_path / "S")] == ["genes.bm2", "weights.xlsx"]


def test_a_fresh_store_is_given_only_what_was_brought_or_stated(tmp_path):
    from tooling.reproducibility import make_fresh

    kept, fresh = tmp_path / "kept", tmp_path / "fresh"
    (kept / "R").mkdir(parents=True)
    (kept / "R" / "studies.json").write_text(json.dumps({"rat": "R_rat", "mouse": "R_mouse"}))
    (kept / "R" / "background.json").write_text("{}")
    _study(kept / "R_rat")
    _study(kept / "R_mouse", processed=False)

    carried = make_fresh(kept, fresh, "R")
    rat = carried["R_rat"]
    assert rat["rerun"] is True
    assert [f["name"] for f in rat["files"]] == ["genes.bm2", "weights.xlsx"]
    assert len(rat["files"][0]["sha256"]) == 64
    assert rat["stated"] == ["study_design.json", "method_profile.json"]
    assert rat["model_text"] == ["_cache_methods_abc.json"]
    made = sorted(p.name for p in (fresh / "R_rat").iterdir())
    # nothing computed is carried: no dataset, no table, no statistics
    assert made == ["_cache_methods_abc.json", "files", "method_profile.json", "study_design.json"]
    assert sorted(p.name for p in (fresh / "R_rat" / "files").iterdir()) == ["genes.bm2", "weights.xlsx"]
    # a study never processed is carried as it is; the report's folder whole
    assert carried["R_mouse"]["rerun"] is False
    assert (fresh / "R_mouse" / "bm2_body-weight.json").is_file()
    assert (fresh / "R" / "background.json").is_file()


def test_the_report_says_what_differs_and_what_it_does_not_show():
    from rendering.printed_items import compare, items
    from tooling.reproducibility import to_markdown

    compared = compare(items(_page()), items(_page(cell="190.1 ± 3.8")))
    result = {
        "report": "R", "made_at": "2026-12-14T12:00:00+00:00",
        "environment": {"commit": "abc", "commit_date": "2026-12-14", "python": "3.12",
                        "java": "openjdk 21", "libraries": {"numpy": "2.0"},
                        "uncommitted_changes": False},
        "carried": {"R_rat": {"rerun": True, "stated": ["study_design.json"], "model_text": [],
                              "files": [{"name": "weights.xlsx", "sha256": "f" * 64, "bytes": 8}]}},
        "took": {"R_rat": {"process": 61.0}}, "compared": compared,
        "studies": {"R_rat": {
            "dataset": {"experiments": 3, "differing": 1, "first": [
                {"at": "/_meta/x", "kept": "absent", "made_again": "present"}]},
            "kept": {"processed": True},
            "fresh": {"processed": True,
                      "method": {"name": "ntp-5day-2025.1", "hash": "3e23"},
                      "statistics_check": {"say": "Every cell agrees."}}}},
    }
    text = to_markdown(result)
    assert "**Not everything came out the same.**" in text
    assert "0 of 1 table the same" in text and "1 of 1 figure the same" in text
    assert "| 0 | 2 | 190.0 ± 3.8 | 190.1 ± 3.8 |" in text
    assert "the combined dataset (3 experiments) differs in 1 value(s), listed below" in text
    assert "| `/_meta/x` | absent | present |" in text
    assert "It does not show that a number is right." in text
    assert " you " not in text.lower()


def test_two_datasets_are_compared_value_by_value_without_when_and_where(tmp_path):
    from tooling.reproducibility import dataset_differences

    def dataset(folder, when, place, value, extra=None):
        folder.mkdir()
        (folder / "integrated.json").write_text(json.dumps({
            "_meta": {"integrated_at": when, "files": [f"{place}/files/obs.csv"], **(extra or {})},
            "doseResponseExperiments": [{"name": "Liver", "values": [1.0, value]}]}))

    dataset(tmp_path / "a", "2026-12-03", "/old/store/S", 2.0)
    dataset(tmp_path / "b", "2026-12-14", "/tmp/fresh/S", 2.0)
    assert dataset_differences(tmp_path / "a", tmp_path / "b") == {
        "experiments": 1, "differing": 0, "first": []}

    dataset(tmp_path / "c", "2026-12-14", "/tmp/fresh/S", 2.5, {"compared": True})
    out = dataset_differences(tmp_path / "a", tmp_path / "c")
    assert out["differing"] == 2
    assert {"at": "/doseResponseExperiments[0]/values[1]", "kept": "2.0",
            "made_again": "2.5"} in out["first"]
    assert {"at": "/_meta/compared", "kept": "absent", "made_again": "present"} in out["first"]
    assert dataset_differences(tmp_path / "a", tmp_path / "nothing") is None
