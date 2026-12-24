"""tooling/tggates/webapp/clinpath_app.py: what the clinical pathology pages ask for.

The pages (clinpath/index.html) show the benchmark dose analysis of the Open TG-GATEs clinical
chemistry, hematology and organ weights: every endpoint of every test at every time point,
whether a dose was reached, and one run in depth with the animals behind it.  Everything is
read from the tables ``tooling/tggates/clinpath_bmd.py collect`` wrote, and from the working
copies of the input files; nothing is modeled or written here.

Two results stand side by side for each endpoint, because neither covers the other:
  - the benchmark dose from model averaging at one standard deviation, where there is one;
  - the no effect and lowest effect levels of the Williams trend test, which stand where there
    is not (a strong response can still leave no modelable curve).

A verdict tells them apart, worked out here in one place (``verdict``), in plain words.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path  # noqa: F401  (used by with_ntp_levels)

import pandas as pd
from fastapi import APIRouter, HTTPException

from tooling.tggates.webapp.server import OUT

router = APIRouter()
VERDICTS = {
    "dose": "Benchmark dose reached",
    "level_only": "Effect level reached, but no benchmark dose",
    "no_response": "Responds by the trend test alone",
    "not_run": "Not run",
}
KINDS_OF_DATA = {"clinical_chemistry": "Clinical chemistry", "hematology": "Hematology", "organ_weight": "Organ weight"}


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


NTP_KEY = ["EXP_ID", "TIME_POINT", "KIND_OF_DATA", "ENDPOINT"]


def with_ntp_levels(endpoints: pd.DataFrame, index: Path) -> pd.DataFrame:
    """The effect levels of the NTP pairwise procedure (clinpath_loel.py) beside the engine's.

    They answer different questions and can disagree: the engine's come from its own Williams
    trend test, these from the test NTP's procedure chooses for the kind of data. Both are given.
    """
    try:
        levels = pd.read_csv(index / "clinpath_loel.csv", dtype={"EXP_ID": str})
    except FileNotFoundError:
        return endpoints
    levels = levels[levels.ENDPOINT.notna() & (levels.ENDPOINT != "")]
    keep = levels[[*NTP_KEY, "TREND_P", "DIRECTION", "TEST", "NOEL", "LOEL"]].rename(
        columns={"TREND_P": "NTP_TREND_P", "DIRECTION": "NTP_DIRECTION", "TEST": "NTP_TEST",
                 "NOEL": "NTP_NOEL", "LOEL": "NTP_LOEL"})
    return endpoints.merge(keep, on=NTP_KEY, how="left")


CATEGORY_KEY = ["EXP_ID", "TIME_POINT", "KIND_OF_DATA"]
PROBE_FILE = Path(__file__).resolve().parents[1] / "categories" / "clinpath_probes.tsv"


@lru_cache(maxsize=1)
def endpoints_with_a_category() -> frozenset:
    """The endpoints the mapping names. Terminal body weight is not one of them, by the mapping."""
    try:
        lines = PROBE_FILE.read_text(encoding="utf-8").splitlines()[1:]
    except FileNotFoundError:
        return frozenset()
    return frozenset(line.split("\t")[0] for line in lines if line.strip())


def categories_of_runs(index: Path) -> dict:
    """The defined category analysis (clinpath_categories.py), by run.

    One category per endpoint, so a category's numbers are its endpoint's; the step is there for
    the engine's own filters and for the note it carries when the mapping and the archive disagree.
    """
    try:
        frame = pd.read_csv(index / "clinpath_categories.csv", dtype={"EXP_ID": str})
        # only the words: a number left empty must stay empty, not become a string the pages cannot format
        for column in ("CATEGORY_ID", "CATEGORY_NAME", "ENDPOINTS_IN_CATEGORY", "COMPONENT_BMDS", "NOTE"):
            if column in frame:
                frame[column] = frame[column].fillna("")
    except FileNotFoundError:
        return {}
    by_run: dict[tuple, list] = {}
    for row in records(frame):
        by_run.setdefault(tuple(str(row[k]) for k in CATEGORY_KEY), []).append(row)
    return by_run


def categories_of_endpoints(by_run: dict) -> dict:
    """The categories each endpoint of each run is in: (run..., endpoint) -> its category rows."""
    by_endpoint: dict[tuple, list] = {}
    for run, rows in by_run.items():
        for row in rows:
            for endpoint in str(row["ENDPOINTS_IN_CATEGORY"]).split(", "):
                if endpoint:
                    by_endpoint.setdefault((*run, endpoint), []).append(row)
    return by_endpoint


def category_order(cid: str) -> tuple:
    panel, _, n = cid.rpartition(" ")
    return (panel, int(n) if n.isdigit() else 0)


def category_table(by_run: dict) -> list[dict]:
    """Each category over every run: how often it has a result, and how often that passed the engine's filters."""
    table: dict[str, dict] = {}
    for rows in by_run.values():
        for row in rows:
            t = table.setdefault(row["CATEGORY_ID"], {"id": row["CATEGORY_ID"], "name": row["CATEGORY_NAME"],
                                                      "results": 0, "passed": 0, "noted": 0})
            t["results"] += 1
            # by the dose, not by the engine's own count: it counts an endpoint with no benchmark
            # dose at all as having passed every filter, since a missing dose exceeds nothing
            t["passed"] += 1 if row.get("BMD_MEAN") is not None else 0
            t["noted"] += 1 if row.get("NOTE") else 0
    return sorted(table.values(), key=lambda t: category_order(t["id"]))


def verdict(row) -> str:
    if row.get("BMD") is not None and row["BMD"] == row["BMD"]:
        return "dose"
    if row.get("LOEL") is not None and row["LOEL"] == row["LOEL"]:
        return "level_only"
    return "no_response"


def group_means(index: Path) -> tuple[dict, dict]:
    """The group means behind every endpoint of every run: (run..., endpoint) -> doses, means, group sizes.

    Read from the working copies of the input files, so they are the numbers BMDExpress was given.
    A run whose dose cannot place its groups has none, and is counted with the reason: a chart
    that sets groups out by dose would put them in the wrong place.
    """
    listed = pd.read_csv(index / "clinpath_runs.csv", dtype={"EXP_ID": str})
    shared = {(r["EXP_ID"], r["TIME_POINT"], r["KIND_OF_DATA"])
              for r in records(pd.read_csv(index / "clinpath_runs_done.csv", dtype={"EXP_ID": str}))
              if r.get("GROUPS_SHARE_A_DOSE")}
    means: dict[tuple, dict] = {}
    left_out = {"two groups of the run share a dose, so the dose does not tell them apart": 0,
                "a dosed group is recorded at a dose the archive does not state": 0}
    for run in listed.to_dict("records"):
        key = (run["EXP_ID"], run["TIME_POINT"], run["KIND_OF_DATA"])
        try:
            data = read_animals(OUT / run["RESULTS"].replace(".results.json", ".data.txt"))
        except (OSError, ValueError, IndexError):
            continue
        levels = sorted(set(data["doses"]))
        if key in shared:
            left_out["two groups of the run share a dose, so the dose does not tell them apart"] += 1
            continue
        if 9999.0 in levels:
            left_out["a dosed group is recorded at a dose the archive does not state"] += 1
            continue
        if 0.0 not in levels or len(levels) < 2:
            continue
        for endpoint, values in data["values"].items():
            groups = [[v for v, d in zip(values, data["doses"]) if d == level and v is not None] for level in levels]
            if groups[0]:
                means[(*key, endpoint)] = {"DOSES": levels, "N": [len(g) for g in groups],
                                           "MEANS": [sum(g) / len(g) if g else None for g in groups]}
    return means, left_out


@lru_cache(maxsize=2)
def load(stamp: float) -> dict:
    """Every endpoint of every run, with its verdict and its dose as a share of the highest dose tested."""
    index = OUT / "index"
    runs = pd.read_csv(index / "clinpath_runs_done.csv", dtype={"EXP_ID": str}).fillna("")
    endpoints = pd.read_csv(index / "clinpath_endpoints.csv", dtype={"EXP_ID": str})
    endpoints = with_ntp_levels(endpoints, index)
    endpoints["DOSE_HIGH"] = pd.to_numeric(endpoints.DOSE_HIGH, errors="coerce")
    by_run = categories_of_runs(index)
    by_endpoint = categories_of_endpoints(by_run)
    means, left_out = group_means(index)
    rows = []
    for n, row in enumerate(endpoints.to_dict("records")):
        row = {k: clean(v) for k, v in row.items()}
        row["ID"] = n
        mine = by_endpoint.get((row["EXP_ID"], row["TIME_POINT"], row["KIND_OF_DATA"], row["ENDPOINT"]), [])
        # the group means behind the row, for the chart of the list (absent where the dose cannot place them)
        row.update(means.get((row["EXP_ID"], row["TIME_POINT"], row["KIND_OF_DATA"], row["ENDPOINT"]),
                             {"DOSES": None, "MEANS": None, "N": None}))
        row["CATEGORY_IDS"] = [c["CATEGORY_ID"] for c in mine]
        # one answer per endpoint: the category has a benchmark dose left after the engine's filters
        passed = [c for c in mine if c.get("BMD_MEAN") is not None]
        row["CATEGORY_PASSED"] = bool(passed) if mine else None
        row["CATEGORY_BMD"] = passed[0].get("BMD_MEAN") if passed else None
        # where the engine gives no average: the mean of its component doses, computed in this project
        here = [c for c in mine if c.get("BMD_MEAN_COMPUTED_HERE_FROM_COMPONENT_BMDS") is not None]
        row["CATEGORY_BMD_COMPUTED_HERE"] = here[0]["BMD_MEAN_COMPUTED_HERE_FROM_COMPONENT_BMDS"] if here else None
        row["CATEGORY_COMPONENT_BMDS"] = here[0].get("COMPONENT_BMDS") if here else None
        row["CATEGORY_NOTE"] = "; ".join(sorted({c["NOTE"] for c in mine if c.get("NOTE")}))
        row["VERDICT"] = verdict(row)
        high = row.get("DOSE_HIGH")
        for what in ("BMD", "LOEL"):
            value = row.get(what)
            row[f"{what}_FRACTION"] = value / high if value and high else None
        rows.append(row)
    return {"endpoints": rows, "runs": records(runs), "by_id": {r["ID"]: r for r in rows},
            "categories": by_run, "category_table": category_table(by_run),
            "not_charted": [{"n": n, "why": why} for why, n in left_out.items() if n]}


def data() -> dict:
    try:
        stamp = (OUT / "index" / "clinpath_endpoints.csv").stat().st_mtime
    except FileNotFoundError:
        raise HTTPException(404, "The benchmark dose results have not been gathered yet.") from None
    return load(stamp)


@router.get("/api/summary")
def summary():
    """What there is: the counts by verdict and by kind of data."""
    d = data()
    rows, runs = d["endpoints"], d["runs"]
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["VERDICT"]] = counts.get(row["VERDICT"], 0) + 1
    return {
        "verdicts": VERDICTS, "kinds_of_data": KINDS_OF_DATA,
        "endpoints": len(rows), "runs": len(runs),
        "runs_ok": sum(1 for r in runs if r["RUN"] == "ok"),
        "measured": int(sum(r["ENDPOINTS"] for r in runs
                            if r["RUN"] == "ok" and isinstance(r["ENDPOINTS"], (int, float)))),
        "usable": sum(1 for r in rows if r.get("USABLE")),
        "categories": sum(len(v) for v in d["categories"].values()),
        "categories_noted": sum(1 for v in d["categories"].values() for r in v if r.get("NOTE")),
        "categories_passed": sum(t["passed"] for t in d["category_table"]),
        "category_table": d["category_table"],
        "not_charted": d["not_charted"],
        "counts": [{"verdict": v, "label": VERDICTS[v], "n": counts.get(v, 0)} for v in VERDICTS],
        "says": "Williams trend test at p < 0.05, then benchmark dose by ToxicR model averaging "
                "at one standard deviation, on data loaded untransformed.",
    }


@router.get("/api/endpoints")
def endpoints():
    """Every endpoint that went through the trend test, with its benchmark dose and its effect levels."""
    return {"endpoints": data()["endpoints"]}


@router.get("/api/runs")
def runs():
    """Every run: one test at one time point for one kind of data."""
    return {"runs": data()["runs"]}


def why_no_categories(endpoints: list[dict]) -> str:
    """Why a run that responded has no category: in plain words, and never 'nobody looked'.

    Every project was categorized, so the only cause left is an endpoint the mapping does not
    name. If one day there is another, say that the result is missing rather than explain it away.
    """
    named = endpoints_with_a_category()
    without = sorted({e["ENDPOINT"] for e in endpoints if e["ENDPOINT"] not in named})
    if not without:
        return ("The category analysis has no result for this run, and the mapping does name its endpoints. "
                "That should not happen: the result is missing, not absent.")
    if len(without) == len(endpoints):
        return ("None of the endpoints that responded in this run are named in the mapping, so there is nothing "
                "to categorize: " + ", ".join(without) + ".")
    return "These endpoints of the run are not named in the mapping: " + ", ".join(without) + "."


def working_copy(row: dict) -> Path:
    """The file given to BMDExpress for this run: the input file without its header."""
    kind, kind_of_data = row["KIND"], row["KIND_OF_DATA"]
    folder = OUT / "clinpath" / kind
    slug = next((p.name for p in folder.iterdir()
                 if p.is_dir() and any(f.name.startswith(f"{p.name}.") for f in p.glob("*.data.txt"))
                 and f"exp{row['EXP_ID']}." in " ".join(f.name for f in p.glob("*.data.txt"))), None)
    if slug is None:
        raise HTTPException(404, "The data of this run is not where the table says.")
    pattern = f"*.exp{row['EXP_ID']}.{row['TIME_POINT']}.{kind_of_data}.data.txt"
    found = sorted((folder / slug).glob(pattern))
    if not found:
        raise HTTPException(404, "The data of this run is not where the table says.")
    return found[0]


def read_animals(path: Path) -> dict:
    """The animals of a run: the dose of each, and the value of each endpoint in each."""
    lines = [ln.split("\t") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    animals, doses = lines[0][1:], [float(x) for x in lines[1][1:]]
    values = {row[0]: [float(x) if x not in ("", "NA") else None for x in row[1:]] for row in lines[2:]}
    return {"animals": animals, "doses": doses, "values": values}


@router.get("/api/run")
def run(exp: str, time_point: str, kind_of_data: str):
    """One run in depth: every endpoint of it, and every animal behind them."""
    d = data()
    mine = [r for r in d["endpoints"]
            if r["EXP_ID"] == exp and r["TIME_POINT"] == time_point and r["KIND_OF_DATA"] == kind_of_data]
    if not mine:
        raise HTTPException(404, "There is no such run.")
    # only what describes the run itself: every other field belongs to one endpoint
    about = {k: mine[0].get(k) for k in ("KIND_OF_DATA", "KIND", "EXP_ID", "TIME_POINT", "ENDPOINTS", "ANIMALS",
                                         "COMPOUND_NAME", "DOSE_UNIT", "DOSE_HIGH")}
    found = d["categories"].get((exp, time_point, kind_of_data), [])
    return {"about": about, "endpoints": mine, "categories": found,
            "no_categories_because": why_no_categories(mine) if not found else None,
            **read_animals(working_copy(mine[0]))}


# ---------- a project as BMDExpress would show it ----------

TABLES = OUT / "clinpath_tables"
JAVA_DRIVER = Path(__file__).resolve().parents[1] / "java"
CATEGORIES = Path(__file__).resolve().parents[1] / "categories"


def principal_components(table: dict) -> dict:
    """The samples of the expression data on their principal components, as BMDExpress's PCA charts place them.

    Endpoints are centered and scaled first: they are in different units, and an unscaled
    component would be whichever endpoint has the largest numbers.
    """
    import numpy as np

    samples = table["header"][1:]
    values = np.array([[v if isinstance(v, (int, float)) else np.nan for v in row[1:]] for row in table["rows"]], dtype=float)
    values = values[~np.isnan(values).any(axis=1)]
    values = values[values.std(axis=1) > 0]
    if values.shape[0] < 2 or values.shape[1] < 3:
        return {"samples": samples, "components": [], "explained": []}
    scaled = ((values - values.mean(axis=1, keepdims=True)) / values.std(axis=1, keepdims=True)).T   # samples x endpoints
    u, sizes, _ = np.linalg.svd(scaled - scaled.mean(axis=0), full_matrices=False)
    keep = min(4, len(sizes))
    explained = (sizes ** 2 / (sizes ** 2).sum())[:keep]
    return {"samples": samples, "components": (u[:, :keep] * sizes[:keep]).T.tolist(), "explained": explained.tolist()}


@router.get("/api/bmdexpress")
def bmdexpress(exp: str, time_point: str, kind_of_data: str):
    """One run as BMDExpress itself would show it: every analysis of its project, with the engine's own columns.

    The tables are asked of the engine (tooling/tggates/java/ProjectTables.java), from the project
    the benchmark dose work saved, the first time a run is opened, and kept. Nothing is modeled again.
    """
    import json
    import subprocess

    import os

    jar = os.environ.get("BMDX_JAR", "/workspace/BMDExpress-Web-Edition/lib/bmdexpress3-3.0.0-SNAPSHOT.jar")
    deps = os.environ.get("BMDX_DEPS", "/workspace/BMDExpress-3/target/deps")
    native = os.environ.get("BMDX_NATIVE", "/workspace/BMDExpress-3")

    listed = pd.read_csv(OUT / "index" / "clinpath_runs.csv", dtype={"EXP_ID": str})
    mine = listed[(listed.EXP_ID == exp) & (listed.TIME_POINT == time_point) & (listed.KIND_OF_DATA == kind_of_data)]
    if not len(mine):
        raise HTTPException(404, "There is no such run.")
    results = Path(mine.iloc[0]["RESULTS"])
    project = OUT / str(results).replace(".results.json", ".bm2")
    kept = TABLES / results.relative_to("clinpath").with_suffix("").with_suffix(".tables.json")
    if not kept.exists():
        if not project.exists():
            raise HTTPException(404, "The BMDExpress project of this run is not there.")
        kept.parent.mkdir(parents=True, exist_ok=True)
        home = Path(__file__).resolve().parents[3] / "assets" / "bmdexpress-annotations" / "home"
        done = subprocess.run(
            ["/opt/liberica-jdk-21/bin/java", "-Xmx2g", f"-Djava.library.path={native}", f"-Duser.home={home}",
             "-cp", f"{jar}:{deps}/*:{JAVA_DRIVER}", "ProjectTables", str(project),
             str(CATEGORIES / "clinpath_categories.used.tsv"), str(CATEGORIES / "clinpath_probes.tsv"), str(kept)],
            capture_output=True, text=True, errors="replace", timeout=300)
        if done.returncode != 0 or not kept.exists():
            raise HTTPException(500, "BMDExpress could not open the project of this run.")
    document = json.loads(kept.read_text(encoding="utf-8"))
    about = next((r for r in data()["runs"] if r["EXP_ID"] == exp and r["TIME_POINT"] == time_point
                  and r["KIND_OF_DATA"] == kind_of_data), {})
    data_table = next((t for t in document["tables"] if t["group"] == "Expression Data"), None)
    return {**document, "about": about, "pca": principal_components(data_table) if data_table else None}
