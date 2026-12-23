"""tooling/tggates/clinpath_effect_levels.py: one lowest effect level per responding endpoint.

Every endpoint that passed the engine's Williams trend test is answered here with one level,
from one stated reading, or with the reason there is none.  Two readings exist and they do not
cover the same ground:

  - the NTP pairwise procedure this project's own reports state (``clinpath_loel.py``): the
    Jonckheere trend test chooses the test, Shirley or Dunn for clinical chemistry and hematology
    and Williams or Dunnett for organ weights, each dosed group against the control at p <= 0.05;
  - BMDExpress's own Williams trend test, which reports a level for about a tenth of the
    endpoints it finds responsive and leaves it empty for the rest.

The NTP reading is the one taken, because it is the procedure the reports state, it covers far
more endpoints, and where both answer it is the lower of the two in 340 endpoints against 8.
The engine's level is carried alongside and never silently overrides it; where the two disagree
that is a fact about the data, not something to average away.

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
           "DOSE_LOW", "DOSE_HIGH", "TREND_P", "ADJUSTED_P", "FOLD_CHANGE", "DIRECTION",
           "LOEL", "NOEL", "LOEL_FROM", "NO_LOEL_BECAUSE",
           "NTP_TEST", "NTP_TREND_P", "NTP_LOEL", "NTP_NOEL", "ENGINE_LOEL", "ENGINE_NOEL",
           "READINGS_AGREE", "BMD", "BMDL", "USABLE", "NOT_USABLE_BECAUSE"]


def gather() -> pd.DataFrame:
    index = OUT / "index"
    responding = pd.read_csv(index / "clinpath_endpoints.csv", dtype={"EXP_ID": str})
    ntp = pd.read_csv(index / "clinpath_loel.csv", dtype={"EXP_ID": str})

    levels = ntp[ntp.ENDPOINT.notna() & (ntp.ENDPOINT != "")]
    frame = responding.merge(
        levels[[*KEY, "TREND_P", "DIRECTION", "TEST", "NOEL", "LOEL", "NOTE"]].rename(
            columns={"TREND_P": "NTP_TREND_P", "TEST": "NTP_TEST", "NOEL": "NTP_NOEL",
                     "LOEL": "NTP_LOEL", "NOTE": "NTP_NOTE"}),
        on=KEY, how="left")
    frame = frame.rename(columns={"NOEL": "ENGINE_NOEL", "LOEL": "ENGINE_LOEL"})

    # why a run has no NTP reading at all: the run-level row of clinpath_loel.py says so
    refused = ntp[ntp.ENDPOINT.isna() | (ntp.ENDPOINT == "")][[*RUN_KEY, "NOTE"]].drop_duplicates(RUN_KEY)
    frame = frame.merge(refused.rename(columns={"NOTE": "RUN_REFUSED_BECAUSE"}), on=RUN_KEY, how="left")
    return frame


def decide(row: dict) -> dict:
    """The one level this endpoint is answered with, and where it comes from."""
    ntp_ran = row.get("NTP_TREND_P") == row.get("NTP_TREND_P") and row.get("NTP_TREND_P") is not None
    ntp_loel = row.get("NTP_LOEL")
    has_ntp_loel = ntp_loel is not None and ntp_loel == ntp_loel
    if has_ntp_loel:
        return {"LOEL": ntp_loel, "NOEL": row.get("NTP_NOEL"),
                "LOEL_FROM": "NTP pairwise procedure", "NO_LOEL_BECAUSE": ""}
    if ntp_ran:
        return {"LOEL": None, "NOEL": row.get("NTP_NOEL"), "LOEL_FROM": "",
                "NO_LOEL_BECAUSE": "the trend is positive, but no dosed group differs from the control "
                                   "of its own run by the NTP pairwise test at p \u2264 0.05"}
    refused = row.get("RUN_REFUSED_BECAUSE")
    if isinstance(refused, str) and refused:
        return {"LOEL": None, "NOEL": None, "LOEL_FROM": "",
                "NO_LOEL_BECAUSE": f"no level can be stated in dose units for this run: {refused}"}
    return {"LOEL": None, "NOEL": None, "LOEL_FROM": "",
            "NO_LOEL_BECAUSE": "this endpoint has no reading by the NTP pairwise procedure"}


def agreement(row: dict) -> str:
    engine, ntp = row.get("ENGINE_LOEL"), row.get("NTP_LOEL")
    if engine != engine or ntp != ntp or engine is None or ntp is None:
        return ""
    if engine == ntp:
        return "the same level"
    return "the NTP level is lower" if ntp < engine else "the engine's level is lower"


def main() -> None:
    frame = gather()
    rows = []
    for row in frame.to_dict("records"):
        rows.append({**row, **decide(row), "READINGS_AGREE": agreement(row)})
    out = pd.DataFrame(rows)
    out = out[[c for c in COLUMNS if c in out.columns]]
    path = OUT / "index" / "clinpath_effect_levels.csv"
    out.to_csv(path, index=False)

    with_level = out.LOEL.notna().sum()
    print(f"{len(out)} endpoints with a positive trend")
    print(f"  {with_level} answered with a lowest effect level ({with_level / len(out):.0%})")
    for reason, group in out[out.LOEL.isna()].groupby("NO_LOEL_BECAUSE"):
        print(f"  {len(group):6}  {reason}")
    print("\n  where both readings give a level:")
    for says, group in out[out.READINGS_AGREE != ""].groupby("READINGS_AGREE"):
        print(f"  {len(group):6}  {says}")
    print(f"\nwritten to {path}")


if __name__ == "__main__":
    main()
