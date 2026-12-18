"""tooling/tggates/organize.py: the Open TG-GATEs archive, organized for benchmark dose analysis.

The archive is one compound per test (``EXP_ID``), each test a grid of dose
levels by time points, each cell of the grid a group of animals (or of culture
samples).  A benchmark dose is fitted across the dose levels of ONE time point,
so the unit written here is: one test, one time point, one kind of data.

    python -I tooling/tggates/organize.py index       # the tests, the animals, the arrays, as tables
    python -I tooling/tggates/organize.py apical      # weights, hematology, chemistry, viability
    python -I tooling/tggates/organize.py expression  # the normalized arrays (after normalize_all.sh)

Every file written is a BMDExpress input file:

    # Key: value            the metadata header (lines without a tab)
    Animal  <id> <id> ...   the animal header: experiment-group-individual
    Dose    <d>  <d>  ...   the dose header
    <endpoint or probe set> <value> ...

BMDExpress refuses a file with an empty cell.  Nothing is filled in here: an
endpoint no animal of the file has is left out and named in the header, and an
endpoint only some animals have goes to a file of its own with those animals.

Where things are (each can be set):  TGGATES_ARCHIVE (default
/data/open-tggates-archive, read-only) and TGGATES_OUT (default
<repo>/assets/open-tggates).
"""
from __future__ import annotations

import gzip
import os
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

import pandas as pd

ARCHIVE = Path(os.environ.get("TGGATES_ARCHIVE", "/data/open-tggates-archive"))
OUT = Path(os.environ.get("TGGATES_OUT", Path(__file__).resolve().parents[2] / "assets" / "open-tggates"))
TABLES = OUT / "source-tables"
KEY = ["EXP_ID", "GROUP_ID", "INDIVIDUAL_ID"]
SOURCE = ("Open TG-GATEs (Toxicogenomics Project and Toxicogenomics Informatics Project), "
          "CC BY-SA 2.1 Japan, https://dbarchive.biosciencedbc.jp/data/open-tggates/LATEST/")
LEVELS = ["Control", "Low", "Middle", "High"]
# the columns of a table that describe the animal, not a measurement
DESIGN = {"COMPOUND_NAME", "SINGLE_REPEAT_TYPE", "SEX_TYPE", "STRAIN_TYPE", "ADMINISTRATION_ROUTE_TYPE",
          "ANIMAL_AGE(week)", "SACRIFICE_PERIOD", "DOSE", "DOSE_UNIT", "DOSE_LEVEL", "SPECIES", "BARCODE",
          "CELL_VIABILITY", *KEY}


def table(name: str) -> pd.DataFrame:
    """One of the archive's small tables, unpacked on first use. Text is kept as text."""
    stem = name if name.startswith("Open-") else f"open_tggates_{name}"
    folder = TABLES / stem
    if not folder.exists():
        folder.mkdir(parents=True)
        with zipfile.ZipFile(ARCHIVE / f"{stem}.zip") as z:
            z.extractall(folder)
    path = next(p for p in folder.iterdir() if p.suffix in (".csv", ".tsv"))
    return pd.read_csv(path, sep="\t" if path.suffix == ".tsv" else ",", encoding="cp932", dtype=str)


def time_key(period: str) -> float:
    """A time point as hours, to sort by: '9 hr' before '24 hr' before '4 day'."""
    number, unit = period.split()
    return float(number) * (24 if unit.startswith("day") else 1)


def samples() -> pd.DataFrame:
    """Every animal and every culture sample, one line each, with its test's kind."""
    animals = table("individual").rename(columns={"ADMINISTRATION_ROUTE_TYPE": "ROUTE", "ANIMAL_AGE(week)": "AGE_WEEKS"})
    animals["SPECIES"], animals["TEST_TYPE"] = "Rat", "in vivo"
    cells = table("cell").drop(columns=["BARCODE", "CELL_VIABILITY"])
    cells["TEST_TYPE"], cells["SINGLE_REPEAT_TYPE"] = "in vitro", ""
    both = pd.concat([animals, cells], ignore_index=True).fillna("")
    both["KIND"] = [f"{s}.in_vivo.{r}" if t == "in vivo" else f"{s}.in_vitro"
                    for s, t, r in zip(both.SPECIES, both.TEST_TYPE, both.SINGLE_REPEAT_TYPE)]
    both["SAMPLE"] = both.EXP_ID + "-" + both.GROUP_ID + "-" + both.INDIVIDUAL_ID
    both["DOSE_NUMBER"] = pd.to_numeric(both.DOSE)
    main = table("main")
    both = both.merge(main[["COMPOUND_NAME", "COMPOUND_ABBREVIATION", "COMPOUND_NO"]], on="COMPOUND_NAME", how="left")
    both["SLUG"] = both.COMPOUND_NAME.map(slugs(main))
    return both


def slugs(main: pd.DataFrame) -> dict[str, str]:
    """A compound's name as the archive writes it in file names."""
    out = {}
    for _, row in main.iterrows():
        link = next(v for v in row.iloc[3:] if isinstance(v, str))
        out[row.COMPOUND_NAME] = re.split(r"\.(Rat|Human)\.", unquote(link.rsplit("/", 1)[1]))[0]
    return out


def arrays() -> pd.DataFrame:
    """Every array: its barcode, organ and the sample it is of."""
    a = table("cel_file_attribute")[["BARCODE", "ARR_DESIGN", "ORGAN", "MATERIAL_ID", *KEY]]
    a["SAMPLE"] = a.EXP_ID + "-" + a.GROUP_ID + "-" + a.INDIVIDUAL_ID
    return a


# ── the tables of what there is ──────────────────────────────────────────────

def index() -> None:
    s, a = samples(), arrays()
    folder = OUT / "index"
    folder.mkdir(parents=True, exist_ok=True)
    per_sample = a.groupby("SAMPLE").ORGAN.agg(lambda o: "+".join(sorted(o)))
    s["ARRAYS"] = s.SAMPLE.map(per_sample).fillna("")
    cols = ["SAMPLE", *KEY, "KIND", "COMPOUND_NAME", "SPECIES", "SEX_TYPE", "STRAIN_TYPE", "ROUTE", "AGE_WEEKS",
            "SACRIFICE_PERIOD", "DOSE_LEVEL", "DOSE", "DOSE_UNIT", "ARRAYS"]
    s[cols].to_csv(folder / "samples.csv", index=False)
    a.merge(s[["SAMPLE", "KIND", "COMPOUND_NAME", "SACRIFICE_PERIOD", "DOSE_LEVEL", "DOSE", "DOSE_UNIT"]], on="SAMPLE") \
        .to_csv(folder / "arrays.csv", index=False)

    groups = s.groupby(["EXP_ID", "GROUP_ID"], as_index=False).agg(
        KIND=("KIND", "first"), COMPOUND_NAME=("COMPOUND_NAME", "first"), SACRIFICE_PERIOD=("SACRIFICE_PERIOD", "first"),
        DOSE_LEVEL=("DOSE_LEVEL", "first"), DOSE=("DOSE", "first"), DOSE_UNIT=("DOSE_UNIT", "first"),
        SAMPLES=("SAMPLE", "size"), ARRAYED=("ARRAYS", lambda x: int((x != "").sum())))
    groups.to_csv(folder / "groups.csv", index=False)

    rows = []
    for exp, g in s.groupby("EXP_ID"):
        times = sorted(g.SACRIFICE_PERIOD.unique(), key=time_key)
        doses = g.drop_duplicates("DOSE_LEVEL").set_index("DOSE_LEVEL").DOSE
        organs = sorted(set(a[a.EXP_ID == exp].ORGAN))
        rows.append({
            "EXP_ID": exp, "KIND": g.KIND.iloc[0], "COMPOUND_NAME": g.COMPOUND_NAME.iloc[0],
            "COMPOUND_ABBREVIATION": g.COMPOUND_ABBREVIATION.iloc[0], "COMPOUND_NO": g.COMPOUND_NO.iloc[0],
            "SEX": "/".join(sorted(g.SEX_TYPE.unique())), "ROUTE": "/".join(sorted(set(g.get("ROUTE", "")) - {""})),
            "DOSE_UNIT": "/".join(sorted(g.DOSE_UNIT.unique())),
            **{f"DOSE_{lvl.upper()}": doses.get(lvl, "") for lvl in LEVELS},
            "TIME_POINTS": "; ".join(times), "GROUPS": g.GROUP_ID.nunique(), "SAMPLES": len(g),
            "ARRAYS": "; ".join(f"{o} {int((a[a.EXP_ID == exp].ORGAN == o).sum())}" for o in organs),
            "COMPLETE_GRID": g.GROUP_ID.nunique() == len(times) * g.DOSE_LEVEL.nunique() and g.DOSE_LEVEL.nunique() == 4,
        })
    pd.DataFrame(rows).to_csv(folder / "tests.csv", index=False)
    print(f"index: {len(rows)} tests, {len(groups)} groups, {len(s)} animals and samples, {len(a)} arrays -> {folder}")


# ── writing one BMDExpress input file ────────────────────────────────────────

def header(group: pd.DataFrame, data_type: str, extra: list[str]) -> list[str]:
    """The metadata header of a file: what every sample in it shares."""
    first = group.iloc[0]
    in_vivo = first.TEST_TYPE == "in vivo"
    test = (f"Rat in vivo, {first.SINGLE_REPEAT_TYPE.lower()} dose" if in_vivo else f"{first.SPECIES} hepatocytes in vitro")
    doses = "; ".join(
        f"{lvl} = {g.DOSE.iloc[0]} (group {g.GROUP_ID.iloc[0]}, n = {len(g)})"
        for lvl in LEVELS for g in [group[group.DOSE_LEVEL == lvl]] if len(g))
    lines = ["BMDExpress Metadata", f"Source: {SOURCE}", f"Test Article: {first.COMPOUND_NAME}",
             f"Compound Abbreviation: {first.COMPOUND_ABBREVIATION}", f"Compound Number: {first.COMPOUND_NO}",
             f"Experiment: {first.EXP_ID}", f"Test: {test}", f"Species: {first.SPECIES}"]
    if in_vivo:
        lines += [f"Strain: {first.STRAIN_TYPE}", f"Sex: {first.SEX_TYPE}", f"Animal Age (weeks): {first.AGE_WEEKS}",
                  f"Article Route: {first.ROUTE}", "Subject Type: in vivo"]
    else:
        lines += [f"Sex: {first.SEX_TYPE}", "Subject Type: in vitro", "Cell Line: primary hepatocytes"]
    what = ("Time of sacrifice after the dose" if in_vivo and first.SINGLE_REPEAT_TYPE == "Single"
            else "Day of sacrifice, dosed daily until the day before" if in_vivo else "Duration of exposure")
    lines += [f"Study Duration: {first.SACRIFICE_PERIOD}", f"Time Point: {first.SACRIFICE_PERIOD} ({what})",
              f"Dose Unit: {first.DOSE_UNIT}", f"Dose Groups: {doses}", f"Data Type: {data_type}",
              "Sample ID: experiment-group-individual", *extra]
    assert not any("\t" in line for line in lines)
    return [f"# {line}" for line in lines]


def write_file(path: Path, group: pd.DataFrame, values: pd.DataFrame, data_type: str, extra: list[str]) -> None:
    """``values``: rows are endpoints, columns are sample ids; every cell has a number."""
    group = group.set_index("SAMPLE").loc[list(values.columns)].reset_index()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(header(group, data_type, extra)) + "\n\n")
        f.write("Animal\t" + "\t".join(group.SAMPLE) + "\n")
        f.write("Dose\t" + "\t".join(group.DOSE) + "\n")
        values.to_csv(f, sep="\t", header=False, lineterminator="\n")


def file_path(first: pd.Series, organ: str, data_type: str, part: str = "") -> Path:
    time = first.SACRIFICE_PERIOD.replace(" ", "")
    kind = first.KIND if not organ or ".in_vitro" in first.KIND else first.KIND.replace("in_vivo", f"in_vivo.{organ}")
    name = f"{first.SLUG}.{kind}.exp{first.EXP_ID}.{time}.{data_type}{part}.txt"
    return OUT / "bmdexpress" / first.KIND / first.SLUG / name


def ordered(group: pd.DataFrame) -> pd.DataFrame:
    return group.sort_values(["DOSE_NUMBER", "GROUP_ID", "INDIVIDUAL_ID"])


# ── weights, hematology, chemistry, viability ────────────────────────────────

def long_table(name: str, value: str, label: str) -> pd.DataFrame:
    """A table of one value per animal per study day, as one column per day."""
    t = table(name)
    t["SAMPLE"] = t.EXP_ID + "-" + t.GROUP_ID + "-" + t.INDIVIDUAL_ID
    t["DAY"] = t.PROGRESS_TIME.astype(int)
    wide = t.pivot(index="SAMPLE", columns="DAY", values=value)
    return wide.rename(columns={d: label.format(day=d) for d in wide.columns})


def wide_table(name: str) -> pd.DataFrame:
    t = table(name)
    t.index = t.EXP_ID + "-" + t.GROUP_ID + "-" + t.INDIVIDUAL_ID
    return t[[c for c in t.columns if c not in DESIGN]]


APICAL = {
    "organ_weight": ("Organ Weight", lambda: wide_table("organ_weight")),
    "hematology": ("Hematology", lambda: wide_table("hematology")),
    "clinical_chemistry": ("Clinical Chemistry", lambda: wide_table("biochemistry")),
    "body_weight": ("Body Weight", lambda: long_table("body_weight", "BODY_WEIGHT", "Body weight, day {day} (g)")),
    "food_consumption": ("Food Consumption", lambda: long_table("food_consumption", "FC_AMOUNT", "Food consumption, day {day} (g)")),
    "cell_viability": ("Cell Viability", lambda: wide_table("cell_viability")),
}


def apical() -> None:
    s = samples()
    manifest = []
    for slug, (data_type, load) in APICAL.items():
        measured = load()
        written = 0
        for _, group in s[s.SAMPLE.isin(measured.index)].groupby(["EXP_ID", "SACRIFICE_PERIOD"]):
            group = ordered(group)
            block = measured.loc[group.SAMPLE]
            has = block.notna() & (block != "")
            absent = [c for c in block.columns if not has[c].any()]
            # endpoints by which samples have them: those every sample has, then the rest
            sets: dict[tuple, list[str]] = {}
            for c in block.columns:
                if c not in absent:
                    sets.setdefault(tuple(has.index[has[c]]), []).append(c)
            for n, (who, endpoints) in enumerate(sorted(sets.items(), key=lambda kv: -len(kv[0]))):
                complete = len(who) == len(group)
                extra = []
                if absent and data_type not in ("Body Weight", "Food Consumption"):
                    extra.append("Not measured in this group of animals: " + ", ".join(absent))
                if not complete:
                    without = [x for x in group.SAMPLE if x not in who]
                    extra.append("Samples with no value for these endpoints, left out of this file: " + ", ".join(without))
                part = "" if n == 0 and complete else f".part{n + 1}"
                path = file_path(group.iloc[0], "", slug, part)
                sub = group[group.SAMPLE.isin(who)]
                write_file(path, sub, block.loc[list(sub.SAMPLE), endpoints].T, data_type, extra)
                levels = sub.DOSE_LEVEL.unique()
                manifest.append({
                    "FILE": str(path.relative_to(OUT)), "EXP_ID": sub.EXP_ID.iloc[0], "KIND": sub.KIND.iloc[0],
                    "COMPOUND_NAME": sub.COMPOUND_NAME.iloc[0], "TIME_POINT": sub.SACRIFICE_PERIOD.iloc[0],
                    "DATA_TYPE": data_type, "ORGAN": "", "SAMPLES": len(sub), "DOSE_LEVELS": len(levels),
                    "HAS_CONTROL": "Control" in levels, "ROWS": len(endpoints),
                    "LEFT_OUT_SAMPLES": len(group) - len(sub), "NOT_MEASURED": "; ".join(absent)})
                written += 1
        print(f"{data_type}: {written} files")
    save_manifest("apical", manifest)


def save_manifest(name: str, rows: list[dict]) -> None:
    (OUT / "index").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "index" / f"files_{name}.csv", index=False)
    print(f"{len(rows)} files listed in index/files_{name}.csv")


# ── the normalized arrays ────────────────────────────────────────────────────

def expression(method: str = "rma") -> None:
    s, a = samples().set_index("SAMPLE", drop=False), arrays()
    of = a.set_index("BARCODE")
    manifest, problems = [], []
    for norm in sorted((OUT / "normalized" / method).glob(f"*/*.{method}.tsv.gz")):
        with gzip.open(norm, "rt") as f:
            values = pd.read_csv(f, sep="\t", index_col=0, dtype=str)
        unknown = [b for b in values.columns if b not in of.index]
        if unknown:
            problems.append(f"{norm.name}: arrays the attribute table does not list: {', '.join(unknown)}")
        known = [b for b in values.columns if b in of.index]
        info = of.loc[known]
        about = pd.read_csv(norm.with_name(norm.name.replace(f".{method}.tsv.gz", ".arrays.tsv")), sep="\t", dtype=str)
        soft = f"{about.r.iloc[0]}, Bioconductor affy {about.affy.iloc[0]}"
        organ = info.ORGAN.iloc[0]
        for _, group in s.loc[info.SAMPLE.unique()].groupby("SACRIFICE_PERIOD"):
            group = ordered(group)
            mine = info[info.SAMPLE.isin(group.SAMPLE)]
            if mine.SAMPLE.duplicated().any():
                problems.append(f"{norm.name}: a sample with two arrays at {group.SACRIFICE_PERIOD.iloc[0]}; the first is used")
                mine = mine[~mine.SAMPLE.duplicated()]
            barcode = dict(zip(mine.SAMPLE, mine.index))
            group = group[group.SAMPLE.isin(barcode)]
            block = values[[barcode[x] for x in group.SAMPLE]]
            block.columns = list(group.SAMPLE)
            extra = [f"Organ: {organ}", f"Platform: {mine.ARR_DESIGN.iloc[0]}", "Provider: Affymetrix",
                     f"Normalization: {method.upper()} ({soft}); the {values.shape[1]} arrays of this test and organ, "
                     "all its time points, were normalized together",
                     "Log Transformation: BASE2",
                     "Arrays: " + "; ".join(f"{x} = {barcode[x]}" for x in group.SAMPLE)]
            path = file_path(group.iloc[0], organ, f"expression_{method}")
            write_file(path, group, block, "Gene Expression", extra)
            levels = group.DOSE_LEVEL.unique()
            manifest.append({
                "FILE": str(path.relative_to(OUT)), "EXP_ID": group.EXP_ID.iloc[0], "KIND": group.KIND.iloc[0],
                "COMPOUND_NAME": group.COMPOUND_NAME.iloc[0], "TIME_POINT": group.SACRIFICE_PERIOD.iloc[0],
                "DATA_TYPE": "Gene Expression", "ORGAN": organ, "SAMPLES": len(group), "DOSE_LEVELS": len(levels),
                "HAS_CONTROL": "Control" in levels, "ROWS": len(block), "LEFT_OUT_SAMPLES": 0, "NOT_MEASURED": ""})
    save_manifest(f"expression_{method}", manifest)
    listed = set(a.BARCODE)
    seen = set()
    for row in manifest:
        with open(OUT / row["FILE"], encoding="utf-8") as f:
            line = next(x for x in f if x.startswith("# Arrays: "))
        seen.update(pair.split(" = ")[1].strip() for pair in line[len("# Arrays: "):].split("; "))
    if listed - seen:
        problems.append(f"{len(listed - seen)} arrays of the attribute table are in no file: {', '.join(sorted(listed - seen)[:10])}")
    (OUT / "index" / f"problems_expression_{method}.txt").write_text("\n".join(problems) + ("\n" if problems else ""))
    print(f"{len(problems)} things to look at, in index/problems_expression_{method}.txt")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "index":
        index()
    elif what == "apical":
        apical()
    elif what == "expression":
        expression(*sys.argv[2:3])
    else:
        sys.exit(__doc__)
