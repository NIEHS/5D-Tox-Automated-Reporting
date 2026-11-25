"""
pipeline.efdr_files — the synthetic-null analyses among a study's files, and
the empirical false discovery rate (eFDR) computed from them.

The 2026 books report an eFDR of the genomic modeling (Appendix D.2): null
data are generated from each tissue's control animals, analyzed in BMDExpress
with the study's parameters, and the share of genes and gene sets that come
out "active" is counted (genomics.efdr).  Each analysis is a BMDExpress
project, one per species and tissue, deposited with the book.

Those projects are data, so they arrive the way data does (the maintainer,
2026-11-25: "as study files"): brought into the study of their species with
its other files, checked with them, replaced to be changed.

    the file check recognizes one      bmdx_pipe.file_integrator.is_synthetic_null
        by what it holds, keeps it out of the combined data, and says here
        what it found                  check()
    Process computes the eFDR          apply()      efdr.json, under the
        from them                                   study's chosen method

``efdr.json`` stays what every reader reads (genomics.efdr.load_efdr); a
report over several studies reads its studies'.  A study with no such file
keeps an ``efdr.json`` recorded the older way (genomics.efdr.record_efdr), and
one whose synthetic-null files are gone loses the result that came from them.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import tempfile
from pathlib import Path

from bmdx_pipe.file_integrator import EFDR_NULL

logger = logging.getLogger(__name__)

PLATFORM = "eFDR"


def _fp_get(fp, key):
    return fp.get(key) if isinstance(fp, dict) else getattr(fp, key, None)


def null_files(fps: dict) -> dict[str, str]:
    """{file id: file name} of the pool's synthetic-null analyses."""
    return {fid: _fp_get(fp, "filename") for fid, fp in fps.items()
            if _fp_get(fp, "data_type") == EFDR_NULL}


def named(filename: str) -> tuple[str, str] | None:
    """(species, tissue) a synthetic-null project's name gives — "Rat Heart DCB
    Synthetic Null Analysis.bm2" is ("rat", "Heart") — or None: the species
    and the tissue are nowhere else in the file."""
    from genomics.efdr import _NAME, _SPECIES
    m = _NAME.match(Path(filename).stem)
    return (_SPECIES[m["species"].lower()], m["tissue"]) if m else None


def study_species(dtxsid: str, session_dir) -> str | None:
    """The species of the study's animals, as far as it is settled before the
    files are combined: the study's place in a report over several studies
    (its rat study, its mouse study), else what the study facts state."""
    from document_model.document_definition import report_of_member
    from rendering.report_compose import member_sessions

    try:
        parent = report_of_member(dtxsid)
        if parent and parent != dtxsid:
            key = next((k for k, sid in member_sessions(parent) if sid == dtxsid), None)
            if key:
                return key
    except Exception as exc:  # noqa: BLE001 — the species is then read from the statement
        logger.warning("%s: its report could not be read: %s", dtxsid, exc)
    try:
        stated = json.loads((Path(session_dir) / "study_design.json").read_text(encoding="utf-8"))
        species = (stated.get("fields") or {}).get("species")
        return str(species).strip().lower() or None if species else None
    except (OSError, ValueError, AttributeError):
        return None


def check(fps: dict, dtxsid: str, session_dir) -> list[dict]:
    """The file check's findings about the synthetic-null analyses, as
    ValidationIssue dicts.

    Errors (each blocks combining the files):
      efdr_null_unnamed — the name gives no species and tissue, and nothing
          else in the file does;
      efdr_null_other_species — an analysis of another species than this
          study's animals: it belongs to the other study of the report;
      efdr_null_twice — two analyses of the same species and tissue.
    Information: which tissues the study has an analysis for.
    """
    from bmdx_pipe.file_integrator import ValidationIssue

    files = null_files(fps)
    if not files:
        return []
    issues: list[ValidationIssue] = []
    species = study_species(dtxsid, session_dir)
    seen: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for fid, name in sorted(files.items(), key=lambda kv: str(kv[1])):
        got = named(name)
        if not got:
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM, issue_type="efdr_null_unnamed",
                message=(f"{name} is a synthetic-null analysis, but its name does not begin "
                         f"with the species and the tissue (as in 'Rat Heart … Synthetic "
                         f"Null Analysis.bm2')."),
                files_involved=[fid], details={"filename": name}))
            continue
        seen.setdefault(got, []).append((fid, name))
        if species and got[0] != species:
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM, issue_type="efdr_null_other_species",
                message=(f"{name} is a synthetic-null analysis of {got[0]} tissue; this "
                         f"study's animals are {species}."),
                files_involved=[fid],
                details={"filename": name, "species": got[0], "study_species": species}))
    for (sp, tissue), found in sorted(seen.items()):
        if len(found) > 1:
            names = [n for _, n in found]
            issues.append(ValidationIssue(
                severity="error", platform=PLATFORM, issue_type="efdr_null_twice",
                message=(f"{' and '.join(names)} are both synthetic-null analyses of "
                         f"{sp} {tissue.lower()}. Only one can be counted."),
                files_involved=[f for f, _ in found],
                details={"filenames": names, "species": sp, "tissue": tissue}))
    tissues = sorted({tissue for (_, tissue) in seen})
    if tissues:
        issues.append(ValidationIssue(
            severity="info", platform=PLATFORM, issue_type="efdr_null_found",
            message=(f"{len(seen)} synthetic-null analysis file(s): {', '.join(tissues)}. "
                     f"The empirical false discovery rate is computed from them by Process."),
            files_involved=sorted(files),
            details={"count": len(seen), "tissues": tissues}))
    return [dataclasses.asdict(i) for i in issues]


def apply(dtxsid: str, store) -> dict | None:
    """Compute the study's eFDR from the synthetic-null analyses among its
    files, under the study's method (its ``genomics.go_display`` decides which
    gene sets count as active), and save it as efdr.json with the files it
    came from.

    Unchanged files under an unchanged criterion: nothing is computed again.
    No such file, and a result that came from files: the result is withdrawn
    with them.  A result recorded the older way is left.  Returns the result
    now in force that came from files, or None.
    """
    from genomics.efdr import EFDR_FILE, null_analysis
    from pipeline.method_profile import session_method

    session_dir = Path(store.session_dir(dtxsid))
    fps = store.ensure_fingerprints(dtxsid) or {}
    files = null_files(fps)
    target = session_dir / EFDR_FILE
    current = store.read_json(dtxsid, EFDR_FILE)
    current = current if isinstance(current, dict) else {}
    from_files = isinstance(current.get("source"), dict)

    if not files:
        if from_files:
            target.unlink(missing_ok=True)
            logger.info("%s: its synthetic-null analyses are gone; the eFDR is withdrawn", dtxsid)
        return None

    go_display = dict(session_method(dtxsid, probe=False).get("genomics.go_display") or {})
    hashes = {_fp_get(fps[fid], "filename"): _fp_get(fps[fid], "content_hash")
              for fid in sorted(files)}
    source = {"files": hashes}
    if from_files and current.get("source") == source and current.get("go_display") == go_display:
        return current

    tissues = []
    for name in sorted(hashes):
        with tempfile.TemporaryDirectory() as work:
            tissues.append(null_analysis(session_dir / "files" / name, go_display, Path(work)))
    tissues.sort(key=lambda t: (t["species"], t["tissue"]))
    out = {"tissues": tissues, "go_display": go_display, "source": source}
    store.write_json(dtxsid, EFDR_FILE, out)
    logger.info("%s: eFDR computed from %d synthetic-null analyses", dtxsid, len(tissues))
    return out
