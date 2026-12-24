"""tooling/tggates/webapp/expression_app.py: what the gene expression pages ask for.

The pages (expression/index.html) show the benchmark dose analysis of the Open TG-GATEs gene
expression: every run (one test, in one organ, at one time point) with how many probe sets
came through each step, and one run in depth with its genes and the arrays behind one of them.
Everything is read from what ``tooling/tggates/expression_bmd.py`` wrote beside each run;
nothing is modeled or written here.  The runs take days, so the pages read the runs as they
stand: a run that has not finished is shown as not run yet.
"""
from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

from tooling.tggates.webapp.clinpath_app import clean, records
from tooling.tggates.webapp.server import OUT

router = APIRouter()
NORMALIZATION = "rma"
COUNTS = ["PROBES", "THROUGH_TREND_TEST", "THROUGH_CURVE_FIT", "WITH_A_DOSE", "USABLE"]
SAYS = ("Williams trend test at p < 0.05, then the curve fit prefilter at three standard deviations, then benchmark "
        "dose by ToxicR model averaging at a relative deviation of 50%, on RMA-normalized log2 data.")


@lru_cache(maxsize=1)
def load(tick: int) -> pd.DataFrame:
    """Every listed run with its status as it stands now. ``tick`` changes twice a minute."""
    try:
        runs = pd.read_csv(OUT / "index" / f"expression_{NORMALIZATION}_runs.csv", dtype=str)
    except FileNotFoundError:
        raise HTTPException(404, "The gene expression runs have not been listed yet.") from None
    tests = pd.read_csv(OUT / "index" / "tests.csv", dtype=str).set_index("EXP_ID")
    rows = []
    for n, run in enumerate(runs.to_dict("records")):
        status = OUT / f"{run['STEM']}.status"
        try:
            text = status.read_text().strip()
        except FileNotFoundError:
            text = ""
        # a run finished by the host batch says only "ok host" until ``expression_bmd.py reparse``
        # reads its results and writes the counts: finished, but not counted yet
        counts, waiting = {}, False
        if text.startswith("ok "):
            try:
                counts = json.loads(text[3:])
            except json.JSONDecodeError:
                waiting = True
        about = tests.loc[run["EXP_ID"]] if run["EXP_ID"] in tests.index else {}
        rows.append({"ID": n, **run, "DOSE_UNIT": about.get("DOSE_UNIT", ""), "DOSE_HIGH": about.get("DOSE_HIGH", ""),
                     "RUN": "ok" if counts or waiting else ("failed" if text else "not run yet"),
                     "WHY": ("finished by the host batch; its results have not been read in yet"
                             if waiting else "" if counts or not text else text[:300]),
                     **{c: counts.get(c) for c in COUNTS}})
    return pd.DataFrame(rows)


def runs_now() -> pd.DataFrame:
    return load(int(time.time() // 30))


@lru_cache(maxsize=2)
def genes(species: str) -> dict:
    try:
        table = pd.read_csv(OUT / "explorer" / f"genes_{species}.csv", dtype=str).fillna("")
    except FileNotFoundError:
        return {}
    return {r.PROBE: (r.SYMBOL, r.GENE_NAME) for r in table.itertuples()}


@router.get("/api/summary")
def summary():
    """How far the runs are, and what came through each step so far."""
    runs = runs_now()
    ok = runs[runs.RUN == "ok"]
    by_kind = []
    for kind, group in runs.groupby("KIND", sort=False):
        done = group[group.RUN == "ok"]
        by_kind.append({"kind": kind, "runs": len(group), "ok": len(done), "failed": int((group.RUN == "failed").sum()),
                        **{c.lower(): int(done[c].sum()) for c in COUNTS}})
    return {"says": SAYS, "normalization": NORMALIZATION, "runs": len(runs), "ok": len(ok),
            "failed": int((runs.RUN == "failed").sum()), "by_kind": by_kind,
            **{c.lower(): int(ok[c].sum()) for c in COUNTS}}


@router.get("/api/runs")
def runs():
    """Every run: one test, in one organ, at one time point."""
    return {"runs": records(runs_now().drop(columns=["INPUT", "STEM"]))}


def the_run(run_id: int) -> dict:
    runs = runs_now()
    if not 0 <= run_id < len(runs):
        raise HTTPException(404, "There is no such run.")
    return runs.iloc[run_id].to_dict()


@router.get("/api/run")
def run(id: int, every: bool = False):
    """One run in depth: the probe sets with a benchmark dose (or every one the trend test passed)."""
    about = the_run(id)
    if about["RUN"] != "ok":
        return {"about": {k: clean(v) for k, v in about.items()}, "probes": []}
    probes = pd.read_csv(OUT / f"{about['STEM']}.probes.csv.gz")
    if not every:
        probes = probes[probes.BMD.notna()]
    names = genes("human" if about["KIND"].startswith("Human") else "rat")
    probes["SYMBOL"] = probes.PROBE.map(lambda p: names.get(p, ("", ""))[0])
    probes["GENE_NAME"] = probes.PROBE.map(lambda p: names.get(p, ("", ""))[1])
    probes = probes.sort_values(["USABLE", "BMD"], ascending=[False, True])
    keep = ["PROBE", "SYMBOL", "GENE_NAME", "P", "FOLD_CHANGE", "THROUGH_CURVE_FIT", "BMD", "BMDL", "BMDU", "R_SQUARED",
            "BEST_MODEL", "ADVERSE_DIRECTION", "BMD_BMDL_RATIO", "USABLE", "NOT_USABLE_BECAUSE"]
    return {"about": {k: clean(v) for k, v in about.items() if k not in ("INPUT", "STEM")},
            "probes": records(probes[[c for c in keep if c in probes.columns]])}


@router.get("/api/probe")
def probe(id: int, probe: str):
    """The arrays behind one probe set of a run: the dose of each animal and its log2 value."""
    about = the_run(id)
    path: Path = OUT / about["INPUT"]
    animals, doses, values = [], [], None
    with open(path, encoding="utf-8") as lines:
        for line in lines:
            if line.startswith("#") or not line.strip():
                continue
            cells = line.rstrip("\n").split("\t")
            if not animals:
                animals = cells[1:]
            elif not doses:
                doses = [float(x) for x in cells[1:]]
            elif cells[0] == probe:
                values = [float(x) for x in cells[1:]]
                break
    if values is None:
        raise HTTPException(404, "This run has no such probe set.")
    return {"animals": animals, "doses": doses, "values": values}
