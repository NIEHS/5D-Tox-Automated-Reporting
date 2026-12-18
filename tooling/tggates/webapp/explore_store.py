"""tooling/tggates/webapp/explore_store.py: the store of the "explore" pages, read once and kept.

The store is made by build_explore_store.py (see its docstring for what each file is).  Each
table is read the first time it is asked for and kept in memory; the two matrices of expression
(probe sets x arrays) are memory maps, and the matrices of log2 ratios (probe sets x conditions)
are read whole, because a question across compounds runs over all of one.  Nothing is written.
"""
from __future__ import annotations

import json
import os
import threading
from functools import cached_property
from pathlib import Path

import numpy as np
import orjson
import pandas as pd
from fastapi import HTTPException
from fastapi.responses import Response

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("TGGATES_OUT", HERE.parents[2] / "assets" / "open-tggates"))
STORE = OUT / "explorer"

LEVELS = ["Control", "Low", "Middle", "High"]
KINDS = {
    "Rat.in_vivo.Single": {"label": "Rat, single dose", "short": "Single", "times": ["3 hr", "6 hr", "9 hr", "24 hr"]},
    "Rat.in_vivo.Repeat": {"label": "Rat, repeated dose", "short": "Repeat", "times": ["4 day", "8 day", "15 day", "29 day"]},
    "Rat.in_vitro": {"label": "Rat hepatocytes", "short": "Rat cells", "times": ["2 hr", "8 hr", "24 hr"]},
    "Human.in_vitro": {"label": "Human hepatocytes", "short": "Human cells", "times": ["2 hr", "8 hr", "24 hr"]},
}
IN_VIVO = ["Rat.in_vivo.Single", "Rat.in_vivo.Repeat"]
SYSTEMS = {
    "rat_liver": {"label": "Rat liver, in vivo", "chip": "rat", "kinds": IN_VIVO, "organ": "Liver"},
    "rat_kidney": {"label": "Rat kidney, in vivo", "chip": "rat", "kinds": IN_VIVO, "organ": "Kidney"},
    "rat_hep": {"label": "Rat hepatocytes, in vitro", "chip": "rat", "kinds": ["Rat.in_vitro"], "organ": "Liver"},
    "human_hep": {"label": "Human hepatocytes, in vitro", "chip": "human", "kinds": ["Human.in_vitro"], "organ": "Liver"},
}
CHIPS = {"rat": "Rat230_2", "human": "HG-U133_Plus_2"}
IDS = {"EXP_ID": str, "GROUP_ID": str, "INDIVIDUAL_ID": str, "CONTROL_GROUP_ID": str, "DOSE": str, "COMPOUND_NO": str}


def reply(data) -> Response:
    """JSON, with numpy values as numbers and a missing number as null."""
    return Response(orjson.dumps(data, option=orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS), media_type="application/json")


def refuse(message: str, status: int = 404) -> HTTPException:
    return HTTPException(status, message)


def records(frame: pd.DataFrame) -> list[dict]:
    """Rows as dictionaries; a missing value is None."""
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


class Store:
    def __init__(self, folder: Path):
        self.folder = folder
        self._lock = threading.Lock()
        self._ratio: dict[str, np.ndarray] = {}
        self._squares: dict[str, np.ndarray] = {}

    def csv(self, name: str, **more) -> pd.DataFrame:
        path = self.folder / name
        if not path.exists():
            raise refuse("The store of the explore pages has not been built: run "
                         "tooling/tggates/webapp/build_explore_store.py.", 503)
        return pd.read_csv(path, dtype=IDS, **more)

    # ── the design ───────────────────────────────────────────────────────────
    @cached_property
    def meta(self) -> dict:
        return json.loads((self.folder / "meta.json").read_text())

    @cached_property
    def tests(self) -> pd.DataFrame:
        return pd.read_csv(OUT / "index" / "tests.csv", dtype=str, keep_default_na=False).set_index("EXP_ID", drop=False)

    @cached_property
    def animals(self) -> pd.DataFrame:
        a = self.csv("animals.csv", keep_default_na=False)
        a["DEAD"] = a.DEAD.astype(str) == "True"
        return a.set_index("SAMPLE", drop=False)

    @cached_property
    def animals_by_test(self) -> dict[str, pd.DataFrame]:
        return dict(iter(self.animals.groupby("EXP_ID")))

    @cached_property
    def groups(self) -> pd.DataFrame:
        """One row per group: time, dose level, dose, animals, arrayed by organ, died."""
        a = self.animals
        g = a.groupby(["EXP_ID", "GROUP_ID"]).agg(
            KIND=("KIND", "first"), COMPOUND_NAME=("COMPOUND_NAME", "first"), SACRIFICE_PERIOD=("SACRIFICE_PERIOD", "first"),
            HOURS=("HOURS", "first"), DOSE_LEVEL=("DOSE_LEVEL", "first"), DOSE=("DOSE", "first"), DOSE_UNIT=("DOSE_UNIT", "first"),
            N=("SAMPLE", "size"), DIED=("DEAD", "sum"),
            LIVER_ARRAYS=("ARRAYS", lambda s: int(s.str.contains("Liver").sum())),
            KIDNEY_ARRAYS=("ARRAYS", lambda s: int(s.str.contains("Kidney").sum())))
        return g

    @cached_property
    def compounds(self) -> pd.DataFrame:
        return self.csv("compounds.csv").set_index("COMPOUND_NAME", drop=False)

    # ── apical ───────────────────────────────────────────────────────────────
    @cached_property
    def endpoints(self) -> pd.DataFrame:
        return self.csv("endpoints.csv", keep_default_na=False).set_index("KEY", drop=False)

    @cached_property
    def apical_animals(self) -> pd.DataFrame:
        return self.csv("apical_animals.csv").set_index("SAMPLE")

    @cached_property
    def apical_groups(self) -> pd.DataFrame:
        design = self.groups[["KIND", "COMPOUND_NAME", "DOSE", "DOSE_UNIT"]]
        return self.csv("apical_groups.csv").join(design, on=["EXP_ID", "GROUP_ID"])

    @cached_property
    def apical_by_test(self) -> dict[str, pd.DataFrame]:
        return dict(iter(self.apical_groups.groupby("EXP_ID")))

    @cached_property
    def apical_by_endpoint(self) -> dict[str, pd.DataFrame]:
        return dict(iter(self.apical_groups.groupby("ENDPOINT")))

    @cached_property
    def body_weight(self) -> dict[str, pd.DataFrame]:
        return dict(iter(self.csv("body_weight.csv").groupby("EXP_ID")))

    @cached_property
    def food(self) -> dict[str, pd.DataFrame]:
        return dict(iter(self.csv("food.csv").groupby("EXP_ID")))

    @cached_property
    def pathology_animals(self) -> pd.DataFrame:
        p = self.csv("pathology_animals.csv", keep_default_na=False)
        p["SP_FLG"] = p.SP_FLG.astype(str).str.lower()  # "true" where the finding was judged spontaneous
        return p

    @cached_property
    def pathology_groups(self) -> pd.DataFrame:
        p = self.csv("pathology_groups.csv")
        p["TOPOGRAPHY_TYPE"] = p.TOPOGRAPHY_TYPE.fillna("")
        return p

    # ── gene expression ──────────────────────────────────────────────────────
    @cached_property
    def genes(self) -> dict[str, pd.DataFrame]:
        out = {}
        for chip in CHIPS:
            g = self.csv(f"genes_{chip}.csv", keep_default_na=False)
            g["SYMBOL_UPPER"] = g.SYMBOL.str.upper()
            g["NAME_LOWER"] = g.GENE_NAME.str.lower()
            out[chip] = g
        return out

    @cached_property
    def probe_row(self) -> dict[str, dict[str, int]]:
        return {chip: {p: i for i, p in enumerate(g.PROBE)} for chip, g in self.genes.items()}

    @cached_property
    def arrays(self) -> dict[str, pd.DataFrame]:
        return {chip: self.csv(f"expr_{chip}_arrays.csv", keep_default_na=False) for chip in CHIPS}

    @cached_property
    def expr(self) -> dict[str, np.memmap]:
        return {chip: np.memmap(self.folder / f"expr_{chip}.f32", dtype=np.float32, mode="r",
                                shape=(len(self.genes[chip]), len(self.arrays[chip]))) for chip in CHIPS}

    @cached_property
    def conds(self) -> dict[str, pd.DataFrame]:
        return {system: self.csv(f"ratio_{system}_conds.csv", keep_default_na=False) for system in SYSTEMS}

    def ratio(self, system: str) -> np.ndarray:
        """Probe sets x conditions, in memory."""
        if system not in self._ratio:
            with self._lock:
                if system not in self._ratio:
                    rows = len(self.genes[SYSTEMS[system]["chip"]])
                    self._ratio[system] = np.fromfile(self.folder / f"ratio_{system}.f32", dtype=np.float32).reshape(rows, -1)
        return self._ratio[system]

    def squares(self, system: str) -> np.ndarray:
        if system not in self._squares:
            with self._lock:
                if system not in self._squares:
                    self._squares[system] = np.square(self._ratio[system] if system in self._ratio else self.ratio(system))
        return self._squares[system]

    def system(self, name: str) -> dict:
        if name not in SYSTEMS:
            raise refuse(f"No such set of arrays: {name}.")
        return SYSTEMS[name]

    def probe(self, chip: str, probe: str) -> int:
        if chip not in CHIPS or probe not in self.probe_row[chip]:
            raise refuse(f"No probe set {probe} on the {chip} array.")
        return self.probe_row[chip][probe]

    def gene_of(self, chip: str, row: int) -> dict:
        g = self.genes[chip].iloc[row]
        return {"probe": g.PROBE, "symbol": g.SYMBOL, "name": g.GENE_NAME, "entrez": g.ENTREZ, "chip": chip}

    def correlate(self, system: str, vector: np.ndarray) -> tuple[np.ndarray, int]:
        """Pearson r of every probe set's log2 ratios with ``vector`` (one value per condition;
        a condition whose value is missing is left out). Returns r and the number of conditions used."""
        matrix = self.ratio(system)
        mask = np.isfinite(vector)
        n = int(mask.sum())
        if n < 5:
            return np.full(matrix.shape[0], np.nan, dtype=np.float32), n
        weights = mask.astype(np.float32)
        centered = np.where(mask, vector - vector[mask].mean(), 0).astype(np.float32)
        sum_x = matrix @ weights
        sum_xx = self.squares(system) @ weights
        var_x = np.maximum(sum_xx - sum_x * sum_x / n, 0)
        var_v = float(centered @ centered)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = (matrix @ centered) / np.sqrt(var_x * var_v)
        return r, n

    def warm(self) -> None:
        """Read everything a first question would wait for."""
        for name in ("tests", "animals", "groups", "compounds", "endpoints", "apical_animals", "apical_by_test",
                     "apical_by_endpoint", "pathology_animals", "pathology_groups", "genes", "probe_row", "arrays",
                     "expr", "conds", "animals_by_test", "body_weight", "food"):
            getattr(self, name)
        for system in SYSTEMS:
            self.ratio(system)
        for system in ("rat_liver", "rat_kidney"):
            self.squares(system)


store = Store(STORE)
_warming = threading.Lock()
_warm = {"done": False}


def warm_in_background() -> dict:
    """Start reading the store if nobody has; say whether it is all in memory."""
    def run():
        with _warming:
            if not _warm["done"]:
                store.warm()
                _warm["done"] = True
    if not _warm["done"]:
        threading.Thread(target=run, daemon=True).start()
    return {"warm": _warm["done"]}
