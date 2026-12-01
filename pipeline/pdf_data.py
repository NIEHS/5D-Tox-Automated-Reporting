"""
pipeline.pdf_data — the study data a package deposits only as a PDF, among a
study's files.

The 2026 packages state three things in a PDF and nowhere else
(bmdx_pipe.pdf_data reads them): which animal each genomic sample came from,
the theoretical inhaled dose per exposure group, and the PA48 summary of blood
and tissue concentrations.  They are data, so they arrive the way data does
(ADR-0040): brought into the study with its other files, checked with them,
replaced to be changed.

    the file check recognizes each by      bmdx_pipe.pdf_data.read
        what it says, reads it whole or
        not at all, and holds it against
        the study                          check()
    what was read is kept for the          apply()     pdf_data.json
        readers that need it               load(), inhaled_dose()

The sample sheet needs nothing more: it is one of the study's sample sheets
(workflow.steps._study_structure), so every genomic sample is traced to its
animal by the check that already does that.  The inhaled dose and the
concentration summary are kept in ``pdf_data.json`` — written by the check
from the files, withdrawn with them, never edited.  Every other PDF is a
report component made from the data; the check says it was not read.

The concentration summary restates values the study's own files give
(the laboratory's results workbook): it is kept to be compared with what the
application computes, not combined into the study's data.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import re
from pathlib import Path

from bmdx_pipe import pdf_data as _pdf
from bmdx_pipe.pdf_data import DOCUMENT, INHALED_DOSE, SAMPLE_SHEET, TISSUE_CONCENTRATION

logger = logging.getLogger(__name__)

PLATFORM = "PDF"
DATA_FILE = "pdf_data.json"

#: The kinds kept in pdf_data.json (the sample sheet is read where sample
#: sheets are).
KEPT = (INHALED_DOSE, TISSUE_CONCENTRATION)

_KIND_SAY = {
    SAMPLE_SHEET: "a list of the animals and their genomic samples",
    INHALED_DOSE: "a table of the theoretical inhaled dose",
    TISSUE_CONCENTRATION: "a summary of blood and tissue concentrations",
}
_MAX_NAMED = 5


def _fp_get(fp, key):
    return fp.get(key) if isinstance(fp, dict) else getattr(fp, key, None)


def pdf_files(fps: dict) -> dict[str, str]:
    """{file id: file name} of the study's PDFs."""
    return {fid: _fp_get(fp, "filename") for fid, fp in fps.items()
            if _fp_get(fp, "file_type") == "pdf"}


def _same(a: float, b: float) -> bool:
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))


def _named(items) -> str:
    items = [str(i) for i in items]
    return ", ".join(items[:_MAX_NAMED]) + (" …" if len(items) > _MAX_NAMED else "")


def _letters(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _animal_order(animal: str) -> tuple[int, str]:
    """Animals by number, "506R" after "506"."""
    m = re.match(r"\d+", str(animal))
    return (int(m.group(0)) if m else 0, str(animal))


def _groups(values) -> str:
    return ", ".join(f"{v:g}" for v in sorted(values))


def check(fps: dict, dtxsid: str, session_dir, structure=None) -> list[dict]:
    """The file check's findings about the study's PDFs, as ValidationIssue dicts.

    Errors (each blocks combining the files):
      pdf_unreadable — one of the three kinds, but not read whole;
      pdf_other_substance, pdf_other_study, pdf_other_species — the file says
          it is of another test article, study or species than this study;
      pdf_other_groups — it has an exposure group the study does not;
      pdf_twice — two files of one kind;
      sample_sheet_animal_unknown, sample_sheet_group_mismatch — the sample
          sheet against the animals of the study workbooks;
      inhaled_dose_incomplete — no inhaled dose for this study's species, or
          for one of its exposure groups;
      concentration_arithmetic — a normalized value is not its measured value
          divided by the exposure concentration or the inhaled dose;
      inhaled_dose_disagrees — the concentration summary was normalized by
          another inhaled dose than the inhaled dose table states.
    Warning: inhaled_dose_named_otherwise — the inhaled dose table, which
    carries no identifier, is headed with another name than the study's.
    Information: what was read from each, and which PDFs were not read.
    """
    from bmdx_pipe.file_integrator import ValidationIssue
    from pipeline.efdr_files import study_species

    files = pdf_files(fps)
    if not files:
        return []
    session_dir = Path(session_dir)
    issues: list[ValidationIssue] = []

    def add(severity, kind, message, fids, **details):
        issues.append(ValidationIssue(
            severity=severity, platform=PLATFORM, issue_type=kind, message=message,
            files_involved=list(fids), details=details))

    substance = re.match(r"DTXSID\d+", dtxsid)
    substance = substance.group(0) if substance else None
    species = study_species(dtxsid, session_dir)
    study_number = getattr(structure, "study_number", None)
    study_groups = list(getattr(structure, "dose_groups", None) or [])
    animals = dict(getattr(structure, "animals", None) or {})
    try:
        study_name = json.loads((session_dir / "identity.json").read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        study_name = None

    read: dict[str, list[tuple[str, str, object]]] = {}
    documents = []
    for fid, name in sorted(files.items(), key=lambda kv: str(kv[1])):
        got = _pdf.read(str(session_dir / "files" / name))
        if got.kind == DOCUMENT:
            if got.problems:
                add("error", "pdf_unreadable",
                    f"{name} is named .pdf, but {got.problems[0]}.", [fid], filename=name)
            else:
                documents.append((fid, name))
            continue
        what = _KIND_SAY[got.kind]
        if not got.ok:
            add("error", "pdf_unreadable",
                f"{name} is {what}, but it could not be read whole: "
                f"{'; '.join(got.problems[:3])}"
                f"{' …' if len(got.problems) > 3 else ''}. Nothing was taken from it.",
                [fid], filename=name, problems=got.problems)
            continue
        # --- whose data the file says it is: another study's is one finding,
        # and is held against nothing of this one ---
        head = got.header
        if substance and head.get("dtxsid") and head["dtxsid"] != substance:
            add("error", "pdf_other_substance",
                f"{name} says it is of {head.get('test_article') or 'another test article'} "
                f"({head['dtxsid']}); this study is of {substance}.",
                [fid], filename=name, stated=head["dtxsid"], study=substance)
            continue
        if study_number and head.get("study_number") and head["study_number"] != study_number:
            add("error", "pdf_other_study",
                f"{name} says it is of study {head['study_number']}; this study's "
                f"workbooks are of study {study_number}.",
                [fid], filename=name, stated=head["study_number"], study=study_number)
            continue
        if species and head.get("species") and head["species"] != species:
            add("error", "pdf_other_species",
                f"{name} is of {head['species']} animals; this study's animals are {species}.",
                [fid], filename=name, stated=head["species"], study=species)
            continue
        read.setdefault(got.kind, []).append((fid, name, got))
        if got.kind != INHALED_DOSE and study_groups:
            extra = [g for g in got.data.get("dose_groups") or []
                     if not any(_same(g, s) for s in study_groups)]
            if extra:
                add("error", "pdf_other_groups",
                    f"{name} has the exposure group(s) {_groups(extra)}, which this study "
                    f"does not have (its groups are {_groups(study_groups)}).",
                    [fid], filename=name, groups=extra)

    for kind, found in sorted(read.items()):
        if len(found) > 1:
            names = [n for _, n, _ in found]
            add("error", "pdf_twice",
                f"{' and '.join(names)} are each {_KIND_SAY[kind]}. Only one can be this study's.",
                [f for f, _, _ in found], filenames=names, read_as=kind)

    # --- the sample sheet against the study's animals ---
    for fid, name, got in read.get(SAMPLE_SHEET, []):
        rows = got.data["rows"]
        by_animal = {r["animal"]: r for r in rows}
        samples = [r for r in rows if r["fastq"]]
        if animals:
            unknown = sorted((a for a in by_animal if a not in animals), key=_animal_order)
            if unknown:
                add("error", "sample_sheet_animal_unknown",
                    f"{name} lists {len(unknown)} animal(s) the study's workbooks do not "
                    f"have: {_named(unknown)}.", [fid], filename=name, animals=unknown)
            moved = []
            for a, r in sorted(by_animal.items(), key=lambda kv: _animal_order(kv[0])):
                known = animals.get(a)
                if not known:
                    continue
                dose, selection = known.get("dose"), str(known.get("selection") or "")
                if dose is not None and not _same(dose, r["dose"]):
                    moved.append(f"animal {a} ({r['dose']:g} here, {dose:g} in the workbooks)")
                elif selection and (selection.lower().startswith("core")
                                    != r["selection"].lower().startswith("core")):
                    moved.append(f"animal {a} ({r['selection']} here, {selection} in the workbooks)")
            if moved:
                add("error", "sample_sheet_group_mismatch",
                    f"{name} puts {len(moved)} animal(s) in another group than the study's "
                    f"workbooks do: {_named(moved)}.", [fid], filename=name, animals=moved)
        tissues = sorted({r["tissue"] for r in samples if r["tissue"]})
        add("info", "pdf_read",
            f"{name} lists which animal each genomic sample came from: {len(samples)} "
            f"sample(s) of {len({r['animal'] for r in samples})} animals "
            f"({', '.join(t.lower() for t in tissues)}). The genomic samples are traced "
            f"to their animals with it.",
            [fid], filename=name, read_as=SAMPLE_SHEET, samples=len(samples),
            read=f"{len(samples)} samples of {len({r['animal'] for r in samples})} animals")

    # --- the inhaled dose ---
    stated_dose: dict[float, float] | None = None
    for fid, name, got in read.get(INHALED_DOSE, []):
        by_species = got.data["by_species"]
        unit = got.data.get("unit") or "inhaled dose"
        # The table carries no identifier, only the name it is headed with.
        headed = got.header.get("test_article")
        if headed and study_name and _letters(headed) != _letters(study_name):
            add("warning", "inhaled_dose_named_otherwise",
                f"{name} is headed {headed!r}; this study's test article is "
                f"{study_name!r}. If that is another name for it, nothing is wrong.",
                [fid], filename=name, stated=headed, study=study_name)
        if species and species not in by_species:
            add("error", "inhaled_dose_incomplete",
                f"{name} states an inhaled dose for {' and '.join(sorted(by_species))}, "
                f"not for {species}, the animals of this study.", [fid], filename=name)
            continue
        if not species:
            add("info", "pdf_read",
                f"{name} states the theoretical inhaled dose ({unit}) for "
                f"{' and '.join(sorted(by_species))}. It is used once the study's species "
                f"is settled.", [fid], filename=name, read_as=INHALED_DOSE)
            continue
        row = {g: v for g, v in by_species[species].items() if v is not None}
        missing = [g for g in study_groups if not any(_same(g, k) for k in row)]
        if missing:
            add("error", "inhaled_dose_incomplete",
                f"{name} states no inhaled dose for this study's exposure group(s) "
                f"{_groups(missing)}.", [fid], filename=name, groups=missing)
            continue
        stated_dose = row
        # The same doses computed from the study's own body weights, by the
        # document's calculation: the concentrations are normalized by these.
        done = compute_inhaled_dose(session_dir, species, got.data)
        says = (f"{name} states the theoretical inhaled dose ({unit}) of each of the "
                f"{species} exposure groups ({_groups(row)}).")
        # What a row of the files shows of it, in a few words.
        short = {"computed": "Doses computed from the study-day-0 body weights; they agree "
                             "with the document in every group.",
                 "not_reproduced": "The document's doses could not be computed from the "
                                   "body weights; the document's are used."}.get(
            done["status"], f"Doses not computed from the body weights: {done.get('why')}.")
        if done["status"] == "computed":
            sets = " and ".join(f"{n} {sel.lower()}" for sel, n in done["sets"].items())
            says += (f" The application computed the same doses from the study-day-0 body "
                     f"weights ({sets} per exposed group) by the document's formula; they "
                     f"agree in every group to the decimals the document prints, with a "
                     f"molecular weight of {done['molecular_weight']:g}, which no file states. "
                     f"The computed doses are the ones used.")
        elif done["status"] == "not_reproduced":
            add("warning", "inhaled_dose_not_reproduced",
                f"The doses {name} states could not be computed from this study's "
                f"study-day-0 body weights by the document's formula: {done['why']}. "
                f"The stated doses are used.", [fid], filename=name)
        else:
            says += f" They were not computed from the body weights: {done['why']}."
        add("info", "pdf_read", says, [fid], filename=name, read_as=INHALED_DOSE,
            species=species, computed=done["status"], read=short, groups=sorted(row),
            molecular_weight=done.get("molecular_weight"))

    # --- the concentration summary ---
    for fid, name, got in read.get(TISSUE_CONCENTRATION, []):
        wrong = _pdf.arithmetic(got.data)
        if wrong:
            add("error", "concentration_arithmetic",
                f"{name}: {len(wrong)} normalized value(s) are not the measured value "
                f"divided by the exposure concentration or the inhaled dose — "
                f"{_named(wrong[:3])}. Either the file was misread or the document is in error.",
                [fid], filename=name, values=wrong)
        legend = got.data.get("inhaled_dose") or {}
        if stated_dose and legend:
            differ = [f"{g:g}: {v:g} here, {stated_dose[k]:g} in the inhaled dose table"
                      for g, v in sorted(legend.items())
                      for k in stated_dose if _same(g, k) and not _same(v, stated_dose[k])]
            if differ:
                add("error", "inhaled_dose_disagrees",
                    f"{name} was normalized by another inhaled dose than the study's "
                    f"inhaled dose table states ({_named(differ)}).",
                    [fid], filename=name, groups=differ)
        days = ", ".join(str(d) for d in got.data["study_days"])
        add("info", "pdf_read",
            f"{name} summarizes the concentrations in "
            f"{', '.join(m.lower() for m in got.data['matrices'])} on study day(s) {days}, "
            f"per exposure group. It is kept to be compared with what the application "
            f"computes from the study's own measurements; it is not combined with them.",
            [fid], filename=name, read_as=TISSUE_CONCENTRATION,
            read=f"{', '.join(m.capitalize() for m in got.data['matrices'])}; "
                 f"study day(s) {days}")

    if documents:
        add("info", "pdf_not_read",
            f"{len(documents)} PDF(s) are not read: each is a table, figure or text made "
            f"from the study's data, not data itself ({_named(n for _, n in documents)}).",
            [f for f, _ in documents], filenames=[n for _, n in documents])
    return [dataclasses.asdict(i) for i in issues]


# ---------------------------------------------------------------------------
# what was read, kept
# ---------------------------------------------------------------------------

def _plain(value):
    """JSON's form of what was read: a group's number is a key as "1", "0.5"."""
    if isinstance(value, dict):
        return {(f"{k:g}" if isinstance(k, float) else str(k)): _plain(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def apply(dtxsid: str, fps: dict, store) -> dict | None:
    """Keep what the study's PDFs state (the inhaled dose, the concentration
    summary) as pdf_data.json, each with the file it came from; withdraw it
    when no such file is left.  A file not read whole gives nothing.  Returns
    what is now kept, or None."""
    session_dir = Path(store.session_dir(dtxsid))
    kept: dict[str, dict] = {}
    for fid, name in sorted(pdf_files(fps).items(), key=lambda kv: str(kv[1])):
        got = _pdf.read(str(session_dir / "files" / name))
        if got.kind in KEPT and got.ok:
            kept[name] = {
                "kind": got.kind,
                "content_hash": _fp_get(fps[fid], "content_hash"),
                "header": got.header,
                "data": _plain(got.data),
            }
            if got.kind == INHALED_DOSE:
                from pipeline.efdr_files import study_species
                species = study_species(dtxsid, session_dir)
                done = compute_inhaled_dose(session_dir, species, got.data) if species else None
                if done and done["status"] == "computed":
                    kept[name]["computed"] = _plain({
                        "species": species, "doses": done["doses"],
                        "molecular_weight": done["molecular_weight"], "sets": done["sets"]})
    target = session_dir / DATA_FILE
    if not kept:
        if target.exists():
            target.unlink()
            logger.info("%s: its PDFs of data are gone; what was read from them is withdrawn", dtxsid)
        return None
    out = {"files": kept}
    if store.read_json(dtxsid, DATA_FILE) != out:
        store.write_json(dtxsid, DATA_FILE, out)
        logger.info("%s: data read from %d PDF(s)", dtxsid, len(kept))
    return out


def load(session_dir, kind: str) -> dict | None:
    """What the study's PDF of this kind states ({"header", "data", …}), or
    None.  Two files of one kind are an error of the file check, and give
    nothing here."""
    try:
        kept = json.loads((Path(session_dir) / DATA_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    found = [f for f in (kept.get("files") or {}).values() if f.get("kind") == kind]
    return found[0] if len(found) == 1 else None


def inhaled_dose(session_dir, species: str, printed: bool = False) -> dict | None:
    """{exposure group: theoretical inhaled dose} for a species, or None when
    the study has no inhaled dose table (or none for the species).
    ``printed``: each value as the document prints it ("1,305.97")."""
    table = load(session_dir, INHALED_DOSE)
    data = (table or {}).get("data") or {}
    row = data.get("printed" if printed else "by_species", {}).get(str(species or "").lower())
    if not row:
        return None
    return {float(g): v for g, v in row.items() if v is not None}


def inhaled_dose_unit(session_dir) -> str | None:
    """The unit the study's inhaled dose table states ("mg/kg/day"), or None."""
    table = load(session_dir, INHALED_DOSE)
    return ((table or {}).get("data") or {}).get("unit")


# ---------------------------------------------------------------------------
# the inhaled dose, computed
# ---------------------------------------------------------------------------

#: The day whose body weights the document's calculation uses ("Study day 0
#: body weights (BW) were used"), as a body weight sidecar names it.
_DAY_0 = "SD0"
_TO_KG = {"g": 0.001, "grams": 0.001, "gram": 0.001, "kg": 1.0, "kilograms": 1.0}
#: The decimals a group's mean body weight is taken to, in the unit the study
#: records it in.  The document says "group mean body weight data" and no
#: more.  Found, not stated: with means to two decimals (of a gram) every one
#: of the 22 doses of NIEHS-12 and NIEHS-13 is the document's under one
#: molecular weight; with unrounded means 21 are (the mouse 150 ppm group of
#: NIEHS-13 comes to 368.165 against the stated 368.16).
_MEAN_DECIMALS = 2


def _day_0_weights(session_dir) -> tuple[dict | None, str | None]:
    """({exposure group: {selection: mean body weight, kg}}, None) from the
    study's body weights — each set's mean taken to ``_MEAN_DECIMALS`` of the
    recorded unit — or (None, why not)."""
    import json as _json

    from tables.table_builder_common import find_sidecar_paths

    paths = find_sidecar_paths(str(session_dir), platform="Body Weight")
    if not paths:
        return None, "the study has no body weights yet"
    if len(paths) > 1:
        return None, ("the study has animals of both sexes, and the document states one "
                      "dose for a group")
    try:
        sidecar = _json.loads(Path(next(iter(paths.values()))).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, "the study's body weights could not be read"
    to_kg = _TO_KG.get(str((sidecar.get("units") or {}).get("Body Weight") or "").strip().lower())
    if to_kg is None:
        return None, "the unit of the study's body weights is not recorded"
    out: dict[float, dict[str, list[float]]] = {}
    for animal in (sidecar.get("animals") or {}).values():
        for obs in animal.get("observations") or []:
            if obs.get("day") == _DAY_0 and obs.get("endpoint") == "Body Weight":
                try:
                    weight = float(obs.get("value"))
                except (TypeError, ValueError):
                    continue
                out.setdefault(float(animal["dose"]), {}).setdefault(
                    str(animal.get("selection") or ""), []).append(weight)
    if not out:
        return None, "the study has no body weights of study day 0"
    counts = {g: {sel: len(w) for sel, w in sets.items()} for g, sets in out.items()}
    means = {g: {sel: round(sum(w) / len(w), _MEAN_DECIMALS) * to_kg for sel, w in sets.items()}
             for g, sets in out.items()}
    return {"means": means, "counts": counts}, None


def compute_inhaled_dose(session_dir, species: str, data: dict) -> dict:
    """The inhaled dose of each exposure group, computed the way the document
    says it was: from the study-day-0 body weights of each set of animals (the
    core animals, the internal concentration animals), by the document's
    formula with the document's numbers, the sets' doses averaged.  Each
    set's mean body weight is taken to two decimals (``_MEAN_DECIMALS``).

    The molecular weight is the one input no file of the study states.  It is
    the value under which the computed doses are the document's own, to the
    two decimals the document prints, in every group: a value of two decimals
    when exactly one fits.  When none fits, the document's doses did not come
    from these body weights by this formula.

    {"status": "computed", "doses": {group: dose}, "molecular_weight", "sets":
     {selection: animals}} | {"status": "not_computed", "why"} |
    {"status": "not_reproduced", "why"}.
    """
    import math
    from statistics import mean

    method = _pdf.inhaled_dose_method(data.get("blocks") or [])
    if not method or species not in method["coefficients"]:
        return {"status": "not_computed",
                "why": "the document does not state its calculation in a form the "
                       "application reads"}
    found, why = _day_0_weights(session_dir)
    if found is None:
        return {"status": "not_computed", "why": why}
    weights = found["means"]
    stated = {float(g): v for g, v in (data.get("by_species") or {}).get(species, {}).items()
              if v is not None}
    printed = {float(g): t for g, t in ((data.get("printed") or {}).get(species) or {}).items()}

    def per_unit(group: float) -> float | None:
        """The group's dose per unit of molecular weight."""
        sets = weights.get(group)
        if not sets:
            return None
        return mean(_pdf.theoretical_inhaled_dose(group, w, 1.0, method, species)
                    for w in sets.values())

    low, high, units = 0.0, math.inf, {}
    for group, dose in stated.items():
        if group == 0:
            continue
        unit = per_unit(group)
        if unit is None:
            return {"status": "not_computed",
                    "why": f"the study has no study-day-0 body weights for the {group:g} group"}
        units[group] = unit
        # As far as the document prints the dose: half a unit of its last decimal.
        text = str(printed.get(group, ""))
        half = 0.5 * 10 ** -(len(text.split(".")[1]) if "." in text else 0 if text else 2)
        low, high = max(low, (dose - half) / unit), min(high, (dose + half) / unit)
    if not units:
        return {"status": "not_computed", "why": "the document states no dose of an exposed group"}
    if low > high:
        return {"status": "not_reproduced",
                "why": "no molecular weight gives the document's dose in every group"}
    two = [round(n / 100, 2) for n in range(math.ceil(low * 100), math.floor(high * 100) + 1)]
    weight = two[0] if len(two) == 1 else (low + high) / 2
    doses = {0.0: 0.0} if 0.0 in stated else {}
    doses.update({g: u * weight for g, u in units.items()})
    return {"status": "computed", "doses": doses, "molecular_weight": weight,
            "sets": dict(sorted(found["counts"][next(iter(units))].items()))}


def inhaled_dose_for(dtxsid: str, session_dir) -> dict | None:
    """The study's theoretical inhaled dose, as the tables that normalize by
    it take it — ``{"unit", "doses": {group: dose}, "printed": {group: text},
    "computed": bool}`` for the species of the study's animals — or None: no
    inhaled dose table among the study's files, or none for its species.

    ``doses`` are the ones the file check computed from the study's body
    weights (compute_inhaled_dose) where it could, else the document's;
    ``printed`` is always the document's, which a footnote states."""
    from pipeline.efdr_files import study_species

    species = study_species(dtxsid, session_dir)
    doses = inhaled_dose(session_dir, species) if species else None
    unit = inhaled_dose_unit(session_dir)
    if not doses or not unit:
        return None
    computed = (load(session_dir, INHALED_DOSE) or {}).get("computed") or {}
    if computed.get("species") == species and computed.get("doses"):
        own = {float(g): v for g, v in computed["doses"].items()}
        if set(own) == set(doses):
            return {"unit": unit, "doses": own, "species": species, "computed": True,
                    "printed": inhaled_dose(session_dir, species, printed=True) or {}}
    return {"unit": unit, "doses": doses, "species": species, "computed": False,
            "printed": inhaled_dose(session_dir, species, printed=True) or {}}
