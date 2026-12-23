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
    The kidney category is given three components, one per weight (as asked on 2026-12-23), so
    each keeps its own benchmark dose and the category is their summary.  They were first all
    carried into the one ``kidney`` component, but the engine averages the endpoints of a
    component, and one that responded without a benchmark dose left no average at all: 12 runs
    lost their kidney dose that way.  Terminal body weight has no category and is left out.
  - everything else carries its own name.

The mapping file itself is not edited.  ``probes`` writes the category file the engine is given,
``clinpath_categories.used.tsv``, which is the mapping with the kidney row written three times.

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
USED_CATEGORY_FILE = HERE / "categories" / "clinpath_categories.used.tsv"
PROBE_FILE = HERE / "categories" / "clinpath_probes.tsv"
DRIVER = HERE / "java"
JAVA = os.environ.get("BMDX_JAVA", "/opt/liberica-jdk-21/bin/java")
WORK = OUT / "clinpath_categories"
ANNOTATION_HOME = Path(os.environ.get(
    "BMDX_ANNOTATION_HOME", Path(__file__).resolve().parents[2] / "assets" / "bmdexpress-annotations" / "home"))

# the endpoints whose name is not the component's name
ORGAN_WEIGHT = {"LIVER(g)": "liver"}
# a component of the mapping that is given to the engine as several, one per endpoint
SPLIT = {"kidney": ["KIDNEY_L(g)", "KIDNEY_R(g)", "KIDNEY_TOTAL(g)"]}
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
    table = pd.read_csv(CATEGORY_FILE, sep="\t", dtype=str)
    used = []
    for row in table.to_dict("records"):
        for component in SPLIT.get(row["Category Component"], [row["Category Component"]]):
            used.append({**row, "Category Component": component})
    pd.DataFrame(used).to_csv(USED_CATEGORY_FILE, sep="\t", index=False)
    print(f"{len(used)} rows written to {USED_CATEGORY_FILE} (the mapping has {len(table)})")
    for component, mine in SPLIT.items():
        print(f"  '{component}' is given as {len(mine)} components: {', '.join(mine)}")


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
         "CategoryOnBm2", str(project), str(USED_CATEGORY_FILE), str(PROBE_FILE),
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


def component_doses(result: dict) -> str:
    """Each component's own benchmark dose, as the engine lists them; only said where there are several."""
    names = [n for n in str(result.get("probeIds") or "").split(";") if n]
    doses = str(result.get("bmdlist") or "").split(";")
    if len(names) < 2 or len(names) != len(doses):
        return ""
    said = []
    for name, dose in sorted(zip(names, doses)):
        value = number(dose)
        said.append(f"{name} {float(value):.4g}" if value is not None else f"{name} none")
    return "; ".join(said)


def note_lost_to_a_missing_dose(frame: pd.DataFrame) -> pd.DataFrame:
    """Mark a category that has no average only because one of its components has no benchmark dose.

    The engine averages the components of a category, and one that went through the trend test
    but got no benchmark dose enters that average as a missing number, which leaves no average
    at all. It can only happen where a category holds several: here, kidney, with its left, right
    and total weights. Each is its own component, so the engine keeps each one's dose
    (COMPONENT_BMDS) even where it gives no average.
    """
    try:
        endpoints = pd.read_csv(OUT / "index" / "clinpath_endpoints.csv", dtype={"EXP_ID": str})
    except FileNotFoundError:
        return frame.drop(columns="_COMPONENTS")
    has_dose = {(r.EXP_ID, r.TIME_POINT, r.KIND_OF_DATA, r.ENDPOINT): r.BMD == r.BMD
                for r in endpoints.itertuples()}
    # the two filters the engine applies in the category analysis, as carried on the endpoint table
    passes = {(r.EXP_ID, r.TIME_POINT, r.KIND_OF_DATA, r.ENDPOINT):
              r.BMD == r.BMD and not r.BMD_ABOVE_HIGHEST_DOSE and not r.R_SQUARED_LOW
              for r in endpoints.itertuples()}
    notes, means, averaged = [], [], []
    for row in frame.to_dict("records"):
        note = row["NOTE"]
        names = [n for n in str(row["ENDPOINTS_IN_CATEGORY"]).split(", ") if n]
        mine = [has_dose[k] for n in names
                if (k := (row["EXP_ID"], row["TIME_POINT"], row["KIND_OF_DATA"], n)) in has_dose]
        no_dose = row["BMD_MEAN"] is None or row["BMD_MEAN"] != row["BMD_MEAN"]
        mean, of = None, 0
        if no_dose and len(mine) > 1 and any(mine) and not all(mine):
            # the same arithmetic as the engine's own average, which this reproduces exactly in every
            # category where the engine gives one (146 of 146); only the components it kept a dose for
            doses = [float(d) for n, d in row["_COMPONENTS"].items()
                     if d is not None and passes.get((row["EXP_ID"], row["TIME_POINT"], row["KIND_OF_DATA"], n))]
            if doses:
                mean, of = sum(doses) / len(doses), len(doses)
        means.append(mean)
        averaged.append(of)
        if no_dose and len(mine) > 1 and any(mine) and not all(mine):
            lost = ("the category has no average because one of its components has no benchmark dose: the "
                    "engine's average takes in the missing one; each component's own dose is given beside it, with "
                    "their mean computed here, which is not the engine's number")
            note = f"{note}; {lost}" if note else lost
        notes.append(note)
    frame["NOTE"] = notes
    # NOT the engine's number: computed here, from the component doses the engine kept, and only
    # where the engine gives the category no average
    frame["BMD_MEAN_COMPUTED_HERE_FROM_COMPONENT_BMDS"] = means
    frame["COMPONENTS_IN_THAT_MEAN"] = averaged
    return frame.drop(columns="_COMPONENTS")


def collect() -> None:
    by_component, panel_of = mapping()
    probes_of_component: dict[str, list[str]] = {}
    for line in PROBE_FILE.read_text(encoding="utf-8").splitlines()[1:]:
        probe, component = line.split("\t")
        probes_of_component.setdefault(component, []).append(probe)
    endpoints_of: dict[str, list[str]] = {}       # category -> the endpoints the engine was given for it
    for row in pd.read_csv(USED_CATEGORY_FILE, sep="\t", dtype=str).to_dict("records"):
        endpoints_of.setdefault(row["Category ID"], []).extend(probes_of_component.get(row["Category Component"], []))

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
                    "ENDPOINTS_IN_CATEGORY": ", ".join(endpoints_of.get(cid, [])),
                    "WITH_A_DOSE": r.get("genesWithBMDLessEqualHighDose"),
                    "PASSED_ALL_FILTERS": r.get("genesThatPassedAllFilters"),
                    "BMD_MEAN": number(r.get("bmdMean")), "BMD_MEDIAN": number(r.get("bmdMedian")),
                    "BMD_MINIMUM": number(r.get("bmdMinimum")),
                    "BMDL_MEAN": number(r.get("bmdlMean")), "BMDU_MEAN": number(r.get("bmduMean")),
                    "COMPONENT_BMDS": component_doses(r),
                    "_COMPONENTS": dict(zip(str(r.get("probeIds") or "").split(";"),
                                            (number(d) for d in str(r.get("bmdlist") or "").split(";")))),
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
