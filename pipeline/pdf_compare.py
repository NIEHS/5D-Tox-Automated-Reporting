"""
pipeline.pdf_compare — what the application computed, held against what a
package's PDF states of the same thing.

A package deposits summaries the laboratory computed from the study's data.
Where the application computes the same summary from the same data, the two
are compared cell by cell, and every difference is named: nothing is rounded
away and nothing is called close enough.

Built so far: the PA48 summary of blood and tissue concentrations
(bmdx_pipe.pdf_data, kept in pdf_data.json by the file check) against the
study-day concentration table (tables.blood_tissue_concentration_table).

    compare_concentration(table_data, summary) -> {"cells", "same",
                                                   "printed_otherwise", "differences"}
    record_concentration_comparison(session_dir, table_data)
        Process's: the comparison kept as pdf_comparison.json, with the file it
        was made against; withdrawn when the study has no such summary.
    load(session_dir) -> the kept comparisons, or None

A cell is one group's value in one row: the measured concentration, or it
normalized by the inhaled dose or by the exposure concentration, of one matrix
on one study day.  Of each cell the printed mean ± standard error, the
significance mark, and the number of animals are compared.

  same               — the two print the same characters;
  printed_otherwise  — the same numbers printed with other figures ("0.800"
                       and "0.80"): not a difference of value, and listed;
  differences        — everything else, each with its kind:
                         "value"    another mean or standard error,
                         "mark"     another significance mark,
                         "n"        another number of animals,
                         "state"    one has a value where the other has none
                                    (below detection, not applicable),
                         "missing"  a row or a group one of the two lacks.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

RECORD_FILE = "pdf_comparison.json"

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_NOT_APPLICABLE = ("−", "-", "–", "NA", "")


def _basis_of(label: str) -> str:
    """Which of a matrix's rows a computed row is, from its label."""
    low = label.lower()
    if not low.startswith("normalized"):
        return "measured"
    # "[(ng/mL)/(mg/kg/day)]" against "[(ng/mL)/ppm]": what it is divided by.
    return "per_dose" if "kg" in low.split(")/", 1)[-1] else "per_concentration"


def _matrix_of(label: str) -> str:
    m = re.match(r"(?:Normalized )?(.+?) concentration\b", label, re.IGNORECASE)
    return (m.group(1) if m else label).strip().lower()


def _dose_key(group: float) -> str:
    from tables.table_builder_common import js_dose_key
    return js_dose_key(group)


def _split(cell: str) -> tuple[str, str]:
    """A computed cell's text and its significance mark."""
    text = str(cell or "").replace(" ", " ").replace(",", "").strip()
    mark = re.search(r"\*+$", text)
    return (text[:mark.start()].strip(), mark.group(0)) if mark else (text, "")


def _computed(rows: list[dict]) -> dict[tuple[int, str, str], dict]:
    """{(study day, matrix, basis): row} of a computed table's rows."""
    out, day = {}, None
    for row in rows:
        label = str(row.get("label") or "")
        if row.get("is_heading"):
            m = re.match(r"Study Day (\d+)", label)
            day = int(m.group(1)) if m else day
            continue
        if row.get("is_n_row") or day is None:
            continue
        out[(day, _matrix_of(label), _basis_of(label))] = row
    return out


def compare_concentration(table_data: dict[str, list[dict]], summary: dict) -> dict:
    """The computed study-day concentration table ({sex: rows}) against the
    PA48 summary read from the PDF (its ``data``).  Module docstring."""
    cells = same = 0
    printed_otherwise: list[dict] = []
    differences: list[dict] = []
    seen: set[tuple] = set()

    def where(table, row, group=None) -> dict:
        at = {"sex": table["sex"], "study_day": table["study_day"],
              "matrix": row["matrix"], "basis": row["basis"]}
        if group is not None:
            at["group"] = group
        return at

    for table in summary.get("tables") or []:
        computed = _computed(table_data.get(table["sex"]) or [])
        for row in table["rows"]:
            key = (table["study_day"], row["matrix"].lower(), row["basis"])
            seen.add((table["sex"],) + key)
            mine = computed.get(key)
            if mine is None:
                differences.append({**where(table, row), "kind": "missing",
                                    "say": "the application computed no such row"})
                continue
            for group, theirs in zip(table["dose_groups"], row["cells"]):
                cells += 1
                at = where(table, row, group)
                dk = _dose_key(group)
                if dk not in (mine.get("values") or {}):
                    differences.append({**at, "kind": "missing",
                                        "say": "the application has no such group"})
                    continue
                text, mark = _split(mine["values"][dk])
                code = theirs.get("code")
                if code:
                    # "NA" is the summary's "not applicable"; ours is a dash.
                    ours_none = text == "BD" if code == "BD" else text in _NOT_APPLICABLE
                    if ours_none:
                        same += 1
                    else:
                        differences.append({**at, "kind": "state", "computed": text or "(empty)",
                                            "stated": code})
                    continue
                stated = theirs["text"].replace(",", "")
                found = []
                if not _NUMBER.search(text):
                    found.append({"kind": "state", "computed": text or "(empty)", "stated": stated})
                elif text != stated:
                    if [float(x) for x in _NUMBER.findall(text)] == [
                            float(x) for x in _NUMBER.findall(stated)]:
                        printed_otherwise.append({**at, "computed": text, "stated": stated})
                    else:
                        found.append({"kind": "value", "computed": text, "stated": stated})
                if _NUMBER.search(text) and mark != (theirs.get("sig") or ""):
                    found.append({"kind": "mark", "computed": mark or "(none)",
                                  "stated": theirs.get("sig") or "(none)"})
                n = (mine.get("n") or {}).get(dk)
                if n is not None and theirs.get("n") is not None and n != theirs["n"]:
                    found.append({"kind": "n", "computed": n, "stated": theirs["n"]})
                if found:
                    differences += [{**at, **one} for one in found]
                elif text == stated:
                    same += 1

    # A row the application computed that the summary does not have.
    for sex, rows in (table_data or {}).items():
        days = {t["study_day"] for t in summary.get("tables") or [] if t["sex"] == sex}
        for (day, matrix, basis) in _computed(rows):
            if (sex, day, matrix, basis) not in seen:
                differences.append({
                    "sex": sex, "study_day": day, "matrix": matrix.capitalize(), "basis": basis,
                    "kind": "missing",
                    "say": ("the summary has no such row" if day in days
                            else "the summary has no such study day")})
    return {"cells": cells, "same": same, "printed_otherwise": printed_otherwise,
            "differences": differences}


def record_concentration_comparison(session_dir, table_data: dict | None) -> dict | None:
    """Compare the study-day concentration table Process built with the PA48
    summary among the study's files, and keep the result in
    ``pdf_comparison.json``.  No summary, or no table: the record is
    withdrawn.  Returns the comparison, or None."""
    from pipeline import pdf_data

    session_dir = Path(session_dir)
    target = session_dir / RECORD_FILE
    summary = pdf_data.load(session_dir, pdf_data.TISSUE_CONCENTRATION)
    if not summary or not table_data:
        target.unlink(missing_ok=True)
        return None
    try:
        kept = json.loads((session_dir / pdf_data.DATA_FILE).read_text(encoding="utf-8"))["files"]
        name = next(n for n, f in kept.items() if f.get("kind") == pdf_data.TISSUE_CONCENTRATION)
    except (OSError, ValueError, KeyError, StopIteration):
        name = None
    result = compare_concentration(table_data, summary["data"])
    record = {"tissue_concentration": {
        "against": name, "content_hash": summary.get("content_hash"), **result}}
    target.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    if result["differences"]:
        logger.warning("%s: %d of %d cells of the concentration table differ from %s",
                       session_dir.name, len(result["differences"]), result["cells"], name)
    else:
        logger.info("%s: the concentration table agrees with %s in all %d cells",
                    session_dir.name, name, result["cells"])
    return result


def load(session_dir) -> dict | None:
    """The comparisons Process kept for the study, or None."""
    try:
        return json.loads((Path(session_dir) / RECORD_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
