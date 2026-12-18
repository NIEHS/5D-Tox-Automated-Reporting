"""tooling/tggates/webapp/build_explore_store.py: the store the "explore" pages read.

    .venv/bin/python -I tooling/tggates/webapp/build_explore_store.py [<open-tggates folder> [<store folder>]]

Reads <open-tggates folder> (default <repo>/assets/open-tggates): index/*.csv, source-tables/ and
normalized/rma/.  Writes everything into <store folder> (default <open-tggates folder>/explorer),
from scratch each time; nothing else is touched.  About 1.5 minutes on 48 cores (the gz tables of
normalized expression are read in parallel; the gene table takes R half a minute); the store is
about 4 GB.

What it makes:

  genes_<chip>.csv            probe set -> gene symbol, gene name, Entrez id (build_explore_genes.R),
                              in the order of the rows of the matrices below; chip is rat or human
  expr_<chip>.f32             float32, probe sets x arrays: the RMA log2 expression of every array
  expr_<chip>_arrays.csv      the columns of that matrix: barcode, animal, test, organ, time, dose level
  ratio_<system>.f32          float32, probe sets x conditions: log2 ratio of the mean of a dosed group
                              to the mean of its time-matched control (difference of mean log2 values)
  ratio_<system>_conds.csv    the columns of that matrix: test, organ, time point, dose level, counts
                              systems: rat_liver, rat_kidney (in vivo), rat_hep, human_hep (in vitro)
  animals.csv                 every animal and culture sample, with whether it died
  endpoints.csv               the measured endpoints: key, name, unit, kind
  apical_animals.csv          one row per animal, one column per endpoint
  apical_groups.csv           one row per group and endpoint: n, mean, SD, the time-matched control's,
                              log2 ratio, percent change, Welch t test p (not adjusted)
  body_weight.csv, food.csv   animal x study day, as the archive has them
  pathology_animals.csv       one row per animal and finding (the highest grade recorded stands)
  pathology_groups.csv        one row per group and finding: examined, with the finding, by grade
  compounds.csv               one row per compound: its tests and a few summary numbers
  meta.json                   when it was built, and counts
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
LEVELS = ["Control", "Low", "Middle", "High"]
GRADES = ["P", "minimal", "slight", "moderate", "severe"]
SCORE = {"P": 1, "minimal": 1, "slight": 2, "moderate": 3, "severe": 4}
KEY = ["EXP_ID", "GROUP_ID", "INDIVIDUAL_ID"]
SYSTEMS = {  # system -> (chip, kinds, organ)
    "rat_liver": ("rat", ("Rat.in_vivo.Single", "Rat.in_vivo.Repeat"), "Liver"),
    "rat_kidney": ("rat", ("Rat.in_vivo.Single", "Rat.in_vivo.Repeat"), "Kidney"),
    "rat_hep": ("rat", ("Rat.in_vitro",), "Liver"),
    "human_hep": ("human", ("Human.in_vitro",), "Liver"),
}
ENDPOINT_KINDS = [("organ_weight", "Body and organ weight"), ("biochemistry", "Clinical chemistry"),
                  ("hematology", "Hematology"), ("cell_viability", "Cell viability")]

# what the archive's short names stand for (README_e.html)
FULL_NAMES = {
    "ALP": "alkaline phosphatase", "TC": "total cholesterol", "TG": "triglyceride", "PL": "phospholipid",
    "TBIL": "total bilirubin", "DBIL": "direct bilirubin", "GLC": "glucose", "BUN": "blood urea nitrogen",
    "CRE": "creatinine", "Na": "sodium", "K": "potassium", "Cl": "chloride", "Ca": "calcium",
    "IP": "inorganic phosphorus", "TP": "total protein", "RALB": "albumin", "A/G": "albumin / globulin ratio",
    "AST": "aspartate aminotransferase", "ALT": "alanine aminotransferase", "LDH": "lactate dehydrogenase",
    "GTP": "gamma-glutamyltranspeptidase", "RBC": "red blood cell count", "Hb": "hemoglobin", "Ht": "hematocrit",
    "MCV": "mean corpuscular volume", "MCH": "mean corpuscular hemoglobin",
    "MCHC": "mean corpuscular hemoglobin concentration", "Ret": "reticulocytes", "Plat": "platelet count",
    "WBC": "white blood cell count", "Neu": "neutrophils", "Eos": "eosinophils", "Bas": "basophils",
    "Mono": "monocytes", "Lym": "lymphocytes", "PT": "prothrombin time",
    "APTT": "activated partial thromboplastin time", "Fbg": "fibrinogen",
}


def time_hours(period: str) -> float:
    number, unit = period.split()
    return float(number) * (24 if unit.startswith("day") else 1)


def source(folder: Path, name: str) -> pd.DataFrame:
    path = next((folder / "source-tables" / f"open_tggates_{name}").glob("*.csv"))
    t = pd.read_csv(path, encoding="cp932", dtype=str)
    t["SAMPLE"] = t.EXP_ID + "-" + t.GROUP_ID + "-" + t.INDIVIDUAL_ID
    return t


def read_expression(path: str) -> tuple[list[str], list[str], np.ndarray]:
    t = pd.read_csv(path, sep="\t", index_col=0, dtype={"probe_set": str})
    return list(t.index), [str(c) for c in t.columns], t.to_numpy(dtype=np.float32)


# ── gene expression ──────────────────────────────────────────────────────────

def expression(folder: Path, store: Path, arrays: pd.DataFrame) -> dict:
    counts = {}
    files = sorted((folder / "normalized" / "rma").glob("*/*.rma.tsv.gz"))
    by_chip = {"rat": [f for f in files if not f.parent.name.startswith("Human")],
               "human": [f for f in files if f.parent.name.startswith("Human")]}
    known = arrays.set_index("BARCODE")
    for chip, paths in by_chip.items():
        genes = pd.read_csv(store / f"genes_{chip}.csv", dtype=str, keep_default_na=False)
        with ProcessPoolExecutor(40) as pool:
            tables = list(pool.map(read_expression, [str(p) for p in paths], chunksize=2))
        order = list(genes.PROBE)
        columns, blocks = [], []
        for path, (probes, barcodes, values) in zip(paths, tables):
            if probes != order:  # the same probe sets in another order: put them in the gene table's
                values = pd.DataFrame(values, index=probes).loc[order].to_numpy()
            keep = [i for i, b in enumerate(barcodes) if b in known.index and b not in columns]
            columns += [barcodes[i] for i in keep]
            blocks.append(values[:, keep])
        matrix = np.ascontiguousarray(np.hstack(blocks))
        cols = known.loc[columns].reset_index()
        cols["HOURS"] = cols.SACRIFICE_PERIOD.map(time_hours)
        # put the arrays of one test, organ, time and dose level beside each other
        cols["LEVEL_NO"] = cols.DOSE_LEVEL.map(LEVELS.index)
        order_cols = cols.sort_values(["KIND", "COMPOUND_NAME", "EXP_ID", "ORGAN", "HOURS", "LEVEL_NO", "SAMPLE"]).index
        matrix, cols = np.ascontiguousarray(matrix[:, order_cols]), cols.loc[order_cols].reset_index(drop=True)
        matrix.tofile(store / f"expr_{chip}.f32")
        cols.drop(columns=["LEVEL_NO"]).to_csv(store / f"expr_{chip}_arrays.csv", index_label="COL")
        counts[f"arrays_{chip}"] = len(cols)
        counts[f"probes_{chip}"] = len(order)
        print(f"  expr_{chip}: {matrix.shape[0]} probe sets x {matrix.shape[1]} arrays", flush=True)

        for system, (sys_chip, kinds, organ) in SYSTEMS.items():
            if sys_chip != chip:
                continue
            part = cols[cols.KIND.isin(kinds) & (cols.ORGAN == organ)]
            conds, ratios = [], []
            for (kind, compound, exp, hours), cell in part.groupby(["KIND", "COMPOUND_NAME", "EXP_ID", "HOURS"], sort=True):
                control = cell[cell.DOSE_LEVEL == "Control"]
                if control.empty:
                    continue
                base = matrix[:, control.index].mean(axis=1)
                for level in LEVELS[1:]:
                    dosed = cell[cell.DOSE_LEVEL == level]
                    if dosed.empty:
                        continue
                    ratio = matrix[:, dosed.index].mean(axis=1) - base
                    first = dosed.iloc[0]
                    conds.append({"EXP_ID": exp, "KIND": kind, "ORGAN": organ, "COMPOUND_NAME": compound,
                                  "SACRIFICE_PERIOD": first.SACRIFICE_PERIOD, "HOURS": hours, "DOSE_LEVEL": level,
                                  "DOSE": first.DOSE, "DOSE_UNIT": first.DOSE_UNIT, "GROUP_ID": first.GROUP_ID,
                                  "CONTROL_GROUP_ID": control.GROUP_ID.iloc[0], "N": len(dosed), "N_CONTROL": len(control),
                                  "UP_2FOLD": int((ratio >= 1).sum()), "DOWN_2FOLD": int((ratio <= -1).sum())})
                    ratios.append(ratio)
            np.ascontiguousarray(np.stack(ratios, axis=1)).tofile(store / f"ratio_{system}.f32")
            pd.DataFrame(conds).to_csv(store / f"ratio_{system}_conds.csv", index_label="COL")
            counts[f"conditions_{system}"] = len(conds)
            print(f"  ratio_{system}: {len(conds)} conditions", flush=True)
    return counts


# ── animals, endpoints, groups ───────────────────────────────────────────────

def apical(folder: Path, store: Path, samples: pd.DataFrame) -> None:
    endpoints, wide = [], samples[["SAMPLE"]].set_index("SAMPLE")
    for name, kind in ENDPOINT_KINDS:
        t = source(folder, name).set_index("SAMPLE")
        design = {"COMPOUND_NAME", "SINGLE_REPEAT_TYPE", "SEX_TYPE", "STRAIN_TYPE", "ADMINISTRATION_ROUTE_TYPE",
                  "ANIMAL_AGE(week)", "SACRIFICE_PERIOD", "DOSE", "DOSE_UNIT", "DOSE_LEVEL", "SPECIES", *KEY}
        for column in [c for c in t.columns if c not in design]:
            label, _, unit = column.partition("(")
            key = column if name != "cell_viability" else f"{label} viability(%)"
            endpoints.append({"KEY": key, "NAME": label if name != "cell_viability" else f"Cell viability, {label} assay",
                              "UNIT": unit.rstrip(")").replace("_", "^"), "KIND": kind, "SOURCE": f"open_tggates_{name}"})
            wide[key] = pd.to_numeric(t[column], errors="coerce").reindex(wide.index)
    for organ, column in (("Liver", "LIVER(g)"), ("Kidneys", "KIDNEY_TOTAL(g)")):
        key = f"{organ} relative weight(% of body weight)"
        position = next(i for i, e in enumerate(endpoints) if e["KEY"] == column) + 1
        endpoints.insert(position, {"KEY": key, "NAME": f"{organ}, relative weight", "UNIT": "% of terminal body weight",
                                    "KIND": "Body and organ weight", "SOURCE": "computed here: organ weight / terminal body weight x 100"})
        wide[key] = (100 * wide[column] / wide["TERMINAL_BW(g)"]).round(4)
    names = {"TERMINAL_BW(g)": "Terminal body weight", "LIVER(g)": "Liver weight", "KIDNEY_TOTAL(g)": "Kidneys weight (both)",
             "KIDNEY_R(g)": "Kidney weight, right", "KIDNEY_L(g)": "Kidney weight, left"}
    for e in endpoints:
        e["NAME"] = names.get(e["KEY"], e["NAME"])
        e["FULL_NAME"] = FULL_NAMES.get(e["NAME"], e["NAME"])
    pd.DataFrame(endpoints).to_csv(store / "endpoints.csv", index=False)
    wide = wide[[e["KEY"] for e in endpoints]]
    wide.to_csv(store / "apical_animals.csv")

    # one row per group and endpoint, against the control group of the same test and time point
    design = samples.set_index("SAMPLE")[["EXP_ID", "GROUP_ID", "SACRIFICE_PERIOD", "DOSE_LEVEL"]]
    data = design.join(wide)
    grouped = data.groupby(["EXP_ID", "GROUP_ID", "SACRIFICE_PERIOD", "DOSE_LEVEL"])[list(wide.columns)]
    n, mean, sd = grouped.count(), grouped.mean(), grouped.std()
    long = pd.concat({"N": n.stack(future_stack=True), "MEAN": mean.stack(future_stack=True),
                      "SD": sd.stack(future_stack=True)}, axis=1).reset_index().rename(columns={"level_4": "ENDPOINT"})
    long = long[long.N > 0]
    control = long[long.DOSE_LEVEL == "Control"][["EXP_ID", "SACRIFICE_PERIOD", "ENDPOINT", "N", "MEAN", "SD"]] \
        .rename(columns={"N": "CONTROL_N", "MEAN": "CONTROL_MEAN", "SD": "CONTROL_SD"})
    long = long.merge(control, on=["EXP_ID", "SACRIFICE_PERIOD", "ENDPOINT"], how="left")
    ok = (long.MEAN > 0) & (long.CONTROL_MEAN > 0)
    long["LOG2_RATIO"] = np.where(ok, np.log2(long.MEAN.where(ok) / long.CONTROL_MEAN.where(ok)), np.nan)
    long["PERCENT_CHANGE"] = np.where(long.CONTROL_MEAN > 0, 100 * (long.MEAN / long.CONTROL_MEAN.where(long.CONTROL_MEAN > 0) - 1), np.nan)
    testable = (long.N >= 2) & (long.CONTROL_N >= 2) & ((long.SD > 0) | (long.CONTROL_SD > 0)) & (long.DOSE_LEVEL != "Control")
    p = np.full(len(long), np.nan)
    t = {c: long.loc[testable, c].to_numpy(dtype=float) for c in ("MEAN", "SD", "N", "CONTROL_MEAN", "CONTROL_SD", "CONTROL_N")}
    p[testable.to_numpy()] = stats.ttest_ind_from_stats(t["MEAN"], t["SD"], t["N"], t["CONTROL_MEAN"], t["CONTROL_SD"],
                                                        t["CONTROL_N"], equal_var=False).pvalue
    long["P_WELCH"] = p
    for column, digits in (("MEAN", 5), ("SD", 5), ("CONTROL_MEAN", 5), ("CONTROL_SD", 5), ("LOG2_RATIO", 4), ("PERCENT_CHANGE", 2)):
        long[column] = long[column].round(digits)
    long.to_csv(store / "apical_groups.csv", index=False)
    print(f"  apical: {len(endpoints)} endpoints, {len(long)} group x endpoint rows", flush=True)

    for name, value, out in (("body_weight", "BODY_WEIGHT", "body_weight.csv"), ("food_consumption", "FC_AMOUNT", "food.csv")):
        t = source(folder, name)[["SAMPLE", "EXP_ID", "GROUP_ID", "DOSE_LEVEL", "SACRIFICE_PERIOD", "PROGRESS_TIME", value]]
        t = t.rename(columns={"PROGRESS_TIME": "DAY", value: "VALUE"})
        t.to_csv(store / out, index=False)


def pathology(folder: Path, store: Path, samples: pd.DataFrame) -> pd.DataFrame:
    p = source(folder, "pathology").fillna("")
    dead = set(p[p.FINDING_TYPE == "DEAD"].SAMPLE)
    samples["DEAD"] = samples.SAMPLE.isin(dead)
    kept = p[(p.FINDING_TYPE != "DEAD") & (p.FINDING_TYPE != "")].copy()
    kept["SCORE"] = kept.GRADE_TYPE.map(SCORE)
    kept["RANK"] = kept.GRADE_TYPE.map(GRADES.index)
    # the same finding recorded twice for an animal: the higher grade stands
    kept = kept.sort_values("RANK").drop_duplicates(["SAMPLE", "ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"], keep="last")
    kept = kept.merge(samples[["SAMPLE", "KIND", "DOSE"]], on="SAMPLE", how="left")
    cols = ["SAMPLE", "EXP_ID", "GROUP_ID", "COMPOUND_NAME", "KIND", "DOSE_LEVEL", "SACRIFICE_PERIOD", "ORGAN",
            "FINDING_TYPE", "TOPOGRAPHY_TYPE", "GRADE_TYPE", "SCORE", "SP_FLG"]
    kept[cols].sort_values(cols[:1] + ["ORGAN", "FINDING_TYPE"]).to_csv(store / "pathology_animals.csv", index=False)

    in_vivo = samples[samples.KIND.str.contains("in_vivo")]
    examined = in_vivo[~in_vivo.DEAD].groupby(["EXP_ID", "GROUP_ID"]).size().rename("EXAMINED")
    died = in_vivo[in_vivo.DEAD].groupby(["EXP_ID", "GROUP_ID"]).size().rename("DIED")
    by = ["EXP_ID", "GROUP_ID", "ORGAN", "FINDING_TYPE", "TOPOGRAPHY_TYPE"]
    groups = kept.groupby(by).agg(WITH_FINDING=("SAMPLE", "nunique"), SCORE_SUM=("SCORE", "sum"),
                                  SPONTANEOUS=("SP_FLG", lambda s: int((s == "true").sum())),
                                  **{g.upper(): ("GRADE_TYPE", lambda s, g=g: int((s == g).sum())) for g in GRADES}).reset_index()
    groups = groups.join(examined, on=["EXP_ID", "GROUP_ID"])
    cell = samples.drop_duplicates(["EXP_ID", "GROUP_ID"]).set_index(["EXP_ID", "GROUP_ID"])[["SACRIFICE_PERIOD", "DOSE_LEVEL"]]
    groups = groups.join(cell, on=["EXP_ID", "GROUP_ID"])
    groups["MEAN_SEVERITY"] = (groups.SCORE_SUM / groups.EXAMINED).round(3)
    groups.drop(columns=["SCORE_SUM"]).to_csv(store / "pathology_groups.csv", index=False)
    print(f"  pathology: {len(kept)} animal x finding records, {len(groups)} group x finding rows, {len(dead)} animals died", flush=True)
    return pd.concat([examined, died], axis=1).fillna(0).astype(int).reset_index()


def compounds(store: Path, tests: pd.DataFrame) -> None:
    """One row per compound: what was done with it, and a few numbers to place it among the others."""
    groups = pd.read_csv(store / "apical_groups.csv", dtype={"EXP_ID": str, "GROUP_ID": str})
    path = pd.read_csv(store / "pathology_groups.csv", dtype={"EXP_ID": str, "GROUP_ID": str})
    kind_of = tests.set_index("EXP_ID").KIND
    name_of = tests.set_index("EXP_ID").COMPOUND_NAME
    dosed = groups[groups.DOSE_LEVEL != "Control"].assign(COMPOUND_NAME=lambda g: g.EXP_ID.map(name_of))
    rows = {name: {"COMPOUND_NAME": name, "COMPOUND_ABBREVIATION": t.COMPOUND_ABBREVIATION.iloc[0],
                   "COMPOUND_NO": t.COMPOUND_NO.iloc[0]} for name, t in tests.groupby("COMPOUND_NAME")}
    for key, column in (("ALT(IU/L)", "MAX_LOG2_ALT"), ("AST(IU/L)", "MAX_LOG2_AST"), ("TBIL(mg/dL)", "MAX_LOG2_TBIL"),
                        ("BUN(mg/dL)", "MAX_LOG2_BUN"), ("Liver relative weight(% of body weight)", "MAX_LOG2_LIVER_REL"),
                        ("TG(mg/dL)", "MIN_LOG2_TG")):
        part = dosed[dosed.ENDPOINT == key].groupby("COMPOUND_NAME").LOG2_RATIO
        for name, value in (part.min() if column.startswith("MIN") else part.max()).items():
            rows[name][column] = round(float(value), 3) if pd.notna(value) else ""
    path = path.assign(COMPOUND_NAME=path.EXP_ID.map(name_of), KIND=path.EXP_ID.map(kind_of))
    conds_by_exp = {}
    for system in SYSTEMS:
        c = pd.read_csv(store / f"ratio_{system}_conds.csv", dtype={"EXP_ID": str})
        c["CHANGED"] = c.UP_2FOLD + c.DOWN_2FOLD
        for name, value in c.groupby("COMPOUND_NAME").CHANGED.max().items():
            rows[name][f"MAX_CHANGED_{system.upper()}"] = int(value)
        conds_by_exp[system] = c
    for organ in ("Liver", "Kidney"):
        part = path[(path.ORGAN == organ) & (path.DOSE_LEVEL != "Control")]
        worst = part.sort_values(["MEAN_SEVERITY", "WITH_FINDING"]).groupby("COMPOUND_NAME").tail(1).set_index("COMPOUND_NAME")
        for name, r in worst.iterrows():
            rows[name][f"TOP_FINDING_{organ.upper()}"] = r.FINDING_TYPE
            rows[name][f"TOP_FINDING_{organ.upper()}_SEVERITY"] = r.MEAN_SEVERITY
        for name, value in part.groupby("COMPOUND_NAME").FINDING_TYPE.nunique().items():
            rows[name][f"FINDINGS_{organ.upper()}"] = int(value)
    pd.DataFrame(rows.values()).to_csv(store / "compounds.csv", index=False)


def main() -> None:
    started = time.time()
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[2] / "assets" / "open-tggates"
    store = Path(sys.argv[2]) if len(sys.argv) > 2 else folder / "explorer"
    store.mkdir(parents=True, exist_ok=True)
    print(f"reading {folder}\nwriting {store}", flush=True)

    subprocess.run(["Rscript", str(HERE / "build_explore_genes.R"), str(store)], check=True)
    samples = pd.read_csv(folder / "index" / "samples.csv", dtype=str, keep_default_na=False)
    arrays = pd.read_csv(folder / "index" / "arrays.csv", dtype=str, keep_default_na=False)
    tests = pd.read_csv(folder / "index" / "tests.csv", dtype=str, keep_default_na=False)

    counts = expression(folder, store, arrays)
    grid = pathology(folder, store, samples)
    samples["HOURS"] = samples.SACRIFICE_PERIOD.map(time_hours)
    samples.to_csv(store / "animals.csv", index=False)
    grid.to_csv(store / "group_examined.csv", index=False)
    apical(folder, store, samples)
    compounds(store, tests)

    counts.update(compounds=int(tests.COMPOUND_NAME.nunique()), tests=len(tests), samples=len(samples),
                  animals=int(samples.KIND.str.contains("in_vivo").sum()), died=int(samples.DEAD.sum()))
    meta = {"built": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - started),
            "normalization": "RMA (affy), one table per test and organ", "counts": counts,
            "genes": (store / "genes_versions.txt").read_text().strip()}
    (store / "meta.json").write_text(json.dumps(meta, indent=1))
    print(f"done in {meta['seconds']} s", flush=True)


if __name__ == "__main__":
    main()
