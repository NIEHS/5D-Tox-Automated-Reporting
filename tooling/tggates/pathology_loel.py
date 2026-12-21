"""tooling/tggates/pathology_loel.py: a lowest effect level for each histopathology finding, from
incidence alone, for the findings CatReg could not give a curve.

    python -I tooling/tggates/pathology_loel.py

For one test, time point, organ, finding and location, each dosed group is compared with the
control group of the SAME time point: animals with the finding (any grade) against animals
without it, by Fisher's exact test, one-sided (more in the dosed group).  The lowest effect
level of that time point is the lowest dose whose group differs at p < 0.05; for the test as
a whole it is the lowest of those over its time points.  Nothing is adjusted for the number
of comparisons.  With five animals a group, only 4 of 5 or 5 of 5 against 0 of 5 (or 5 of 5
against 1 of 5) reaches p < 0.05.

Dead animals were not examined and are left out of their groups, as for CatReg
(pathology_catreg.py, whose reading of the records this uses).

Written to <TGGATES_OUT>/index:
    pathology_pairwise.csv   every dosed group of every finding and time point: incidence, control incidence, p
    pathology_loel.csv       every finding and time point: its lowest effect level, if any

A level is called only at a dose the archive states. Some dosed groups are recorded at a dose of
0 and the diet studies at 9999; such a group can still differ from its control, and the
comparison is kept and the difference noted, but no level is called from it.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd
from scipy.stats import fisher_exact

sys.path.insert(0, str(Path(__file__).resolve().parent))
from organize import OUT, samples, time_key  # noqa: E402
from pathology_catreg import findings  # noqa: E402

ALPHA = 0.05
# The archive records some dosed groups at a dose of 0, and the diet studies at 9999: in neither
# case does it state a dose a level could be called at. 100 groups of 26 tests are at 0
# (cisplatin, aflatoxin B1, doxorubicin and others); the cholesterol diet is the 9999 one.
UNSTATED_DOSES = (0.0, 9999.0)


def dose_stated(dose: float) -> bool:
    return dose not in UNSTATED_DOSES


@lru_cache(maxsize=None)
def p_more(affected: int, n: int, control_affected: int, control_n: int) -> float:
    return float(fisher_exact([[affected, n - affected], [control_affected, control_n - control_affected]],
                              alternative="greater")[1])


def main() -> None:
    s = samples()
    s = s[s.TEST_TYPE == "in vivo"]
    kept, dead, _ = findings()
    examined = s[~s.SAMPLE.isin(dead.SAMPLE)]
    groups = {key: g for key, g in examined.groupby(["EXP_ID", "SACRIFICE_PERIOD"])}
    kept = kept.merge(examined[["SAMPLE", "SACRIFICE_PERIOD"]], on="SAMPLE", suffixes=("_P", ""))
    pairs, calls = [], []
    for (exp, time, organ, finding, where), found in kept.groupby(
            ["EXP_ID", "SACRIFICE_PERIOD", "ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"]):
        test = groups[(exp, time)]
        first = test.iloc[0]
        has = set(found.SAMPLE)
        about = {"EXP_ID": exp, "KIND": first.KIND, "COMPOUND_NAME": first.COMPOUND_NAME, "TIME_POINT": time,
                 "ORGAN": organ, "FINDING": finding, "LOCATION": where, "DOSE_UNIT": first.DOSE_UNIT}
        control = test[test.DOSE_LEVEL == "Control"]
        c_n, c_hit = len(control), int(control.SAMPLE.isin(has).sum())
        call = {**about, "CONTROL_AFFECTED": c_hit, "CONTROL_EXAMINED": c_n, "LOEL": None, "LOEL_LEVEL": "",
                "LOEL_AFFECTED": None, "LOEL_EXAMINED": None, "LOEL_P": None, "HIGHER_DOSES_ALSO": ""}
        if c_n == 0:
            call["NOTE"] = "no control group examined at this time point"
            calls.append(call)
            continue
        dosed = test[test.DOSE_LEVEL != "Control"].sort_values("DOSE_NUMBER")
        rows = []
        for _, g in dosed.groupby("GROUP_ID", sort=False):
            hit = int(g.SAMPLE.isin(has).sum())
            p = p_more(hit, len(g), c_hit, c_n)
            dose = float(g.DOSE.iloc[0])
            rows.append({**about, "DOSE_LEVEL": g.DOSE_LEVEL.iloc[0], "DOSE": dose, "AFFECTED": hit,
                         "EXAMINED": len(g), "CONTROL_AFFECTED": c_hit, "CONTROL_EXAMINED": c_n, "P": round(p, 5),
                         "DIFFERS": p < ALPHA, "DOSE_STATED": dose_stated(dose)})
        rows.sort(key=lambda r: r["DOSE"])
        pairs += rows
        # a level can only be called at a dose the archive states
        differ = [i for i, r in enumerate(rows) if r["DIFFERS"] and r["DOSE_STATED"]]
        unstated = [r for r in rows if r["DIFFERS"] and not r["DOSE_STATED"]]
        if differ:
            r = rows[differ[0]]
            above = rows[differ[0] + 1:]
            call.update(LOEL=r["DOSE"], LOEL_LEVEL=r["DOSE_LEVEL"], LOEL_AFFECTED=r["AFFECTED"], LOEL_EXAMINED=r["EXAMINED"],
                        LOEL_P=r["P"], HIGHER_DOSES_ALSO="highest dose" if not above else
                        "yes" if all(x["DIFFERS"] for x in above) else "no")
        if unstated:
            levels = ", ".join(sorted({r["DOSE_LEVEL"].lower() for r in unstated}))
            call["NOTE"] = (f"the {levels} group differs, but the archive states no dose for it"
                            + ("" if differ else "; no level is called"))
        else:
            call["NOTE"] = ""
        calls.append(call)
    index = OUT / "index"
    p, c = pd.DataFrame(pairs), pd.DataFrame(calls)
    c["T"] = c.TIME_POINT.map(time_key)
    c = c.sort_values(["COMPOUND_NAME", "KIND", "ORGAN", "FINDING", "LOCATION", "T"]).drop(columns="T")
    p.to_csv(index / "pathology_pairwise.csv", index=False)
    c.to_csv(index / "pathology_loel.csv", index=False)
    called = c[c.LOEL.notna()]
    print(f"{len(p)} dosed groups compared with their controls; {int(p.DIFFERS.sum())} differ at p < {ALPHA}")
    print(f"{int((~p.DOSE_STATED).sum())} of those comparisons are at a dose the archive does not state")
    print(f"{len(c)} findings at a time point; {len(called)} with a lowest effect level; "
          f"{int((c.NOTE != '').sum())} where a group differs at a dose the archive does not state")
    print(called.HIGHER_DOSES_ALSO.value_counts().to_string())


if __name__ == "__main__":
    main()
