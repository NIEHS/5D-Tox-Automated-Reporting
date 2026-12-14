#!/usr/bin/env python3
"""tests/tools/gen_phase_oracle.py — write the phase machine's oracle again.

    .venv/bin/python tests/tools/gen_phase_oracle.py

Runs every case of tests/fixtures/characterization/workflow_phase_cases.json
through ``workflow.phases`` (derive_phase, compute_section_completeness,
is_node_complete) and writes what came out as workflow_phase_oracle.json, in
the shape the earlier generator wrote.  A case whose output differs from its
hand-written ``expected`` is listed and the script ends with status 1: the
file is still written, so the difference can be read.

When to run it: after adding a case, or after a deliberate change of a rule
in workflow/phases.py made together with the case table (the table's
``_EVOLVING_THIS_CONTRACT`` says how).  Never to make a failing test pass.

This replaces tests/tools/gen_phase_oracle.mjs, which ran the earlier
interface's JavaScript (retired 2026-12-11).  ADR-0014 planned the change:
workflow/phases.py is the source of truth, so the oracle is made from it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from workflow.phases import compute_section_completeness, derive_phase, is_node_complete  # noqa: E402

CHAR_DIR = REPO / "tests" / "fixtures" / "characterization"
CASES_PATH = CHAR_DIR / "workflow_phase_cases.json"
ORACLE_PATH = CHAR_DIR / "workflow_phase_oracle.json"


def _attr(obj, name):
    return obj[name] if isinstance(obj, dict) else getattr(obj, name)


def _completeness(found) -> dict:
    return {platform: {"hasToxStudy": _attr(v, "hasToxStudy"), "hasBm2": _attr(v, "hasBm2"),
                       "complete": _attr(v, "complete"), "missing": list(_attr(v, "missing"))}
            for platform, v in found.items()}


def main() -> int:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    tree = cases["document_tree"]
    runs = {
        "derive_phase": lambda c: derive_phase(c["input"]),
        "section_completeness": lambda c: _completeness(compute_section_completeness(c["input"])),
        "node_complete": lambda c: (lambda got: {"complete": _attr(got, "complete"),
                                                 "missing": list(_attr(got, "missing"))})(
            is_node_complete(c["input"]["nodeId"], c["input"]["completeness"], tree)),
    }
    oracle: dict[str, list] = {}
    differs: list[str] = []
    for group, run in runs.items():
        oracle[group] = []
        for case in cases[group]:
            got = run(case)
            oracle[group].append({"name": case["name"], "input": case["input"], "output": got})
            if got != case["expected"]:
                differs.append(f"{group}/{case['name']}: expected {case['expected']!r}, got {got!r}")
    ORACLE_PATH.write_text(json.dumps(oracle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{ORACLE_PATH.relative_to(REPO)}: {sum(len(v) for v in oracle.values())} cases written")
    for line in differs:
        print("DIFFERS  " + line)
    return 1 if differs else 0


if __name__ == "__main__":
    raise SystemExit(main())
