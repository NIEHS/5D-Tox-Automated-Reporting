"""genomics/pca_figure.py — Appendix C.1 principal component analysis figure.

NIEHS Report 10's Appendix C shows, per tissue × sex, a PCA of the normalized
expression data "employed in dose response modeling": each animal a dot,
coloured by dose group, in three panels (PC1×PC2, PC1×PC3, PC2×PC3).

The recipe reproduces the published figures exactly (project_appendix_c_pca):
columns mean-centred, no scaling, SVD, and scikit-learn's sign convention (the
largest-magnitude score of each component positive).  The input is the
integrated project's gene-expression experiments — the matrix BMDExpress
modeled — so nothing is read around the integrated dataset.

Two forms, as the report's definition declares (``pca_figure:``):

  rows    (NIEHS-07 … 10) one figure, one row of three panels per experiment
          (the tissues in the report's order; male before female), so any
          number of tissues fits the single template node;
  corner  (NIEHS-12, 13) one figure per tissue and sex, in the form of the
          books' Figures D-1 …: three panels in a corner, a marker per dose
          group, percentages to one decimal.  NIEHS-12's ten printed
          percentages are reproduced from the deposited expression data; the
          rat .bm2's values differ slightly from those files, which moves the
          rat heart's by 0.1.
"""

from __future__ import annotations

import base64
import io
import math

import numpy as np

_SEX_RANK = {"male": 0, "female": 1}
_PAIRS = ((0, 1), (0, 2), (1, 2))

CAPTION = "Principal Component Analysis of the Normalized Transcriptomic Data"


def _experiments(integrated: dict, tissue_order: list[str] | None = None) -> list[dict]:
    """The gene-expression experiments in the report's tissue order
    (document_tree.tissue_key), then male before female."""
    from document_model.document_tree import tissue_key
    organ_key = tissue_key(tissue_order)
    out = []
    for exp in integrated.get("doseResponseExperiments") or []:
        desc = exp.get("experimentDescription") or {}
        if (desc.get("dataType") or "").lower() != "gene_expression":
            continue
        out.append(exp)
    out.sort(key=lambda e: (
        organ_key((e.get("experimentDescription") or {}).get("organ")),
        _SEX_RANK.get(str((e.get("experimentDescription") or {}).get("sex") or "").lower(), 99),
    ))
    return out


def pca_scores(matrix: np.ndarray, n: int = 3,
               orient: str = "largest_score") -> tuple[np.ndarray, np.ndarray]:
    """(scores [samples × n], explained-variance %) of a samples × features
    matrix: mean-centred, unscaled, SVD.

    ``orient`` — which way each component points, which the analysis leaves
    open and each book's plotting tool settled its own way:
      largest_score   scikit-learn's convention, the largest-magnitude score of
                      each component positive (NIEHS-07 … 10);
      decomposition   as the decomposition returns it (NIEHS-12, 13: all ten
                      of NIEHS-12's figures are oriented so)."""
    x = matrix - matrix.mean(axis=0)
    u, s, _vt = np.linalg.svd(x, full_matrices=False)
    if orient == "largest_score":
        signs = np.sign(u[np.argmax(np.abs(u), axis=0), range(u.shape[1])])
        signs[signs == 0] = 1.0
        u = u * signs
    elif orient != "decomposition":
        raise ValueError(f"orient must be largest_score or decomposition, got {orient!r}")
    scores = u * s
    var = s ** 2
    pct = 100.0 * var / var.sum() if var.sum() > 0 else np.zeros_like(var)
    return scores[:, :n], pct[:n]


def _matrix(exp: dict) -> tuple[np.ndarray, list[float]] | None:
    treatments = exp.get("treatments") or []
    rows = []
    for pr in exp.get("probeResponses") or []:
        vals = pr.get("responses") or []
        if len(vals) != len(treatments):
            continue
        try:
            row = [float(v) for v in vals]
        except (TypeError, ValueError):
            continue
        if all(math.isfinite(v) for v in row):
            rows.append(row)
    if len(rows) < 3 or len(treatments) < 4:
        return None
    return np.asarray(rows).T, [float(t.get("dose") or 0.0) for t in treatments]


def _dose_label(d: float) -> str:
    return f"{d:g}"


def _analyses(integrated: dict, tissue_order: list[str] | None, orient: str) -> list[dict]:
    """One per gene-expression experiment large enough for a PCA: its tissue,
    sex, scores, percentages and each animal's dose."""
    out = []
    for exp in _experiments(integrated, tissue_order):
        m = _matrix(exp)
        if m is None:
            continue
        matrix, doses = m
        scores, pct = pca_scores(matrix, orient=orient)
        if scores.shape[1] < 3:
            continue
        desc = exp.get("experimentDescription") or {}
        out.append({"organ": str(desc.get("organ") or "").strip().lower(),
                    "sex": str(desc.get("sex") or "").strip().lower(),
                    "name": exp.get("name", ""), "scores": scores, "pct": pct, "doses": doses})
    return out


def build_pca_figure(integrated: dict, dose_unit: str,
                     tissue_order: list[str] | None = None,
                     spec: dict | None = None) -> dict | None:
    """The PCA figure(s) of the study's gene-expression experiments, in the
    form its document definition declares (``pca_figure:``,
    document_template.load_pca_figure), or None when the project has no
    experiment large enough.

    ``rows`` (the default): one payload ``{png_b64, filename, caption}``.
    ``corner``: ``{"by_tissue": {"<organ>|<sex>": {png_b64, filename,
    notes}}}``, a figure per tissue and sex; ``scope_by_analysis`` keys them
    for the report's per-analysis figure nodes."""
    spec = spec or {}
    if spec.get("style") == "corner":
        found = _analyses(integrated, tissue_order, "decomposition")
        legend = str(spec.get("legend_title") or "").replace("${unit}", dose_unit)
        figures = {f"{a['organ']}|{a['sex']}": {
            "png_b64": _corner_png(a, legend),
            "filename": f"pca-{a['organ']}-{a['sex']}.png".replace(" ", "-"),
            "notes": list(spec.get("notes") or [])} for a in found}
        return {"by_tissue": figures} if figures else None
    panels = [(f"{a['organ'].title()}, {a['sex'].title()}".strip(", ") or a["name"],
               a["scores"], a["pct"], a["doses"])
              for a in _analyses(integrated, tissue_order, "largest_score")]
    if not panels:
        return None

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    all_doses = sorted({d for *_x, doses in panels for d in doses})
    cmap = plt.get_cmap("viridis", max(len(all_doses), 2))
    colour = {d: cmap(i) for i, d in enumerate(all_doses)}

    fig, axes = plt.subplots(len(panels), 3, figsize=(10.5, 3.2 * len(panels)), squeeze=False)
    for r, (label, scores, pct, doses) in enumerate(panels):
        for c, (i, j) in enumerate(_PAIRS):
            ax = axes[r][c]
            for d in sorted(set(doses)):
                idx = [k for k, dd in enumerate(doses) if dd == d]
                ax.scatter(scores[idx, i], scores[idx, j], s=18, color=colour[d],
                           label=_dose_label(d), edgecolors="none")
            ax.set_xlabel(f"PC{i + 1} ({pct[i]:.2f}%)", fontsize=8)
            ax.set_ylabel(f"PC{j + 1} ({pct[j]:.2f}%)", fontsize=8)
            ax.tick_params(labelsize=7)
            if c == 0:
                ax.set_title(f"{label} — PCA ({pct.sum():.2f}%)", fontsize=9, loc="left")
        handles, labels = axes[r][2].get_legend_handles_labels()
        axes[r][2].legend(handles, labels, title=f"Dose ({dose_unit})", fontsize=7,
                          title_fontsize=7, ncol=2, loc="center left",
                          bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return {"png_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
            "filename": "appendix-c-pca.png", "caption": CAPTION}


# ---------------------------------------------------------------------------
# The 2026 books' form (NIEHS-12, 13, Figures D-1 …): one figure per tissue
# ---------------------------------------------------------------------------

# A dose group's marker, by its place among the groups: (marker, face, edge).
_MARKS = (("o", "#404040", "#404040"), ("s", "#6F69C9", "#6F69C9"), ("D", "#4A9DDC", "#4A9DDC"),
          ("P", "#45BF96", "#45BF96"), ("o", "none", "#D9694A"), ("s", "none", "#F0965A"),
          ("D", "none", "#555555"), ("^", "none", "#8C6BB1"), ("v", "none", "#2B8C8C"))


def percent(value: float) -> str:
    """A percentage as the 2026 figures print it: one decimal, no trailing
    zero ("26.9", "20", "73")."""
    return f"{round(float(value) + 1e-9, 1):g}"


def total_percent(pct) -> str:
    """The figure's title percentage: the sum of the three percentages as
    printed (48.9 + 7.3 + 5.7 = 61.9, where the unrounded sum is 61.8)."""
    return percent(sum(round(float(v) + 1e-9, 1) for v in pct))


def _corner_png(analysis: dict, legend_title: str) -> str:
    """Three panels in a corner — PCA #1 × #2 above PCA #1 × #3, PCA #2 × #3
    beside it — with the title and the legend where the fourth would be."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    scores, pct, doses = analysis["scores"], analysis["pct"], analysis["doses"]
    groups = sorted(set(doses))
    mark = {d: _MARKS[i % len(_MARKS)] for i, d in enumerate(groups)}
    fig, axes = plt.subplots(2, 2, figsize=(8.0, 9.0))
    for (r, c), (i, j) in (((0, 0), (0, 1)), ((1, 0), (0, 2)), ((1, 1), (1, 2))):
        ax = axes[r][c]
        for d in groups:
            idx = [k for k, dd in enumerate(doses) if dd == d]
            m, face, edge = mark[d]
            ax.scatter(scores[idx, i], scores[idx, j], s=44, marker=m, facecolors=face,
                       edgecolors=edge, linewidths=1.0, label=_dose_label(d), zorder=3)
        ax.grid(True, color="#9A9A9A", linewidth=0.8, zorder=0)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.tick_params(length=0, labelsize=11)
        # Whole-number ticks with a plain hyphen for the minus, as printed.
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MaxNLocator(nbins=6, steps=[1, 2, 5, 10], integer=True))
            axis.set_major_formatter(FuncFormatter(lambda v, _pos: f"{v:g}"))
        if r == 1:
            ax.set_xlabel(f"PCA #{i + 1} ({percent(pct[i])}%)", fontsize=14, labelpad=10)
        if c == 0:
            ax.set_ylabel(f"PCA #{j + 1} ({percent(pct[j])}%)", fontsize=14, labelpad=8)
    key = axes[0][1]
    key.axis("off")
    key.text(0.5, 0.74, f"PCA ({total_percent(pct)}%)", ha="center", va="center",
             fontsize=20, fontweight="bold", transform=key.transAxes)
    handles, labels = axes[0][0].get_legend_handles_labels()
    key.legend(handles, labels, title=legend_title, ncol=2, loc="upper center",
               bbox_to_anchor=(0.5, 0.62), frameon=False, fontsize=12, title_fontsize=14,
               handletextpad=0.6, columnspacing=2.0, labelspacing=0.7)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def scope_by_analysis(data: dict) -> None:
    """Key a report's per-tissue PCA figures for its per-analysis figure nodes
    (``repeat: genomic_analyses`` / ``study_analyses``; render_common.
    scoped_value): ``data["appendix_pca_figure"]`` becomes ``{"by_analysis":
    {key: payload}}`` with document_tree.analysis_key's keys.  A report over
    several studies takes each study's figures from that study's data.  A
    single figure (the ``rows`` form) is left as it is."""
    from document_model.document_tree import analysis_key

    studies = {s.get("key"): (s.get("data") or {}).get("appendix_pca_figure")
               for s in data.get("studies") or []}
    own = data.get("appendix_pca_figure")
    sources = studies if studies else {None: own}
    if not any(isinstance(v, dict) and "by_tissue" in v for v in sources.values()):
        return
    keyed: dict[str, dict] = {}
    for entry in data.get("genomics_sections") or []:
        organ = (entry.get("organ") or "").strip().lower()
        if not organ or entry.get("type") not in (None, "gene_set"):
            continue
        for block in [b for b in entry.get("sexes") or [] if isinstance(b, dict)] or [entry]:
            label = (block.get("sex") or "").strip().lower() or None
            study = block.get("study") or None
            figures = (sources.get(study) or {}).get("by_tissue") or {}
            mine = {k: v for k, v in figures.items() if k.split("|")[0] == organ}
            if len(mine) > 1 and label:        # a study of both sexes: its group's
                sex = "female" if "female" in label else "male" if "male" in label else label
                mine = {k: v for k, v in mine.items() if k.split("|")[1] == sex}
            if len(mine) == 1:
                keyed[analysis_key(organ, label, study)] = next(iter(mine.values()))
    if keyed:
        # A study's own figures stay beside the keyed ones: a report over
        # several studies keys them again, under its own analyses' keys.
        data["appendix_pca_figure"] = {"by_analysis": keyed,
                                       **({"by_tissue": own["by_tissue"]} if not studies else {})}
    else:
        data.pop("appendix_pca_figure", None)
