"""tooling/tggates/webapp/bmdexpress_app.py: what the BMD Express UI Layout pages ask for.

The pages (bmdexpress/index.html) are a facsimile of the BMDExpress desktop program, opened on
one project at a time: one run of the clinical pathology and organ weight work. Everything they
show is asked of the engine itself, from the project the benchmark dose work saved
(tooling/tggates/java/ProjectTables.java): every analysis with the engine's own columns, its
analysis information, and each fitted curve sampled from the engine's model. Nothing is
modeled again, and nothing here is worked out from the other pages' tables.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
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


@router.get("/api/projects")
def projects():
    """The projects there are: one for each run that went through, as File > Open Project lists them."""
    runs = pd.read_csv(OUT / "index" / "clinpath_runs_done.csv", dtype={"EXP_ID": str}).fillna("")
    runs = runs[runs.RUN == "ok"]
    keep = ["COMPOUND_NAME", "KIND", "EXP_ID", "TIME_POINT", "KIND_OF_DATA", "DOSE_UNIT", "ANIMALS", "ENDPOINTS"]
    return {"projects": [{k: clean(v) for k, v in row.items()} for row in runs[keep].to_dict("records")]}


@router.get("/splash.png")
def splash():
    """BMDExpress's own opening picture, read from its jar: it is shown where the program shows it."""
    try:
        with zipfile.ZipFile(JAR) as jar:
            return Response(jar.read("splash.png"), media_type="image/png")
    except (OSError, KeyError):
        raise HTTPException(404, "The picture is not there.") from None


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


@router.get("/api/project")
def project_tables(exp: str, time_point: str, kind_of_data: str):
    """One run as BMDExpress itself would show it: every analysis of its project, with the engine's own columns.

    The tables are asked of the engine (tooling/tggates/java/ProjectTables.java), from the project
    the benchmark dose work saved, the first time a run is opened, and kept. Nothing is modeled again.
    """
    jar = JAR
    deps = os.environ.get("BMDX_DEPS", "/workspace/BMDExpress-3/target/deps")
    native = os.environ.get("BMDX_NATIVE", "/workspace/BMDExpress-3")

    listed = pd.read_csv(OUT / "index" / "clinpath_runs.csv", dtype={"EXP_ID": str})
    mine = listed[(listed.EXP_ID == exp) & (listed.TIME_POINT == time_point) & (listed.KIND_OF_DATA == kind_of_data)]
    if not len(mine):
        raise HTTPException(404, "There is no such run.")
    results = Path(mine.iloc[0]["RESULTS"])
    project = OUT / str(results).replace(".results.json", ".bm2")
    kept = TABLES / results.relative_to("clinpath").with_suffix("").with_suffix(".project.json")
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
    about = next((r for r in projects()["projects"] if r["EXP_ID"] == exp and r["TIME_POINT"] == time_point
                  and r["KIND_OF_DATA"] == kind_of_data), {})
    data_table = next((t for t in document["tables"] if t["group"] == "Expression Data"), None)
    return {**document, "about": about, "pca": principal_components(data_table) if data_table else None}
