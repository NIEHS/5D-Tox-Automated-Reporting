"""
bmdx_pipe.team_analyses — a study team's benchmark dose analyses, combined
with the study's data.

A non-genomic BMDExpress project (``bm2_contents``) holds the study team's own
analyses: for each endpoint the team modeled, the benchmark dose BMDExpress
gave, the settings it ran with, and the values it was run on.  Those values are
the *modeling input*: the study's data, with a missing value of an animal
filled in (the dose group's mean) so that a curve can be fitted.

When such a project is among a study's files, its analyses of this study are
part of the study's dataset (a study is a study: the files brought in decide
what the report is written from):

  - each analyzed endpoint is matched to the endpoint of the study's own data
    it is an analysis of — by the animals the two share and by the endpoint's
    name — and its benchmark dose is attached there, to be printed as the
    team's analysis gave it;
  - a value the project holds for an animal whose value the study's data
    leaves missing is counted as imputed, per dose group;
  - a value both hold and that differs is counted, per endpoint;
  - what could not be matched is kept, with why.

The record goes into ``integrated["_meta"]["team_analyses"]`` as plain data;
the project file itself is not merged (one experiment of it spans several
assays, and one file several studies).  ``lookup_entries`` and ``notes_by_assay``
are how the readers of ``bMDResult`` see it.
"""

from __future__ import annotations

import logging
import math
import re

from . import bm2_contents

logger = logging.getLogger(__name__)

#: The key of the record in ``integrated["_meta"]``.
META_KEY = "team_analyses"

# The scalar fields of a bestStatResult the classification of a result reads
# (``apical_report._classify_bmd_result``), and what describes the fit.
_BEST_FIELDS = ("@type", "success", "rSquared", "fitPValue", "bmd", "bmdl", "bmdu",
                "isStepFunction", "adverseDirection")


def _number(value) -> float | None:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _missing(value) -> bool:
    return _number(value) is None


def results(project: dict | None, study_number: str | None) -> list[dict]:
    """The analyses of ``study_number`` a project holds, as plain data:

        {analysis, experiment, notes: [...], animals: [...], doses: [...],
         endpoints: [{name, kind, values: [...], bmd, bmdl, bmdu, best: {...}}]}

    ``animals``/``doses``/``values`` share one order (the experiment's
    treatments).  [] for a project ``bm2_contents.analyses`` cannot read.
    """
    found = bm2_contents.analyses(project)
    if not found:
        return []
    kinds = {(a["name"], e["name"]): e["kind"] for a in found for e in a["endpoints"]}
    wanted = {a["name"] for a in found if a.get("study_number") == study_number}
    refs = bm2_contents._index(project)

    def deref(value):
        return refs.get(value) if isinstance(value, int) else value

    out = []
    for result in project.get("bMDResult") or []:
        if not isinstance(result, dict) or result.get("name") not in wanted:
            continue
        experiment = deref(result.get("doseResponseExperiment")) or {}
        treatments = [deref(t) for t in experiment.get("treatments") or []]
        treatments = [t for t in treatments if isinstance(t, dict)]
        endpoints, seen = [], set()
        for row in result.get("probeStatResults") or []:
            if not isinstance(row, dict):
                continue
            response = deref(row.get("probeResponse"))
            probe = deref(response.get("probe")) if isinstance(response, dict) else None
            name = str(probe.get("id")) if isinstance(probe, dict) and probe.get("id") else None
            if not name or name in seen:
                continue
            seen.add(name)
            best = deref(row.get("bestStatResult"))
            endpoints.append({
                "name": name, "kind": kinds.get((result.get("name"), name)),
                "values": list(response.get("responses") or []),
                "bmd": _number(row.get("bestBMD")), "bmdl": _number(row.get("bestBMDL")),
                "bmdu": _number(row.get("bestBMDU")),
                "best": ({k: best.get(k) for k in _BEST_FIELDS if k in best}
                         if isinstance(best, dict) else None)})
        out.append({
            "analysis": result.get("name"), "experiment": experiment.get("name"),
            "notes": list((result.get("analysisInfo") or {}).get("notes") or []),
            "animals": [str(t.get("name")) for t in treatments],
            "doses": [_number(t.get("dose")) for t in treatments],
            "endpoints": endpoints})
    return out


# --- matching an analyzed endpoint to the study's own ----------------------

def _sex_of(experiment: dict) -> str | None:
    described = (experiment.get("experimentDescription") or {}).get("sex")
    word = str(described or experiment.get("name") or "").lower()
    if "female" in word:
        return "Female"
    if "male" in word:
        return "Male"
    return None


def _own_experiments(integrated: dict) -> list[dict]:
    """The study's own apical experiments: every experiment with a platform
    that is not a genomic one."""
    refs = bm2_contents._index({"e": integrated.get("doseResponseExperiments") or []})
    out = []
    for experiment in integrated.get("doseResponseExperiments") or []:
        described = experiment.get("experimentDescription") if isinstance(experiment, dict) else None
        if not isinstance(described, dict) or described.get("provider") == "BioSpyder":
            continue
        platform = described.get("platform")
        if not platform or platform == "gene_expression":
            continue
        probes = {}
        for response in experiment.get("probeResponses") or []:
            probe = response.get("probe") if isinstance(response, dict) else None
            if isinstance(probe, int):
                probe = refs.get(probe)
            if isinstance(probe, dict) and probe.get("id"):
                probes[str(probe["id"])] = response.get("responses") or []
        treatments = [t for t in experiment.get("treatments") or [] if isinstance(t, dict)]
        out.append({"name": experiment.get("name"), "platform": platform,
                    "sex": _sex_of(experiment), "probes": probes,
                    "animals": [str(t.get("name")) for t in treatments],
                    "doses": [_number(t.get("dose")) for t in treatments]})
    return out


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def _candidates(name: str) -> list[tuple[str, bool]]:
    """The names an analyzed endpoint may have in the study's data, most
    exact first: (name, derived).  ``derived``: the endpoint is one the
    application derives per animal (a relative organ weight), so the study's
    data holds what it is derived from, not the endpoint itself.

        Liver Weight Absolute  → Liver Weight Absolute, Liver
        Kidney-Left Absolute   → Kidney-Left Absolute, Kidney-Left
        Liver Weight Relative  → Liver Weight Relative, Liver Relative (derived: Liver)
    """
    out = [(name, False)]
    match = re.match(r"^(.*?)(?:\s+weight)?\s+(absolute|relative)$", name.strip(), re.I)
    if match:
        organ = match.group(1).strip()
        if match.group(2).lower() == "absolute":
            out.append((organ, False))
        else:
            out.append((f"{organ} Relative", True))
    return out


def _match(endpoint: dict, animals: list[str], own: list[dict]) -> dict:
    """Where an analyzed endpoint belongs in the study's data:
    {experiment, platform, sex, endpoint, source} or {why}.

    ``source``: the endpoint of the study's data its values are compared
    with (None for a derived one).  The experiment is one that shares the
    analysis's animals; of those, the endpoint's kind first."""
    team = set(animals)
    sharing = [e for e in own
               if team and len(team & set(e["animals"])) >= 0.8 * len(team)]
    if not sharing:
        return {"why": "none of the study's data is of the animals this analysis is of"}
    sharing.sort(key=lambda e: e["platform"] != endpoint.get("kind"))
    for name, derived in _candidates(endpoint["name"]):
        for experiment in sharing:
            by_plain = {_plain(p): p for p in experiment["probes"]}
            if not derived and _plain(name) in by_plain:
                label = by_plain[_plain(name)]
                return {"experiment": experiment["name"], "platform": experiment["platform"],
                        "sex": experiment["sex"], "endpoint": label, "source": label}
            if derived:
                organ = _plain(name[: -len("Relative")])
                if organ in by_plain:
                    return {"experiment": experiment["name"],
                            "platform": experiment["platform"], "sex": experiment["sex"],
                            "endpoint": f"{by_plain[organ]} Relative", "source": None}
    # An endpoint the application derives from measured ones (Globulin, the
    # albumin/globulin ratio): it belongs with the data it is derived from,
    # under the name the application gives it.
    from .apical_report import DERIVED_SOURCE
    derived_names = {_plain(k): k for k in DERIVED_SOURCE}
    label = derived_names.get(_plain(endpoint["name"]))
    if label:
        for experiment in sharing:
            if _plain(DERIVED_SOURCE[label]) in {_plain(p) for p in experiment["probes"]}:
                return {"experiment": experiment["name"], "platform": experiment["platform"],
                        "sex": experiment["sex"], "endpoint": label, "source": None}
    return {"why": "the study's data has no endpoint of this name"}


def _compare(endpoint: dict, analysis: dict, experiment: dict, source: str) -> tuple[dict, int]:
    """({dose: values imputed}, values that differ) between an analyzed
    endpoint and the study's own, animal by animal."""
    own_of = dict(zip(experiment["animals"], experiment["probes"].get(source) or []))
    imputed: dict[str, int] = {}
    differing = 0
    for animal, dose, value in zip(analysis["animals"], analysis["doses"], endpoint["values"]):
        mine, theirs = _number(own_of.get(animal)), _number(value)
        if theirs is None:
            continue
        if mine is None:
            key = str(dose) if dose is not None else "?"
            imputed[key] = imputed.get(key, 0) + 1
        elif not math.isclose(mine, theirs, rel_tol=1e-6, abs_tol=1e-9):
            differing += 1
    return imputed, differing


def attach(integrated: dict, project: dict | None, *, filename: str,
           study_number: str | None, basis: str | None = None) -> dict:
    """Combine a project's analyses of ``study_number`` with ``integrated``.

    Adds one record to ``integrated["_meta"]["team_analyses"]`` and the
    imputed values it found to ``_meta["imputed_cells"]`` (per assay, sex and
    dose group: what the tables' imputation footnote is written from);
    returns the record, which keeps them per endpoint as well:

        {file, study_number, basis,
         analyses: [{name, notes, assays: [[platform, sex], …]}],
         results:  [{analysis, experiment, platform, sex, endpoint,
                     team_endpoint, bmd, bmdl, bmdu, best, imputed, differing}],
         unmatched: [{analysis, endpoint, why}]}
    """
    meta = integrated.setdefault("_meta", {})
    own = _own_experiments(integrated)
    by_name = {e["name"]: e for e in own}
    record = {"file": filename, "study_number": study_number, "basis": basis,
              "analyses": [], "results": [], "unmatched": []}
    taken: set[tuple[str, str]] = set()
    for analysis in results(project, study_number):
        assays: list[list] = []
        for endpoint in analysis["endpoints"]:
            where = _match(endpoint, analysis["animals"], own)
            if "why" not in where and (where["experiment"], where["endpoint"]) in taken:
                where = {"why": "another analysis of this endpoint is already combined"}
            if "why" in where:
                record["unmatched"].append({"analysis": analysis["analysis"],
                                            "endpoint": endpoint["name"], "why": where["why"]})
                continue
            taken.add((where["experiment"], where["endpoint"]))
            imputed, differing = ({}, 0)
            if where["source"]:
                imputed, differing = _compare(endpoint, analysis, by_name[where["experiment"]],
                                              where["source"])
            record["results"].append({
                "analysis": analysis["analysis"], "experiment": where["experiment"],
                "platform": where["platform"], "sex": where["sex"],
                "endpoint": where["endpoint"], "team_endpoint": endpoint["name"],
                "bmd": endpoint["bmd"], "bmdl": endpoint["bmdl"], "bmdu": endpoint["bmdu"],
                "best": endpoint["best"], "imputed": imputed, "differing": differing})
            # The per-assay map the tables' imputation footnote is written from
            # (the customer's rule: the footnote names the dose groups).
            cells = meta.setdefault("imputed_cells", {}) if imputed else None
            for dose, count in imputed.items():
                by_dose = cells.setdefault(where["platform"], {}).setdefault(where["sex"] or "", {})
                by_dose[dose] = by_dose.get(dose, 0) + count
            if [where["platform"], where["sex"]] not in assays:
                assays.append([where["platform"], where["sex"]])
        record["analyses"].append({"name": analysis["analysis"], "notes": analysis["notes"],
                                   "assays": assays})
    meta.setdefault(META_KEY, []).append(record)
    logger.info("%s: %d benchmark dose result(s) of study %s combined, %d not matched",
                filename, len(record["results"]), study_number, len(record["unmatched"]))
    return record


# --- how the readers of bMDResult see the record ----------------------------

def records(integrated: dict | None) -> list[dict]:
    found = ((integrated or {}).get("_meta") or {}).get(META_KEY)
    return [r for r in found or [] if isinstance(r, dict)]


def lookup_entries(integrated: dict | None) -> list[dict]:
    """Every combined result: {experiment, endpoint, bmd, bmdl, bmdu, best}."""
    return [r for record in records(integrated) for r in record.get("results") or []]


def notes_by_assay(integrated: dict | None) -> list[tuple[str, str, list[str]]]:
    """(sex, platform, the analysis's notes) for each assay a combined
    analysis covers: what the project records of how it was run."""
    out = []
    for record in records(integrated):
        for analysis in record.get("analyses") or []:
            for platform, sex in analysis.get("assays") or []:
                out.append((sex or "", platform, list(analysis.get("notes") or [])))
    return out
