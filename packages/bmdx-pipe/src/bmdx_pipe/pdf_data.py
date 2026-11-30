"""
pdf_data — the study data a package deposits only as a PDF, read from the PDF.

The 2026 packages (NIEHS-12, NIEHS-13) deposit three kinds of data as PDFs,
with no workbook or text file beside them:

  * the animal and FASTQ metadata — which animal, group and tissue each
    genomic sample came from.  It is the study's sample sheet (sample_sheet),
    in another form;
  * the theoretical inhaled dose — mg/kg/day per exposure group and species,
    which the dose-normalized internal concentrations are divided by;
  * the PA48 blood and tissue concentration summary — group mean ± SEM [N]
    per matrix and study day, with its normalized rows.

A PDF is recognised by what it says, whatever it is called, and read from its
text layer (pypdf, layout mode: one table row per line).  Reading is strict:
a table row that cannot be read whole is a ``problem``, never a row silently
dropped, and a file with problems yields no data (PdfData.ok).  Every other
PDF of a package is a report component made from the data (a table, a figure,
a methods text); it is a DOCUMENT here and nothing is read from it.

    read(path)         -> PdfData        what the file is and what it holds
    arithmetic(data)   -> [str]          a concentration summary's normalized
                                         rows against its own measured rows
    sample_map(path)   -> {key: {...}}   the sample sheet's map (sample_sheet)
"""

from __future__ import annotations

import functools
import logging
import os
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

SAMPLE_SHEET = "sample_sheet"
INHALED_DOSE = "inhaled_dose"
TISSUE_CONCENTRATION = "tissue_concentration"
DOCUMENT = "document"

#: The kinds read from a PDF (a DOCUMENT is recognised, not read).
READ_KINDS = (SAMPLE_SHEET, INHALED_DOSE, TISSUE_CONCENTRATION)

#: A normalized value is printed from unrounded numbers; recomputed from the
#: printed (three significant figure) ones it may differ by this much.
_ARITHMETIC_TOLERANCE = 0.015


@dataclass
class PdfData:
    kind: str
    # What the file says of itself: study_number, dtxsid, species ("rat",
    # "mouse"), strain, test_article, cas — each only where it is printed.
    header: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)
    # Why the file could not be read whole.  Non-empty: ``data`` is not used.
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.kind in READ_KINDS and not self.problems


# ---------------------------------------------------------------------------
# text
# ---------------------------------------------------------------------------

def page_lines(path: str, first: int | None = None) -> list[list[str]]:
    """Each page's non-empty lines, runs of blanks collapsed to one (of the
    ``first`` pages only, when given)."""
    from pypdf import PdfReader

    # pypdf reports repairable flaws of a file's cross-reference table at
    # WARNING; they are not findings about the study.
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(path)
    pages = []
    for page in reader.pages[:first]:
        text = page.extract_text(extraction_mode="layout") or ""
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
        pages.append([ln for ln in lines if ln])
    return pages


def _num(text: str) -> float:
    return float(text.replace(",", ""))


_HEADER_FIELDS = {
    "study_number": r"Study Number:\s*(\d+)",
    "dtxsid": r"DTXSID:\s*(DTXSID\d+)",
    "cas": r"CAS Number:\s*([\d-]+)",
    "strain": r"Species/Strain:\s*(.+?)$",
    "test_article": r"Test Compound:\s*(.+?)(?=\s+(?:Date:|CAS Number:|DTXSID:|Time:|\d+/\d+/\d{4})|$)",
}


def _header(lines: list[str]) -> dict:
    out: dict = {}
    for ln in lines:
        for key, pattern in _HEADER_FIELDS.items():
            if key not in out:
                m = re.search(pattern, ln)
                if m:
                    out[key] = m.group(1).strip()
    strain = out.get("strain", "").lower()
    for species in ("rat", "mouse"):
        if re.match(rf"{species}\b", strain):
            out["species"] = species
    return out


# ---------------------------------------------------------------------------
# what a PDF is
# ---------------------------------------------------------------------------

def _kind(pages: list[list[str]]) -> str:
    first = " ".join(pages[0]) if pages else ""
    if re.search(r"FASTQ (Data )?File Name", first):
        return SAMPLE_SHEET
    if "Blood and Tissue Concentration" in first:
        return TISSUE_CONCENTRATION
    if "Theoretical Inhaled" in first and "mg/kg/day" in first:
        return INHALED_DOSE
    return DOCUMENT


@functools.lru_cache(maxsize=64)
def _read(path: str, _mtime: float, _size: int) -> PdfData:
    # What a PDF is shows on its first page; only one that is read is read whole.
    try:
        pages = page_lines(path, first=1)
        kind = _kind(pages)
        if kind == DOCUMENT:
            return PdfData(DOCUMENT, header=_header(pages[0] if pages else []))
        pages = page_lines(path)
    except Exception as exc:  # noqa: BLE001 — any unreadable PDF is one finding
        return PdfData(DOCUMENT, problems=[f"it cannot be opened as a PDF ({exc})"])
    reader = {SAMPLE_SHEET: _read_sample_sheet, INHALED_DOSE: _read_inhaled_dose,
              TISSUE_CONCENTRATION: _read_tissue_concentration}[kind]
    got = reader(pages)
    if kind == INHALED_DOSE and not got.problems:
        try:
            text, problems = _inhaled_dose_text(path)
        except Exception as exc:  # noqa: BLE001 — the table stands without its text
            text, problems = {}, [f"its text could not be read ({exc})"]
        got.data.update(text)
        got.problems += problems
    return got


def read(path: str) -> PdfData:
    """What a PDF is and what it holds.  Read once per version of the file."""
    st = os.stat(path)
    return _read(str(path), st.st_mtime, st.st_size)


# ---------------------------------------------------------------------------
# the animal and FASTQ metadata: the sample sheet
# ---------------------------------------------------------------------------

_SAMPLE_ROW = re.compile(
    r"^(?P<animal>\d+[A-Za-z]*) (?P<selection>\S+(?: \S+)*? Animals) (?P<group>.+?) "
    r"(?P<dose>\d+(?:\.\d+)?) (?P<survived>Yes|No)"
    r"(?: (?P<tissue>[A-Za-z][A-Za-z ]*?) (?P<fastq>NA|\S+\.f(?:ast)?q(?:\.gz)?))?$")
# An animal's number may carry a letter ("506R", a replacement animal).  Any
# line that names a set of animals is a row: one not read is a problem, never
# a row left out.
_LOOKS_LIKE_A_ROW = re.compile(r"^\S+ (?:\S+ )*?Animals\b")


def _read_sample_sheet(pages: list[list[str]]) -> PdfData:
    lines = [ln for p in pages for ln in p]
    out = PdfData(SAMPLE_SHEET, header=_header(lines))
    rows, sexes = [], set()
    for ln in lines:
        if ln in ("Female", "Male"):
            sexes.add(ln)
            continue
        m = _SAMPLE_ROW.match(ln)
        if m:
            row = m.groupdict()
            row["dose"] = _num(row["dose"])
            row["survived"] = row["survived"] == "Yes"
            # An animal no tissue was sequenced of is listed with "None"; a
            # tissue that gave no data, with "NA" for its file.
            if row["tissue"] == "None":
                row["tissue"] = None
            if row["fastq"] == "NA":
                row["fastq"] = None
            rows.append(row)
        elif _LOOKS_LIKE_A_ROW.match(ln):
            out.problems.append(f"a row could not be read: {ln!r}")
    if not rows:
        out.problems.append("it has no row of an animal")
    # One animal is in one group, whatever the tissue.
    seen: dict[str, tuple] = {}
    for row in rows:
        was = seen.setdefault(row["animal"], (row["selection"], row["group"], row["dose"]))
        if was != (row["selection"], row["group"], row["dose"]):
            out.problems.append(f"animal {row['animal']} is in two groups")
    files = [r["fastq"] for r in rows if r["fastq"]]
    twice = sorted({f for f in files if files.count(f) > 1})
    if twice:
        out.problems.append(f"{len(twice)} FASTQ file(s) are listed twice: {', '.join(twice[:3])}")
    # The column is headed "Dose (ppm)", the unit on the header's second line.
    unit = re.search(r"\bDose\b[^()]{0,120}\(([^()]+)\)", " ".join(lines))
    out.data = {
        "rows": rows,
        "sexes": sorted(sexes),
        "dose_unit": unit.group(1) if unit else None,
        "dose_groups": sorted({r["dose"] for r in rows}),
    }
    return out


def sample_map(path: str) -> dict[str, dict]:
    """{sample key: {"sample", "animal_id", "tissue"}} — sample_sheet's map —
    from a PDF that is a sample sheet read whole; else {}."""
    from .sample_sheet import sample_key

    got = read(path)
    if got.kind != SAMPLE_SHEET or not got.ok:
        return {}
    return {
        sample_key(r["fastq"]): {"sample": r["fastq"], "animal_id": r["animal"],
                                 "tissue": r["tissue"]}
        for r in got.data["rows"] if r["fastq"]
    }


# ---------------------------------------------------------------------------
# the theoretical inhaled dose
# ---------------------------------------------------------------------------

_DOSE_HEAD = re.compile(r"^(?:\d+(?:\.\d+)? (?P<unit>[^\d\s]\S*) ?)+$")
_VALUE = r"(?:NA|\d[\d,]*(?:\.\d+)?)"
_DOSE_ROW = re.compile(rf"^(?P<name>[A-Za-z][A-Za-z ]*?) (?P<values>{_VALUE}(?: {_VALUE})*)$")


def _read_inhaled_dose(pages: list[list[str]]) -> PdfData:
    lines = [ln for p in pages for ln in p]
    out = PdfData(INHALED_DOSE, header={"test_article": lines[0]} if lines else {})
    caption, groups, unit, by_species, printed = [], [], None, {}, {}
    at = next((i for i, ln in enumerate(lines) if re.match(r"^Table \d+\.", ln)), None)
    if at is None:
        out.problems.append("it has no table")
        return out
    i = at
    while i < len(lines) and not _DOSE_HEAD.match(lines[i]):
        caption.append(lines[i])
        i += 1
    if i == len(lines):
        out.problems.append("its table has no row of exposure groups")
        return out
    unit = _DOSE_HEAD.match(lines[i]).group("unit")
    groups = [_num(v) for v in re.findall(r"(\d+(?:\.\d+)?) \S+", lines[i])]
    for ln in lines[i + 1:]:
        m = _DOSE_ROW.match(ln)
        if not m:
            break
        values = m.group("values").split(" ")
        if len(values) != len(groups):
            out.problems.append(
                f"the row of {m.group('name')} has {len(values)} values for "
                f"{len(groups)} exposure groups")
            continue
        name = m.group("name").strip().lower()
        by_species[name] = {g: (None if v == "NA" else _num(v)) for g, v in zip(groups, values)}
        printed[name] = {g: v for g, v in zip(groups, values) if v != "NA"}
    if not by_species:
        out.problems.append("its table has no row of values")
    caption_text = " ".join(caption)
    of = re.search(r"\(([^()]*/day)\)", caption_text)
    out.data = {
        "caption": caption_text,
        "unit": of.group(1) if of else None,
        "group_unit": unit,
        "dose_groups": groups,
        "by_species": by_species,
        # Each value as the document prints it ("1,305.97", "74.20").
        "printed": printed,
        # The text the table stands in: how the dose was calculated.
        "text": lines[1:at],
    }
    return out


# --- the text the inhaled dose table stands in --------------------------------
#
# The document is a page of prose: paragraphs, a bulleted list, an indented
# formula with its terms, the table with its notes, and the references the
# prose cites by superscript number.  Layout mode gives each printed line with
# its words spaced, but runs a superscript into the word before it
# ("Dosimetry1", "m3") and says nothing of where a paragraph ends.  The
# positions of the same lines say both: a superscript is a short run printed
# just above its line, and a paragraph ends where the next line is set further
# down than a wrapped line is.

_SUPERSCRIPT_DIGITS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _positioned_lines(page) -> list[dict]:
    """A page's printed lines from the top: {"y", "x", "runs": [(x, text)],
    "sups": [(x, text)]} — the superscripts set on a line apart from its runs."""
    rows: dict[float, list[tuple[float, str]]] = {}

    def visit(text, cm, tm, _font, _size):
        if text.strip():
            rows.setdefault(round(tm[5] + cm[5], 1), []).append((tm[4] + cm[4], text))

    page.extract_text(visitor_text=visit)
    ys = sorted(rows, reverse=True)
    gaps = sorted(a - b for a, b in zip(ys, ys[1:]))
    if not gaps:
        return [{"y": y, "x": min(x for x, _ in rows[y]), "runs": sorted(rows[y]), "sups": []}
                for y in ys]
    # A wrapped line's distance: the commonest step down the page.
    step = gaps[len(gaps) // 2]
    lines, pending = [], []
    for i, y in enumerate(ys):
        below = ys[i] - ys[i + 1] if i + 1 < len(ys) else None
        if below is not None and below < 0.5 * step:
            pending += rows[y]          # set just above the next line: its superscripts
            continue
        lines.append({"y": y, "x": min(x for x, _ in rows[y]), "runs": sorted(rows[y]),
                      "sups": sorted(pending)})
        pending = []
    return lines


def _with_superscripts(text: str, line: dict, citable) -> str | None:
    """A layout line with its superscripts set apart: a reference number as
    ``[[ref:1]]`` (``[[ref:1]][[ref:2]]`` for "1,2"), an exponent as the
    superscript digit ("m³").  None when a superscript cannot be placed."""
    if not line["sups"]:
        return text
    squeeze = lambda t: re.sub(r"\s+", "", t)  # noqa: E731
    # Where each superscript falls among the line's characters, blanks aside.
    at, seen = [], 0
    pieces = sorted([(x, t, False) for x, t in line["runs"]]
                    + [(x, t, True) for x, t in line["sups"]])
    for _, piece, is_sup in pieces:
        if is_sup:
            at.append((seen, squeeze(piece)))
        seen += len(squeeze(piece))
    out, count, marks = [], 0, dict(at)
    i = 0
    while i < len(text):
        mark = marks.get(count)
        if mark and not text[i].isspace():
            if squeeze(text[i:i + len(mark) + 4])[:len(mark)] != mark:
                return None
            numbers = mark.split(",")
            if all(citable(n) for n in numbers):
                out.append("".join(f"[[ref:{n}]]" for n in numbers))
            else:
                out.append(mark.translate(_SUPERSCRIPT_DIGITS))
            taken = 0
            while taken < len(mark):          # past the mark in the layout line
                taken += 0 if text[i].isspace() else 1
                i += 1
            count += len(mark)
            del marks[count - len(mark)]
            continue
        if not text[i].isspace():
            count += 1
        out.append(text[i])
        i += 1
    return "".join(out) if not marks else None


def _inhaled_dose_text(path: str) -> tuple[dict, list[str]]:
    """({"blocks", "notes", "references"}, problems) of the inhaled dose
    document's first page.

    blocks:     [{"kind": "paragraph" | "bullet" | "indented", "text"}], the
                prose above the table, in order;
    notes:      the sentences printed under the table;
    references: {"1": "U.S. Environmental Protection Agency …"}.
    """
    from pypdf import PdfReader

    page = PdfReader(path).pages[0]
    layout = [re.sub(r"\s+", " ", ln).strip()
              for ln in (page.extract_text(extraction_mode="layout") or "").splitlines()]
    layout = [ln for ln in layout if ln]
    lines = _positioned_lines(page)
    if len(lines) != len(layout):
        return {}, [f"its text could not be laid out ({len(layout)} lines read one way, "
                    f"{len(lines)} the other)"]
    table = next((i for i, ln in enumerate(layout) if re.match(r"^Table \d+\.", ln)), None)
    head = next((i for i, ln in enumerate(layout) if _DOSE_HEAD.match(ln)), None)
    if table is None or head is None:
        return {}, []          # the table's own reading says what is missing
    after = head + 1
    while after < len(layout) and _DOSE_ROW.match(layout[after]):
        after += 1

    # The references: each begins with its number, set as a superscript.
    first_ref = next((i for i in range(after, len(lines))
                      if lines[i]["sups"] and lines[i]["sups"][0][0] <= lines[i]["x"]), len(lines))
    references: dict[str, str] = {}
    number = None
    for i in range(first_ref, len(lines)):
        sups = lines[i]["sups"]
        if sups and sups[0][0] <= lines[i]["x"]:
            number = sups[0][1].strip()
            text = layout[i]
            # The number runs into the entry's first word in the layout line.
            references[number] = text[len(number):].strip() if text.startswith(number) else text
        elif number:
            sep = "" if references[number].endswith(("-", "/")) else " "
            references[number] += sep + layout[i]
    citable = lambda n: n in references  # noqa: E731

    problems: list[str] = []

    def text_of(i: int) -> str:
        got = _with_superscripts(layout[i], lines[i], citable)
        if got is None:
            problems.append(f"a superscript of the line {layout[i]!r} could not be placed")
            return layout[i]
        return got

    # The prose: a block ends where the next line is set further down than a
    # wrapped line.  The title lines (the test article, the heading) go first.
    body = list(range(2, table))
    steps = sorted(lines[a]["y"] - lines[b]["y"] for a, b in zip(body, body[1:]))
    wrapped = steps[len(steps) // 2] if steps else 0
    left = min((lines[i]["x"] for i in body), default=0)
    blocks: list[dict] = []
    for n, i in enumerate(body):
        text = text_of(i)
        starts = (n == 0 or lines[body[n - 1]]["y"] - lines[i]["y"] > 1.35 * wrapped
                  or text.startswith("•"))
        if starts:
            kind = ("bullet" if text.startswith("•")
                    else "indented" if lines[i]["x"] > left + 1 else "paragraph")
            blocks.append({"kind": kind, "text": text.lstrip("• ").strip()})
        else:
            blocks[-1]["text"] += " " + text

    # The notes under the table: sentences, an abbreviation's meaning its own.
    notes: list[str] = []
    for i in range(after, first_ref):
        text = text_of(i)
        if not notes or re.match(r"^[A-Z]{2,} ?= ?", text):
            notes.append(text)
        else:
            notes[-1] += " " + text
    return {"blocks": blocks, "notes": notes, "references": references}, problems


# --- the calculation the inhaled dose document states --------------------------
#
#   Dose (mg/kg/day) = C [(mg/m³)/1,000] × Mv (L/min) × 360 min/day ÷ BW (kg)
#   C (mg/m³) = 0.0409 × C (ppm) × molecular weight of test article
#   LnMv = b0 + b1 × Ln(BW), b0 and b1 stated per species
#
# The form is the document's and is written here once; every number in it (the
# conversion factor, the divisor, the minutes of exposure, the coefficients of
# each species) is read from the document's text.  The molecular weight is the
# one input the document does not state.

_SPECIES_WORD = {"rats": "rat", "mice": "mouse"}
_SIGNED = r"[−-]?\d+(?:\.\d+)?"


def inhaled_dose_method(blocks: list[dict]) -> dict | None:
    """The numbers of the document's calculation — {"ppm_to_mg_m3", "per",
    "minutes", "coefficients": {species: (b0, b1)}} — or None when the text
    does not state the calculation in the form above."""
    text = " ".join(b.get("text", "") for b in blocks or [])
    factor = re.search(r"C \(mg/m³\) = (\d+(?:\.\d+)?) × C \(ppm\) × molecular weight", text)
    per = re.search(r"C \[\(mg/m³\)/([\d,]+)\)?\] × Mv \(L/min\) × (\d+) min/day", text)
    stated = re.search(r"LnMv = b0 \+ b1 × Ln\(BW\)", text)
    pairs = re.findall(rf"({_SIGNED}) and ({_SIGNED}) for (rats|mice)", text)
    if not (factor and per and stated and pairs):
        return None
    signed = lambda v: float(v.replace("−", "-"))  # noqa: E731
    return {"ppm_to_mg_m3": float(factor.group(1)), "per": _num(per.group(1)),
            "minutes": float(per.group(2)),
            "coefficients": {_SPECIES_WORD[sp]: (signed(b0), signed(b1)) for b0, b1, sp in pairs}}


def theoretical_inhaled_dose(concentration: float, body_weight_kg: float,
                             molecular_weight: float, method: dict, species: str) -> float:
    """The document's calculation for one group of animals (mg/kg/day)."""
    import math

    b0, b1 = method["coefficients"][species]
    minute_volume = math.exp(b0 + b1 * math.log(body_weight_kg))
    c = method["ppm_to_mg_m3"] * concentration * molecular_weight
    return c / method["per"] * minute_volume * method["minutes"] / body_weight_kg


# ---------------------------------------------------------------------------
# the blood and tissue concentration summary
# ---------------------------------------------------------------------------

_CELL = re.compile(
    r"(?P<code>NA|BD)|(?P<mean>\d[\d,]*(?:\.\d+)?) ?± ?(?P<sem>\d[\d,]*(?:\.\d+)?) ?"
    r"[\[(] ?(?P<n>\d+) ?[\])] ?(?P<sig>\*{0,2})")
_CONC_ROW = re.compile(r"^(?P<label>(?P<normalized>Normalized )?(?P<matrix>[A-Za-z][A-Za-z ]*?) "
                       r"Concentration \((?P<unit>.+?)\)) (?P<cells>(?:NA|BD|\d).*)$")
_SEX_DAY = re.compile(r"^(?P<sex>Female|Male) SD ?(?P<day>\d+)$")
_PAGE_FURNITURE = re.compile(
    r"^(PA\d+:|Study Number:|Test Type:|Route:|Species/Strain:|Treatment Groups? \(|\d+$|\*\* END OF REPORT)")


def _cells(text: str) -> list[dict] | None:
    """A row's cells, or None when anything of the row is left unread."""
    cells, end = [], 0
    for m in _CELL.finditer(text):
        if text[end:m.start()].strip():
            return None
        end = m.end()
        if m.group("code"):
            cells.append({"code": m.group("code")})
        else:
            cells.append({
                "mean": _num(m.group("mean")), "sem": _num(m.group("sem")),
                "n": int(m.group("n")), "sig": m.group("sig") or "",
                # As printed: the significant figures are the document's.
                "text": f"{m.group('mean')} ± {m.group('sem')}",
            })
    return cells if cells and not text[end:].strip() else None


def _basis(unit: str, normalized: bool) -> str:
    if not normalized:
        return "measured"
    return "per_dose" if "kg" in unit.split("/")[-1] else "per_concentration"


def _read_tissue_concentration(pages: list[list[str]]) -> PdfData:
    out = PdfData(TISSUE_CONCENTRATION, header=_header([ln for p in pages for ln in p]))
    tables, notes, group_unit = [], [], None
    for page in pages:
        if "LEGEND" in page:
            notes += [ln for ln in page[page.index("LEGEND") + 1:]
                      if not _PAGE_FURNITURE.match(ln)]
            continue
        table = None
        for i, ln in enumerate(page):
            m = _SEX_DAY.match(ln)
            if m:
                table = {"sex": m.group("sex"), "study_day": int(m.group("day")),
                         "dose_groups": [], "rows": []}
                tables.append(table)
                continue
            head = re.match(r"^Treatment Groups? \((.+?)\)$", ln)
            if head:
                group_unit = head.group(1)
                continue
            if table is not None and not table["dose_groups"] and re.fullmatch(r"[\d. ]+", ln):
                table["dose_groups"] = [_num(v) for v in ln.split(" ")]
                continue
            if _PAGE_FURNITURE.match(ln) or re.fullmatch(r"[A-Za-z][A-Za-z ]*", ln):
                continue  # the page's header and footer; a matrix's heading
            row = _CONC_ROW.match(ln)
            cells = _cells(row.group("cells")) if row else None
            if table is None or cells is None:
                out.problems.append(f"a line of page {pages.index(page) + 1} could not be read: {ln!r}")
                continue
            if len(cells) != len(table["dose_groups"]):
                out.problems.append(
                    f"{row.group('label')} (study day {table['study_day']}) has "
                    f"{len(cells)} values for {len(table['dose_groups'])} groups")
                continue
            table["rows"].append({
                "label": row.group("label"),
                "matrix": row.group("matrix").strip(),
                "unit": row.group("unit"),
                "basis": _basis(row.group("unit"), bool(row.group("normalized"))),
                "cells": cells,
            })
    if not tables or not all(t["rows"] for t in tables):
        out.problems.append("it has no table of concentrations")
    # The legend's own statement of the inhaled dose its rows were divided by.
    inhaled = {}
    legend = " ".join(notes)
    m = re.search(r"Theoretical doses estimated for ([\d., and]+?) (\S+) exposure "
                  r"concentrations? (?:are|is) ([\d., and]+?) (mg/kg\S*?),? ", legend + " ")
    if m:
        groups = re.findall(r"\d+(?:\.\d+)?", m.group(1))
        doses = re.findall(r"\d+(?:\.\d+)?", m.group(3).rstrip("."))
        if len(groups) == len(doses):
            inhaled = {_num(g): _num(d) for g, d in zip(groups, doses)}
        else:
            out.problems.append("its legend names a different number of exposure "
                                "concentrations than inhaled doses")
    out.data = {
        "tables": tables,
        "group_unit": group_unit,
        "dose_groups": sorted({g for t in tables for g in t["dose_groups"]}),
        "sexes": sorted({t["sex"] for t in tables}),
        "study_days": sorted({t["study_day"] for t in tables}),
        "matrices": sorted({r["matrix"] for t in tables for r in t["rows"]}),
        "inhaled_dose": inhaled,
        "notes": notes,
    }
    return out


def arithmetic(data: dict) -> list[str]:
    """Where a concentration summary's normalized rows are not its measured
    rows divided by the exposure concentration, or by the inhaled dose its
    legend states.  Each is a misread digit or an error of the document."""
    wrong = []
    inhaled = data.get("inhaled_dose") or {}
    for table in data.get("tables") or []:
        measured = {r["matrix"]: r for r in table["rows"] if r["basis"] == "measured"}
        for row in table["rows"]:
            base = measured.get(row["matrix"])
            if row["basis"] == "measured" or base is None:
                continue
            for group, cell, of in zip(table["dose_groups"], row["cells"], base["cells"]):
                by = group if row["basis"] == "per_concentration" else inhaled.get(group)
                if "mean" not in cell or "mean" not in of or not by:
                    continue
                for key in ("mean", "sem"):
                    expected = of[key] / by
                    if abs(cell[key] - expected) > _ARITHMETIC_TOLERANCE * abs(expected):
                        wrong.append(
                            f"{row['label']}, study day {table['study_day']}, group "
                            f"{group:g}: prints {cell[key]:g} where {of[key]:g} ÷ {by:g} "
                            f"is {expected:.3g}")
    return wrong
