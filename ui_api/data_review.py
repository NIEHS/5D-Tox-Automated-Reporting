"""
ui_api.data_review — the new interface's "Data review" page (module M6): is
the data right, before anything is computed from it.

The page informs and gates nothing (the maintainer's decision, Q3: the data
approval does not stop Process).  It shows, derived from what the file check
and the combining wrote:

  the animals     every animal of the study's workbooks: its sex, group and
                  set (core, biosample), and which assays hold data for it
  the samples     the gene expression samples, each traced to its animal by
                  the sample sheet, or said not to be
  the assays      for each assay, how many animals of each group have data:
                  a hole in a group shows as a number below the group's size
  the problems    an animal the files give two sexes or two doses
  the values      left out of the analysis by the study's own package
  a checklist     what the earlier steps settled and what they left, each
                  with the page that settles it

One thing is set right here that the record gets wrong: the animal accounting
(``animal_report.json``, bmdx_pipe.animal_report) lists a gene expression
sample as if it were an animal, so its "total animals" is animals plus
samples.  The animals are the ones the study's workbooks name
(``validation_report.json``'s study structure); a sample is a sample.

Reads only.  Nothing here writes, and nothing is computed that a later step
uses.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from safeguards.refusals import StudyRefusal

logger = logging.getLogger(__name__)

GENE_EXPRESSION = "Gene Expression"

#: The words for the set an animal belongs to, as the workbooks name it.
_SET_SAY = {"Core Animals": "Core", "Biosample Animals": "Biosample",
            "Biosampling Animals": "Biosample"}
_KIND_SAY = {"xlsx": "workbook", "txt_csv": "table", "bm2": "BMDExpress project"}
_ASSAY_SAY = {"Clinical": "Clinical Observations"}

GATE_SAY = ("Nothing on this page stops the analysis. It is here to be read before the "
            "analysis is run: what is wrong with the data is cheaper to find now than "
            "in the report.")


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _session(dtxsid: str) -> Path:
    from ui_api.dataset import _session as data_session
    return data_session(dtxsid)   # refuses a malformed id, an absent study, a report


def _dose_key(value) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _present(record: dict) -> dict[str, bool]:
    """{assay: whether any file of the assay holds data for the animal}."""
    return {assay: any(bool(v) for v in (kinds or {}).values())
            for assay, kinds in (record.get("domain_presence") or {}).items()}


def _problem_say(one: dict) -> str:
    details = one.get("details") or {}
    who = f"Animal {one.get('animal_id')}"
    if one.get("type") == "sex_mismatch":
        return f"{who} is given two sexes by the files: {', '.join(details.get('sexes_found') or [])}."
    if one.get("type") == "dose_mismatch":
        found = ", ".join(_dose_key(d) for d in details.get("doses_found") or [])
        return f"{who} is given more than one dose by the files: {found}."
    return f"{who}: {one.get('type')}."


def _animals_and_samples(report: dict, structure: dict | None):
    """The accounting's entries split into the study's animals and the gene
    expression samples: ``(animals, samples)``.

    An animal is one the workbooks name (the study structure); without a
    structure, an entry with data in any assay but gene expression. Every
    other entry is a sample, traced to its animal by the sample sheet or by a
    name that ends in the animal's number (bmdx_pipe.sample_sheet)."""
    from bmdx_pipe.sample_sheet import resolve_sample

    entries = report.get("animals") or {}
    named = (structure or {}).get("animals") or {}
    sheet = (structure or {}).get("samples") or {}

    def is_animal(key: str, record: dict) -> bool:
        if named:
            return key in named
        return any(assay != GENE_EXPRESSION for assay in (record.get("domain_presence") or {}))

    animals: dict[str, dict] = {}
    for key in sorted(set(named) | {k for k, r in entries.items() if is_animal(k, r)},
                      key=lambda k: (len(k), k)):
        record, known = entries.get(key) or {}, named.get(key) or {}
        animals[key] = {
            "id": key,
            "sex": known.get("sex") or record.get("sex"),
            "dose": known.get("dose") if known.get("dose") is not None else record.get("dose"),
            "set": known.get("selection") or record.get("selection"),
            "disposition": known.get("disposition"),
            "removal_day": known.get("removal_day"),
            "assays": {a: v for a, v in _present(record).items() if a != GENE_EXPRESSION},
            "samples": [],
        }
    for a in animals.values():
        a["set_say"] = _SET_SAY.get(a["set"] or "", a["set"])

    # The record keeps the samples apart from the animals, each traced to its
    # animal (bmdx_pipe.animal_report).  A record written before it did has
    # them among its entries: every entry that is no animal is a sample.
    recorded = report.get("samples") if isinstance(report.get("samples"), dict) else {}
    loose = {k: r for k, r in entries.items() if k not in animals and k not in recorded}
    samples = []
    for key, record in sorted({**loose, **recorded}.items()):
        hit = resolve_sample(key, sheet, animals)
        if key in recorded and record.get("animal_id"):
            hit = {"animal_id": str(record["animal_id"]),
                   "tissue": record.get("tissue") or (hit or {}).get("tissue")}
        animal = hit["animal_id"] if hit and hit["animal_id"] in animals else None
        samples.append({"name": key, "animal": animal, "tissue": (hit or {}).get("tissue"),
                        "dose": record.get("dose")})
        if animal:
            animals[animal]["samples"].append(key)
    return list(animals.values()), samples


def _groups(animals: list[dict]) -> list[dict]:
    """One row per dose group and sex: how many animals, of which set."""
    rows: dict[tuple, dict] = {}
    for a in animals:
        key = (float(a["dose"]) if a["dose"] is not None else None, a["sex"])
        row = rows.setdefault(key, {"dose": key[0], "dose_key": _dose_key(key[0]),
                                    "sex": key[1], "animals": 0, "sets": {}})
        row["animals"] += 1
        name = a["set_say"] or "Set not recorded"
        row["sets"][name] = row["sets"].get(name, 0) + 1
    return [rows[k] for k in sorted(rows, key=lambda k: (k[0] is None, k[0] or 0.0, str(k[1])))]


def _by_set_say(have: list[dict], animals: list[dict]) -> str:
    """Which animals have data, by the set they belong to: "All 40 core
    animals; none of the 21 biosample animals." An assay that is run on one
    set alone then reads as that, not as a hole."""
    with_data = {a["id"] for a in have}
    sets: dict[str, list[dict]] = {}
    for a in animals:
        sets.setdefault(a["set_say"] or "", []).append(a)
    parts = []
    for name in sorted(sets, key=lambda n: (n != "Core", n)):
        members = sets[name]
        n = sum(1 for a in members if a["id"] in with_data)
        what = f"{name.lower()} animals" if name else "animals"
        if n == len(members):
            parts.append(f"all {n} {what}")
        elif n == 0:
            parts.append(f"none of the {len(members)} {what}")
        else:
            parts.append(f"{n} of the {len(members)} {what}")
    text = "; ".join(parts)
    return text[:1].upper() + text[1:] + "." if text else ""


def _assays(animals: list[dict], samples: list[dict], report: dict, groups: list[dict]):
    """For each assay: the animals with data, by group, beside the group's
    size; and what kinds of file hold it."""
    coverage = report.get("domain_coverage") or {}
    out = []
    for assay in sorted(coverage):
        kinds = [{"kind": k, "say": _KIND_SAY.get(k, k), "ids": n}
                 for k, n in (coverage[assay] or {}).items() if n]
        if assay == GENE_EXPRESSION:
            traced = {s["animal"] for s in samples if s["animal"]}
            have = [a for a in animals if a["id"] in traced]
            note = (f"{len(samples)} samples of {len(traced)} animals."
                    if samples else "No sample.")
        else:
            have = [a for a in animals if a["assays"].get(assay)]
            note = None
        by_group = []
        for g in groups:
            n = sum(1 for a in have
                    if _dose_key(a["dose"]) == g["dose_key"] and a["sex"] == g["sex"])
            by_group.append({"dose_key": g["dose_key"], "sex": g["sex"], "with_data": n,
                             "of": g["animals"]})
        out.append({"assay": assay, "title": _ASSAY_SAY.get(assay, assay),
                    "animals": len(have), "of": len(animals), "kinds": kinds,
                    "by_group": by_group, "note": note,
                    "say": _by_set_say(have, animals)})
    return out


def _checklist(dtxsid: str, session: Path, state: dict, *, accounted: bool,
               problems: list[str], samples: list[dict], left_out: int) -> list[dict]:
    """What the steps before this one settled, each with where it is settled.
    ``state``: "ok", "attention" (a person should look), "not_yet" (the step
    has not been done)."""
    from ui_api.facts import facts_view
    from ui_api.pins import pins_view
    from workflow import file_issues

    def item(key, state_, say, fix):
        return {"id": key, "state": state_, "say": say, "fix": fix}

    out = []
    report = _read(session / "validation_report.json")
    if not isinstance(report, dict):
        out.append(item("files", "not_yet", "The study's files have not been checked.", "M2"))
    else:
        names = {fid: fp.get("filename", fid)
                 for fid, fp in (report.get("fingerprints") or {}).items() if isinstance(fp, dict)}
        counts = file_issues.counts([file_issues.say(one, names)
                                     for one in report.get("issues") or []])
        if counts["fix"]:
            out.append(item("files", "attention",
                            f"The file check found {counts['fix']} thing"
                            f"{'' if counts['fix'] == 1 else 's'} that must be fixed.", "M2"))
        elif counts["look"]:
            out.append(item("files", "attention",
                            f"The file check found nothing to fix, and {counts['look']} "
                            f"thing{'' if counts['look'] == 1 else 's'} worth a look.", "M2"))
        else:
            out.append(item("files", "ok", "The file check found nothing to fix.", "M2"))

    combined = (session / "integrated.json").is_file()
    out.append(item("combined", "ok" if combined else "not_yet",
                    "The files are combined into one dataset." if combined
                    else "The files have not been combined into one dataset.", "M3"))

    if not accounted:
        out.append(item("animals", "not_yet", "The animals have not been accounted for: "
                                              "that is done when the files are combined.", "M3"))
    elif problems:
        out.append(item("animals", "attention",
                        f"{len(problems)} animal{'' if len(problems) == 1 else 's'} "
                        "the files disagree about (listed below).", "M6"))
    else:
        out.append(item("animals", "ok", "No animal is given two sexes or two doses "
                                         "by the files.", "M6"))

    if samples:
        loose = sum(1 for s in samples if not s["animal"])
        out.append(item("samples", "attention" if loose else "ok",
                        (f"{loose} of the {len(samples)} gene expression samples are not "
                         "traced to an animal. A sample sheet among the study's files "
                         "names each sample's animal.") if loose else
                        f"All {len(samples)} gene expression samples are traced to an animal.",
                        "M2"))

    try:
        facts = facts_view(dtxsid)
        out.append(item("facts", "ok" if facts.get("complete") else "attention",
                        facts.get("say") or "", "M4"))
    except Exception:  # noqa: BLE001 — the page still shows; the facts page says why
        logger.exception("data review %s: the study facts could not be read", dtxsid)
        out.append(item("facts", "attention", "The study facts could not be read.", "M4"))
    try:
        pins = pins_view(dtxsid)
        out.append(item("method", "ok" if pins.get("complete") else "attention",
                        pins.get("say") or "", "M5"))
    except Exception:  # noqa: BLE001
        logger.exception("data review %s: the method could not be read", dtxsid)
        out.append(item("method", "attention", "The analysis method could not be read.", "M5"))

    if left_out:
        out.append(item("left_out", "ok",
                        f"{left_out} value{'' if left_out == 1 else 's'} left out of the "
                        "analysis by the study's own package (listed below).", "M6"))
    return out


def data_review(dtxsid: str) -> dict:
    """Everything the Data review page shows."""
    from ui_api.dataset import _left_out
    from ui_api.read_model import study_state

    session = _session(dtxsid)
    state = study_state(dtxsid)
    report = _read(session / "animal_report.json")
    report = report if isinstance(report, dict) else None
    checked = _read(session / "validation_report.json")
    structure = checked.get("study_structure") if isinstance(checked, dict) else None
    structure = structure if isinstance(structure, dict) else None
    left_out = _left_out(session)

    if report is None:
        animals, samples, groups, assays, problems = [], [], [], [], []
    else:
        animals, samples = _animals_and_samples(report, structure)
        groups = _groups(animals)
        assays = _assays(animals, samples, report, groups)
        problems = [_problem_say(one) for one in report.get("consistency_issues") or []]

    sets: dict[str, int] = {}
    for a in animals:
        name = a["set_say"] or "Set not recorded"
        sets[name] = sets.get(name, 0) + 1
    traced = sum(1 for s in samples if s["animal"])
    checklist = _checklist(dtxsid, session, state, accounted=report is not None,
                           problems=problems, samples=samples, left_out=len(left_out))
    attention = [c for c in checklist if c["state"] != "ok"]
    if report is None:
        say = ("The animals have not been accounted for yet. That is done when the "
               "study's files are combined.")
    elif attention:
        say = (f"{len(attention)} thing{'' if len(attention) == 1 else 's'} to look at "
               "before the analysis is run.")
    else:
        say = "Nothing was found that needs a look before the analysis is run."

    return {
        "id": dtxsid,
        "phase": state.get("phase"),
        "accounted": report is not None,
        "say": say,
        "gate_say": GATE_SAY,
        "next": (state.get("stands") or {}).get("next"),
        "study_number": (structure or {}).get("study_number") or (report or {}).get("study_number"),
        "dose_unit": (structure or {}).get("dose_unit"),
        "summary": {
            "animals": len(animals),
            "sets": [{"set": k, "animals": n} for k, n in sorted(sets.items())],
            "samples": len(samples),
            "samples_traced": traced,
            "from_workbooks": bool((structure or {}).get("animals")),
            # What the accounting's own total counts, when it is not the animals.
            "recorded_total": (report or {}).get("total_animals"),
        },
        "groups": groups,
        "assays": assays,
        "animals": animals,
        "samples_untraced": [s["name"] for s in samples if not s["animal"]],
        "problems": problems,
        "left_out": left_out,
        "checklist": checklist,
    }


__all__ = ["data_review", "StudyRefusal"]
