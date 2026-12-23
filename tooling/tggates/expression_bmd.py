"""tooling/tggates/expression_bmd.py: the Open TG-GATEs gene expression through BMDExpress.

    python -I tooling/tggates/expression_bmd.py reparse <rma|gcrma>   # read what a host run left
    python -I tooling/tggates/expression_bmd.py configs [rma|gcrma]   # the list of runs, in vivo first
    tooling/tggates/expression_bmd.sh [workers] [rma|gcrma]           # runs BMDExpress on each
    python -I tooling/tggates/expression_bmd.py collect [rma|gcrma]   # the results as tables

One run is one test (a compound, single or repeat dose, or a culture) in one organ at one time
point: about 31,000 probe sets of the Rat Genome 230 2.0 array (54,675 of HG-U133 Plus 2.0 for
the human cultures) in a control group and up to three dosed groups.  The arrays are the ones
normalize_cel.R normalized (RMA, or GC-RMA), already on the log2 scale.

The settings.  They differ from the clinical pathology ones (clinpath_bmd.py), which have no
curve fit prefilter and a benchmark response of one standard deviation:
  - loaded as log2 data (BASE2), platform "generic" (see below)
  - Williams trend test, p < 0.05, no fold change filter, 10,000 permutations
  - curve fit prefilter on what the trend test passes: hill, power, linear, exponential 3 and
    5, constant variance, BMR factor 3 (three standard deviations; the example configuration
    has 1.581).  Given by the study director on 2026-12-18.
  - benchmark dose by ToxicR model averaging (hill, power, exponential 3 and 5), constant
    variance, BMR type 2 (relative deviation), BMR factor 0.5.  The study director said the
    model averaging stays on relative deviation; the factor is the one NTP's own 2025 runs of
    this archive record (BMDExpress 3.20.0119, "BMR Type: Relative Deviation", "BMR Factor:
    0.5", the same four models), in /data/dmxdata/TG_Gates for BMDExpress 2023/BMDExpress
    2025- RD50_3SD.  Those files hold no trend test and no curve fit prefilter.
  - no category analysis.  BMDExpress fetches a chip's annotation from Sciome's server, which
    cannot be reached here, so the platform is "generic" and no gene or GO analysis is run.
    The checks that analysis applies are worked out and carried on every row instead, as for
    clinical pathology (clinpath_bmd.judged), and the gene behind a probe set is joined at
    collection from rat2302.db / hgu133plus2.db (webapp/build_explore_genes.R).

What is kept of a run, beside its config, in <TGGATES_OUT>/expression/<rma|gcrma>/...:
  <stem>.bm2             the BMDExpress project
  <stem>.results.json.gz the export of it, compressed (34 MB as written)
  <stem>.probes.csv.gz   one row per probe set the trend test passed
  <stem>.status          "ok ..." with the counts, or "failed: ..."
A probe set the trend test did not pass has no row; the run's counts say how many there were.

Where things are (each can be set): TGGATES_OUT, BMDX_JAR, BMDX_DEPS, BMDX_NATIVE, as in
clinpath_bmd.py; BMDX_THREADS (default 4) is the number of threads one run uses.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clinpath_bmd import DEPS, JAR, NATIVE, endpoint_name, judged, number, resolve  # noqa: E402
from organize import OUT, time_key  # noqa: E402

NORMALIZATIONS = ["rma", "gcrma"]
# the settings were given for the animal studies, so those run first; the cultures follow
KIND_ORDER = ["Rat.in_vivo.Single", "Rat.in_vivo.Repeat", "Rat.in_vitro", "Human.in_vitro"]
THREADS = int(os.environ.get("BMDX_THREADS", "4"))
JAVA = os.environ.get("BMDX_JAVA", "/opt/liberica-jdk-21/bin/java")
TIME_LIMIT = 3 * 3600

MA_MODELS = [{"@type": "hill"}, {"@type": "power"}, {"@type": "exp", "expModel": 3}, {"@type": "exp", "expModel": 5}]
PREFILTER_MODELS = [{"@type": "hill"}, {"@type": "power"}, {"@type": "poly", "degree": 1},
                    {"@type": "exp", "expModel": 3}, {"@type": "exp", "expModel": 5}]
LOTEL = {"useFoldChange": False, "foldChange": 0, "foldChangeLotel": 2.0, "pValueLotel": 0.05, "lotelTest": 2}


def work(normalization: str) -> Path:
    return OUT / "expression" / normalization


def config_for(data: Path, bm2: Path, out_json: Path) -> dict:
    """The run as BMDExpress takes it: load, Williams, curve fit prefilter, model averaging."""
    return {
        "bm2FileName": str(bm2), "jsonExportFileName": str(out_json), "overwrite": True,
        "expressionDataConfigs": [{
            "inputFileName": str(data), "outputName": "data", "hasHeaders": True,
            "logTransformation": "BASE2", "platform": "generic",
        }],
        "preFilterConfigs": [
            {"@type": "williams", "inputName": "data", "outputName": "williams",
             "pValueCutoff": 0.05, "useMultipleTestingCorrection": False, "filterOutControlGenes": True,
             "numberOfPermutations": 10000, "numberOfThreads": THREADS, **LOTEL},
            {"@type": "curvefit", "inputCategory": "williams", "inputName": "williams", "outputName": "curvefit",
             "pValueCutoff": 0.05, "useMultipleTestingCorrection": False, "filterOutControlGenes": True,
             "bmrFactor": 3, "poly2BmrFactor": None, "constantVariance": True, "numberOfThreads": THREADS,
             "modelConfigs": PREFILTER_MODELS, **LOTEL},
        ],
        "maConfigs": [{
            "method": 1, "inputCategory": "curvefit_prefilter", "inputName": "curvefit", "outputName": "bmd",
            "numberOfThreads": THREADS, "modelConfigs": MA_MODELS,
            "bmdsInputConfig": {"constantVariance": True, "bmrType": 2, "bmrFactor": 0.5,
                                "stepFunctionThreshold": 0.5},
        }],
    }


def configs(normalization: str) -> None:
    """The list of runs, from the index organize.py wrote of the expression input files."""
    files = pd.read_csv(OUT / "index" / f"files_expression_{normalization}.csv", dtype=str)
    files["ORDER"] = files.KIND.map(KIND_ORDER.index)
    files["T"] = files.TIME_POINT.map(time_key)
    files = files.sort_values(["ORDER", "COMPOUND_NAME", "ORGAN", "T"]).drop(columns=["ORDER", "T"])
    base = work(normalization)
    runs = []
    for row in files.to_dict("records"):
        data = OUT / row["FILE"]
        stem = base / data.parent.parent.name / data.parent.name / data.name[: -len(".txt")]
        runs.append({**{k: row[k] for k in ("EXP_ID", "KIND", "COMPOUND_NAME", "ORGAN", "TIME_POINT", "SAMPLES",
                                            "DOSE_LEVELS", "ROWS")},
                     "INPUT": row["FILE"], "STEM": str(stem.relative_to(OUT))})
    frame = pd.DataFrame(runs)
    frame.to_csv(OUT / "index" / f"expression_{normalization}_runs.csv", index=False)
    (base).mkdir(parents=True, exist_ok=True)
    (base / "runs.txt").write_text("\n".join(frame.INPUT) + "\n", encoding="utf-8")
    print(f"{len(frame)} runs listed in {base / 'runs.txt'}")
    print(frame.KIND.value_counts().reindex(KIND_ORDER).to_string())


def read_probes(document: dict) -> tuple[list[dict], dict]:
    """One row per probe set the trend test passed, and the counts of the run."""
    seen = resolve(document)
    rows: dict[int, dict] = {}
    for group in document.get("williamsTrendResults") or []:
        for row in group.get("williamsTrendResults") or []:
            rows[row["probeResponse"]] = {
                "PROBE": endpoint_name(seen, row["probeResponse"]),
                "P": number(row.get("pValue")), "ADJUSTED_P": number(row.get("adjustedPValue")),
                "FOLD_CHANGE": number(row.get("bestFoldChange")),
                "NOEL": number(row.get("noelDose")), "LOEL": number(row.get("loelDose")),
                "THROUGH_CURVE_FIT": False, "FITTED": False,
            }
    for group in document.get("curveFitPrefilterResults") or []:
        for row in group.get("curveFitPrefilterResults") or []:
            mine = rows.setdefault(row["probeResponse"], {"PROBE": endpoint_name(seen, row["probeResponse"])})
            mine.update({"THROUGH_CURVE_FIT": True, "CURVE_FIT_P": number(row.get("pValue")),
                         "CURVE_FIT_MODEL": row.get("bestModel"), "CURVE_FIT_BMD": number(row.get("bmd")),
                         "CURVE_FIT_BMDL": number(row.get("bmdl"))})
    for group in document.get("bMDResult") or []:
        for row in group.get("probeStatResults") or []:
            best = row.get("bestStatResult") or {}
            mine = rows.setdefault(row["probeResponse"], {"PROBE": endpoint_name(seen, row["probeResponse"])})
            mine.update({
                "BMD": number(best.get("bmd")), "BMDL": number(best.get("bmdl")), "BMDU": number(best.get("bmdu")),
                "R_SQUARED": number(best.get("rSquared")), "STEP_FUNCTION": best.get("isStepFunction"),
                "STEP_BELOW_LOWEST_DOSE": best.get("stepWithBMDLessLowest"),
                "BEST_MODEL": (seen.get(best.get("modelWithHighestPP"), {}) or {}).get("@type"),
                "ADVERSE_DIRECTION": best.get("adverseDirection"),
                "FOLD_CHANGE_TO_TOP": number(best.get("foldChangeToTop")),
                "FITTED": best.get("success") == "true",
            })
    experiment = (document.get("doseResponseExperiments") or [{}])[0]
    probes = experiment.get("probeResponses")
    counts = {"PROBES": len(probes) if isinstance(probes, list) else probes,
              "THROUGH_TREND_TEST": sum(1 for r in rows.values() if "P" in r),
              "THROUGH_CURVE_FIT": sum(1 for r in rows.values() if r.get("THROUGH_CURVE_FIT")),
              "WITH_A_DOSE": sum(1 for r in rows.values() if r.get("BMD") is not None)}
    return list(rows.values()), counts


def doses_of(data: Path) -> tuple[list[float], bool]:
    """The doses of a run's groups, and whether two groups carry the same dose (see clinpath_bmd)."""
    lines = [ln.split("\t") for ln in data.read_text(encoding="utf-8").splitlines()[:60]
             if ln.strip() and not ln.startswith("#")][:2]
    groups = {name.split("-")[1] if name.count("-") >= 2 else name for name in lines[0][1:]}
    doses = sorted({float(d) for d in lines[1][1:]})
    return doses, len(groups) > len(doses)


def one(normalization: str, relative_input: str) -> None:
    """One run, start to finish. Leaves a status file; a run that has one saying ok is left alone."""
    data = OUT / relative_input
    stem = work(normalization) / data.parent.parent.name / data.parent.name / data.name[: -len(".txt")]
    status = Path(f"{stem}.status")
    if status.exists() and status.read_text().startswith("ok"):
        return
    stem.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="tggx-"))
    try:
        # BMDExpress rejects the "# Key: value" header (clinpath_bmd.py says why): a copy without it
        plain = scratch / "data.txt"
        plain.write_text("\n".join(ln for ln in data.read_text(encoding="utf-8").splitlines()
                                   if ln.strip() and not ln.startswith("#")) + "\n", encoding="utf-8")
        out_json = scratch / "results.json"
        config = config_for(plain, Path(f"{stem}.bm2"), out_json)
        Path(f"{stem}.config.json").write_text(json.dumps(config, indent=1))
        (scratch / "config.json").write_text(json.dumps(config))
        with open(f"{stem}.log", "w") as log:
            done = subprocess.run(
                [JAVA, "-Xmx6g", f"-Djava.library.path={NATIVE}", "-cp", f"{JAR}:{DEPS}/*",
                 "com.sciome.bmdexpress2.commandline.BMDExpressCommandLine", "analyze",
                 "--config-file", str(scratch / "config.json")],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TIME_LIMIT, text=True, errors="replace")
            # the log is mostly progress counters and rule traces; keep what a person would read
            log.write("\n".join(ln for ln in done.stdout.replace("\r", "\n").splitlines()
                                if " DEBUG " not in ln and "%" not in ln)[-20000:])
        if done.returncode != 0 or not out_json.exists() or out_json.stat().st_size == 0:
            raise RuntimeError(f"BMDExpress ended with code {done.returncode} and no results")
        rows, counts = read_probes(json.loads(out_json.read_text(encoding="utf-8")))
        doses, shared = doses_of(data)
        dosed = [d for d in doses if d > 0]
        about = {"DOSE_LOW": min(dosed) if dosed else None, "DOSE_HIGH": max(dosed) if dosed else None,
                 "GROUPS_SHARE_A_DOSE": shared}
        frame = pd.DataFrame([{**r, **judged(r, about)} for r in rows])
        if len(frame):  # say which step a probe set without a dose stopped at
            stopped = ~frame.THROUGH_CURVE_FIT.astype(bool)
            frame.loc[stopped, "NOT_USABLE_BECAUSE"] = frame.loc[stopped, "NOT_USABLE_BECAUSE"].str.replace(
                "no benchmark dose was reached", "the curve fit prefilter did not pass it", regex=False)
        frame.to_csv(f"{stem}.probes.csv.gz", index=False)
        with open(out_json, "rb") as src, gzip.open(f"{stem}.results.json.gz", "wb", compresslevel=6) as dst:
            shutil.copyfileobj(src, dst)
        counts["USABLE"] = int(frame.USABLE.sum()) if len(frame) else 0
        status.write_text("ok " + json.dumps(counts) + "\n")
    except Exception as problem:  # the batch goes on; the status says what happened to this run
        status.write_text(f"failed: {type(problem).__name__}: {str(problem)[:300]}\n")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def collect(normalization: str) -> None:
    """The runs as one table, and every probe set row of every finished run in one DuckDB file."""
    import duckdb

    runs = pd.read_csv(OUT / "index" / f"expression_{normalization}_runs.csv", dtype=str)
    tests = pd.read_csv(OUT / "index" / "tests.csv", dtype=str).set_index("EXP_ID").to_dict("index")
    done = []
    for run in runs.to_dict("records"):
        status = OUT / f"{run['STEM']}.status"
        text = status.read_text().strip() if status.exists() else "not run"
        counts = json.loads(text[3:]) if text.startswith("ok ") else {}
        about = tests.get(run["EXP_ID"], {})
        done.append({**run, "DOSE_UNIT": about.get("DOSE_UNIT", ""), "DOSE_LOW": about.get("DOSE_LOW", ""),
                     "DOSE_HIGH": about.get("DOSE_HIGH", ""),
                     "RUN": "ok" if counts else text[:200], **counts})
    table = pd.DataFrame(done)
    table.to_csv(OUT / "index" / f"expression_{normalization}_runs_done.csv", index=False)
    finished = table[table.RUN == "ok"]
    print(f"{len(table)} runs: {len(finished)} ok, {int((table.RUN == 'not run').sum())} not run, "
          f"{int(table.RUN.str.startswith('failed').sum())} failed")
    if not len(finished):
        return
    store = work(normalization) / "probes.duckdb"
    store.unlink(missing_ok=True)
    con = duckdb.connect(str(store))
    con.register("finished", finished[["STEM", "EXP_ID", "KIND", "COMPOUND_NAME", "ORGAN", "TIME_POINT"]])
    con.execute("CREATE TABLE runs AS SELECT * FROM finished")
    files = [str(OUT / f"{stem}.probes.csv.gz") for stem in finished.STEM]
    con.execute(
        "CREATE TABLE probes AS SELECT replace(replace(filename, ?, ''), '.probes.csv.gz', '') AS STEM, * EXCLUDE (filename) "
        "FROM read_csv(?, filename = true, union_by_name = true, all_varchar = false, sample_size = -1)",
        [str(OUT) + "/", files])
    for species, pattern in (("rat", "Rat.%"), ("human", "Human.%")):
        genes = OUT / "explorer" / f"genes_{species}.csv"
        if genes.exists():
            con.execute(f"CREATE TABLE genes_{species} AS SELECT * FROM read_csv(?, all_varchar = true)", [str(genes)])
    n, with_dose, usable = con.execute(
        "SELECT count(*), count(BMD), count(*) FILTER (WHERE USABLE) FROM probes").fetchone()
    con.close()
    print(f"{n} probe set rows through the trend test; {with_dose} with a benchmark dose, "
          f"{usable} of them through the usual checks; in {store}")


def reparse(normalization: str) -> None:
    """Make the per-probe table for any run that has results but no table of its own.

    The host runner (expression_bmd_host.sh) runs the engine and keeps its results, but does not
    read them: it carries no Python. This reads what it left and writes what `one` would have,
    so a run made on the host is indistinguishable from one made here.
    """
    here = work(normalization)
    done = failed = 0
    for results in sorted(here.rglob("*.results.json.gz")):
        stem = Path(str(results)[: -len(".results.json.gz")])
        probes = Path(f"{stem}.probes.csv.gz")
        status = Path(f"{stem}.status")
        if probes.exists() and status.exists() and status.read_text().startswith("ok {"):
            continue
        data = OUT / "bmdexpress" / stem.parent.parent.name / stem.parent.name / f"{stem.name}.txt"
        if not data.exists():
            print(f"  no input for {stem.name}")
            failed += 1
            continue
        try:
            with gzip.open(results, "rt", encoding="utf-8", errors="replace") as f:
                rows, counts = read_probes(json.load(f))
            doses, shared = doses_of(data)
            dosed = [d for d in doses if d > 0]
            about = {"DOSE_LOW": min(dosed) if dosed else None, "DOSE_HIGH": max(dosed) if dosed else None,
                     "GROUPS_SHARE_A_DOSE": shared}
            frame = pd.DataFrame([{**r, **judged(r, about)} for r in rows])
            if len(frame):
                stopped = ~frame.THROUGH_CURVE_FIT.astype(bool)
                frame.loc[stopped, "NOT_USABLE_BECAUSE"] = frame.loc[stopped, "NOT_USABLE_BECAUSE"].str.replace(
                    "no benchmark dose was reached", "the curve fit prefilter did not pass it", regex=False)
            frame.to_csv(probes, index=False)
            counts["USABLE"] = int(frame.USABLE.sum()) if len(frame) else 0
            status.write_text("ok " + json.dumps(counts) + "\n")
            done += 1
        except (OSError, ValueError, KeyError) as problem:
            status.write_text(f"failed: {type(problem).__name__}: {str(problem)[:300]}\n")
            failed += 1
    print(f"{done} runs read into per-probe tables, {failed} could not be read")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    which = sys.argv[2] if len(sys.argv) > 2 else "rma"
    if which not in NORMALIZATIONS:
        sys.exit(f"the normalization is one of {NORMALIZATIONS}")
    if what == "configs":
        configs(which)
    elif what == "one":
        one(which, sys.argv[3])
    elif what == "reparse":
        reparse(which)
    elif what == "collect":
        collect(which)
    else:
        sys.exit(__doc__)
