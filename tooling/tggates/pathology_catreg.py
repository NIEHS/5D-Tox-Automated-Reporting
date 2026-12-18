"""tooling/tggates/pathology_catreg.py: the Open TG-GATEs histopathology, as input to EPA's CatReg,
and CatReg's results gathered into one table.

    python -I tooling/tggates/pathology_catreg.py inputs [by_time]   # the CatReg input files, and what was left out
    tooling/tggates/pathology_catreg.sh [workers] [by_time]          # runs CatReg on each of them
    python -I tooling/tggates/pathology_catreg.py collect [by_time]  # the results as tables

One fit is one test (a compound, single or repeat dose), one organ, one finding at one
location, over all the test's dose levels AND time points: severity against dose and time.
With ``by_time`` a fit is one TIME POINT of that: severity against dose alone, the unit the
other kinds of data are fitted in.  (CatReg ends a fit whose time coefficient is negative;
a lesion that appears early and resolves has one.)  The two sets are kept side by side:
``catreg/`` with ``index/catreg_*.csv``, and ``catreg_by_time/`` with ``index/catreg_by_time_*.csv``.

What the archive records, and what is made of it here:
  - a finding, per animal, with a grade: minimal, slight, moderate, severe, or "P" (present,
    no grade given).  An animal with no record of a finding did not have it: severity 0.
  - the grades of one finding in one test are numbered 1, 2, ... in their order, leaving out
    grades that never occur there (CatReg cannot estimate a level nobody has).  Which grade
    each number stands for is written with the results.
  - "P" is entered as a range, from the lowest to the highest level of that finding: present,
    at a severity that was not stated.
  - "DEAD" is not a finding.  A dead animal has no other record and was not examined: it is
    taken out of its group's count, and listed.
  - a record with no finding named is left out, and listed.
  - a finding is fitted when animals have it in at least two groups (dose level x time point)
    and at least one of those animals was treated.  The rest are listed with the reason.

Where things are (each can be set): TGGATES_OUT (default <repo>/assets/open-tggates).
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from organize import OUT, samples, table, time_key  # noqa: E402

GRADES = ["minimal", "slight", "moderate", "severe"]


def where_kept(by_time: bool) -> tuple[Path, str]:
    """Where a set of fits is kept, and the stem of its tables in index/."""
    return (OUT / "catreg_by_time", "catreg_by_time") if by_time else (OUT / "catreg", "catreg")


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")


def findings() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The pathology records that are findings; the dead animals; the records left out."""
    p = table("pathology").fillna("")
    p["SAMPLE"] = p.EXP_ID + "-" + p.GROUP_ID + "-" + p.INDIVIDUAL_ID
    dead = p[p.FINDING_TYPE == "DEAD"].drop_duplicates("SAMPLE")
    unnamed = p[p.FINDING_TYPE == ""]
    kept = p[(p.FINDING_TYPE != "DEAD") & (p.FINDING_TYPE != "")].copy()
    # the same finding recorded twice for an animal: the higher grade stands
    kept["RANK"] = kept.GRADE_TYPE.map({g: n + 1 for n, g in enumerate(GRADES)}).fillna(0)
    kept = kept.sort_values("RANK").drop_duplicates(["SAMPLE", "ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"], keep="last")
    return kept, dead, unnamed


def inputs(by_time: bool = False) -> None:
    folder, stem = where_kept(by_time)
    s = samples()
    s = s[s.TEST_TYPE == "in vivo"]
    kept, dead, unnamed = findings()
    examined = s[~s.SAMPLE.isin(dead.SAMPLE)]
    folder.mkdir(parents=True, exist_ok=True)
    (OUT / "index").mkdir(exist_ok=True)
    s[s.SAMPLE.isin(dead.SAMPLE)][["SAMPLE", "COMPOUND_NAME", "KIND", "SACRIFICE_PERIOD", "DOSE_LEVEL", "DOSE", "DOSE_UNIT"]] \
        .to_csv(OUT / "index" / "pathology_dead_animals.csv", index=False)
    unnamed[["SAMPLE", "COMPOUND_NAME", "SACRIFICE_PERIOD", "DOSE_LEVEL", "ORGAN", "GRADE_TYPE"]] \
        .to_csv(OUT / "index" / "pathology_records_without_a_finding.csv", index=False)

    units = []
    by = ["EXP_ID", "SACRIFICE_PERIOD"] if by_time else ["EXP_ID"]
    for key, found in kept.groupby([*by, "ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"]):
        exp, organ, finding, where = key[0], key[-3], key[-2], key[-1]
        test = examined[examined.EXP_ID == exp]
        if by_time:
            test = test[test.SACRIFICE_PERIOD == key[1]]
        if test.empty:
            continue
        first = test.iloc[0]
        found = found[found.SAMPLE.isin(test.SAMPLE)]
        if found.empty:
            continue
        with_dose = found.merge(test[["SAMPLE", "DOSE_LEVEL", "GROUP_ID"]], on="SAMPLE", suffixes=("_P", ""))
        groups_affected = with_dose.GROUP_ID.nunique()
        treated = int((with_dose.DOSE_LEVEL != "Control").sum())
        graded = [g for g in GRADES if (found.GRADE_TYPE == g).any()]
        levels = graded or ["present"]
        number = {g: n + 1 for n, g in enumerate(levels)}
        repeat = first.SINGLE_REPEAT_TYPE == "Repeat"
        time_name = "none" if by_time else "Day" if repeat else "Hours"
        unit = {
            "TIME_POINT": first.SACRIFICE_PERIOD if by_time else "all",
            "EXP_ID": exp, "KIND": first.KIND, "COMPOUND_NAME": first.COMPOUND_NAME, "ORGAN": organ,
            "FINDING": finding, "LOCATION": where, "DOSE_UNIT": first.DOSE_UNIT, "TIME_UNIT": "Day" if repeat else "Hours",
            "TIME_COLUMN": time_name,
            "ANIMALS_EXAMINED": len(test), "ANIMALS_AFFECTED": len(found), "TREATED_AFFECTED": treated,
            "CONTROLS_AFFECTED": len(found) - treated, "GROUPS_AFFECTED": groups_affected,
            "SEVERITY_LEVELS": "; ".join(f"{n} = {g}" for g, n in number.items()),
            "PRESENT_WITHOUT_GRADE": int((found.GRADE_TYPE == "P").sum()),
            "SPONTANEOUS": int((found.SP_FLG == "true").sum()),
        }
        if groups_affected < 2 or treated == 0:
            unit["FITTED"] = "no: " + ("only in control animals" if treated == 0 else "in one group only")
            units.append(unit)
            continue
        low = found.GRADE_TYPE.map(number).fillna(1).astype(int)
        high = found.GRADE_TYPE.map(number).fillna(len(levels)).astype(int)
        score = dict(zip(found.SAMPLE, zip(low, high)))
        rows = []
        order = test.assign(T=test.SACRIFICE_PERIOD.map(time_key)).sort_values(["T", "DOSE_NUMBER"])
        for (_, group_id), g in order.groupby(["T", "GROUP_ID"], sort=False):
            time = g.SACRIFICE_PERIOD.iloc[0].split()[0]
            counts: dict[tuple[int, int], int] = {}
            for x in g.SAMPLE:
                counts[score.get(x, (0, 0))] = counts.get(score.get(x, (0, 0)), 0) + 1
            for (lo, hi), n in sorted(counts.items()):
                rows.append([f"{exp}-{group_id}", g.DOSE_LEVEL.iloc[0], g.DOSE.iloc[0], time, lo, hi, len(g), n])
        at = "." + first.SACRIFICE_PERIOD.replace(" ", "") if by_time else ""
        name = f"{first.SLUG}.{first.KIND}.exp{exp}{at}.{organ}.{slug(finding)}" + (f".{slug(where)}" if where else "")
        path = folder / first.KIND / first.SLUG / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            # with one time point there is no time column: CatReg then fits dose alone
            keep = [0, 1, 2, 4, 5, 6, 7] if by_time else list(range(8))
            head = ["Group", "DoseLevel", "Dose", time_name, "SevLo", "SevHi", "Nsub", "Incid"]
            w.writerow([head[i] for i in keep])
            w.writerows([[r[i] for i in keep] for r in rows])
        times = sorted({r[3] for r in rows}, key=float)
        unit.update(FITTED="yes", FILE=str(path.relative_to(OUT)), TIMES=",".join(times), SEVS=len(levels))
        units.append(unit)
    done = pd.DataFrame(units)
    done.to_csv(OUT / "index" / f"{stem}_units.csv", index=False)
    print(f"{len(done)} findings in tests; {int((done.FITTED == 'yes').sum())} input files written to {folder}")
    print(done.FITTED.value_counts().to_string())
    print(f"{len(dead)} dead animals taken out of their groups; {len(unnamed)} records without a finding left out")


def number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def read_summary(path: Path) -> tuple[dict, list[dict]]:
    """CatReg's summary table: the fit, and each extra risk concentration."""
    fit: dict = {}
    ercs: list[dict] = []
    level = None
    section = ""
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.reader(f):
            cells = [c.strip() for c in row]
            if not any(cells):
                continue
            head = cells[0]
            if head.startswith("Message:"):
                fit["MESSAGE"] = " ".join(cells[1:]).strip()
            elif head.startswith("Deviance:"):
                fit["DEVIANCE"] = number(cells[1])
            elif head.startswith("Residual DF:"):
                fit["RESIDUAL_DF"] = number(cells[1])
            elif head.startswith("AIC:"):
                fit["AIC"] = number(cells[1])
            elif head in ("Coefficients:", "Variance:", "Analysis of Deviance Statistics:"):
                section = head
            elif head.startswith("*") and "ERC" in head:
                section = "ERC"
                level = re.search(r"SEV(\d+)", head)
                level = int(level.group(1)) if level else None
            elif section == "Coefficients:" and head == "" and len(cells) >= 6 and cells[1] and number(cells[2]) is not None:
                fit[f"COEF_{cells[1]}"] = number(cells[2])
                fit[f"SE_{cells[1]}"] = number(cells[3])
                fit[f"P_{cells[1]}"] = number(cells[5])
            elif section == "Analysis of Deviance Statistics:" and "Generalized R-squared" in " ".join(cells):
                fit["GENERALIZED_R2"] = number(cells[-1])
            elif section == "Analysis of Deviance Statistics:" and len(cells) > 6 and cells[1] == "Model":
                fit["MODEL_P"] = number(cells[6])
            elif section == "ERC" and head == "" and len(cells) >= 6 and number(cells[2]) is not None:
                ercs.append({"SEVERITY": level, "TIME": cells[1].split()[0], "ERC10": number(cells[2]),
                             "ERC10_LOWER": number(cells[3]), "ERC10_UPPER": number(cells[4]), "ERC10_SE": number(cells[5])})
    return fit, ercs


def collect(by_time: bool = False) -> None:
    _, stem = where_kept(by_time)
    units = pd.read_csv(OUT / "index" / f"{stem}_units.csv", dtype=str).fillna("")
    fits, ercs = [], []
    for _, unit in units[units.FITTED == "yes"].iterrows():
        base = OUT / unit.FILE.removesuffix(".csv")
        summary = Path(f"{base}_summary.csv")
        log = Path(f"{base}.status")
        said = log.read_text().strip().split("|", 1)[-1].strip() if log.exists() else "not run"
        about = {k: unit[k] for k in ("EXP_ID", "KIND", "COMPOUND_NAME", "ORGAN", "FINDING", "LOCATION", "DOSE_UNIT",
                                      "TIME_UNIT", "TIME_POINT", "ANIMALS_EXAMINED", "ANIMALS_AFFECTED", "SEVERITY_LEVELS", "FILE")}
        names = dict(pair.split(" = ") for pair in unit.SEVERITY_LEVELS.split("; "))
        fit, found = read_summary(summary) if summary.exists() else ({}, [])
        usable = [e for e in found if e["ERC10"] is not None and e["ERC10"] == e["ERC10"]]
        fits.append({**about, "RUN": said, "ERC_ROWS": len(usable), **fit})
        for e in found:
            ercs.append({**about, **e, "SEVERITY_NAME": "at least " + names.get(str(e["SEVERITY"]), "?")})
    f, e = pd.DataFrame(fits), pd.DataFrame(ercs)
    f.to_csv(OUT / "index" / f"{stem}_fits.csv", index=False)
    e.to_csv(OUT / "index" / f"{stem}_erc.csv", index=False)
    print(f"{len(f)} fits: {f.RUN.str.slice(0, 40).value_counts().head(8).to_dict()}")
    print(f"{len(e)} extra risk concentrations in index/{stem}_erc.csv")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    by_time = sys.argv[2:3] == ["by_time"]
    if what == "inputs":
        inputs(by_time)
    elif what == "collect":
        collect(by_time)
    else:
        sys.exit(__doc__)
