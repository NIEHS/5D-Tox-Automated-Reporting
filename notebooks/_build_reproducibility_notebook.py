"""
Author notebooks/reproducibility.ipynb programmatically.

The notebook makes a report again from its files, one step per cell, and
holds every table and every figure of it against the report as it is kept.
It runs the functions of `tooling.reproducibility` (the command line runs the
same ones in one go):

    .venv/bin/python -m tooling.reproducibility run <REPORT> --work <empty folder>

Edit the cells here, not the .ipynb, then regenerate:
    .venv/bin/python notebooks/_build_reproducibility_notebook.py
Run it headless (writes the outputs into the notebook; a few minutes):
    .venv/bin/python -m nbconvert --to notebook --execute --inplace \\
        --ExecutePreprocessor.timeout=3600 notebooks/reproducibility.ipynb
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

cells: list = []


def md(text: str) -> None:
    cells.append(new_markdown_cell(text.strip("\n")))


def code(src: str) -> None:
    cells.append(new_code_cell(src.strip("\n")))


md(r"""
# Reproducibility: a report made again from its files

**The question.** With the same files and the same stated choices, does the
application print the same tables and the same figures, every time?

**How it is answered.** The report is made a second time, in an empty store,
from nothing but what a person brought or stated. Then every table and every
figure is read off both reports *as printed* and compared: a table cell by
cell with its caption and footnotes, a figure by its caption and its image.

| Step | What happens | Function |
|---|---|---|
| 1 | The report and its studies are copied into a work folder. The real store is not touched again | `copy_kept` |
| 2 | An empty store is given the files brought in and what was stated of each study. Nothing computed is carried | `make_fresh` |
| 3 | Every step is run again there: check the files, confirm what each is, combine, the animal report, Process | `rerun` |
| 4 | Both reports are rendered; every table and figure is read off the page | `reading` |
| 5 | The two readings are compared, and the report of the run is written | `gather` |

The steps are the application's own (`workflow.steps`, the same the interface
runs), called without the safeguards, as in the workflow notebook.

**What is carried besides the files.** The study facts, the method chosen, the
definition, what each file was said to be, a reviewer's decisions. And the
text a model wrote: a model does not write the same words twice, so its text
is not made again. Tables and figures are computed, never written by a model.
""")

md(r"""
## Parameters

`REPORT` is the report to make again. `SOURCE` is the store it is in (the
application's own by default; it is only read, once, in step 1). `WORK` is an
empty folder for the run: both stores and the report of the run are written
there.
""")

code(r"""
import os, sys, tempfile, json
from pathlib import Path

REPO = Path.cwd() if (Path.cwd() / "tooling").is_dir() else Path.cwd().parent
os.chdir(REPO)
sys.path.insert(0, str(REPO))

REPORT = os.environ.get("REPRO_REPORT", "DTXSID1020431")
WORK = Path(os.environ.get("REPRO_WORK") or tempfile.mkdtemp(prefix="reproducibility-"))

import common.paths
from tooling import reproducibility as rp

SOURCE = Path(os.environ.get("REPRO_SOURCE") or common.paths.SESSIONS_DIR)
KEPT, FRESH = WORK / "kept" / "sessions", WORK / "fresh" / "sessions"
for folder in (KEPT, FRESH, WORK / "kept" / "output", WORK / "fresh" / "output"):
    folder.mkdir(parents=True, exist_ok=True)
print("report:", REPORT, "\nfrom:  ", SOURCE, "\nwork:  ", WORK)
""")

md(r"""
## 1. The report as it is kept

The report's folder and the folder of each study it covers are copied whole.
From here on the run reads the copy.
""")

code(r"""
ids = rp.copy_kept(SOURCE, KEPT, REPORT)
for sid in ids:
    session = KEPT / sid
    print(f"{sid:28} {'processed' if rp.processed(session) else 'no dataset of its own'}")
""")

md(r"""
## 2. The fresh store: only what was brought or stated

Of each processed study the fresh store gets:

- **the files brought in.** A table the file check converted from a workbook
  is left out: the check makes it again. Each file's SHA-256 digest is
  recorded, so the run says exactly which bytes it was made from;
- **the stated records**: study facts, the method, the definition, what each
  file was said to be;
- **the text a model wrote**, each under a key of the data it was written from.

It does not get the combined dataset, any table, any statistic, any figure.
""")

code(r"""
from IPython.display import HTML, Markdown, display

carried = rp.make_fresh(KEPT, FRESH, REPORT)
for sid, what in carried.items():
    if not what["rerun"]:
        print(f"{sid}: never processed; carried as it is")
        continue
    rows = "".join(f"<tr><td>{f['name']}</td><td style='text-align:right'>{f['bytes']:,}</td>"
                   f"<td><code>{f['sha256'][:16]}…</code></td></tr>" for f in what["files"])
    display(HTML(f"<b>{sid}</b>: {len(what['files'])} files brought in; stated: "
                 f"{', '.join(what['stated'])}; {len(what['model_text'])} records of model text"
                 f"<table><tr><th>File</th><th>Bytes</th><th>SHA-256</th></tr>{rows}</table>"))
    print("in the fresh study folder now:", sorted(p.name for p in (FRESH / sid).iterdir())[:12], "…")
""")

md(r"""
## 3. The crank, turned again

Every step, in the fresh store, in a process of its own (a store's place is
read once, when the code is loaded):

1. **check the files** (`workflow.steps.validate_step`): each file is read and
   fingerprinted; workbooks are converted to tables;
2. **confirm what each file is** (`confirm_metadata_step`);
3. **combine** (`integrate_step`): the one dataset, `integrated.json`;
4. **the animal report** (`generate_animal_report_step`);
5. **Process** (`process_step`, then the result sections): the statistics, the
   benchmark doses, the genomic tables and figures.

This takes minutes; Process is most of it.
""")

code(r"""
took = {}
for sid, what in carried.items():
    if what["rerun"]:
        took[sid] = rp.in_store(FRESH, WORK / "fresh" / "output", "rerun", sid, log=WORK / "run.log")
        print(sid, "|", "; ".join(f"{k} {v} s" for k, v in took[sid].items()))
""")

md(r"""
## 4. Every table and figure, read off both reports

Each report is rendered as a reader gets it, and the page is read
(`rendering.printed_items.items`): a table is its caption, its cells and its
footnotes; a figure is its caption and the digest of its image. The
statistics check (`tables.worked_statistic`) is run on each study as well: it
computes every statistic again and holds it against the table as printed.
""")

code(r"""
first = rp.in_store(KEPT, WORK / "kept" / "output", "reading", REPORT,
                    "--page", str(WORK / "kept" / "report.html"), log=WORK / "run.log")
second = rp.in_store(FRESH, WORK / "fresh" / "output", "reading", REPORT,
                     "--page", str(WORK / "fresh" / "report.html"), log=WORK / "run.log")
for name, read in (("kept", first), ("made again", second)):
    kinds = [i["kind"] for i in read["items"]]
    print(f"{name:11} {kinds.count('table')} tables, {kinds.count('figure')} figures")
""")

md(r"""
## 5. The comparison

Item by item, in the order printed. **same**: caption, every cell, every
footnote (or the image) are identical. **differs**: how many cells, and
whether the caption or the footnotes differ. An item only one report prints
is said so.
""")

code(r"""
result = rp.gather(REPORT, WORK, carried, took, first, second)
compared = result["compared"]
display(Markdown(("### Every table and every figure came out the same." if compared["same"]
                  else "### Not everything came out the same.")
                 + f"\n\n{rp._counts(compared, 'table')}; {rp._counts(compared, 'figure')}."))
color = {"same": "#237804", "differs": "#cf1322", "only_first": "#cf1322", "only_second": "#cf1322"}
rows = "".join(
    f"<tr><td>{r['kind']}</td><td style='text-align:left'>{r['label']}</td>"
    f"<td style='color:{color[r['state']]}'><b>{r['state'].replace('_', ' ')}</b></td>"
    f"<td>{r.get('cells_differing', '')}</td><td>{r.get('cells', '')}</td></tr>"
    for r in compared["items"])
display(HTML("<table><tr><th></th><th>Item</th><th>Result</th><th>Cells differing</th>"
             f"<th>Cells</th></tr>{rows}</table>"))
""")

md(r"""
### The cells that differ

Empty when everything is the same. Otherwise the first cells of each table
that differs, with the value in the kept report and in the one made again.
""")

code(r"""
differing = [r for r in compared["items"] if r.get("differences")]
if not differing:
    print("No cell differs.")
for r in differing:
    rows = "".join(f"<tr><td>{d['row_name']}</td><td>{d['column']}</td><td>{d['first']}</td>"
                   f"<td>{d['second']}</td></tr>" for d in r["differences"])
    display(HTML(f"<b>{r['label']}</b><table><tr><th>Row</th><th>Column</th><th>Kept</th>"
                 f"<th>Made again</th></tr>{rows}</table>"))
""")

md(r"""
## 6. The dataset and the statistics

The combined dataset of each study is compared value by value. Two things
are left out, because they are records of the run and not of the study: when
the dataset was combined, and where its files are. A value present in one
and absent in the other is usually a record the code has come to write since
the kept dataset was made.
""")

code(r"""
for sid, pair in result["studies"].items():
    data, fresh = pair.get("dataset"), pair.get("fresh") or {}
    if data is None:
        print(f"{sid}: never processed")
        continue
    print(f"{sid}: {data['experiments']} experiments; {data['differing']} value(s) differ")
    for d in data["first"]:
        print(f"   {d['at']}: kept {d['kept']!r}, made again {d['made_again']!r}")
    print("   statistics check:", (fresh.get("statistics_check") or {}).get("say"))
""")

md(r"""
## 7. Every table, as made again

Each table of the report made again, as read off the page. Open one to see
its cells and footnotes.
""")

code(r"""
import html as _h

def table_html(item):
    body = "".join("<tr>" + "".join(f"<td>{_h.escape(c)}</td>" for c in row) + "</tr>"
                   for row in item["rows"]) or "<tr><td><i>printed with no rows</i></td></tr>"
    notes = "".join(f"<li>{_h.escape(n)}</li>" for n in item["notes"])
    return (f"<details><summary>{_h.escape(item['caption'])}</summary>"
            f"<table>{body}</table><ol>{notes}</ol></details>")

display(HTML("".join(table_html(i) for i in second["items"] if i["kind"] == "table")))
""")

md(r"""
## 8. Every figure, as made again

Each figure of the report made again, with the digest of its image in both
reports. The comparison is of the image's bytes: one pixel is a difference.
""")

code(r"""
import re

page = (WORK / "fresh" / "report.html").read_text()
shown = re.findall(r"<figure\b.*?</figure>", page, flags=re.S)
kept_figures = [i for i in first["items"] if i["kind"] == "figure"]
made_figures = [i for i in second["items"] if i["kind"] == "figure"]
for n, (figure, made) in enumerate(zip(shown, made_figures)):
    kept = kept_figures[n] if n < len(kept_figures) else None
    same = kept is not None and kept["images"] == made["images"]
    display(HTML(f"<p><b>{'same image' if same else 'IMAGE DIFFERS'}</b>: made again "
                 f"<code>{made['images'][0][:16]}…</code>, kept "
                 f"<code>{(kept['images'][0][:16] + '…') if kept else 'not printed'}</code></p>"
                 f"<div style='max-width:640px'>{figure}</div>"))
""")

md(r"""
## 9. The report of the run

Written to the work folder as `reproducibility.md` (below) and
`reproducibility.json` (the same, for a program): what the report was made
from, what computed (the code's commit, the library versions), every item's
result, and what the run does and does not show.
""")

code(r"""
print(WORK / "reproducibility.md")
display(Markdown((WORK / "reproducibility.md").read_text()))
""")

nb = new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {
    "display_name": "Python 3 (rlm-bmdx .venv)",
    "language": "python",
    "name": "python3",
}
nb["metadata"]["language_info"] = {"name": "python"}
out = Path(__file__).parent / "reproducibility.ipynb"
with open(out, "w", encoding="utf-8") as fh:
    nbf.write(nb, fh)
print(f"wrote {out}  ({len(cells)} cells)")
