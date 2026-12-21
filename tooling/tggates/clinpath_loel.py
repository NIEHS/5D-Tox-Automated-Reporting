"""tooling/tggates/clinpath_loel.py: a lowest effect level for each clinical pathology and organ
weight endpoint, by the NTP pairwise procedure, for the endpoints the benchmark dose did not reach.

    python -I tooling/tggates/clinpath_loel.py [workers]

Why: of the endpoints the Williams trend test finds responsive, a little over a third end with
neither a benchmark dose that passes the usual checks nor a no effect and lowest effect level from
BMDExpress.  Those endpoints are real responses with nothing to report a dose against.  This is
their counterpart of what ``pathology_loel.py`` does for the histopathology, where a finding that
CatReg cannot fit still gets a level from a pairwise comparison with its control.

The procedure is this project's own, the one its reports state (``bmdx_pipe.ntp_stats``): the
Jonckheere trend test chooses the pairwise test, and the family follows the kind of data, as NTP
has it --- Shirley or Dunn for clinical chemistry and hematology, which are skewed, and Williams or
Dunnett for organ weights, which are near enough normal.  Each dosed group is compared with the
control of its own run (one test, one time point), and the lowest effect level is the lowest
STATED dose whose group differs at p <= 0.05, two-sided.  Nothing is adjusted for the number of
endpoints in a panel, which matches how the trend test was run.

Two kinds of run are left out and said so rather than quietly fitted:
  - a run whose dosed group is recorded at a dose of 0, or at the diet studies' 9999: the archive
    states no dose there, and a dosed group at 0 cannot even be told from the control;
  - a run with no control group.

Written to <TGGATES_OUT>/index:
    clinpath_pairwise.csv   every endpoint and dosed group: n, mean, the pairwise p, whether it differs
    clinpath_loel.csv       every endpoint: the trend test, the test chosen, and the levels
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
from bmdx_pipe.ntp_stats import family_for_platform, ntp_pairwise

sys.path.insert(0, str(Path(__file__).resolve().parent))
from organize import OUT  # noqa: E402

ALPHA = 0.05
# the archive states no dose at either (see pathology_loel.py, which leaves them out the same way)
UNSTATED_DOSES = (0.0, 9999.0)
DATA_TYPE = {"clinical_chemistry": "Clinical Chemistry", "hematology": "Hematology", "organ_weight": "Organ Weight"}


def read_run(path: Path) -> tuple[list[float], list[str], dict[str, list[float | None]]]:
    """The working copy given to BMDExpress: each animal's dose and group, and each endpoint's values.

    The group is the middle part of the animal's name (experiment-group-individual). It is needed
    because the dose does not always tell two groups apart: see ``main``."""
    lines = [ln.split("\t") for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    groups = [name.split("-")[1] if name.count("-") >= 2 else name for name in lines[0][1:]]
    doses = [float(x) for x in lines[1][1:]]
    values = {row[0]: [float(x) if x not in ("", "NA") else None for x in row[1:]] for row in lines[2:]}
    return doses, groups, values


def one_run(run: dict) -> tuple[list[dict], list[dict]]:
    """Every endpoint of one run: its trend test, its pairwise comparisons, and its levels."""
    about = {k: run[k] for k in ("KIND_OF_DATA", "KIND", "EXP_ID", "TIME_POINT")}
    data = OUT / run["RESULTS"].replace(".results.json", ".data.txt")
    if not data.exists():
        return [], [{**about, "ENDPOINT": "", "NOTE": "the run has no working copy to read"}]
    doses, in_group, values = read_run(data)
    # Two groups at the same dose cannot be told apart once the dose is all that identifies them.
    # It happens where the archive records a dosed group at 0, which then merges with the control.
    if len(set(in_group)) > len(set(doses)):
        return [], [{**about, "ENDPOINT": "",
                     "NOTE": "two groups of this run share a dose, so the dose does not tell them apart"}]
    levels = sorted(set(doses))
    if 0.0 not in levels:
        return [], [{**about, "ENDPOINT": "", "NOTE": "the run has no control group"}]
    dosed = [d for d in levels if d != 0.0]
    if any(d in UNSTATED_DOSES for d in dosed):
        return [], [{**about, "ENDPOINT": "", "NOTE": "a dosed group is recorded at a dose the archive does not state"}]

    family = family_for_platform(DATA_TYPE[run["KIND_OF_DATA"]])
    pairs, calls = [], []
    for endpoint, column in values.items():
        groups = {d: [v for v, at in zip(column, doses) if at == d and v is not None] for d in levels}
        result = ntp_pairwise(groups, family=family)
        call = {**about, "ENDPOINT": endpoint, "FAMILY": family, "TREND_P": result.jonckheere_p,
                "DIRECTION": result.direction, "TEST": result.method, "NOEL": None, "LOEL": None, "NOTE": ""}
        if not result.pairwise_p:
            call["NOTE"] = "the trend and pairwise tests could not be run on this endpoint"
            calls.append(call)
            continue
        control = groups[0.0]
        differs = []
        for d in dosed:
            p = result.pairwise_p.get(d)
            mine = groups[d]
            pairs.append({**about, "ENDPOINT": endpoint, "DOSE": d, "N": len(mine),
                          "MEAN": sum(mine) / len(mine) if mine else None,
                          "CONTROL_N": len(control), "CONTROL_MEAN": sum(control) / len(control) if control else None,
                          "P": p, "DIFFERS": bool(p is not None and p <= ALPHA)})
            if p is not None and p <= ALPHA:
                differs.append(d)
        if differs:
            call["LOEL"] = differs[0]
            below = [d for d in dosed if d < differs[0]]
            call["NOEL"] = below[-1] if below else None
        else:
            call["NOEL"] = dosed[-1]           # nothing differs: the highest dose tested is a no effect level
        calls.append(call)
    return pairs, calls


def main(workers: int = 12) -> None:
    runs = pd.read_csv(OUT / "index" / "clinpath_runs.csv", dtype={"EXP_ID": str})
    todo = [r for r in runs.to_dict("records")
            if (OUT / r["RESULTS"].replace(".results.json", ".data.txt")).exists()]
    print(f"{len(todo)} runs with a working copy, of {len(runs)}")
    pairs: list[dict] = []
    calls: list[dict] = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for n, (p, c) in enumerate(pool.map(one_run, todo, chunksize=8), start=1):
            pairs += p
            calls += c
            if n % 400 == 0:
                print(f"  {n} of {len(todo)} runs")
    p, c = pd.DataFrame(pairs), pd.DataFrame(calls)
    index = OUT / "index"
    p.to_csv(index / "clinpath_pairwise.csv", index=False)
    c.to_csv(index / "clinpath_loel.csv", index=False)
    called = c[c.LOEL.notna()] if "LOEL" in c else c
    print(f"{len(p)} dosed groups compared with their controls; {int(p.DIFFERS.sum()) if len(p) else 0} differ at p <= {ALPHA}")
    print(f"{len(c)} endpoints; {len(called)} with a lowest effect level")
    if "TEST" in c:
        print(c.TEST.value_counts().to_string())
    left_out = c[c.ENDPOINT == ""] if "ENDPOINT" in c else c.iloc[:0]
    if len(left_out):
        print(f"{len(left_out)} runs left out:")
        print(left_out.NOTE.value_counts().to_string())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 12)
