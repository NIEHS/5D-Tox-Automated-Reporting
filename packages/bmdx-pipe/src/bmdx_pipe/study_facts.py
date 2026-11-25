"""
bmdx_pipe.study_facts — the study facts workbook: what no data file records,
stated in a file.

Some of a study's facts are in none of its data files: the route of
administration, the vehicle, how many days the animals were dosed.  They are
data all the same, so they arrive the way data does — in a file that belongs
to the study's files, is checked on arrival, and is changed only by being
replaced.  This module reads and writes that file; it knows the file's form
and nothing about what the facts mean (the application that hands the file
out supplies the facts, their labels and their allowed values).

The form: an .xlsx with a sheet named ``Study facts``

    Fact                     | Value          | What to enter           | Key
    Species                  | rat            | One of the allowed ...  | species
    Number of dosing days    | 5              | A whole number of days  | dosingDays

and a sheet ``Allowed values`` with one column per fact that has a list.  The
``Value`` cells carry the list as a drop-down, so a value outside it is hard
to type in the first place.  A file is recognized by the sheet, never by its
name: a study team may call it anything.

``Key`` is what the application reads; ``Fact`` is for the person.  A row
whose Value is empty states nothing.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DATA_TYPE = "study_facts"
SHEET = "Study facts"
ALLOWED_SHEET = "Allowed values"
COLUMNS = ("Fact", "Value", "What to enter", "Key")


def _norm(cell) -> str:
    return str(cell).strip().lower() if cell is not None else ""


def is_study_facts_file(path) -> bool:
    """Whether this is a study facts workbook: an .xlsx with a ``Study facts``
    sheet.  False for anything that cannot be opened as a workbook."""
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


def read_study_facts(path) -> tuple[dict[str, object], list[str]]:
    """The facts the workbook states, by key, and why any row cannot be
    followed.  A whole number typed as 5.0 is 5; text is stripped; an empty
    Value states nothing.

    Problems (each in words a person reads): the sheet has no Key or Value
    column, a row has a value but no key, a key is given twice.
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

    header = next((i for i, r in enumerate(rows)
                   if {"key", "value"} <= {_norm(c) for c in r}), None)
    if header is None:
        return {}, [f"the {SHEET!r} sheet has no row with both a 'Key' and a 'Value' column"]
    names = [_norm(c) for c in rows[header]]
    key_at, value_at = names.index("key"), names.index("value")

    facts: dict[str, object] = {}
    problems: list[str] = []
    for n, row in enumerate(rows[header + 1:], start=header + 2):
        key = str(row[key_at]).strip() if key_at < len(row) and row[key_at] is not None else ""
        value = row[value_at] if value_at < len(row) else None
        if isinstance(value, str):
            value = value.strip() or None
        elif isinstance(value, float) and value.is_integer():
            value = int(value)
        if value is None:
            continue
        if not key:
            problems.append(f"row {n} has the value {value!r} but its Key cell is empty")
            continue
        if key in facts:
            problems.append(f"row {n} states {key!r} a second time")
            continue
        facts[key] = value
    return facts, problems


def write_study_facts(path, rows: list[dict], notes: list[str] | None = None) -> Path:
    """Write a study facts workbook.

    ``rows``: one dict per fact — ``key``, ``label``, ``value`` (None: left
    empty), ``help`` (what to enter), ``allowed`` (the list of allowed values,
    or None for a fact with no list).  ``notes``: lines shown above the table.
    """
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = SHEET
    allowed_sheet = wb.create_sheet(ALLOWED_SHEET)

    for line in notes or []:
        sheet.append([line])
        sheet.cell(row=sheet.max_row, column=1).alignment = Alignment(wrap_text=False)
    if notes:
        sheet.append([])
    sheet.append(list(COLUMNS))
    header_row = sheet.max_row
    for cell in sheet[header_row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDDDDD")

    column = 0
    for row in rows:
        sheet.append([row["label"], row.get("value"), row.get("help") or "", row["key"]])
        at = sheet.max_row
        sheet.cell(row=at, column=2).fill = PatternFill("solid", fgColor="FFF8DC")
        allowed = row.get("allowed")
        if allowed:
            column += 1
            letter = get_column_letter(column)
            allowed_sheet.cell(row=1, column=column, value=row["label"]).font = Font(bold=True)
            for i, value in enumerate(allowed, start=2):
                allowed_sheet.cell(row=i, column=column, value=value)
            allowed_sheet.column_dimensions[letter].width = max(
                18, max(len(str(v)) for v in [row["label"], *allowed]) + 2)
            rule = DataValidation(
                type="list", allow_blank=True, showErrorMessage=True,
                formula1=f"='{ALLOWED_SHEET}'!${letter}$2:${letter}${len(allowed) + 1}",
                errorTitle="Not an allowed value",
                error=f"Choose one of the values listed for {row['label']} "
                      f"(sheet '{ALLOWED_SHEET}').")
            sheet.add_data_validation(rule)
            rule.add(f"B{at}")

    for letter, width in (("A", 34), ("B", 26), ("C", 70), ("D", 22)):
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = sheet.cell(row=header_row + 1, column=1)
    path = Path(path)
    wb.save(path)
    return path
