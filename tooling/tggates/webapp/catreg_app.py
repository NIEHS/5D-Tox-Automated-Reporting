"""tooling/tggates/webapp/catreg_app.py: what the CatReg pages ask for.

The pages (catreg/index.html) show the categorical regression of the Open TG-GATEs
histopathology: every finding in every test, whether it was fitted, how the fit came out,
and one fit in depth.  Everything is read from the tables that
``tooling/tggates/pathology_catreg.py collect`` wrote; nothing is fitted or written here.

Two sets of fits are kept side by side:
    both   severity against dose AND time, one fit per test (catreg_*.csv)
    time   severity against dose alone, one fit per time point (catreg_by_time_*.csv)

A fit is told apart by a verdict, worked out here in one place (``verdict``), in plain words.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

from tooling.tggates.webapp.server import OUT

router = APIRouter()
SETS = {"both": "catreg", "time": "catreg_by_time"}
SET_SAYS = {
    "both": "Dose and time together: one fit per test, over all its dose levels and time points",
    "time": "Dose alone: one fit per time point",
}

# why CatReg ended a fit, in plain words; matched against what it said
STOPS = [
    ("LG10CONC is negative", "no_dose", "Stopped: severity does not rise with dose"),
    ("LG10TIME is negative", "no_time", "Stopped: severity does not rise with time"),
    ("computationally singular", "singular", "Stopped: too little variation to fit"),
    ("missing value", "singular", "Stopped: too little variation to fit"),
]
VERDICTS = {
    "supported": "Dose-response supported",
    "estimate": "Estimate only: dose term not significant",
    "uninformative": "Fitted, but no usable extra risk dose",
    "no_dose": "Stopped: severity does not rise with dose",
    "no_time": "Stopped: severity does not rise with time",
    "singular": "Stopped: too little variation to fit",
    "one_group": "Not fitted: affected animals in one group only",
    "controls": "Not fitted: affected animals only among controls",
}


def clean(value):
    """A value as JSON can carry it: no NaN, no numpy types."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        return clean(value.item())
    return value


def records(frame: pd.DataFrame) -> list[dict]:
    return [{k: clean(v) for k, v in row.items()} for row in frame.to_dict("records")]


@lru_cache(maxsize=4)
def load(which: str, stamp: float) -> dict:
    """The three tables of one set, joined to the doses of each test, with a verdict per finding."""
    stem = SETS[which]
    index = OUT / "index"
    units = pd.read_csv(index / f"{stem}_units.csv", dtype={"EXP_ID": str}).fillna("")
    fits = pd.read_csv(index / f"{stem}_fits.csv", dtype={"EXP_ID": str})
    erc = pd.read_csv(index / f"{stem}_erc.csv", dtype={"EXP_ID": str})
    tests = pd.read_csv(index / "tests.csv", dtype=str).set_index("EXP_ID")
    high = pd.to_numeric(tests.DOSE_HIGH, errors="coerce").fillna(pd.to_numeric(tests.DOSE_MIDDLE, errors="coerce"))
    low = pd.to_numeric(tests.DOSE_LOW, errors="coerce").fillna(pd.to_numeric(tests.DOSE_MIDDLE, errors="coerce"))

    erc["HIGH"] = erc.EXP_ID.map(high)
    erc["IN_RANGE"] = (erc.ERC10 > 0) & (erc.ERC10 <= erc.HIGH) & (erc.ERC10_LOWER > 0)
    usable = erc[erc.IN_RANGE]
    best = usable.sort_values("ERC10").groupby("FILE").first()
    by_file = fits.set_index("FILE")

    pairs, calls = pairwise()
    called = calls[calls.LOEL.notna()] if len(calls) else calls
    keys = [*FINDING_KEY, "TIME_POINT"] if which == "time" else FINDING_KEY
    lowest = {k: g.sort_values("LOEL").iloc[0] for k, g in called.groupby(keys)} if len(called) else {}

    rows = []
    for n, unit in enumerate(units.to_dict("records")):
        row = {k: unit.get(k, "") for k in (
            "EXP_ID", "KIND", "COMPOUND_NAME", "ORGAN", "FINDING", "LOCATION", "DOSE_UNIT", "TIME_UNIT", "TIME_POINT",
            "ANIMALS_EXAMINED", "ANIMALS_AFFECTED", "TREATED_AFFECTED", "CONTROLS_AFFECTED", "GROUPS_AFFECTED",
            "SEVERITY_LEVELS", "PRESENT_WITHOUT_GRADE", "SPONTANEOUS", "FILE")}
        row["ID"] = n
        row["DOSE_LOW"], row["DOSE_HIGH"] = clean(low.get(unit["EXP_ID"])), clean(high.get(unit["EXP_ID"]))
        if unit["FITTED"] != "yes":
            row["VERDICT"] = "controls" if "control" in unit["FITTED"] else "one_group"
        else:
            fit = by_file.loc[unit["FILE"]]
            said = str(fit.RUN)
            if said == "ok":
                p = fit.get("P_LG10CONC")
                row.update(P_DOSE=clean(p), P_TIME=clean(fit.get("P_LG10TIME")), MODEL_P=clean(fit.get("MODEL_P")),
                           R2=clean(fit.get("GENERALIZED_R2")), DEVIANCE=clean(fit.get("DEVIANCE")))
                if unit["FILE"] in best.index:
                    b = best.loc[unit["FILE"]]
                    row.update(ERC10=clean(b.ERC10), ERC10_LOWER=clean(b.ERC10_LOWER), ERC10_UPPER=clean(b.ERC10_UPPER),
                               ERC_AT=str(b.TIME), ERC_SEVERITY=str(b.SEVERITY_NAME),
                               ERC_FRACTION=clean(b.ERC10 / b.HIGH))
                    row["VERDICT"] = "supported" if p == p and p < 0.05 else "estimate"
                else:
                    row["VERDICT"] = "uninformative"
            else:
                row["VERDICT"] = next((code for text, code, _ in STOPS if text in said), "singular")
                row["SAID"] = said
        at = lowest.get(tuple(unit[k] for k in keys))
        if at is not None:
            row.update(LOEL=clean(at.LOEL), LOEL_LEVEL=at.LOEL_LEVEL, LOEL_TIME=at.TIME_POINT, LOEL_P=clean(at.LOEL_P),
                       LOEL_SAYS=f"{int(at.LOEL_AFFECTED)} of {int(at.LOEL_EXAMINED)} against "
                                 f"{int(at.CONTROL_AFFECTED)} of {int(at.CONTROL_EXAMINED)} in the control")
        rows.append(row)
    return {"units": rows, "pairs": pairs, "erc": erc, "fits": by_file, "by_id": {r["ID"]: r for r in rows}}


FINDING_KEY = ["EXP_ID", "ORGAN", "FINDING", "LOCATION"]


def pairwise() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Each dosed group against its control by incidence, and the lowest effect levels called from that
    (tooling/tggates/pathology_loel.py); empty when that has not been run."""
    index = OUT / "index"
    try:
        pairs = pd.read_csv(index / "pathology_pairwise.csv", dtype={"EXP_ID": str}).fillna({"LOCATION": ""})
        calls = pd.read_csv(index / "pathology_loel.csv", dtype={"EXP_ID": str}).fillna({"LOCATION": "", "LOEL_LEVEL": ""})
    except FileNotFoundError:
        return pd.DataFrame(), pd.DataFrame()
    return pairs, calls


def data(which: str) -> dict:
    if which not in SETS:
        raise HTTPException(404, "There is no such set of fits.")
    stem = SETS[which]
    try:
        stamp = (OUT / "index" / f"{stem}_fits.csv").stat().st_mtime
    except FileNotFoundError:
        raise HTTPException(404, "The fits of this set have not been gathered yet.") from None
    return load(which, stamp)


@router.get("/api/sets")
def sets():
    """The sets of fits there are, each with its counts by verdict."""
    out = []
    for which, says in SET_SAYS.items():
        try:
            units = data(which)["units"]
        except HTTPException:
            continue
        counts: dict[str, int] = {}
        for u in units:
            counts[u["VERDICT"]] = counts.get(u["VERDICT"], 0) + 1
        out.append({"set": which, "says": says, "findings": len(units),
                    "counts": [{"verdict": v, "label": VERDICTS[v], "n": counts.get(v, 0)} for v in VERDICTS]})
    return {"sets": out, "verdicts": VERDICTS}


@router.get("/api/units")
def units(set: str = "both"):  # noqa: A002 - the name the pages use
    """Every finding of the set, fitted or not, with its verdict and its lowest usable extra risk dose."""
    return {"units": data(set)["units"]}


@router.get("/api/erc")
def erc(set: str = "both"):  # noqa: A002
    """Every extra risk dose CatReg computed, with whether it is inside the tested doses with a lower bound above zero."""
    d = data(set)
    ids = {u["FILE"]: u["ID"] for u in d["units"] if u["FILE"]}
    e = d["erc"][["FILE", "SEVERITY", "SEVERITY_NAME", "TIME", "ERC10", "ERC10_LOWER", "ERC10_UPPER", "IN_RANGE"]].copy()
    e["ID"] = e.FILE.map(ids)
    return {"erc": records(e.drop(columns=["FILE"]))}


def matrix_after(lines: list[str], head: str) -> dict:
    """A named square table of CatReg's summary file, such as the variances of the coefficients."""
    try:
        at = next(i for i, line in enumerate(lines) if line.startswith(head))
    except StopIteration:
        return {}
    names = [c.strip() for c in lines[at + 1].split(",")[2:]]
    out = {}
    for line in lines[at + 2:]:
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < 3 or not cells[1]:
            break
        out[cells[1]] = dict(zip(names, [float(c) if re.fullmatch(r"-?[\d.eE+-]+", c) else None for c in cells[2:]]))
    return out


@router.get("/api/fit")
def fit(id: int, set: str = "both"):  # noqa: A002
    """One finding in depth: what was given to CatReg, what it estimated, and what it wrote."""
    d = data(set)
    unit = d["by_id"].get(id)
    if unit is None:
        raise HTTPException(404, "There is no such finding in this set.")
    out = {"unit": unit, "verdict_label": VERDICTS[unit["VERDICT"]], "set_says": SET_SAYS[set]}
    pairs = d["pairs"]
    if len(pairs):
        mine = pairs[(pairs[FINDING_KEY] == [unit[k] for k in FINDING_KEY]).all(axis=1)]
        if set == "time":
            mine = mine[mine.TIME_POINT == unit["TIME_POINT"]]
        out["pairs"] = records(mine[["TIME_POINT", "DOSE_LEVEL", "DOSE", "AFFECTED", "EXAMINED", "CONTROL_AFFECTED",
                                     "CONTROL_EXAMINED", "P", "DIFFERS"]])
    if not unit["FILE"]:
        return out
    base = OUT / unit["FILE"]                       # a path from the units table, never from the request
    stem = str(base)[: -len(".csv")]
    out["input"] = records(pd.read_csv(base))
    row = d["fits"].loc[unit["FILE"]]
    coefficients = []
    for name in ("SEV1", "SEV2", "SEV3", "SEV4", "LG10CONC", "LG10TIME", "Gamma"):
        value = row.get(f"COEF_{name}")
        if value == value and value is not None:
            coefficients.append({"name": name, "estimate": clean(value), "se": clean(row.get(f"SE_{name}")),
                                 "p": clean(row.get(f"P_{name}"))})
    out["coefficients"] = coefficients
    out["fit"] = {k: clean(row.get(k)) for k in ("DEVIANCE", "RESIDUAL_DF", "AIC", "GENERALIZED_R2", "MODEL_P", "RUN")}
    e = d["erc"][d["erc"].FILE == unit["FILE"]]
    out["erc"] = records(e[["SEVERITY", "SEVERITY_NAME", "TIME", "ERC10", "ERC10_LOWER", "ERC10_UPPER", "ERC10_SE", "IN_RANGE"]])
    report = Path(f"{stem}.otx")
    text = report.read_text(errors="replace") if report.exists() else ""
    out["report"] = text
    out["warnings"] = [w for w in (
        "CatReg warned of extreme values while fitting; it says the results may not be accurate."
        if "extreme link scores" in text else "",
        "The background term (Gamma) is at its lower limit, 0.001: the data say nothing about a background response."
        if any(c["name"] == "Gamma" and c["estimate"] is not None and c["estimate"] <= 0.0011 for c in coefficients) else "",
    ) if w]
    summary = Path(f"{stem}_summary.csv")
    if summary.exists():
        out["variance"] = matrix_after(summary.read_text(errors="replace").splitlines(), "Variance:")
    # the same finding in the other set, to go across
    other = "time" if set == "both" else "both"
    try:
        same = [u for u in data(other)["units"] if all(u[k] == unit[k] for k in ("EXP_ID", "ORGAN", "FINDING", "LOCATION"))]
    except HTTPException:
        same = []
    out["other_set"] = {"set": other, "says": SET_SAYS[other],
                        "units": [{"ID": u["ID"], "TIME_POINT": u["TIME_POINT"], "VERDICT": u["VERDICT"],
                                   "label": VERDICTS[u["VERDICT"]]} for u in same]}
    return out
