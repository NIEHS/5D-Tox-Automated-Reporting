"""tooling/tggates/webapp/bmdexpress_app.py: what the BMD Express UI Layout pages ask for.

The pages (bmdexpress/index.html) are a facsimile of the BMDExpress desktop program, on one
project whose experiments are opened a few at a time: an experiment is one run of the clinical
pathology and organ weight work, or of the gene expression arrays. Everything they
show is asked of the engine itself, from the project the benchmark dose work saved
(tooling/tggates/java/ProjectTables.java): every analysis with the engine's own columns, its
analysis information, and each fitted curve sampled from the engine's model. Nothing is
modeled again, and nothing here is worked out from the other pages' tables.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import subprocess
import time
import zipfile
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from tooling.tggates.webapp.server import OUT

router = APIRouter()
TABLES = OUT / "clinpath_tables"
JAVA_DRIVER = Path(__file__).resolve().parents[1] / "java"
CATEGORIES = Path(__file__).resolve().parents[1] / "categories"
JAR = os.environ.get("BMDX_JAR", "/workspace/BMDExpress-Web-Edition/lib/bmdexpress3-3.0.0-SNAPSHOT.jar")


def clean(value):
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value.item() if hasattr(value, "item") else value


_LISTED: dict = {"at": 0.0, "experiments": [], "by_key": {}}


def experiments() -> dict:
    """Every experiment there is: one for each run that went through, of the clinical work and of the arrays.

    An experiment is one BMDExpress project file. The array runs are still being made, so the
    list is read again once a minute: an experiment is listed when its run says it finished.
    """
    if time.time() - _LISTED["at"] < 60:
        return _LISTED
    listed = []
    index = OUT / "index"
    clinical = pd.read_csv(index / "clinpath_runs.csv", dtype=str).fillna("")
    done = pd.read_csv(index / "clinpath_runs_done.csv", dtype=str).fillna("")
    went = {(r.EXP_ID, r.TIME_POINT, r.KIND_OF_DATA): r for r in done[done.RUN == "ok"].itertuples()}
    for run in clinical.itertuples():
        about = went.get((run.EXP_ID, run.TIME_POINT, run.KIND_OF_DATA))
        if about is None:
            continue
        stem = run.RESULTS[: -len(".results.json")]
        listed.append({"KEY": f"{run.EXP_ID}/{run.TIME_POINT}/{run.KIND_OF_DATA}", "NAME": Path(stem).name, "STEM": stem,
                       "COMPOUND_NAME": about.COMPOUND_NAME, "KIND": run.KIND, "EXP_ID": run.EXP_ID, "TIME_POINT": run.TIME_POINT,
                       "DATA": run.KIND_OF_DATA, "DOSE_UNIT": about.DOSE_UNIT, "CATEGORIES": True})
    try:
        arrays = pd.read_csv(index / "expression_rma_runs.csv", dtype=str).fillna("")
        units = pd.read_csv(index / "tests.csv", dtype=str).fillna("").set_index("EXP_ID").DOSE_UNIT.to_dict()
    except FileNotFoundError:
        arrays, units = pd.DataFrame(), {}
    for run in arrays.itertuples():
        try:
            finished = (OUT / f"{run.STEM}.status").read_text()[:2] == "ok" and (OUT / f"{run.STEM}.bm2").exists()
        except OSError:
            finished = False
        if not finished:
            continue
        time_point = run.TIME_POINT.replace(" ", "")
        listed.append({"KEY": f"{run.EXP_ID}/{time_point}/gene_expression/{run.ORGAN}", "NAME": Path(run.STEM).name, "STEM": run.STEM,
                       "COMPOUND_NAME": run.COMPOUND_NAME, "KIND": run.KIND, "EXP_ID": run.EXP_ID, "TIME_POINT": time_point,
                       "DATA": "gene_expression", "ORGAN": run.ORGAN, "DOSE_UNIT": units.get(run.EXP_ID, ""), "CATEGORIES": False})
    _LISTED.update(at=time.time(), experiments=listed, by_key={e["KEY"]: e for e in listed})
    return _LISTED


@router.get("/api/experiments")
def experiments_listed():
    """The experiments of the project, as File > Open Experiments lists them."""
    return {"experiments": [{k: v for k, v in e.items() if k != "STEM"} for e in experiments()["experiments"]]}


@router.get("/splash.png")
def splash():
    """BMDExpress's own opening picture, read from its jar: it is shown where the program shows it."""
    try:
        with zipfile.ZipFile(JAR) as jar:
            return Response(jar.read("splash.png"), media_type="image/png")
    except (OSError, KeyError):
        raise HTTPException(404, "The picture is not there.") from None


def principal_components(header: list, rows: list) -> dict:
    """The samples of the expression data on their principal components, as BMDExpress's PCA charts place them.

    Probes are centered and scaled first: clinical endpoints are in different units, and an
    unscaled component would be whichever has the largest numbers.
    """
    import numpy as np

    samples = header[1:]
    values = np.array([[v if isinstance(v, (int, float)) else np.nan for v in row[1:]] for row in rows], dtype=float)
    values = values[~np.isnan(values).any(axis=1)]
    values = values[values.std(axis=1) > 0]
    if values.shape[0] < 2 or values.shape[1] < 3:
        return {"samples": samples, "components": [], "explained": []}
    scaled = ((values - values.mean(axis=1, keepdims=True)) / values.std(axis=1, keepdims=True)).T   # samples x probes
    u, sizes, _ = np.linalg.svd(scaled - scaled.mean(axis=0), full_matrices=False)
    keep = min(4, len(sizes))
    explained = (sizes ** 2 / (sizes ** 2).sum())[:keep]
    return {"samples": samples, "components": (u[:, :keep] * sizes[:keep]).T.tolist(), "explained": explained.tolist()}


def java(*arguments: str, heap: str = "6g") -> subprocess.CompletedProcess:
    deps = os.environ.get("BMDX_DEPS", "/workspace/BMDExpress-3/target/deps")
    native = os.environ.get("BMDX_NATIVE", "/workspace/BMDExpress-3")
    home = Path(__file__).resolve().parents[3] / "assets" / "bmdexpress-annotations" / "home"
    return subprocess.run(
        ["/opt/liberica-jdk-21/bin/java", f"-Xmx{heap}", f"-Djava.library.path={native}", f"-Duser.home={home}",
         "-cp", f"{JAR}:{deps}/*:{JAVA_DRIVER}", "ProjectTables", *arguments],
        capture_output=True, text=True, errors="replace", timeout=600)


def opened(key: str) -> tuple[dict, Path]:
    """The experiment and the folder its tables are kept in, asked of the engine the first time."""
    experiment = experiments()["by_key"].get(key)
    if experiment is None:
        raise HTTPException(404, "There is no such experiment.")
    kept = TABLES / experiment["STEM"]
    if not (kept / "meta.json").exists():
        project = OUT / f"{experiment['STEM']}.bm2"
        if not project.exists():
            raise HTTPException(404, "The BMDExpress project of this experiment is not there.")
        files = ([str(CATEGORIES / "clinpath_categories.used.tsv"), str(CATEGORIES / "clinpath_probes.tsv")]
                 if experiment["CATEGORIES"] else ["-", "-"])   # the arrays' category mapping has not been given yet
        java(str(project), *files, str(kept))
        if not (kept / "meta.json").exists():
            raise HTTPException(500, "BMDExpress could not open the project of this experiment.")
    return experiment, kept


@router.get("/api/experiment")
def experiment_opened(key: str):
    """One experiment as BMDExpress itself would show it: its analyses, with the engine's own column headings.

    The rows of an analysis are asked for separately (api/table): an array has tens of thousands.
    """
    experiment, kept = opened(key)
    document = json.loads((kept / "meta.json").read_text(encoding="utf-8"))
    pca = kept / "pca.json"
    if not pca.exists() and document["tables"] and document["tables"][0]["group"] == "Expression Data":
        with gzip.open(kept / "table_0.json.gz", "rt", encoding="utf-8") as rows:
            pca.write_text(json.dumps(principal_components(document["tables"][0]["header"], json.load(rows))), encoding="utf-8")
    return {**document, "about": {k: v for k, v in experiment.items() if k != "STEM"},
            "pca": json.loads(pca.read_text(encoding="utf-8")) if pca.exists() else None}


@router.get("/api/table")
def table_rows(key: str, n: int):
    """The rows of one analysis of an experiment, as the engine wrote them (sent as they are kept, compressed)."""
    _, kept = opened(key)
    try:
        return Response((kept / f"table_{n}.json.gz").read_bytes(), media_type="application/json",
                        headers={"Content-Encoding": "gzip"})
    except OSError:
        raise HTTPException(404, "The experiment has no such analysis.") from None


@router.get("/api/curve")
def curve(key: str, probe: str):
    """One probe's animals and fitted models, sampled from the engine: asked for where an experiment has too many to carry."""
    experiment, kept = opened(key)
    name = hashlib.sha1(probe.encode("utf-8")).hexdigest()[:16]
    found = kept / "curves" / f"{name}.json"
    if not found.exists():
        found.parent.mkdir(exist_ok=True)
        java("curve", str(OUT / f"{experiment['STEM']}.bm2"), probe, str(found))
    try:
        answer = json.loads(found.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        answer = None
    if answer is None:
        raise HTTPException(404, "This probe has no fitted curve.")
    return answer
