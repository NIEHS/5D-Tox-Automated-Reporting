"""tooling/web_edition_imports.py — the studies this project was developed on, as
annotated data files BMDExpress Web Edition can import.

For each study's integrated dataset (the newest ``integrated.json`` kept for it),
every dose-response experiment is written as one tab-delimited file in the
BMDExpress expression-data layout (a row of sample names, a row of doses, a row
per probe or endpoint), under a metadata header:

    # BMDExpress Metadata
    # Species: rat
    # Sex: female
    # ...
    # Metadata Provenance: species=workbook; sex=workbook; organ=llm; ...

The header states the experiment's description as this project holds it, and
where each value came from (``_meta.metadata_provenance``).  The Web Edition
reads both and holds them to this project's rules (metadata_service, ADR-0048).

A field this project recorded no source for is written as "inferred": the
lowest authority, so a person can correct it there.  A value the rules would
refuse as a new statement is left out and listed in the manifest (an
organ-weight experiment's organ is a list of its endpoints, not a term).
A missing measurement is written as "NaN", which BMDExpress reads as missing.

Beside each study's folder (named by its DTXSID) a soft link is made, named
after the test article.

Usage:
    python -m tooling.web_edition_imports [--out /workspace/web-edition-imports]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import glob
import json
import math
import os
import re
from pathlib import Path

from bmdx_pipe import metadata_authority as authority

REPO = Path(__file__).resolve().parent.parent

# Jackson's computed properties of a description: not fields.
_COMPUTED = ("columnHeaders", "columnValues", "experimentType", "formattedString",
             "inVivo", "inVitro", "statusBarString")

# Description field -> its name in a data file's metadata header (BMDExpress 3's
# ExperimentDescriptionParser), in the order written.
HEADER_NAMES = {
    "subjectType": "Subject Type", "species": "Species", "strain": "Strain", "sex": "Sex",
    "organ": "Organ", "cellLine": "Cell Line", "articleType": "Article Type",
    "articleRoute": "Article Route", "articleVehicle": "Article Vehicle",
    "administrationMeans": "Administration Means", "studyDuration": "Study Duration",
    "platform": "Platform", "provider": "Provider", "dataType": "Data Type",
}

# Sessions superseded by their per-species parts, and working copies.
SKIP = {"DTXSID1020431", "DTXSID6020430", "_pre_male_genomics_2026-10-01"}


def newest_integrated() -> dict[str, str]:
    """{study: path of its newest integrated.json}, from the live sessions and
    the backups kept under output/_session_backups."""
    newest: dict[str, tuple[float, str]] = {}
    paths = (glob.glob(str(REPO / "output/_session_backups/**/integrated.json"), recursive=True)
             + glob.glob(str(REPO / "sessions/*/integrated.json")))
    for path in paths:
        folder = os.path.basename(os.path.dirname(path))
        study = re.sub(r"-pre.*", "", folder)
        mtime = os.path.getmtime(path)
        if study not in SKIP and (study not in newest or mtime > newest[study][0]):
            newest[study] = (mtime, path)
    return {study: path for study, (_, path) in sorted(newest.items())}


def _refs(node, found: dict) -> dict:
    """Every object of a Jackson-identity document by its @ref."""
    if isinstance(node, dict):
        if "@ref" in node:
            found[node["@ref"]] = node
        for value in node.values():
            _refs(value, found)
    elif isinstance(node, list):
        for value in node:
            _refs(value, found)
    return found


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._+-]+", "_", name).strip("_")


# A missing measurement, as BMDExpress reads one: it rejects an empty cell and
# drops the whole table; "NaN" is a missing value it skips (pool_integrator
# writes the same; tests/test_missing_values_reach_java.py).
MISSING = "NaN"


def _number(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return MISSING
    return repr(float(value)) if isinstance(value, float) else str(value)


def describe(description: dict, sources: dict) -> tuple[dict, dict, list[str]]:
    """(fields to state, each field's source, what was left out and why)."""
    fields = {k: v for k, v in (description or {}).items()
              if k not in _COMPUTED and v not in (None, "", {})}
    left_out = []
    checked, _ = authority.canonical_fields({k: v for k, v in fields.items() if k != "testArticle"})
    for key in list(fields):
        if key != "testArticle" and key not in checked:
            left_out.append(f"{key}={fields.pop(key)!r} (not a term of the vocabulary)")
    # A study split by species is kept under "<DTXSID>_rat" / "_mouse", and its
    # experiments carry that session name as the chemical's DTXSID.  The
    # chemical's own identifier is stated here.
    article = fields.get("testArticle")
    if isinstance(article, dict):
        match = re.fullmatch(r"(DTXSID\d+)_\w+", str(article.get("dsstox") or ""))
        if match:
            fields["testArticle"] = {**article, "dsstox": match.group(1)}
            left_out.append(f"DSSTox {article['dsstox']!r} written as {match.group(1)!r} (a session name, not a DTXSID)")
    # No recorded source: the lowest authority, so it can be corrected.
    provenance = {k: (sources.get(k) if sources.get(k) in authority.SOURCES else "inferred") for k in fields}
    return fields, provenance, left_out


def write_experiment(path: Path, exp: dict, fields: dict, provenance: dict, refs: dict) -> tuple[int, int, int]:
    """Write one experiment; returns (probes, samples, missing values)."""
    treatments = [refs[t] if isinstance(t, int) else t for t in exp.get("treatments") or []]
    missing = 0
    with open(path, "w", encoding="utf-8", newline="") as out:
        out.write("# BMDExpress Metadata\n")
        for key, name in HEADER_NAMES.items():
            if key in fields:
                out.write(f"# {name}: {fields[key]}\n")
        article = fields.get("testArticle") or {}
        for part, name in (("name", "Test Article"), ("casrn", "CASRN"), ("dsstox", "DSSTox")):
            if article.get(part):
                out.write(f"# {name}: {article[part]}\n")
        out.write("# Metadata Provenance: " + "; ".join(f"{k}={v}" for k, v in provenance.items()) + "\n")
        out.write("Samples\t" + "\t".join(str(t.get("name")) for t in treatments) + "\n")
        out.write("Dose\t" + "\t".join(_number(t.get("dose")) for t in treatments) + "\n")
        n = 0
        for response in exp.get("probeResponses") or []:
            probe = response.get("probe")
            probe = refs[probe] if isinstance(probe, int) else (probe or {})
            values = response.get("responses") or []
            missing += sum(1 for v in values if _number(v) == MISSING)
            out.write(str(probe.get("id") or response.get("name")) + "\t" + "\t".join(_number(v) for v in values) + "\n")
            n += 1
    return n, len(treatments), missing


def link_by_test_article(out_dir: Path, rows: list[dict]) -> dict[str, str]:
    """Beside each study's folder, a relative soft link named after its test
    article ({link name: study}).  Two studies of one chemical are told apart
    by the study's suffix ("(rat)", "(proposed)"), or "(published)" for the
    one without a suffix.  A link of that name left by an earlier run is
    replaced; anything else of that name is left alone and not linked."""
    names: dict[str, str] = {}
    for row in rows:
        if row["test_article"]:
            names.setdefault(row["study"], row["test_article"])
    shared = {name for name in names.values() if list(names.values()).count(name) > 1}
    links = {}
    for study, name in sorted(names.items()):
        if name in shared:
            name = f"{name} ({study.split('_', 1)[1] if '_' in study else 'published'})"
        link = out_dir / name.replace("/", "-")
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            print(f"not linked: {link} exists and is not a link")
            continue
        link.symlink_to(study)
        links[link.name] = study
    return links


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default="/workspace/web-edition-imports")
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for study, path in newest_integrated().items():
        with open(path, encoding="utf-8") as f:
            integrated = json.load(f)
        refs = _refs(integrated, {})
        sources = (integrated.get("_meta") or {}).get("metadata_provenance") or {}
        study_dir = out_dir / study
        study_dir.mkdir(exist_ok=True)
        for exp in integrated.get("doseResponseExperiments") or []:
            name = exp.get("name", "")
            fields, provenance, left_out = describe(exp.get("experimentDescription"), sources.get(name) or {})
            chip = exp.get("chip")
            chip = refs.get(chip, {}) if isinstance(chip, int) else (chip or {})
            file = study_dir / f"{_safe(name)}.txt"
            probes, samples, missing = write_experiment(file, exp, fields, provenance, refs)
            article = fields.get("testArticle") or {}
            rows.append({
                "study": study, "file": str(file.relative_to(out_dir)), "experiment": name,
                "test_article": article.get("name", ""), "casrn": article.get("casrn", ""),
                "species": fields.get("species", ""), "strain": fields.get("strain", ""),
                "sex": fields.get("sex", ""), "organ": fields.get("organ", ""),
                "data_type": fields.get("dataType", ""), "platform": fields.get("platform", ""),
                "probes": probes, "samples": samples, "missing_values": missing,
                "annotation_platform": chip.get("geoID") or "", "chip_name": chip.get("geoName") or chip.get("name") or "",
                "log_transformation": exp.get("logTransformation") or "",
                "left_out": "; ".join(left_out),
                "source_dataset": os.path.relpath(path, REPO),
                "integrated_on": datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat(),
            })
        print(f"{study}: {sum(1 for r in rows if r['study'] == study)} experiments")

    with open(out_dir / "MANIFEST.tsv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)
    links = link_by_test_article(out_dir, rows)
    print(f"{len(rows)} files, manifest at {out_dir / 'MANIFEST.tsv'}; "
          f"{len(links)} links named by test article")


if __name__ == "__main__":
    main()
