"""tooling/tggates/clinpath_bmd.py: the Open TG-GATEs clinical pathology and organ weights
through BMDExpress, with the settings the study director gave on 2026-12-18.

    python -I tooling/tggates/clinpath_bmd.py configs [kind ...]   # a working copy and a config per file
    tooling/tggates/clinpath_bmd.sh [workers]                      # runs BMDExpress on each config
    python -I tooling/tggates/clinpath_bmd.py collect              # the results as tables

One run is one test (a compound, single or repeat dose) at one time point, for one kind of
data: clinical chemistry, hematology or organ weight.  Each is a handful of endpoints
measured in every animal, so the unit is the same one the apical input files were written in.

The settings, as given (they differ from the gene expression settings, which keep the curve
fit prefilter and use a relative deviation):
  - loaded untransformed (NONE), platform "generic": these are not arrays
  - Williams trend test, p < 0.05, no fold change filter, 10,000 permutations
  - NO curve fit prefilter: it is not run for this data
  - benchmark dose by ToxicR model averaging (hill, power, exponential 3 and 5),
    constant variance, BMR type 1 (standard deviation), BMR factor 1 (one standard deviation)
  - no category analysis: the defined category files for clinical pathology do not exist yet.
    Nothing else waits on them; every endpoint-level number is made without them.

Two results are kept for every endpoint, because neither covers the other:
  - the benchmark dose, where model averaging reached one;
  - the no effect and lowest effect levels of the Williams trend test, which stand where it
    did not (a strong response can still leave no modelable curve).

The importer rejects the "# Key: value" header our input files carry, and it cannot be made to
accept one that stays true to the archive.  BMDExpress reads those lines as metadata and holds
them against its rules, two of which are compiled in rather than read from its own extensible
vocabulary.yml:
  - in vivo study durations must be one of 1d, 3d, 5d, 7d, 14d, 28d (SubjectTypeRules).
    Open TG-GATEs reads repeat dose at 4, 8, 15 and 29 days, and single dose at 3, 6, 9 and 24
    hours, so no Open TG-GATEs duration is accepted for an in vivo study;
  - the strain must be one of five, which do not include Crj:CD(SD)IGS (SpeciesStrainRules),
    and an in vivo study is required to state a strain, so leaving it out does not help.
Adding these values to vocabulary.yml on the classpath does not reach either rule (it does
reach the others, such as the organ a study names).  So a working copy without the header is
written beside each config, and the input files keep theirs, since the header is what tells a
person what the file holds.

Where things are (each can be set): TGGATES_OUT (default <repo>/assets/open-tggates),
BMDX_JAR, BMDX_DEPS, BMDX_NATIVE (the BMDExpress jar, its dependencies, and libDRBMD.so).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from organize import OUT, time_key  # noqa: E402

KINDS = ["clinical_chemistry", "hematology", "organ_weight"]
WORK = OUT / "clinpath"
JAR = os.environ.get("BMDX_JAR", "/workspace/BMDExpress-Web-Edition/lib/bmdexpress3-3.0.0-SNAPSHOT.jar")
DEPS = os.environ.get("BMDX_DEPS", "/workspace/BMDExpress-3/target/deps")
NATIVE = os.environ.get("BMDX_NATIVE", "/workspace/BMDExpress-3")

MODELS = [{"@type": "hill"}, {"@type": "power"}, {"@type": "exp", "expModel": 3}, {"@type": "exp", "expModel": 5}]


def config_for(data: Path, bm2: Path, out_json: Path) -> dict:
    """The run as BMDExpress takes it: load, Williams, model averaging. No curve fit, no categories."""
    return {
        "bm2FileName": str(bm2),
        "jsonExportFileName": str(out_json),
        "overwrite": True,
        "expressionDataConfigs": [{
            "inputFileName": str(data), "outputName": "data", "hasHeaders": True,
            "logTransformation": "NONE", "platform": "generic",
        }],
        "preFilterConfigs": [{
            "@type": "williams", "inputName": "data", "outputName": "williams",
            "pValueCutoff": 0.05, "useMultipleTestingCorrection": False, "filterOutControlGenes": False,
            "useFoldChange": False, "foldChange": 0,
            # see LOTEL_FOLD_GATE: at the default of 2 the engine reports no effect level unless the
            # endpoint doubles, which for clinical chemistry silences nearly all of them
            "foldChangeLotel": 0, "pValueLotel": 0.05, "lotelTest": 2,
            "numberOfPermutations": 10000, "numberOfThreads": 2,
        }],
        "maConfigs": [{
            "method": 1, "inputCategory": "williams", "inputName": "williams", "outputName": "bmd",
            "numberOfThreads": 2, "modelConfigs": MODELS,
            "bmdsInputConfig": {"constantVariance": True, "bmrType": 1, "bmrFactor": 1.0,
                                "stepFunctionThreshold": 0.5},
        }],
    }


def configs(kinds: list[str]) -> None:
    source = OUT / "bmdexpress"
    runs = []
    for kind in kinds:
        for data in sorted(source.rglob(f"*.{kind}.txt")):
            # <slug>.<kind of test>.exp<EXP>.<time>.<kind of data>.txt
            parts = data.name[: -len(f".{kind}.txt")].split(".")
            exp, time = parts[-2], parts[-1]
            folder = WORK / data.parent.parent.name / data.parent.name
            folder.mkdir(parents=True, exist_ok=True)
            stem = folder / data.name[: -len(".txt")]
            lines = [ln for ln in data.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
            plain = Path(f"{stem}.data.txt")
            plain.write_text("\n".join(lines) + "\n", encoding="utf-8")
            config = Path(f"{stem}.config.json")
            config.write_text(json.dumps(config_for(plain, Path(f"{stem}.bm2"), Path(f"{stem}.results.json")), indent=1))
            runs.append({"KIND_OF_DATA": kind, "KIND": data.parent.parent.name, "SLUG": data.parent.name,
                         "EXP_ID": exp.removeprefix("exp"), "TIME_POINT": time,
                         "ENDPOINTS": len(lines) - 2, "ANIMALS": len(lines[0].split("\t")) - 1,
                         "CONFIG": str(config.relative_to(OUT)), "RESULTS": str(Path(f"{stem}.results.json").relative_to(OUT))})
    frame = pd.DataFrame(runs)
    (OUT / "index").mkdir(exist_ok=True)
    frame.to_csv(OUT / "index" / "clinpath_runs.csv", index=False)
    print(f"{len(frame)} runs prepared in {WORK}")
    print(frame.KIND_OF_DATA.value_counts().to_string())


def number(value):
    """A number as the export writes it. BMDExpress writes a missing one as the STRING "NaN"."""
    if isinstance(value, str):
        return None if value.strip() in ("NaN", "Infinity", "-Infinity", "") else value
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return None
    return value


def resolve(document: dict) -> dict:
    """Every object of the export by its reference number (the export names an object once, then points at it)."""
    seen: dict[int, dict] = {}

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("@ref"), int):
                seen[node["@ref"]] = node
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(document)
    return seen


def endpoint_name(seen: dict, ref) -> str:
    response = seen.get(ref, {}) if isinstance(ref, int) else {}
    probe = response.get("probe")
    probe = seen.get(probe, {}) if isinstance(probe, int) else (probe or {})
    return str(probe.get("id", "?"))


# BMDExpress calls its own lowest effect level the LOTEL, and gates it on a pair of settings of
# its own, separate from the fold change filter: foldChangeLotel and pValueLotel.  Its rule, read
# from PrefilterService$1 in the engine jar, is the first dose level at which
#     abs(fold change) > foldChangeLotel  AND  p < pValueLotel
# where p is the test lotelTest names (2 = Dunnett's), the NOEL being the level below it.  The
# gate defaults to 2, a two-fold change: right for gene expression, wrong for clinical chemistry,
# where it silenced the level for nine endpoints in ten.  Applied at 0 below, which is what "no
# fold change filter" means for these runs.
LOTEL_FOLD_GATE = 0.0
LOTEL_P = 0.05


def over_the_gate(fold, gate: float) -> bool:
    """The engine's abs(fold) > gate, on the values as the export writes them.

    An infinite fold change (a control mean of zero) is over any gate; a missing one is over none.
    """
    if isinstance(fold, str):
        return fold in ("Infinity", "-Infinity")
    return fold is not None and fold == fold and abs(fold) > gate


def dose_levels(document: dict, seen: dict) -> list[float]:
    """The distinct doses in the order the engine holds them: the control first."""
    levels: list[float] = []
    for group in document.get("doseResponseExperiments") or []:
        for treatment in group.get("treatments") or []:
            if isinstance(treatment, int):
                treatment = seen.get(treatment, {})
            dose = number(treatment.get("dose"))
            if dose is not None and dose not in levels:
                levels.append(float(dose))
    return levels


def lotel(trend: dict, levels: list[float], gate: float = LOTEL_FOLD_GATE) -> tuple[float | None, float | None]:
    """The engine's own NOEL and LOEL for one endpoint, by its own rule at the gate given."""
    folds = trend.get("foldChanges") or []
    ps = [number(p) for p in (trend.get("noelLoelPValues") or [])]
    for i, (fold, p) in enumerate(zip(folds, ps)):
        if over_the_gate(fold, gate) and p is not None and p < LOTEL_P and i + 1 < len(levels):
            return levels[i], levels[i + 1]
    return None, None


def read_results(path: Path) -> list[dict]:
    """One row per endpoint: what the trend test said, and the benchmark dose where there is one."""
    document = json.loads(path.read_text(encoding="utf-8"))
    seen = resolve(document)
    levels = dose_levels(document, seen)
    trends = {}
    for group in document.get("williamsTrendResults") or []:
        for row in group.get("williamsTrendResults") or []:
            trends[row["probeResponse"]] = row
    rows = []
    for group in document.get("bMDResult") or []:
        for row in group.get("probeStatResults") or []:
            best = row.get("bestStatResult") or {}
            trend = trends.get(row["probeResponse"], {})
            noel, loel = lotel(trend, levels)
            rows.append({
                "ENDPOINT": endpoint_name(seen, row["probeResponse"]),
                "P": number(trend.get("pValue")), "ADJUSTED_P": number(trend.get("adjustedPValue")),
                "NOEL": noel, "LOEL": loel,
                "ENGINE_RAN_NOEL": number(trend.get("noelDose")), "ENGINE_RAN_LOEL": number(trend.get("loelDose")),
                "FOLD_CHANGE": number(trend.get("bestFoldChange")),
                "BMD": number(best.get("bmd")), "BMDL": number(best.get("bmdl")), "BMDU": number(best.get("bmdu")),
                "R_SQUARED": number(best.get("rSquared")), "STEP_FUNCTION": best.get("isStepFunction"),
                "STEP_BELOW_LOWEST_DOSE": best.get("stepWithBMDLessLowest"),
                "BEST_MODEL": (seen.get(best.get("modelWithHighestPP"), {}) or {}).get("@type"),
                "ADVERSE_DIRECTION": best.get("adverseDirection"), "MODEL": best.get("@type"),
                "FITTED": best.get("success") == "true",
            })
    # an endpoint the trend test dropped has no benchmark dose row at all
    done = {row["ENDPOINT"] for row in rows}
    for ref, trend in trends.items():
        name = endpoint_name(seen, ref)
        if name not in done:
            rows.append({"ENDPOINT": name, "P": number(trend.get("pValue")), "ADJUSTED_P": number(trend.get("adjustedPValue")),
                         "NOEL": number(trend.get("noelDose")), "LOEL": number(trend.get("loelDose")),
                         "FOLD_CHANGE": number(trend.get("bestFoldChange")), "FITTED": False})
    return rows


R_SQUARED_CUTOFF = 0.6


def judged(row: dict, about: dict) -> dict:
    """The checks a benchmark dose is usually held to before it is read as a result.

    BMDExpress applies some of these in its category analysis (clinpath_categories.py), where a
    failing dose is dropped. Here they are worked out and carried on every row instead.
    Nothing is dropped: a dose that does not pass is still given, with the reason it did not.
    The benchmark-dose-to-lower-bound ratio is reported but is NOT one of the checks: the study
    director asked for that filter to be left out.
    """
    bmd, bmdl = row.get("BMD"), row.get("BMDL")
    low = pd.to_numeric(pd.Series([about.get("DOSE_LOW")]), errors="coerce").iloc[0]
    high = pd.to_numeric(pd.Series([about.get("DOSE_HIGH")]), errors="coerce").iloc[0]
    out = {
        "BMD_BELOW_LOWEST_DOSE": bool(bmd is not None and low == low and bmd < low),
        "BMD_ABOVE_HIGHEST_DOSE": bool(bmd is not None and high == high and bmd > high),
        "BMD_BMDL_RATIO": (bmd / bmdl) if (bmd and bmdl) else None,
        "R_SQUARED_LOW": bool(row.get("R_SQUARED") is not None and row["R_SQUARED"] < R_SQUARED_CUTOFF),
    }
    why = []
    if about.get("GROUPS_SHARE_A_DOSE"):
        why.append("two groups of the run share a dose, so the dose does not tell them apart")
    if bmd is None:
        why.append("no benchmark dose was reached")
    else:
        if out["BMD_ABOVE_HIGHEST_DOSE"]:
            why.append("the dose is above the highest dose tested")
        if row.get("STEP_BELOW_LOWEST_DOSE"):
            why.append("the response is a step with its dose below the lowest dose tested")
        elif out["BMD_BELOW_LOWEST_DOSE"]:
            why.append("the dose is below the lowest dose tested")
        if out["R_SQUARED_LOW"]:
            why.append(f"the fit explains less than {R_SQUARED_CUTOFF:.0%} of the variation")
    out["USABLE"] = not why
    out["NOT_USABLE_BECAUSE"] = "; ".join(why)
    return out


def groups_share_a_dose(data: Path) -> bool:
    """Whether two groups of a run carry the same dose, so the dose cannot tell them apart.

    It happens where the archive records a dosed group at 0: that group then merges with the
    control in anything keyed by dose, BMDExpress included. Such a run's results are not read.
    """
    try:
        lines = [ln.split("\t") for ln in data.read_text(encoding="utf-8").splitlines() if ln.strip()][:2]
    except OSError:
        return False
    if len(lines) < 2:
        return False
    groups = {name.split("-")[1] if name.count("-") >= 2 else name for name in lines[0][1:]}
    return len(groups) > len(set(lines[1][1:]))


def doses_of_run(data: Path) -> tuple[float | None, float | None]:
    """The lowest and highest dose the animals of THIS run were given, read from its data file.

    Not the test's stated range: a run can lack the test's top group (the animals died, or the
    time point was not sampled at that dose), and the checks on a benchmark dose are against what
    the engine was given. Where the stated range was used, a dose above the run's own highest dose
    could pass as usable; the engine's category analysis refuses those, rightly.
    """
    try:
        cells = data.read_text(encoding="utf-8").splitlines()[1].split("\t")[1:]
        dosed = sorted({float(c) for c in cells if float(c) > 0})
    except (OSError, IndexError, ValueError):
        return None, None
    return (dosed[0], dosed[-1]) if dosed else (None, None)


def collect() -> None:
    runs = pd.read_csv(OUT / "index" / "clinpath_runs.csv", dtype={"EXP_ID": str})
    tests = pd.read_csv(OUT / "index" / "tests.csv", dtype=str).set_index("EXP_ID")
    about_test = tests.to_dict("index")
    done, every = [], []
    for run in runs.to_dict("records"):
        results = OUT / run["RESULTS"]
        about = about_test.get(run["EXP_ID"], {})
        head = {k: run[k] for k in ("KIND_OF_DATA", "KIND", "EXP_ID", "TIME_POINT", "ENDPOINTS", "ANIMALS")}
        head["COMPOUND_NAME"] = about.get("COMPOUND_NAME", run["SLUG"])
        head["DOSE_UNIT"] = about.get("DOSE_UNIT", "")
        data = OUT / run["RESULTS"].replace(".results.json", ".data.txt")
        low, high = doses_of_run(data)
        head["DOSE_HIGH"] = high if high is not None else about.get("DOSE_HIGH", "")
        head["DOSE_LOW"] = low if low is not None else about.get("DOSE_LOW", "")
        head["GROUPS_SHARE_A_DOSE"] = groups_share_a_dose(data)
        if not results.exists():
            done.append({**head, "RUN": "not run", "THROUGH_TREND_TEST": 0, "WITH_A_DOSE": 0})
            continue
        try:
            rows = read_results(results)
        except (json.JSONDecodeError, OSError) as problem:
            done.append({**head, "RUN": f"unreadable: {problem}", "THROUGH_TREND_TEST": 0, "WITH_A_DOSE": 0})
            continue
        rows = [{**r, **judged(r, head)} for r in rows]
        with_dose = [r for r in rows if r.get("BMD") is not None]  # number() has already dropped "NaN"
        done.append({**head, "RUN": "ok", "THROUGH_TREND_TEST": len(rows), "WITH_A_DOSE": len(with_dose)})
        every += [{**head, **r} for r in rows]
    runs_table, endpoints = pd.DataFrame(done), pd.DataFrame(every)
    for frame in (runs_table, endpoints):
        if len(frame):
            frame["T"] = frame.TIME_POINT.map(lambda t: time_key(t.replace("day", " day").replace("hr", " hr")))
            frame.sort_values(["COMPOUND_NAME", "KIND", "KIND_OF_DATA", "T"], inplace=True)
            frame.drop(columns="T", inplace=True)
    runs_table.to_csv(OUT / "index" / "clinpath_runs_done.csv", index=False)
    endpoints.to_csv(OUT / "index" / "clinpath_endpoints.csv", index=False)
    print(f"{len(runs_table)} runs: {runs_table.RUN.value_counts().head(5).to_dict()}")
    if len(endpoints):
        print(f"{len(endpoints)} endpoints through the trend test; "
              f"{int(endpoints.BMD.notna().sum())} with a benchmark dose "
              f"({int(endpoints.USABLE.sum())} of them through the usual checks), "
              f"{int(endpoints.LOEL.notna().sum())} with a lowest effect level")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "configs":
        configs(sys.argv[2:] or KINDS)
    elif what == "collect":
        collect()
    else:
        sys.exit(__doc__)
