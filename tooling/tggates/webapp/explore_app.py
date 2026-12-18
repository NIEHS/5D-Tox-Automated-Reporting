"""tooling/tggates/webapp/explore_app.py: the Open TG-GATEs data itself, for the pages in explore/.

What a toxicologist asks of the data set, as addresses (each appears at explore/api/...):

    overview                    what there is: compounds, their tests, the endpoints, a few numbers per compound
    test, test/animals, animal  one compound in one kind of test: design, weights, clinical pathology, histopathology
    endpoint                    one endpoint across all compounds
    findings, finding           one histopathology finding across all compounds
    genes, gene, test/genes, test/gene, similar, pair, track, track/points
                                gene expression (explore_genes.py)

Everything is read from the store made by build_explore_store.py (explore_store.py); a request
writes nothing.  The numbers: a change is that of a group's mean against the mean of the control
group of the same test and time point; p is Welch's t test of the two groups, not adjusted for
the number of comparisons.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter

from . import explore_genes
from .explore_store import CHIPS, IN_VIVO, KINDS, LEVELS, SYSTEMS, records, refuse, reply, store, warm_in_background

router = APIRouter()
router.include_router(explore_genes.router)

GRADES = ["P", "MINIMAL", "SLIGHT", "MODERATE", "SEVERE"]
GRADE_WORDS = {"P": "present, no grade", "MINIMAL": "minimal", "SLIGHT": "slight", "MODERATE": "moderate", "SEVERE": "severe"}


def number(value, digits: int = 3):
    """A number as it is shown: a few significant digits; None when missing."""
    if value is None or not np.isfinite(value):
        return None
    return float(f"{float(value):.{digits}g}")


def columns(kinds: list[str], with_control: bool) -> list[dict]:
    levels = LEVELS if with_control else LEVELS[1:]
    return [{"kind": k, "time": t, "level": lvl} for k in kinds for t in KINDS[k]["times"] for lvl in levels]


def grid(frame: pd.DataFrame, kinds: list[str], values: list[str], with_control: bool = False) -> dict:
    """Compounds down, (kind of test, time point, dose level) across.  ``frame`` has one row per
    group: COMPOUND_NAME, KIND, SACRIFICE_PERIOD, DOSE_LEVEL, the ``values`` and TEXT (what the cell says)."""
    cols = columns(kinds, with_control)
    at = {(c["kind"], c["time"], c["level"]): i for i, c in enumerate(cols)}
    names = sorted(frame.COMPOUND_NAME.unique(), key=str.lower)
    row = {name: i for i, name in enumerate(names)}
    out = {v: np.full((len(names), len(cols)), np.nan) for v in values}
    text = [[None] * len(cols) for _ in names]
    fields = ["COMPOUND_NAME", "KIND", "SACRIFICE_PERIOD", "DOSE_LEVEL", "TEXT", *values]
    for record in frame[fields].itertuples(index=False):
        j = at.get((record[1], record[2], record[3]))
        if j is None:
            continue
        i = row[record[0]]
        text[i][j] = record[4]
        for k, v in enumerate(values):
            out[v][i, j] = record[5 + k]
    return {"cols": cols, "rows": names, "values": {v: np.round(m, 4) for v, m in out.items()}, "text": text}


# ── what there is ────────────────────────────────────────────────────────────

@router.get("/api/warm")
def warm():
    return reply(warm_in_background())


@router.get("/api/overview")
def overview():
    tests, summary = store.tests, store.compounds
    compounds = []
    for name, t in tests.groupby("COMPOUND_NAME"):
        row = {k.lower(): v for k, v in records(summary.loc[[name]])[0].items()}
        row["tests"] = [{"exp": r.EXP_ID, "kind": r.KIND, "route": r.ROUTE, "unit": r.DOSE_UNIT,
                         "doses": [r.DOSE_LOW, r.DOSE_MIDDLE, r.DOSE_HIGH], "arrays": r.ARRAYS, "animals": int(r.SAMPLES)}
                        for r in t.itertuples()]
        compounds.append(row)
    compounds.sort(key=lambda c: c["compound_name"].lower())
    animals = store.animals
    return reply({
        "meta": store.meta, "compounds": compounds,
        "kinds": [{"key": k, **v, "tests": int((tests.KIND == k).sum())} for k, v in KINDS.items()],
        "systems": [{"key": k, **v, "conditions": len(store.conds[k])} for k, v in SYSTEMS.items()],
        "chips": CHIPS, "levels": LEVELS,
        "endpoints": [{k.lower(): v for k, v in e.items()} for e in records(store.endpoints)],
        "counts": {"animals": int(animals.KIND.str.contains("in_vivo").sum()),
                   "cultures": int(animals.KIND.str.contains("in_vitro").sum()),
                   "died": int(animals.DEAD.sum()), "findings": len(store.pathology_animals)},
    })


# ── one compound in one kind of test ─────────────────────────────────────────

def the_test(exp: str) -> pd.Series:
    if exp not in store.tests.index:
        raise refuse(f"No test {exp}.")
    return store.tests.loc[exp]


def by_day(frame: pd.DataFrame | None) -> list[dict]:
    """Mean, SD and n of a value by dose level and study day, over every animal still on study."""
    if frame is None or frame.empty:
        return []
    g = frame.groupby(["DOSE_LEVEL", "DAY"]).VALUE.agg(["mean", "std", "count"]).reset_index()
    return [{"level": r.DOSE_LEVEL, "day": int(r.DAY), "mean": number(r["mean"], 5), "sd": number(r["std"]), "n": int(r["count"])}
            for _, r in g.iterrows()]


@router.get("/api/test")
def test(exp: str):
    t = the_test(exp)
    groups = store.groups.loc[exp].reset_index().sort_values(["HOURS", "DOSE_LEVEL"], key=lambda s: s.map(
        lambda v: LEVELS.index(v) if v in LEVELS else v))
    design = [{"group": g.GROUP_ID, "time": g.SACRIFICE_PERIOD, "level": g.DOSE_LEVEL, "dose": g.DOSE, "n": int(g.N),
               "died": int(g.DIED), "liver_arrays": int(g.LIVER_ARRAYS), "kidney_arrays": int(g.KIDNEY_ARRAYS)}
              for g in groups.itertuples()]

    apical = []
    values = store.apical_by_test.get(exp)
    if values is not None:
        for key, rows in values.groupby("ENDPOINT", sort=False):
            e = store.endpoints.loc[key]
            cells = {r.GROUP_ID: [int(r.N), number(r.MEAN, 5), number(r.SD), number(r.LOG2_RATIO, 4), number(r.PERCENT_CHANGE, 4),
                                  number(r.P_WELCH, 2)] for r in rows.itertuples()}
            apical.append({"key": key, "name": e.NAME, "full_name": e.FULL_NAME, "unit": e.UNIT, "kind": e.KIND, "cells": cells})

    p = store.pathology_groups
    p = p[p.EXP_ID == exp]
    pathology = []
    for (organ, finding, topography), rows in p.groupby(["ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"]):
        cells = {r.GROUP_ID: {"with": int(r.WITH_FINDING), "examined": int(r.EXAMINED), "severity": r.MEAN_SEVERITY,
                              "spontaneous": int(r.SPONTANEOUS), "grades": [int(getattr(r, g)) for g in GRADES]}
                 for r in rows.itertuples()}
        dosed = rows[rows.DOSE_LEVEL != "Control"]
        pathology.append({"organ": organ, "finding": finding, "topography": topography, "cells": cells,
                          "dosed": int(dosed.WITH_FINDING.sum()), "control": int(rows.WITH_FINDING.sum() - dosed.WITH_FINDING.sum())})
    pathology.sort(key=lambda f: (f["organ"] != "Liver", -f["dosed"], f["finding"]))

    organs = [o for o in ("Liver", "Kidney") if f"{o} " in t.ARRAYS]
    return reply({
        "exp": exp, "compound": t.COMPOUND_NAME, "abbreviation": t.COMPOUND_ABBREVIATION, "kind": t.KIND,
        "kind_label": KINDS[t.KIND]["label"], "route": t.ROUTE, "unit": t.DOSE_UNIT, "times": KINDS[t.KIND]["times"],
        "in_vivo": t.KIND in IN_VIVO, "organs": organs,
        "systems": {o: next(k for k, s in SYSTEMS.items() if t.KIND in s["kinds"] and s["organ"] == o) for o in organs},
        "design": design, "apical": apical, "pathology": pathology,
        "body_weight": by_day(store.body_weight.get(exp)), "food": by_day(store.food.get(exp)),
    })


@router.get("/api/test/animals")
def test_animals(exp: str, endpoint: str):
    """Every animal of a test with its value of one endpoint (or its body weight by day: endpoint 'body_weight')."""
    the_test(exp)
    animals = store.animals_by_test[exp]
    if endpoint in ("body_weight", "food"):
        frame = (store.body_weight if endpoint == "body_weight" else store.food).get(exp)
        rows = [] if frame is None else [{"sample": r.SAMPLE, "level": r.DOSE_LEVEL, "time": r.SACRIFICE_PERIOD,
                                         "day": int(r.DAY), "value": r.VALUE} for r in frame.itertuples()]
        return reply({"rows": rows})
    if endpoint not in store.endpoints.index:
        raise refuse(f"No endpoint {endpoint}.")
    values = store.apical_animals[endpoint].reindex(animals.index)
    e = store.endpoints.loc[endpoint]
    rows = [{"sample": a.SAMPLE, "group": a.GROUP_ID, "time": a.SACRIFICE_PERIOD, "level": a.DOSE_LEVEL, "dose": a.DOSE,
             "arrays": a.ARRAYS, "died": bool(a.DEAD), "value": None if pd.isna(v) else float(v)}
            for a, v in zip(animals.itertuples(), values)]
    return reply({"endpoint": {"key": endpoint, "name": e.NAME, "full_name": e.FULL_NAME, "unit": e.UNIT, "source": e.SOURCE},
                  "rows": rows})


@router.get("/api/animal")
def animal(sample: str):
    """Everything recorded for one animal (or culture sample)."""
    if sample not in store.animals.index:
        raise refuse(f"No animal {sample}.")
    a = store.animals.loc[sample]
    values = store.apical_animals.loc[sample]
    groups = store.apical_by_test.get(a.EXP_ID)
    control = {} if groups is None else groups[groups.GROUP_ID == a.GROUP_ID].set_index("ENDPOINT")[["CONTROL_MEAN", "CONTROL_SD", "MEAN"]].to_dict("index")
    measured = []
    for key, value in values.items():
        if pd.isna(value):
            continue
        e, c = store.endpoints.loc[key], control.get(key, {})
        measured.append({"key": key, "name": e.NAME, "full_name": e.FULL_NAME, "unit": e.UNIT, "kind": e.KIND, "value": float(value),
                         "group_mean": number(c.get("MEAN"), 5), "control_mean": number(c.get("CONTROL_MEAN"), 5),
                         "control_sd": number(c.get("CONTROL_SD"))})
    p = store.pathology_animals
    findings = [{"organ": r.ORGAN, "finding": r.FINDING_TYPE, "topography": r.TOPOGRAPHY_TYPE, "grade": r.GRADE_TYPE,
                 "spontaneous": r.SP_FLG == "true"} for r in p[p.SAMPLE == sample].itertuples()]
    weights = store.body_weight.get(a.EXP_ID)
    weights = [] if weights is None else [{"day": int(r.DAY), "value": r.VALUE} for r in weights[weights.SAMPLE == sample].itertuples()]
    arrays = []
    for chip in CHIPS:
        table = store.arrays[chip]
        arrays += [{"barcode": r.BARCODE, "organ": r.ORGAN, "chip": CHIPS[chip]} for r in table[table.SAMPLE == sample].itertuples()]
    return reply({"sample": sample, "exp": a.EXP_ID, "group": a.GROUP_ID, "compound": a.COMPOUND_NAME, "kind": a.KIND,
                  "kind_label": KINDS[a.KIND]["label"], "time": a.SACRIFICE_PERIOD, "level": a.DOSE_LEVEL, "dose": a.DOSE,
                  "unit": a.DOSE_UNIT, "route": a.ROUTE, "strain": a.STRAIN_TYPE, "sex": a.SEX_TYPE, "age_weeks": a.AGE_WEEKS,
                  "died": bool(a.DEAD), "measured": measured, "findings": findings, "body_weight": weights, "arrays": arrays})


# ── one endpoint across all compounds ────────────────────────────────────────

@router.get("/api/endpoint")
def endpoint(key: str):
    if key not in store.endpoints.index:
        raise refuse(f"No endpoint {key}.")
    e = store.endpoints.loc[key]
    frame = store.apical_by_endpoint[key]
    frame = frame[frame.DOSE_LEVEL != "Control"].copy()
    kinds = [k for k in KINDS if (frame.KIND == k).any()]
    unit = f" {e.UNIT}" if e.UNIT else ""
    frame["TEXT"] = [
        f"{r.DOSE} {r.DOSE_UNIT}: mean {r.MEAN:.4g}{unit} (n {r.N}) against control {r.CONTROL_MEAN:.4g}{unit} (n {r.CONTROL_N:.0f})"
        + (f"; {r.PERCENT_CHANGE:+.0f}%" if pd.notna(r.PERCENT_CHANGE) else "")
        + (f"; p {r.P_WELCH:.2g}" if pd.notna(r.P_WELCH) else "")
        for r in frame.itertuples()]
    out = grid(frame, kinds, ["LOG2_RATIO", "PERCENT_CHANGE", "P_WELCH", "MEAN"])
    out["endpoint"] = {"key": key, "name": e.NAME, "full_name": e.FULL_NAME, "unit": e.UNIT, "kind": e.KIND, "source": e.SOURCE}
    return reply(out)


# ── one finding across all compounds ─────────────────────────────────────────

def finding_groups(organ: str, finding: str, topography: str | None = None) -> pd.DataFrame:
    """One row per group with the finding: animals with it (at any site unless one is named), their
    highest grades, and the group's design."""
    p = store.pathology_animals
    p = p[(p.ORGAN == organ) & (p.FINDING_TYPE == finding)]
    if topography is not None:
        p = p[p.TOPOGRAPHY_TYPE == topography]
    if p.empty:
        raise refuse(f"No record of {finding} in the {organ.lower()}.")
    worst = p.sort_values("SCORE").drop_duplicates("SAMPLE", keep="last")
    worst = worst.assign(GRADE=worst.GRADE_TYPE.str.upper(), SPONT=(worst.SP_FLG == "true").astype(int))
    g = worst.groupby(["EXP_ID", "GROUP_ID"]).agg(WITH=("SAMPLE", "size"), SCORE=("SCORE", "sum"), SPONT=("SPONT", "sum"),
                                                  **{grade: ("GRADE", lambda s, grade=grade: int((s == grade).sum())) for grade in GRADES})
    g = g.join(store.groups[["KIND", "COMPOUND_NAME", "SACRIFICE_PERIOD", "DOSE_LEVEL", "DOSE", "DOSE_UNIT", "N", "DIED"]])
    g["EXAMINED"] = g.N - g.DIED
    g["INCIDENCE"] = g.WITH / g.EXAMINED
    g["SEVERITY"] = g.SCORE / g.EXAMINED
    return g.reset_index()


@router.get("/api/findings")
def findings():
    p = store.pathology_animals
    dosed = p.DOSE_LEVEL != "Control"
    rows = []
    for (organ, finding), part in p.groupby(["ORGAN", "FINDING_TYPE"]):
        d = part[dosed.loc[part.index]]
        rows.append({"organ": organ, "finding": finding, "animals_dosed": int(d.SAMPLE.nunique()),
                     "animals_control": int(part.SAMPLE.nunique() - d.SAMPLE.nunique()),
                     "compounds": int(d.COMPOUND_NAME.nunique()),
                     "spontaneous": int(part[part.SP_FLG == "true"].SAMPLE.nunique()),
                     "worst": max(part.GRADE_TYPE, key=lambda g: GRADES.index(g.upper())),
                     "topographies": sorted(t for t in part.TOPOGRAPHY_TYPE.unique() if t)})
    rows.sort(key=lambda r: (r["organ"] != "Liver", -r["animals_dosed"]))
    return reply({"findings": rows})


@router.get("/api/finding")
def finding(organ: str, finding: str, topography: str | None = None):
    g = finding_groups(organ, finding, topography or None)
    g["TEXT"] = [
        f"{r.DOSE} {r.DOSE_UNIT}: {r.WITH} of {r.EXAMINED} examined: "
        + ", ".join(f"{GRADE_WORDS[grade]} {getattr(r, grade)}" for grade in GRADES if getattr(r, grade))
        + (f"; {r.SPONT} judged spontaneous" if r.SPONT else "") + (f"; {r.DIED} died, not examined" if r.DIED else "")
        for r in g.itertuples()]
    out = grid(g, IN_VIVO, ["INCIDENCE", "SEVERITY", "WITH"], with_control=True)
    # a group with no record of the finding had none of it: 0, where the compound has that group at all
    groups = store.groups[store.groups.KIND.isin(IN_VIVO) & store.groups.COMPOUND_NAME.isin(out["rows"])]
    at = {(c["kind"], c["time"], c["level"]): i for i, c in enumerate(out["cols"])}
    row = {name: i for i, name in enumerate(out["rows"])}
    for r in groups.itertuples():
        i, j = row[r.COMPOUND_NAME], at[(r.KIND, r.SACRIFICE_PERIOD, r.DOSE_LEVEL)]
        if out["text"][i][j] is None:
            examined = int(r.N - r.DIED)
            out["text"][i][j] = f"{r.DOSE} {r.DOSE_UNIT}: 0 of {examined} examined" + (f"; {int(r.DIED)} died, not examined" if r.DIED else "")
            for v in out["values"].values():
                v[i, j] = 0 if examined else np.nan
    p = store.pathology_animals
    p = p[(p.ORGAN == organ) & (p.FINDING_TYPE == finding)]
    out["finding"] = {"organ": organ, "finding": finding, "topography": topography or "",
                      "topographies": [{"name": t, "animals": int(n)} for t, n in p.groupby("TOPOGRAPHY_TYPE").SAMPLE.nunique().items()]}
    return reply(out)
