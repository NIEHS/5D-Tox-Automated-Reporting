"""tooling/tggates/clinpath_effect_levels.py: one lowest effect level per responding endpoint.

The level is BMDExpress's.  This data set is BMDExpress throughout, apart from the
histopathology, which is EPA's CatReg and has no place here.

BMDExpress calls it the LOTEL and computes it inside the Williams trend test: the first dose
level at which the fold change clears ``foldChangeLotel`` and Dunnett's p is below
``pValueLotel``, the NOEL being the level below it.  The fold gate defaults to 2, a doubling,
which is a reasonable thing to ask of a transcript and an unreasonable thing to ask of a serum
chemistry; at that default the engine reported a level for 1,226 of 12,243 responding endpoints
and left the rest empty.  At a gate of 0, which is what "no fold change filter" means for these
runs, it reports 9,741.  See ``clinpath_bmd.lotel``.

A second reading is carried alongside and is **not from BMDExpress**: the Jonckheere trend test
and the NTP pairwise procedure of ``clinpath_loel.py``, computed in this project from the
per-animal values.  It is reported because it answers a question the engine does not ask, and
every column of it is named so that it cannot be mistaken for the engine's own.  It never
overrides the engine's level.

A level is NOT invented where the dose cannot carry it.  A run whose dosed group is recorded at
dose 0, so that it merges with the control, and a run whose dose the archive does not state, are
left without a level and say so: a number in those runs would be a number about nothing.

    .venv/bin/python -I tooling/tggates/clinpath_effect_levels.py

    assets/open-tggates/index/clinpath_effect_levels.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from organize import OUT  # noqa: E402

KEY = ["EXP_ID", "TIME_POINT", "KIND_OF_DATA", "ENDPOINT"]
RUN_KEY = ["EXP_ID", "TIME_POINT", "KIND_OF_DATA"]
COLUMNS = ["KIND", "EXP_ID", "COMPOUND_NAME", "TIME_POINT", "KIND_OF_DATA", "ENDPOINT", "DOSE_UNIT",
           "DOSE_LOW", "DOSE_HIGH", "TREND_P", "ADJUSTED_P", "FOLD_CHANGE",
           "LOEL", "NOEL", "LOEL_FROM", "NO_LOEL_BECAUSE", "BMD", "BMDL", "USABLE", "NOT_USABLE_BECAUSE",
           # NOT from BMDExpress: this project's own reading, for comparison only
           "NOT_BMDEXPRESS_JONCKHEERE_P", "NOT_BMDEXPRESS_DIRECTION", "NOT_BMDEXPRESS_TEST",
           "NOT_BMDEXPRESS_LOEL", "NOT_BMDEXPRESS_NOEL", "NOT_BMDEXPRESS_AGREES"]


def gather() -> pd.DataFrame:
    index = OUT / "index"
    responding = pd.read_csv(index / "clinpath_endpoints.csv", dtype={"EXP_ID": str})
    ntp = pd.read_csv(index / "clinpath_loel.csv", dtype={"EXP_ID": str})

    levels = ntp[ntp.ENDPOINT.notna() & (ntp.ENDPOINT != "")]
    frame = responding.merge(
        levels[[*KEY, "TREND_P", "DIRECTION", "TEST", "NOEL", "LOEL"]].rename(
            columns={"TREND_P": "NOT_BMDEXPRESS_JONCKHEERE_P", "TEST": "NOT_BMDEXPRESS_TEST",
                     "DIRECTION": "NOT_BMDEXPRESS_DIRECTION", "NOEL": "NOT_BMDEXPRESS_NOEL",
                     "LOEL": "NOT_BMDEXPRESS_LOEL"}),
        on=KEY, how="left")

    # why a run has no NTP reading at all: the run-level row of clinpath_loel.py says so
    refused = ntp[ntp.ENDPOINT.isna() | (ntp.ENDPOINT == "")][[*RUN_KEY, "NOTE"]].drop_duplicates(RUN_KEY)
    frame = frame.merge(refused.rename(columns={"NOTE": "RUN_REFUSED_BECAUSE"}), on=RUN_KEY, how="left")
    return frame


def decide(row: dict) -> dict:
    """The level this endpoint is answered with: BMDExpress's own, or the reason there is none."""
    loel = row.get("LOEL")
    refused_run = row.get("RUN_REFUSED_BECAUSE")
    if isinstance(refused_run, str) and refused_run and loel is not None and loel == loel:
        # the engine gives a number, but the dose it names is not one the archive states
        return {"LOEL": None, "NOEL": None, "LOEL_FROM": "", "NO_LOEL_BECAUSE":
                f"BMDExpress gives a level of {loel:g}, which is not a dose this run states: {refused_run}"}
    if loel is not None and loel == loel:
        return {"LOEL_FROM": "BMDExpress (LOTEL, Dunnett's at p < 0.05, no fold change required)",
                "NO_LOEL_BECAUSE": ""}
    refused = row.get("RUN_REFUSED_BECAUSE")
    if isinstance(refused, str) and refused:
        return {"LOEL_FROM": "", "NO_LOEL_BECAUSE":
                f"the level BMDExpress gives cannot be trusted to a dose in this run: {refused}"}
    return {"LOEL_FROM": "", "NO_LOEL_BECAUSE":
            "the trend is positive, but no dose level of this run reaches p < 0.05 against the "
            "control by the Dunnett's test BMDExpress runs for its effect level"}


def agreement(row: dict) -> str:
    """Whether this project's own reading lands where BMDExpress does. It decides nothing."""
    engine, mine = row.get("LOEL"), row.get("NOT_BMDEXPRESS_LOEL")
    if engine is None or mine is None or engine != engine or mine != mine:
        return ""
    if engine == mine:
        return "the same level"
    return "this project's reading is lower" if mine < engine else "BMDExpress's level is lower"


def main() -> None:
    frame = gather()
    rows = []
    for row in frame.to_dict("records"):
        rows.append({**row, **decide(row), "NOT_BMDEXPRESS_AGREES": agreement(row)})
    out = pd.DataFrame(rows)
    out = out[[c for c in COLUMNS if c in out.columns]]
    path = OUT / "index" / "clinpath_effect_levels.csv"
    out.to_csv(path, index=False)

    with_level = out.LOEL.notna().sum()
    print(f"{len(out)} endpoints with a positive trend")
    print(f"  {with_level} answered with a lowest effect level ({with_level / len(out):.0%})")
    without = out[out.LOEL.isna()].copy()
    without["WHY"] = without.NO_LOEL_BECAUSE.str.replace(r"level of [\d.]+", "level", regex=True)
    for reason, group in without.groupby("WHY"):
        print(f"  {len(group):6}  {reason}")
    print("\n  where this project's own reading (NOT BMDExpress) also gives a level:")
    for says, group in out[out.NOT_BMDEXPRESS_AGREES != ""].groupby("NOT_BMDEXPRESS_AGREES"):
        print(f"  {len(group):6}  {says}")
    print(f"\nwritten to {path}")


if __name__ == "__main__":
    main()
