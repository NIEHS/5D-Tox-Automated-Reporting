"""
bmdx_pipe.report_definition — the report definition workbook: which sections
a report has, stated in a file.

A report's definition (which parts of the Results it has, which appendices,
which optional front-matter pages) is a statement about the report that no
data file records.  A study team may make it in a file that comes with the
study's files, is checked on arrival, and is changed only by being replaced —
the way the study facts workbook is (``bmdx_pipe.study_facts``).  This module
reads and writes that file; it knows the file's form and nothing about what
the sections are (the application that hands the file out supplies them).

The form: an .xlsx with a sheet named ``Report definition``

    Section                          | In the report | Where it prints | Key
    Apical Endpoint Analysis         | yes           | The Results     | apical-analysis
        Clinical Pathology           | yes           | The Results     | clinical-path
    Animal Identifiers               | no            | Appendices      | appendix-b

Every row is answered ``yes`` or ``no`` (the cells carry the two as a
drop-down).  A file is recognized by the sheet, never by its name.

``Key`` is what the application reads; ``Section`` is for the person.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DATA_TYPE = "report_definition"
SHEET = "Report definition"
COLUMNS = ("Section", "In the report", "Where it prints", "Key")
YES, NO = "yes", "no"


def _norm(cell) -> str:
    return str(cell).strip().lower() if cell is not None else ""


def is_report_definition_file(path) -> bool:
    """Whether this is a report definition workbook: an .xlsx with a
    ``Report definition`` sheet.  False for anything that cannot be opened."""
    if not str(path).lower().endswith(".xlsx"):
        return False
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True)
        try:
            return any(_norm(name) == SHEET.lower() for name in wb.sheetnames)
        finally:
            wb.close()
    except Exception:
        return False


def read_report_definition(path) -> tuple[dict[str, bool], list[str]]:
    """What the workbook answers, by key (True: in the report), and why any
    row cannot be followed.

    Problems (each in words a person reads): the sheet has no Key or
    "In the report" column, a row is answered with something other than yes
    or no, a row is not answered, a row has an answer but no key, a key is
    given twice.
    """
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        return {}, [f"the workbook cannot be opened ({exc})"]
    try:
        sheet = next((wb[n] for n in wb.sheetnames if _norm(n) == SHEET.lower()), None)
        if sheet is None:
            return {}, [f"there is no sheet named {SHEET!r}"]
        rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    finally:
        wb.close()

    answer_name = COLUMNS[1].lower()
    header = next((i for i, r in enumerate(rows)
                   if {"key", answer_name} <= {_norm(c) for c in r}), None)
    if header is None:
        return {}, [f"the {SHEET!r} sheet has no row with both a 'Key' and an "
                    f"'{COLUMNS[1]}' column"]
    names = [_norm(c) for c in rows[header]]
    key_at, answer_at = names.index("key"), names.index(answer_name)
    label_at = names.index("section") if "section" in names else None

    answers: dict[str, bool] = {}
    problems: list[str] = []
    for n, row in enumerate(rows[header + 1:], start=header + 2):
        key = str(row[key_at]).strip() if key_at < len(row) and row[key_at] is not None else ""
        answer = _norm(row[answer_at]) if answer_at < len(row) else ""
        label = (str(row[label_at]).strip() if label_at is not None and label_at < len(row)
                 and row[label_at] is not None else "") or key
        if not key and not answer:
            continue
        if not key:
            problems.append(f"row {n} is answered {answer!r} but its Key cell is empty")
            continue
        if key in answers:
            problems.append(f"row {n} names {key!r} a second time")
            continue
        if answer not in (YES, NO):
            problems.append(
                f"{label}: " + (f"{answer!r} is not yes or no" if answer else
                                "is not answered; enter yes or no"))
            continue
        answers[key] = answer == YES
    return answers, problems


def write_report_definition(path, rows: list[dict], notes: list[str] | None = None) -> Path:
    """Write a report definition workbook.

    ``rows``: one dict per section — ``key``, ``label``, ``where`` (the part
    of the report it prints in), ``chosen`` (True/False), ``indent`` (True for
    a part within the section above it).  ``notes``: lines shown above the
    table.
    """
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = SHEET
    for line in notes or []:
        sheet.append([line])
    if notes:
        sheet.append([])
    sheet.append(list(COLUMNS))
    header_row = sheet.max_row
    for cell in sheet[header_row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDDDDD")

    rule = DataValidation(
        type="list", allow_blank=False, showErrorMessage=True,
        formula1=f'"{YES},{NO}"', errorTitle="Not yes or no",
        error="Enter yes (the report has this section) or no.")
    sheet.add_data_validation(rule)
    for row in rows:
        label = ("    " if row.get("indent") else "") + row["label"]
        sheet.append([label, YES if row.get("chosen") else NO, row.get("where") or "",
                      row["key"]])
        at = sheet.max_row
        sheet.cell(row=at, column=2).fill = PatternFill("solid", fgColor="FFF8DC")
        rule.add(f"B{at}")

    for letter, width in (("A", 62), ("B", 16), ("C", 22), ("D", 36)):
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    path = Path(path)
    wb.save(path)
    return path
