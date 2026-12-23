"""tooling/tggates/clinpath_categories.py: the defined category analysis of the Open TG-GATEs
clinical pathology and organ weights, on the projects that were already made.

    python -I tooling/tggates/clinpath_categories.py probes    # the probe file, from our endpoint names
    python -I tooling/tggates/clinpath_categories.py run [workers]
    python -I tooling/tggates/clinpath_categories.py collect

The category mapping is the study director's, kept verbatim at
``tooling/tggates/categories/clinpath_categories.tsv``: Category ID, Category Name, Category
Component.  BMDExpress needs a second file beside it, the probe file, which says which array
probe carries which component; that one is derived from our endpoint names here, because two of
them do not match the mapping's words:

  - the mapping's organ weight components are ``liver`` and ``kidney``, while the archive measures
    ``LIVER(g)``, ``KIDNEY_L(g)``, ``KIDNEY_R(g)``, ``KIDNEY_TOTAL(g)`` and ``TERMINAL_BW(g)``.
    The left, right and total kidney weights are all carried into ``kidney`` (as asked on
    2026-12-23); terminal body weight has no category and is left out.
  - everything else carries its own name.

Nothing is run again: ``run`` opens each project that the benchmark dose work already wrote and
adds a category analysis to a copy of it (tooling/tggates/java/CategoryOnBm2.java), leaving the
original alone.

Two things about the mapping are reported rather than silently changed (``collect``):
  - a category whose panel is not the panel the endpoint is measured in.  ``Plat(x10_4/uL)`` and
    ``Fbg(mg/dL)`` are Biochemistry 1 and 2 in the mapping, but the archive measures both in the
    hematology panel, so they arrive under a Biochemistry heading inside a hematology result.
  - a component that belongs to more than one category.  ``Plat(x10_4/uL)`` is both Biochemistry 1
    and Hematology 8, so it is reported twice with the same numbers.

Where things are (each can be set): TGGATES_OUT, BMDX_JAR, BMDX_DEPS, BMDX_NATIVE, BMDX_JAVA.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clinpath_bmd import DEPS, JAR, NATIVE  # noqa: E402
from organize import OUT  # noqa: E402

HERE = Path(__file__).resolve().parent
CATEGORY_FILE = HERE / "categories" / "clinpath_categories.tsv"
PROBE_FILE = HERE / "categories" / "clinpath_probes.tsv"
DRIVER = HERE / "java"
JAVA = os.environ.get("BMDX_JAVA", "/opt/liberica-jdk-21/bin/java")
WORK = OUT / "clinpath_categories"
ANNOTATION_HOME = Path(os.environ.get(
    "BMDX_ANNOTATION_HOME", Path(__file__).resolve().parents[2] / "assets" / "bmdexpress-annotations" / "home"))

# the endpoints whose name is not the component's name
ORGAN_WEIGHT = {"LIVER(g)": "liver", "KIDNEY_L(g)": "kidney", "KIDNEY_R(g)": "kidney",
                "KIDNEY_TOTAL(g)": "kidney"}
LEFT_OUT = {"TERMINAL_BW(g)": "the mapping gives body weight no category"}
PANEL_OF_DATA = {"clinical_chemistry": "Biochemistry", "hematology": "Hematology",
                 "organ_weight": "Organ Weight"}


def endpoints() -> pd.DataFrame:
    return pd.read_csv(OUT / "index" / "clinpath_endpoints.csv", dtype={"EXP_ID": str})


def probes() -> None:
    """The probe file: which array probe carries which category component."""
    names = sorted(endpoints().ENDPOINT.unique())
    rows = []
    for name in names:
        if name in LEFT_OUT:
            continue
        rows.append((name, ORGAN_WEIGHT.get(name, name)))
    PROBE_FILE.write_text("Array Probe\tCategory Component\n"
                          + "".join(f"{a}\t{b}\n" for a, b in rows), encoding="utf-8")
    print(f"{len(rows)} probes written to {PROBE_FILE}")
    for name, why in LEFT_OUT.items():
        if name in names:
            print(f"  left out: {name} ({why})")
    folded = {}
    for name, component in ORGAN_WEIGHT.items():
        folded.setdefault(component, []).append(name)
    for component, mine in folded.items():
        if len(mine) > 1:
            print(f"  carried into '{component}': {', '.join(mine)}")


def one(project: Path) -> tuple[Path, str]:
    """One project categorized into a copy of itself; the original is not touched."""
    out = WORK / project.relative_to(OUT / "clinpath")
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.with_suffix("")
    if Path(f"{stem}.json").exists():
        return project, "already done"
    done = subprocess.run(
        [JAVA, "-Xmx3g", f"-Djava.library.path={NATIVE}",
         # the engine looks for chip annotation it does not need on a "generic" platform; pointing
         # it at the copy already downloaded keeps it from asking the network once per project
         f"-Duser.home={ANNOTATION_HOME}",
         "-cp", f"{JAR}:{DEPS}/*:{DRIVER}",
         "CategoryOnBm2", str(project), str(CATEGORY_FILE), str(PROBE_FILE),
         f"{stem}.bm2", f"{stem}.json"],
        capture_output=True, text=True, errors="replace", timeout=900)
    if done.returncode != 0 or not Path(f"{stem}.json").exists():
        first = next((ln for ln in done.stdout.splitlines() + done.stderr.splitlines()
                      if "Exception" in ln or "Error" in ln), "no results")
        return project, f"failed: {first[:160]}"
    Path(f"{stem}.bm2").unlink(missing_ok=True)   # the copy is large and nothing reads it back
    return project, "ok"


def run(workers: int = 4) -> None:
    projects = sorted((OUT / "clinpath").rglob("*.bm2"))
    print(f"{len(projects)} projects to categorize, {workers} at a time")
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for n, (project, said) in enumerate(pool.map(one, projects), start=1):
            key = said if said in ("ok", "already done") else "failed"
            counts[key] = counts.get(key, 0) + 1
            if said.startswith("failed"):
                print(f"  {project.name}: {said}")
            if n % 400 == 0:
                print(f"  {n} of {len(projects)}")
    print(f"done: {counts}")


def mapping() -> tuple[dict[str, list[str]], dict[str, str]]:
    """The mapping as given: which categories a component belongs to, and each category's panel."""
    table = pd.read_csv(CATEGORY_FILE, sep="\t", dtype=str)
    by_component: dict[str, list[str]] = {}
    panel: dict[str, str] = {}
    for row in table.to_dict("records"):
        by_component.setdefault(row["Category Component"], []).append(row["Category ID"])
        panel[row["Category ID"]] = row["Category ID"].rsplit(" ", 1)[0]
    return by_component, panel


def number(value):
    """BMDExpress writes a missing number as the STRING "NaN"."""
    if isinstance(value, str):
        return None if value.strip() in ("NaN", "Infinity", "-Infinity", "") else value
    if isinstance(value, float) and value != value:
        return None
    return value


def note_lost_to_a_missing_dose(frame: pd.DataFrame) -> pd.DataFrame:
    """Mark a category that has no benchmark dose only because one of its endpoints has none.

    The engine averages the endpoints of a category, and an endpoint that went through the trend
    test but got no benchmark dose enters that average as a missing number, which leaves no
    average at all. It can only happen where a category holds several endpoints: here, kidney,
    with its left, right and total weights. The endpoints' own doses are on the endpoint table.
    """
    try:
        endpoints = pd.read_csv(OUT / "index" / "clinpath_endpoints.csv", dtype={"EXP_ID": str})
    except FileNotFoundError:
        return frame
    has_dose = {(r.EXP_ID, r.TIME_POINT, r.KIND_OF_DATA, r.ENDPOINT): r.BMD == r.BMD
                for r in endpoints.itertuples()}
    notes = []
    for row in frame.to_dict("records"):
        note = row["NOTE"]
        names = [n for n in str(row["ENDPOINTS_IN_CATEGORY"]).split(", ") if n]
        mine = [has_dose[k] for n in names
                if (k := (row["EXP_ID"], row["TIME_POINT"], row["KIND_OF_DATA"], n)) in has_dose]
        no_dose = row["BMD_MEAN"] is None or row["BMD_MEAN"] != row["BMD_MEAN"]
        if no_dose and len(mine) > 1 and any(mine) and not all(mine):
            lost = ("the category has no benchmark dose because one of its endpoints has none: the engine "
                    "averages them, and a missing one leaves no average; the others' doses are on the endpoint table")
            note = f"{note}; {lost}" if note else lost
        notes.append(note)
    frame["NOTE"] = notes
    return frame


def collect() -> None:
    by_component, panel_of = mapping()
    component_of = {}
    for line in PROBE_FILE.read_text(encoding="utf-8").splitlines()[1:]:
        probe, component = line.split("\t")
        component_of.setdefault(component, []).append(probe)

    rows = []
    for results in sorted(WORK.rglob("*.json")):
        name = results.name[: -len(".json")]
        parts = name.split(".")
        exp, time, kind_of_data = parts[-3].removeprefix("exp"), parts[-2], parts[-1]
        kind = results.parent.parent.name
        found = json.loads(results.read_text(encoding="utf-8")).get("categoryAnalysisResults") or []
        for group in found:
            for r in group.get("categoryAnalsyisResults") or []:
                who = r.get("categoryIdentifier") or {}
                cid, title = who.get("id", ""), who.get("title", "")
                shared = by_component.get(title, [])
                notes = []
                if panel_of.get(cid) and panel_of[cid] != PANEL_OF_DATA.get(kind_of_data):
                    notes.append(f"the mapping files this under {panel_of[cid]}, but the archive "
                                 f"measures it in the {PANEL_OF_DATA.get(kind_of_data, kind_of_data)} panel")
                if len(shared) > 1:
                    notes.append("the mapping gives this endpoint more than one category ("
                                 + ", ".join(shared) + "), so it is reported once under each")
                rows.append({
                    "KIND": kind, "EXP_ID": exp, "TIME_POINT": time, "KIND_OF_DATA": kind_of_data,
                    "CATEGORY_ID": cid, "CATEGORY_NAME": title,
                    "ENDPOINTS_IN_CATEGORY": ", ".join(component_of.get(title, [])),
                    "WITH_A_DOSE": r.get("genesWithBMDLessEqualHighDose"),
                    "PASSED_ALL_FILTERS": r.get("genesThatPassedAllFilters"),
                    "BMD_MEAN": number(r.get("bmdMean")), "BMD_MEDIAN": number(r.get("bmdMedian")),
                    "BMD_MINIMUM": number(r.get("bmdMinimum")),
                    "BMDL_MEAN": number(r.get("bmdlMean")), "BMDU_MEAN": number(r.get("bmduMean")),
                    "NOTE": "; ".join(notes),
                })
    frame = pd.DataFrame(rows)
    frame = note_lost_to_a_missing_dose(frame)
    out = OUT / "index" / "clinpath_categories.csv"
    frame.to_csv(out, index=False)
    print(f"{len(frame)} category results from {len(set(zip(frame.EXP_ID, frame.TIME_POINT, frame.KIND_OF_DATA)))} runs"
          if len(frame) else "no category results found")
    if len(frame):
        flagged = frame[frame.NOTE != ""]
        print(f"{len(flagged)} carry a note:")
        for note, g in flagged.groupby("NOTE"):
            print(f"  {len(g):5}  {note[:120]}")
        print(f"written to {out}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "probes":
        probes()
    elif what == "run":
        run(int(sys.argv[2]) if len(sys.argv) > 2 else 4)
    elif what == "collect":
        collect()
    else:
        sys.exit(__doc__)
