"""tooling/tggates/webapp/explore_genes.py: the gene expression of Open TG-GATEs, for the pages in explore/.

    genes          find a gene (symbol, name, probe set) on either array
    gene           one probe set across all compounds, time points and dose levels
    test/genes     the probe sets that change most in one test
    test/gene      one probe set in one test, array by array, beside an endpoint of the same animals
    similar        the conditions whose response looks like that of one condition
    pair           two conditions against each other, probe set by probe set
    track          the probe sets whose response follows an endpoint, a finding or another gene across conditions
    track/points   one of those, group by group or animal by animal

A "condition" is one dosed group of one test: a compound, an organ, a time point and a dose level.
Its number for a probe set is the log2 ratio of the group's mean to the mean of the control group
of the same test and time point (RMA; the difference of the two means of log2 values).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from fastapi import APIRouter

from .explore_store import CHIPS, KINDS, LEVELS, SYSTEMS, refuse, reply, store

router = APIRouter()


def cond_text(conds: pd.DataFrame) -> list[str]:
    return [f"{c.DOSE} {c.DOSE_UNIT}: {c.N} arrays against {c.N_CONTROL} control arrays" for c in conds.itertuples()]


def cond_dict(c) -> dict:
    return {"col": int(c.COL), "exp": c.EXP_ID, "compound": c.COMPOUND_NAME, "kind": c.KIND, "kind_short": KINDS[c.KIND]["short"],
            "time": c.SACRIFICE_PERIOD, "level": c.DOSE_LEVEL, "dose": c.DOSE, "unit": c.DOSE_UNIT, "n": int(c.N),
            "n_control": int(c.N_CONTROL)}


# ── finding a gene; one gene everywhere ──────────────────────────────────────

@router.get("/api/genes")
def genes(q: str, limit: int = 40):
    q = q.strip()
    if not q:
        return reply({"genes": []})
    upper, lower, found = q.upper(), q.lower(), []
    for chip, g in store.genes.items():
        rank = np.full(len(g), 9)
        rank[g.NAME_LOWER.str.contains(lower, regex=False).to_numpy()] = 4
        rank[g.SYMBOL_UPPER.str.contains(upper, regex=False).to_numpy()] = 3
        rank[g.SYMBOL_UPPER.str.startswith(upper).to_numpy()] = 2
        rank[(g.SYMBOL_UPPER == upper).to_numpy() | (g.PROBE == lower).to_numpy() | (g.ENTREZ == q).to_numpy()] = 1
        hits = np.flatnonzero(rank < 9)
        found += [(rank[i], len(g.SYMBOL.iat[i]), chip != "rat", g.SYMBOL.iat[i], i, chip) for i in hits]
    found.sort()
    return reply({"genes": [store.gene_of(chip, i) for *_, i, chip in found[:limit]], "found": len(found)})


@router.get("/api/gene")
def gene(chip: str, probe: str):
    from .explore_app import grid

    row = store.probe(chip, probe)
    info = store.gene_of(chip, row)
    systems = []
    for key, system in SYSTEMS.items():
        if system["chip"] != chip:
            continue
        conds = store.conds[key].copy()
        conds["RATIO"] = store.ratio(key)[row]
        conds["TEXT"] = cond_text(conds)
        systems.append({"key": key, "label": system["label"], **grid(conds, system["kinds"], ["RATIO"])})
    g = store.genes[chip]
    same = g[(g.SYMBOL == info["symbol"]) & (g.PROBE != probe)] if info["symbol"] else g.iloc[:0]
    other_chip = "human" if chip == "rat" else "rat"
    o = store.genes[other_chip]
    symbols = {s.upper() for s in info["symbol"].split(" /// ") if s}
    other = o[o.SYMBOL_UPPER.isin(symbols)]
    return reply({"gene": info, "chip_name": CHIPS[chip], "systems": systems,
                  "same_gene": [store.gene_of(chip, i) for i in same.index[:12]],
                  "other_species": [store.gene_of(other_chip, i) for i in other.index[:12]]})


# ── one test ─────────────────────────────────────────────────────────────────

def test_conds(exp: str, organ: str) -> tuple[str, pd.DataFrame]:
    if exp not in store.tests.index:
        raise refuse(f"No test {exp}.")
    kind = store.tests.loc[exp].KIND
    system = next((k for k, s in SYSTEMS.items() if kind in s["kinds"] and s["organ"] == organ), None)
    if system is None:
        raise refuse(f"No {organ.lower()} arrays in this kind of test.")
    conds = store.conds[system]
    conds = conds[conds.EXP_ID == exp]
    if conds.empty:
        raise refuse(f"No {organ.lower()} arrays with a control for test {exp}.")
    conds = conds.assign(LEVEL_NO=conds.DOSE_LEVEL.map(LEVELS.index)).sort_values(["HOURS", "LEVEL_NO"])
    return system, conds


@router.get("/api/test/genes")
def test_genes(exp: str, organ: str = "Liver", n: int = 40, by: str = "max", direction: str = "both", clear: int = 1):
    """The probe sets of a test that change most: by the largest change in any of its conditions
    (by=max), or in one condition (by=<its column>).  With ``clear``, a condition counts only where
    every dosed array lies beyond every control array of the same time point (all above, or all below),
    and over all conditions a probe set is ranked by its second largest such change in one direction."""
    system, conds = test_conds(exp, organ)
    chip = SYSTEMS[system]["chip"]
    values = store.ratio(system)[:, conds.COL.to_numpy()]
    chosen = np.arange(len(conds)) if by == "max" else np.array([list(conds.COL).index(int(by))])
    pick = values[:, chosen].copy()
    if clear:
        table = store.arrays[chip]
        cols = table[(table.EXP_ID == exp) & (table.ORGAN == organ)]
        data = np.asarray(store.expr[chip][:, cols.COL.min():cols.COL.max() + 1])
        at = cols.COL.to_numpy() - cols.COL.min()
        for k, j in enumerate(chosen):
            c = conds.iloc[j]
            dosed = data[:, at[(cols.GROUP_ID == c.GROUP_ID).to_numpy()]]
            control = data[:, at[(cols.GROUP_ID == c.CONTROL_GROUP_ID).to_numpy()]]
            apart = (dosed.min(axis=1) > control.max(axis=1)) | (dosed.max(axis=1) < control.min(axis=1))
            pick[~apart, k] = 0
    # over all conditions with ``clear``: the second largest change counts, so that a gene which differs
    # between individual rats whatever the dose does not come first by one chance split of six animals
    second = clear and pick.shape[1] > 1
    ordered = np.sort(pick, axis=1)
    up = ordered[:, -2 if second else -1]
    down = -ordered[:, 1 if second else 0]
    score = up if direction == "up" else down if direction == "down" else np.maximum(up, down)
    n = max(1, min(n, 500))
    top = np.argpartition(-score, n)[:n]
    top = top[np.argsort(-score[top])]
    top = top[score[top] > 0]
    return reply({"system": system, "chip": chip, "conds": [cond_dict(c) for c in conds.itertuples()],
                  "genes": [{**store.gene_of(chip, int(i)), "values": np.round(values[i], 3)} for i in top]})


@router.get("/api/test/gene")
def test_gene(exp: str, probe: str, organ: str = "Liver", endpoint: str | None = None):
    """One probe set in one test: the value of every array, and beside it the same animal's endpoint."""
    system, _ = test_conds(exp, organ)
    chip = SYSTEMS[system]["chip"]
    row = store.probe(chip, probe)
    table = store.arrays[chip]
    cols = table[(table.EXP_ID == exp) & (table.ORGAN == organ)]
    values = np.asarray(store.expr[chip][row, cols.COL.to_numpy()])
    control = pd.Series(values, index=cols.index)[cols.DOSE_LEVEL == "Control"].groupby(cols.SACRIFICE_PERIOD).mean()
    apical = None
    if endpoint:
        if endpoint not in store.endpoints.index:
            raise refuse(f"No endpoint {endpoint}.")
        apical = store.apical_animals[endpoint].reindex(cols.SAMPLE).to_numpy()
    rows = []
    for k, a in enumerate(cols.itertuples()):
        base = control.get(a.SACRIFICE_PERIOD)
        rows.append({"sample": a.SAMPLE, "barcode": a.BARCODE, "time": a.SACRIFICE_PERIOD, "level": a.DOSE_LEVEL, "dose": a.DOSE,
                     "value": round(float(values[k]), 4), "log2_ratio": None if base is None else round(float(values[k] - base), 4),
                     "endpoint": None if apical is None or np.isnan(apical[k]) else float(apical[k])})
    e = store.endpoints.loc[endpoint] if endpoint else None
    return reply({"gene": store.gene_of(chip, row), "organ": organ, "unit": store.tests.loc[exp].DOSE_UNIT, "rows": rows,
                  "times": KINDS[store.tests.loc[exp].KIND]["times"],
                  "endpoint": None if e is None else {"key": endpoint, "name": e.NAME, "unit": e.UNIT}})


# ── conditions that look alike ───────────────────────────────────────────────

@lru_cache(maxsize=8)
def column_stats(system: str) -> tuple[np.ndarray, np.ndarray]:
    matrix = store.ratio(system)
    return matrix.mean(axis=0), matrix.std(axis=0)


@router.get("/api/similar")
def similar(system: str, exp: str, time: str, level: str, probes: int = 500, n: int = 40):
    """Pearson r between one condition and every other of the same set of arrays, over the
    ``probes`` probe sets that change most in the condition asked about (0: over all of them)."""
    store.system(system)
    conds = store.conds[system]
    hit = conds[(conds.EXP_ID == exp) & (conds.SACRIFICE_PERIOD == time) & (conds.DOSE_LEVEL == level)]
    if hit.empty:
        raise refuse("No arrays for that test, time point and dose level.")
    col = int(hit.COL.iloc[0])
    matrix = store.ratio(system)
    query = matrix[:, col]
    if probes and probes < len(query):
        rows = np.argpartition(-np.abs(query), probes)[:probes]
        part = matrix[rows]
        q = query[rows] - query[rows].mean()
        centered = part - part.mean(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = (q @ centered) / np.sqrt((q @ q) * np.einsum("ij,ij->j", centered, centered))
    else:
        mean, sd = column_stats(system)
        q = query - query.mean()
        with np.errstate(divide="ignore", invalid="ignore"):
            r = (q @ matrix) / (len(q) * sd * query.std())
    r = np.nan_to_num(r, nan=-2.0)
    r[col] = -2
    order = np.argsort(-r)
    top = [{**cond_dict(conds.iloc[i]), "r": round(float(r[i]), 3)} for i in order[:max(1, min(n, 200))]]
    # the most alike condition of every other compound
    best = pd.DataFrame({"compound": conds.COMPOUND_NAME, "r": r, "i": np.arange(len(r))})
    best = best[(best.compound != hit.COMPOUND_NAME.iloc[0]) & (best.r > -2)].sort_values("r", ascending=False).drop_duplicates("compound")
    by_compound = [{**cond_dict(conds.iloc[int(b.i)]), "r": round(float(b.r), 3)} for b in best.head(25).itertuples()]
    query_changed = int((np.abs(query) >= 1).sum())
    return reply({"query": {**cond_dict(hit.iloc[0]), "changed_2fold": query_changed}, "probes": probes or len(query),
                  "similar": top, "by_compound": by_compound})


@router.get("/api/pair")
def pair(system: str, a: int, b: int, probes: int = 1500):
    """Two conditions, probe set by probe set: the ``probes`` that change most in either."""
    chip = store.system(system)["chip"]
    conds, matrix = store.conds[system], store.ratio(system)
    if not (0 <= a < len(conds) and 0 <= b < len(conds)):
        raise refuse("No such condition.")
    x, y = matrix[:, a], matrix[:, b]
    score = np.maximum(np.abs(x), np.abs(y))
    rows = np.argpartition(-score, probes)[:probes]
    g = store.genes[chip]
    return reply({"a": cond_dict(conds.iloc[a]), "b": cond_dict(conds.iloc[b]), "x": np.round(x[rows], 3), "y": np.round(y[rows], 3),
                  "probe": g.PROBE.to_numpy()[rows].tolist(), "symbol": g.SYMBOL.to_numpy()[rows].tolist(),
                  "r_all": round(float(np.corrcoef(x, y)[0, 1]), 3)})


# ── genes that follow an endpoint, a finding or another gene ─────────────────

def what_is_followed(system: str, kind: str, key: str, organ: str, finding: str, probe: str) -> tuple[np.ndarray, dict]:
    """The value of every condition of ``system`` for what the genes are held against."""
    from .explore_app import finding_groups

    chip = store.system(system)["chip"]
    conds = store.conds[system]
    pairs = pd.MultiIndex.from_frame(conds[["EXP_ID", "GROUP_ID"]])
    if kind == "endpoint":
        if key not in store.endpoints.index:
            raise refuse(f"No endpoint {key}.")
        e = store.endpoints.loc[key]
        values = store.apical_by_endpoint[key].set_index(["EXP_ID", "GROUP_ID"]).LOG2_RATIO.reindex(pairs).to_numpy()
        return values, {"kind": kind, "label": f"{e.NAME}", "axis": f"{e.NAME}: log2 ratio of the group mean to the control mean",
                        "animal_axis": f"{e.NAME}: log2 ratio of the animal's value to the control mean"}
    if kind == "finding":
        if "in vivo" not in SYSTEMS[system]["label"]:
            raise refuse("Histopathology was recorded in the animal tests only.")
        g = finding_groups(organ, finding).set_index(["EXP_ID", "GROUP_ID"])
        values = g.INCIDENCE.reindex(pairs).fillna(0).to_numpy()
        return values, {"kind": kind, "label": f"{finding} ({organ.lower()})",
                        "axis": f"{finding}, {organ.lower()}: fraction of the group's examined animals with the finding",
                        "animal_axis": f"{finding}, {organ.lower()}: the animal's grade (0 none, 1 minimal or present, 2 slight, 3 moderate, 4 severe)"}
    if kind == "gene":
        row = store.probe(chip, probe)
        info = store.gene_of(chip, row)
        name = info["symbol"] or probe
        return store.ratio(system)[row].astype(float), {"kind": kind, "label": f"{name} ({probe})", "row": row,
                                                        "axis": f"{name} ({probe}): log2 ratio to control",
                                                        "animal_axis": f"{name} ({probe}): log2 difference from the control mean"}
    raise refuse("Genes can be held against an endpoint, a finding or a gene.")


@router.get("/api/track")
def track(system: str, kind: str, key: str = "", organ: str = "", finding: str = "", probe: str = "", n: int = 30):
    """The probe sets whose log2 ratios rise and fall, across all conditions, with an endpoint's
    change, a finding's incidence, or another probe set (Pearson r)."""
    values, what = what_is_followed(system, kind, key, organ, finding, probe)
    chip = SYSTEMS[system]["chip"]
    r, used = store.correlate(system, values)
    r = np.nan_to_num(r, nan=0.0)
    if "row" in what:
        r[what["row"]] = 0
    order = np.argsort(r)
    n = max(1, min(n, 200))
    one = lambda i: {**store.gene_of(chip, int(i)), "r": round(float(r[i]), 3)}  # noqa: E731
    return reply({"system": system, "what": {k: v for k, v in what.items() if k != "row"}, "conditions": used,
                  "conditions_all": len(values), "nonzero": int(np.count_nonzero(np.nan_to_num(values))),
                  "up": [one(i) for i in order[::-1][:n]], "down": [one(i) for i in order[:n]]})


@lru_cache(maxsize=8)
def system_arrays(system: str) -> pd.DataFrame:
    """The arrays of a set, with the number of the (test, time point) each belongs to."""
    s = SYSTEMS[system]
    table = store.arrays[s["chip"]]
    part = table[table.KIND.isin(s["kinds"]) & (table.ORGAN == s["organ"])].copy()
    part["CELL"] = pd.factorize(part.EXP_ID + "|" + part.SACRIFICE_PERIOD)[0]
    return part


def from_control(system: str, row: int) -> np.ndarray:
    """Each array's log2 value less the mean of the control arrays of its test and time point."""
    arrays = system_arrays(system)
    values = np.asarray(store.expr[SYSTEMS[system]["chip"]][row, arrays.COL.to_numpy()], dtype=float)
    control = (arrays.DOSE_LEVEL == "Control").to_numpy()
    cells = arrays.CELL.to_numpy()
    size = cells.max() + 1
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = np.bincount(cells[control], values[control], size) / np.bincount(cells[control], minlength=size)
    return values - mean[cells]


@router.get("/api/track/points")
def track_points(system: str, probe: str, kind: str, key: str = "", organ: str = "", finding: str = "", other: str = "",
                 unit: str = "groups"):
    """One probe set against what it is held against: a point per dosed group, or per arrayed animal."""
    values, what = what_is_followed(system, kind, key, organ, finding, other)
    chip = SYSTEMS[system]["chip"]
    row = store.probe(chip, probe)
    info = store.gene_of(chip, row)
    name = info["symbol"] or probe
    if unit == "groups":
        conds = store.conds[system]
        y = store.ratio(system)[row]
        ok = np.isfinite(values)
        r = float(np.corrcoef(values[ok], y[ok])[0, 1]) if ok.sum() > 2 else None
        return reply({"gene": info, "what": {k: v for k, v in what.items() if k != "row"}, "unit": unit, "r": r, "n": int(ok.sum()),
                      "x": np.round(values[ok], 4), "y": np.round(y[ok], 4), "x_axis": what["axis"],
                      "y_axis": f"{name} ({probe}): log2 ratio of the group mean to the control mean",
                      "compound": conds.COMPOUND_NAME[ok].tolist(), "exp": conds.EXP_ID[ok].tolist(),
                      "level": conds.DOSE_LEVEL[ok].tolist(), "time": conds.SACRIFICE_PERIOD[ok].tolist(),
                      "dose": (conds.DOSE + " " + conds.DOSE_UNIT)[ok].tolist()})
    arrays = system_arrays(system)
    y = from_control(system, row)
    if kind == "endpoint":
        animal = store.apical_animals[key].reindex(arrays.SAMPLE).to_numpy()
        control = store.apical_by_endpoint[key].set_index(["EXP_ID", "GROUP_ID"]).CONTROL_MEAN \
            .reindex(pd.MultiIndex.from_frame(arrays[["EXP_ID", "GROUP_ID"]])).to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            x = np.where((animal > 0) & (control > 0), np.log2(animal / control), np.nan)
    elif kind == "finding":
        p = store.pathology_animals
        p = p[(p.ORGAN == organ) & (p.FINDING_TYPE == finding)]
        x = arrays.SAMPLE.map(p.groupby("SAMPLE").SCORE.max()).fillna(0).to_numpy(dtype=float)
    else:
        x = from_control(system, what["row"])
    ok = np.isfinite(x) & np.isfinite(y)
    r = float(np.corrcoef(x[ok], y[ok])[0, 1]) if ok.sum() > 2 else None
    return reply({"gene": info, "what": {k: v for k, v in what.items() if k != "row"}, "unit": unit, "r": r, "n": int(ok.sum()),
                  "x": np.round(x[ok], 4), "y": np.round(y[ok], 4), "x_axis": what["animal_axis"],
                  "y_axis": f"{name} ({probe}): log2 difference of the array from the control mean",
                  "compound": arrays.COMPOUND_NAME[ok].tolist(), "exp": arrays.EXP_ID[ok].tolist(),
                  "sample": arrays.SAMPLE[ok].tolist(), "level": arrays.DOSE_LEVEL[ok].tolist(),
                  "time": arrays.SACRIFICE_PERIOD[ok].tolist(), "dose": (arrays.DOSE + " " + arrays.DOSE_UNIT)[ok].tolist()})
