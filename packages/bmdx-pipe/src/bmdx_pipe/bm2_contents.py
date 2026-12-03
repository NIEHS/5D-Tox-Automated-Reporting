"""
bmdx_pipe.bm2_contents — what a BMDExpress project holds, analysis by analysis.

A study team's non-genomic project (``…_NonGenomic_….bm2``) is not one kind of
data.  It holds the benchmark dose analyses of every non-genomic endpoint the
team modeled — body weights, organ weights, clinical chemistry, hematology —
sometimes in one experiment, and often for several studies at once (the
NIEHS-12 and NIEHS-13 projects each hold the analyses of both chemicals'
rat and mouse studies).  The file's name and its experiments' names do not say
which endpoint is which kind; the project itself does:

    every benchmark dose analysis has a Defined Category Analysis run against
    the team's category file ("Category File-Non-genomic 5 day end points"),
    whose category of an endpoint is its kind and a number:

        Cholesterol            Clinical Chemistry 14
        Liver Weight Relative  Organ Weight 23
        Body Weight Gain       Body Weight 7
        Reticulocyte count     Hemtology 47        (so spelled in that file)

and the study an analysis is of is the number its experiment's name begins
with (``108020004_4D_Rat_BMDExpress_Input_Fnl``).

``analyses(project)`` reads that: one entry per benchmark dose analysis, with
its study number, its endpoints and the kind of each.  Nothing is inferred and
no model is asked: an endpoint the category analysis does not name has no
kind.
"""

from __future__ import annotations

import re

#: The data type of a project read this way: the study team's benchmark dose
#: analyses of several kinds of data (or of several studies), read for
#: themselves; the analyses of this study are combined with the study's data
#: (team_analyses).
DATA_TYPE = "bmd_analyses"

#: The kinds a category names, as the application names them.
KINDS = ("Body Weight", "Organ Weight", "Clinical Chemistry", "Hematology", "Hormones",
         "Tissue Concentration")

#: How a category file spells a kind, where it differs: the study team's
#: "Category File-Non-genomic 5 day end points.txt" writes "Hemtology".
_SPELLED = {"hemtology": "Hematology", "haematology": "Hematology",
            "organ weights": "Organ Weight", "body weights": "Body Weight"}

_KIND_BY_NAME = {k.lower(): k for k in KINDS} | _SPELLED

# "108020004_4D_Rat_…", "C20022-01_…": the study number an experiment's name
# begins with.
_STUDY_NUMBER = re.compile(r"^([A-Z]?\d{5,}(?:-\d+)?)(?=[_\s]|$)")


def study_number_of(name: str | None) -> str | None:
    """The study number an experiment's or an analysis's name begins with."""
    match = _STUDY_NUMBER.match((name or "").strip())
    return match.group(1) if match else None


def kind_of(category: str | None) -> str | None:
    """The kind of data a category identifier names ("Clinical Chemistry 14"
    → "Clinical Chemistry"), or None when it names none the application has."""
    words = re.sub(r"\s*\d+\s*$", "", str(category or "")).strip().lower()
    return _KIND_BY_NAME.get(words)


def _index(project) -> dict[int, dict]:
    """Every object of the exported project by its ``@ref``: a shared object
    is written once and referred to by number afterwards."""
    found: dict[int, dict] = {}
    stack = [project]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            ref = item.get("@ref")
            if isinstance(ref, int):
                found[ref] = item
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


def analyses(project: dict | None, *, most_endpoints: int = 400) -> list[dict]:
    """The benchmark dose analyses a project holds, in the project's order:

        {name, experiment, study_number, endpoints: [{name, kind, category}],
         kinds: [...], unnamed: n}

    ``kinds``: the kinds its endpoints are of, in ``KINDS``' order;
    ``unnamed``: how many of its endpoints no category names.  [] for a
    project that cannot be read this way and for one whose analyses are of
    more than ``most_endpoints`` endpoints (a genomic project: its probes are
    genes, and its categories are gene sets)."""
    if not isinstance(project, dict):
        return []
    results = [b for b in project.get("bMDResult") or [] if isinstance(b, dict)]
    if not results or any(len(b.get("probeStatResults") or []) > most_endpoints
                          for b in results):
        return []
    refs = _index(project)

    def deref(value):
        return refs.get(value) if isinstance(value, int) else value

    # The category of each endpoint, per benchmark dose analysis.
    categories: dict[int | str, dict[str, str]] = {}
    for run in project.get("categoryAnalysisResults") or []:
        if not isinstance(run, dict):
            continue
        of = deref(run.get("bmdResult"))
        key = of.get("@ref") if isinstance(of, dict) else None
        if key is None:
            continue
        named = categories.setdefault(key, {})
        rows = run.get("categoryAnalsyisResults") or run.get("categoryAnalysisResults") or []
        if len(rows) > most_endpoints:
            return []
        for row in rows:
            identifier = deref(row.get("categoryIdentifier")) if isinstance(row, dict) else None
            if isinstance(identifier, dict) and identifier.get("title"):
                named.setdefault(str(identifier["title"]), str(identifier.get("id") or ""))

    out = []
    for result in results:
        rows = result.get("probeStatResults") or []
        if len(rows) > most_endpoints:
            return []
        experiment = deref(result.get("doseResponseExperiment")) or {}
        named = categories.get(result.get("@ref"), {})
        endpoints, seen = [], set()
        for row in rows:
            response = deref(row.get("probeResponse")) if isinstance(row, dict) else None
            probe = deref(response.get("probe")) if isinstance(response, dict) else None
            name = str(probe.get("id")) if isinstance(probe, dict) and probe.get("id") else None
            if not name or name in seen:
                continue
            seen.add(name)
            category = named.get(name)
            endpoints.append({"name": name, "kind": kind_of(category), "category": category})
        has = {e["kind"] for e in endpoints if e["kind"]}
        experiment_name = experiment.get("name") if isinstance(experiment, dict) else None
        out.append({
            "name": result.get("name"), "experiment": experiment_name,
            "study_number": study_number_of(experiment_name) or study_number_of(result.get("name")),
            "endpoints": endpoints, "kinds": [k for k in KINDS if k in has],
            "unnamed": sum(1 for e in endpoints if not e["kind"])})
    return out


def study_numbers(found: list[dict]) -> list[str]:
    """The study numbers the analyses are of, in order of first appearance."""
    return list(dict.fromkeys(a["study_number"] for a in found if a.get("study_number")))


def kinds(found: list[dict]) -> list[str]:
    """The kinds of data the analyses are of, in ``KINDS``' order."""
    has = {k for a in found for k in a.get("kinds") or []}
    return [k for k in KINDS if k in has]


def is_several(found: list[dict]) -> bool:
    """Whether a project is the study team's analyses of several kinds of
    data or of several studies: what cannot be one platform's file."""
    return bool(kinds(found)) and (len(kinds(found)) > 1 or len(study_numbers(found)) > 1)
