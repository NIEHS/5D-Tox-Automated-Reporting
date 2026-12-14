#!/usr/bin/env python3
"""tooling/reproducibility.py — a report made again from its files, and every
table and figure of it held against the report as it is kept.

The question it answers (the customer's, 2026-12-09): with the same files and
the same stated choices, does the application print the same tables and the
same figures, every time?

What a run does, for a report ``R`` of the store ``FROM``:

  1. **kept**: ``R`` and its studies are copied, whole, into a work folder
     (``<work>/kept``).  Nothing of the real store is read again or written.
  2. **fresh**: an empty store (``<work>/fresh``) is given, of each processed
     study, only what a person brought or stated: the files brought in (not
     the tables converted from them), the study facts, the method chosen, the
     definition, what each file was said to be, a reviewer's decisions.  And
     the text a model wrote, carried, because a model does not write the same
     words twice: each is kept under a key of what it was written from, so it
     is used only where the data it was written from came out the same.
  3. **the crank**: in the fresh store every step is run again, by the same
     core steps the interface runs: check the files, confirm what each is,
     combine, the animal report, Process.
  4. **the reading**: both reports are rendered, and every table (caption,
     cells, footnotes) and every figure (caption, image) is read off the page
     (rendering.printed_items) and compared.  The dataset and the statistics
     check (tables.worked_statistic) are compared and run as well.
  5. **the report**: ``reproducibility.md`` and ``reproducibility.json`` in
     the work folder: what it was made from (each file's digest, the method,
     the code's commit, the versions of what computes), and item by item
     whether it came out the same.

Each store is its own process (the store's place is read once, at import).

Usage (from the repo root):
    python -m tooling.reproducibility run DTXSID1020431 --work /tmp/repro
    python -m tooling.reproducibility run DTXSID1020431 --work /tmp/repro --from /path/to/sessions

The notebook ``notebooks/reproducibility.ipynb`` runs the same steps one cell
at a time and shows every table and figure.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# What a person, or a definition a person chose, states of a study: carried
# into the fresh store.  Everything else there is made again.
STATED = (
    "identity.json", "meta.json", "study_design.json", "method_profile.json",
    "document_definition.json", "document_definition.yaml", "front_matter.json",
    "classifications.json", "classification_guesses.json", "bmd_analyses.json",
    "bmd_reviews.json", "experiment_metadata.json", "excluded_values.json",
    "deposit.json", "efdr.json", "knowledge_base.json", "responsibilities.json",
)
# Text a model wrote, each under a key of what it was written from.
MODEL_TEXT = ("_cache_methods_*.json", "_cache_interpretation_*.json",
              "_cache_apical_narrative_*.json", "_cache_bmd_summary_*.json",
              "summary.json", "references.json")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


# --- what a study was made from ---------------------------------------------

def brought_in(session: Path) -> list[Path]:
    """The files of a study that were brought in, by name: not the tables the
    file check converted from a workbook (their sidecar names their source, or
    the check's own note does), and not the sidecars."""
    files = session / "files"
    fps = _read(session / "_fingerprints.json") or {}
    out = []
    for path in sorted(files.iterdir()) if files.is_dir() else []:
        if not path.is_file() or path.name.endswith(".sidecar.json"):
            continue
        sidecar = _read(files / f"{path.stem}.sidecar.json")
        if isinstance(sidecar, dict) and sidecar.get("source"):
            continue
        note = fps.get(path.name)
        if isinstance(note, dict) and note.get("derived_from"):
            continue
        out.append(path)
    return out


def members(store: Path, report: str) -> list[str]:
    """The studies a report is composed of; a study that is its own report is
    its own only member."""
    named = _read(store / report / "studies.json")
    ids = [v for v in named.values() if isinstance(v, str)] if isinstance(named, dict) else []
    return ids or [report]


def processed(session: Path) -> bool:
    return (session / "integrated.json").is_file()


def copy_kept(source: Path, kept: Path, report: str) -> list[str]:
    """Step 1: the report and its studies, whole, into ``kept``."""
    ids = list(dict.fromkeys([report, *members(source, report)]))
    for sid in ids:
        if (source / sid).is_dir():
            shutil.copytree(source / sid, kept / sid, dirs_exist_ok=True)
    if (source / "_people.json").is_file():
        shutil.copy2(source / "_people.json", kept / "_people.json")
    return ids


def make_fresh(kept: Path, fresh: Path, report: str) -> dict:
    """Step 2: the fresh store.  Returns what was carried, study by study:
    ``{study: {"files": [{name, sha256, bytes}], "stated": [...],
    "model_text": [...], "rerun": bool}}``."""
    carried: dict[str, dict] = {}
    for sid in members(kept, report):
        src, dst = kept / sid, fresh / sid
        if not src.is_dir():
            continue
        if not processed(src):
            # A study never processed has nothing to make again: it is part of
            # the report as it stands, and is carried as it is.
            shutil.copytree(src, dst, dirs_exist_ok=True)
            carried[sid] = {"rerun": False, "files": [], "stated": [], "model_text": []}
            continue
        (dst / "files").mkdir(parents=True, exist_ok=True)
        files = []
        for path in brought_in(src):
            shutil.copy2(path, dst / "files" / path.name)
            files.append({"name": path.name, "sha256": _sha256(path),
                          "bytes": path.stat().st_size})
        stated = [n for n in STATED if (src / n).is_file()]
        text = sorted(p.name for p in src.iterdir()
                      if p.is_file() and any(fnmatch.fnmatch(p.name, pat) for pat in MODEL_TEXT))
        for name in (*stated, *text):
            shutil.copy2(src / name, dst / name)
        carried[sid] = {"rerun": True, "files": files, "stated": stated, "model_text": text}
    if report not in carried and (kept / report).is_dir():
        # The report's own folder holds what a person stated of the report and
        # the Background a model wrote: carried whole.
        shutil.copytree(kept / report, fresh / report, dirs_exist_ok=True)
    if (kept / "_people.json").is_file():
        shutil.copy2(kept / "_people.json", fresh / "_people.json")
    return carried


# --- inside one store (a process of its own) ---------------------------------

def _in_repo() -> None:
    os.chdir(REPO_ROOT)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))


def rerun(study: str) -> dict:
    """Step 3, in the store this process runs on: every step again, by the
    core steps.  Returns ``{step: seconds}``."""
    _in_repo()
    import tooling.generate_report as gr
    gr._bootstrap_env()
    from workflow.store import DiskPoolStore

    store = DiskPoolStore()
    took: dict[str, float] = {}

    def step(name, act):
        start = time.time()
        out = act()
        took[name] = round(time.time() - start, 1)
        return out

    step("check the files", lambda: gr.validate(study, store))
    step("confirm what each file is", lambda: gr.confirm_metadata(study, None, store))
    identity = store.read_json(study, "identity.json") or {}
    step("combine", lambda: gr.integrate(study, identity, store))
    step("animal report", lambda: gr.animal_report(study, store))
    params = {"compound_name": identity.get("abbreviation") or identity.get("name") or study}
    step("process", lambda: gr.process(study, params, store))
    return took


def environment() -> dict:
    """What computed: the code's commit and the versions of the libraries the
    numbers come from."""
    from importlib import metadata

    def git(*args):
        try:
            return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True,
                                  text=True, check=True).stdout.strip()
        except Exception:  # noqa: BLE001
            return None

    versions = {}
    for name in ("bmdx-pipe", "numpy", "scipy", "pandas", "statsmodels", "pybmds",
                 "matplotlib", "scikit-learn", "umap-learn"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    java = None
    try:
        out = subprocess.run(["java", "-version"], capture_output=True, text=True)
        java = (out.stderr or out.stdout).splitlines()[0]
    except Exception:  # noqa: BLE001
        pass
    dirty = git("status", "--porcelain", "--untracked-files=no")
    return {"commit": git("rev-parse", "HEAD"), "commit_date": git("log", "-1", "--format=%cI"),
            "uncommitted_changes": bool(dirty), "python": sys.version.split()[0],
            "java": java, "libraries": versions}


# What the dataset records of the run itself, not of the study: when it was
# combined.  (Where its files are is told apart below, by the file's name.)
_OF_THE_RUN = ("/_meta/integrated_at",)


def dataset_differences(first: Path, second: Path, *, most: int = 20) -> dict | None:
    """The combined datasets of two study folders, value by value:
    ``{"experiments", "differing", "first": [{at, kept, made_again}]}``.
    Left out: when it was combined, and a file's place where the file's name
    is the same (each store is somewhere else).  None: one has no dataset."""
    a, b = _read(first / "integrated.json"), _read(second / "integrated.json")
    if not isinstance(a, dict) or not isinstance(b, dict):
        return None
    found: list[dict] = []
    count = 0

    def note(at, kept, made):
        nonlocal count
        count += 1
        if len(found) < most:
            found.append({"at": at, "kept": kept, "made_again": made})

    def walk(x, y, at):
        if at in _OF_THE_RUN:
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for key in sorted(set(x) | set(y)):
                if key not in x or key not in y:
                    note(f"{at}/{key}", "present" if key in x else "absent",
                         "present" if key in y else "absent")
                else:
                    walk(x[key], y[key], f"{at}/{key}")
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                note(at, f"{len(x)} entries", f"{len(y)} entries")
            else:
                for i, (p, q) in enumerate(zip(x, y)):
                    walk(p, q, f"{at}[{i}]")
        elif x != y:
            if (isinstance(x, str) and isinstance(y, str) and "/" in x and "/" in y
                    and Path(x).name == Path(y).name):
                return                       # the same file, in another store
            note(at, str(x)[:80], str(y)[:80])

    walk(a, b, "")
    return {"experiments": len(b.get("doseResponseExperiments") or []),
            "differing": count, "first": found}


def reading(report: str, page: Path | None = None) -> dict:
    """Step 4, in the store this process runs on: every table and figure of
    the report as it prints, and the statistics check of each study.  The
    page read is kept at ``page`` when given (the notebook shows it)."""
    _in_repo()
    import tooling.generate_report as gr
    gr._bootstrap_env()
    import common.paths
    from document_model.view_config import DEFAULT_VIEW
    from rendering.html_generator import generate_html
    from rendering.preview_surface import preview_inputs
    from rendering.printed_items import items

    data, tree = preview_inputs(report, DEFAULT_VIEW)
    markup = generate_html(data, tree=tree)
    if page is not None:
        page.write_text(markup)
    found = items(markup)
    store = Path(common.paths.SESSIONS_DIR)
    studies = {}
    for sid in members(store, report):
        session = store / sid
        if not processed(session):
            studies[sid] = {"processed": False}
            continue
        check = None
        try:
            from pipeline.integrated_io import load_integrated
            from tables.worked_study import check_study, study_inputs
            answer = check_study(session, sid, study_inputs(sid, load_integrated(sid)))
            check = {"agrees": answer["agrees"], "say": answer["say"],
                     "cells": answer["cells_checked"], "rows": answer["rows_checked"],
                     "differing": len(answer["differing"])}
        except Exception as exc:  # noqa: BLE001 — said, not hidden
            check = {"agrees": None, "say": f"The check could not be made "
                                            f"({type(exc).__name__}: {exc})"[:300]}
        method = _read(session / "method_profile.json") or {}
        studies[sid] = {"processed": True,
                        "method": {k: method.get(k) for k in ("name", "hash", "mode")},
                        "statistics_check": check}
    return {"report": report, "items": found, "studies": studies}


# --- the report --------------------------------------------------------------

def _counts(compared: dict, kind: str) -> str:
    of_kind = compared["counts"].get(kind, {})
    total = sum(of_kind.values())
    same = of_kind.get("same", 0)
    word = kind if total == 1 else f"{kind}s"
    return f"{same} of {total} {word} the same"


def to_markdown(result: dict) -> str:
    """The reproducibility report, for a person to read."""
    compared, env = result["compared"], result["environment"]
    lines = [
        f"# Reproducibility report: {result['report']}", "",
        f"Made {result['made_at']}. The report was made again in an empty store from the "
        "files brought in and what was stated of each study, by the same steps the "
        "interface runs, and every table and figure it prints was held against the "
        "report as it is kept.", "",
        "## The result", "",
        ("**Every table and every figure came out the same.**" if compared["same"]
         else "**Not everything came out the same.** What differs is listed below."), "",
        f"- {_counts(compared, 'table')}",
        f"- {_counts(compared, 'figure')}",
    ]
    for sid, pair in result["studies"].items():
        kept, fresh = pair.get("kept") or {}, pair.get("fresh") or {}
        if not fresh.get("processed"):
            lines.append(f"- {sid}: never processed; carried as it is, nothing to make again")
            continue
        data = pair.get("dataset")
        if data is not None:
            lines.append(
                f"- {sid}: the combined dataset ({data['experiments']} experiments) "
                + ("is the same, value for value" if not data["differing"] else
                   f"differs in {data['differing']} value(s), listed below; none of them "
                   "changed a table or a figure" if compared["same"] else
                   f"differs in {data['differing']} value(s), listed below"))
        check = fresh.get("statistics_check") or {}
        if check.get("say"):
            lines.append(f"- {sid}: the statistics check on the tables made again: {check['say']}")
    lines += ["", "## What it was made from", ""]
    for sid, what in result["carried"].items():
        if not what["rerun"]:
            continue
        method = ((result["studies"].get(sid) or {}).get("fresh") or {}).get("method") or {}
        lines += [f"### {sid}", "",
                  f"Method: {method.get('name')} ({method.get('hash')}). "
                  f"Stated records carried: {', '.join(what['stated']) or 'none'}.", "",
                  "| File brought in | Bytes | SHA-256 |", "|---|---:|---|"]
        lines += [f"| {f['name']} | {f['bytes']:,} | `{f['sha256']}` |" for f in what["files"]]
        lines += ["", f"Text a model wrote, carried ({len(what['model_text'])} records). Each is "
                  "kept under a key of what it was written from; where the run did not find "
                  "one under the key it computed, the model was asked again. Text is not "
                  "compared here.", ""]
        took = (result.get("took") or {}).get(sid) or {}
        if took:
            lines += ["Steps run again: " + "; ".join(f"{k} {v} s" for k, v in took.items()) + ".", ""]
    lines += ["## What computed", "",
              f"- code: commit `{env.get('commit')}` ({env.get('commit_date')})"
              + (", **with uncommitted changes**" if env.get("uncommitted_changes") else ""),
              f"- Python {env.get('python')}; {env.get('java') or 'Java not found'}",
              "- " + ", ".join(f"{k} {v}" for k, v in (env.get("libraries") or {}).items()), "",
              "## Item by item", "",
              "| | Item | Result |", "|---|---|---|"]
    for row in compared["items"]:
        if row["state"] == "same":
            said = "same" + (f" ({row['cells']} cells)" if row.get("cells") else
                             " (printed with no rows in both)" if row["kind"] == "table" else "")
        elif row["state"] == "differs" and row["kind"] == "table":
            parts = [f"{row['cells_differing']} of {row['cells']} cells differ"]
            parts += ["caption differs"] if row.get("caption_differs") else []
            parts += ["footnotes differ"] if row.get("notes_differ") else []
            said = "**differs**: " + "; ".join(parts)
        elif row["state"] == "differs":
            said = "**differs**: " + ("image" if row.get("image_differs") else "caption")
        else:
            said = ("**only in the kept report**" if row["state"] == "only_first"
                    else "**only in the report made again**")
        lines.append(f"| {row['kind']} | {row['label']} | {said} |")
    differing = [r for r in compared["items"] if r.get("differences")]
    if differing:
        lines += ["", "## The cells that differ (the first of each table)", ""]
        for row in differing:
            lines += [f"### {row['label']}", "", "| Row | Column | Kept | Made again |",
                      "|---|---:|---|---|"]
            lines += [f"| {d['row_name']} | {d['column']} | {d['first']} | {d['second']} |"
                      for d in row["differences"]]
            lines.append("")
    for sid, pair in result["studies"].items():
        data = pair.get("dataset") or {}
        if data.get("differing"):
            lines += ["", f"## The dataset values that differ: {sid}", "",
                      "When the dataset was combined, and where its files are, are left out. "
                      "A value present in one and absent in the other is usually a record "
                      "the code has come to write since the kept dataset was made.", "",
                      "| Where in the dataset | Kept | Made again |", "|---|---|---|"]
            lines += [f"| `{d['at']}` | {d['kept']} | {d['made_again']} |" for d in data["first"]]
            if data["differing"] > len(data["first"]):
                lines.append(f"| … | {data['differing'] - len(data['first'])} more | |")
    lines += ["", "## What this does and does not show", "",
              "- It shows that the tables and figures follow from the files, the stated "
              "facts and the method alone: nothing else decides them.",
              "- A figure is compared by its image, byte for byte: one pixel is a difference.",
              "- Text a model wrote is not made again (a model does not write the same words "
              "twice); it is carried, and used only where its data came out the same.",
              "- It does not show that a number is right. That is the statistics check, the "
              "comparison with the laboratory's own summaries, and the conformance tests.",
              "- A different commit or a different library version is a different run: the "
              "section above says which were used.", ""]
    return "\n".join(lines)


# --- the whole run ------------------------------------------------------------

def in_store(store: Path, output: Path, *args: str, log: Path | None = None) -> dict:
    """One step in a process of its own, on one store; its JSON answer."""
    env = {**os.environ, "SESSIONS_DIR": str(store), "OUTPUT_DIR": str(output),
           "PYTHONPATH": str(REPO_ROOT)}
    answer = store.parent / f"_answer_{args[0]}_{args[1]}.json"
    answer.unlink(missing_ok=True)
    done = subprocess.run([sys.executable, "-m", "tooling.reproducibility", *args,
                           "--answer", str(answer)], cwd=REPO_ROOT, env=env,
                          capture_output=True, text=True)
    if log is not None:
        with open(log, "a") as handle:
            handle.write(f"\n=== {' '.join(args)} ===\n{done.stdout}\n{done.stderr}\n")
    if done.returncode != 0 or not answer.is_file():
        raise SystemExit(f"{' '.join(args)} failed:\n{(done.stderr or done.stdout)[-3000:]}")
    return json.loads(answer.read_text())


def gather(report: str, work: Path, carried: dict, took: dict, first: dict, second: dict) -> dict:
    """Step 5: the two readings compared, with what the run was made from;
    written to ``work`` as ``reproducibility.json`` and ``reproducibility.md``."""
    from common.clock import now_iso
    from rendering.printed_items import compare

    kept, fresh = work / "kept" / "sessions", work / "fresh" / "sessions"
    result = {
        "report": report, "made_at": now_iso(), "environment": environment(),
        "carried": carried, "took": took,
        "compared": compare(first["items"], second["items"]),
        "studies": {sid: {"kept": first["studies"].get(sid), "fresh": second["studies"].get(sid),
                          "dataset": dataset_differences(kept / sid, fresh / sid)}
                    for sid in second["studies"]},
    }
    (work / "reproducibility.json").write_text(json.dumps(result, indent=1))
    (work / "reproducibility.md").write_text(to_markdown(result))
    return result


def run(report: str, work: Path, source: Path, *, say=print) -> dict:
    """Steps 1 to 5; the result, also written to ``work``."""
    if work.exists() and any(work.iterdir()):
        raise SystemExit(f"{work} is not empty: a run starts in an empty work folder")
    kept, fresh = work / "kept" / "sessions", work / "fresh" / "sessions"
    for folder in (kept, fresh, work / "kept" / "output", work / "fresh" / "output"):
        folder.mkdir(parents=True, exist_ok=True)
    log = work / "run.log"
    say(f"1. copying {report} and its studies from {source}")
    copy_kept(source, kept, report)
    say("2. the fresh store: the files brought in and what was stated")
    carried = make_fresh(kept, fresh, report)
    took = {}
    for sid, what in carried.items():
        if what["rerun"]:
            say(f"3. {sid}: every step again ({len(what['files'])} files; minutes)")
            took[sid] = in_store(fresh, work / "fresh" / "output", "rerun", sid, log=log)
            say("   " + "; ".join(f"{k} {v} s" for k, v in took[sid].items()))
    say("4. reading every table and figure of both reports")
    first = in_store(kept, work / "kept" / "output", "reading", report,
                     "--page", str(work / "kept" / "report.html"), log=log)
    second = in_store(fresh, work / "fresh" / "output", "reading", report,
                      "--page", str(work / "fresh" / "report.html"), log=log)
    result = gather(report, work, carried, took, first, second)
    compared = result["compared"]
    say(f"5. {_counts(compared, 'table')}; {_counts(compared, 'figure')}. "
        f"Report: {work / 'reproducibility.md'}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="act", required=True)
    whole = sub.add_parser("run", help="the whole run, for a report")
    whole.add_argument("report")
    whole.add_argument("--work", type=Path, required=True, help="an empty folder for the run")
    whole.add_argument("--from", dest="source", type=Path, default=None,
                       help="the store the report is in (default: the application's)")
    for name in ("rerun", "reading"):          # one step, in the store of the environment
        one = sub.add_parser(name)
        one.add_argument("id")
        one.add_argument("--answer", type=Path, required=True)
        one.add_argument("--page", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.act == "run":
        _in_repo()
        source = args.source
        if source is None:
            import common.paths
            source = Path(common.paths.SESSIONS_DIR)
        result = run(args.report, args.work.resolve(), source.resolve())
        return 0 if result["compared"]["same"] else 1
    answer = rerun(args.id) if args.act == "rerun" else reading(args.id, args.page)
    args.answer.write_text(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
