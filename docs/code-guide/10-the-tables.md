# 10. From results to a printed table

How a results table is made from the statistics, when a cell holds a word
instead of a number, and where each footnote comes from.
[Back to the guide](README.md). The mathematics behind the numbers is
[chapter 9](09-the-formulas.md).

## The path of one table

```
  integrated.json ──▶ statistics per endpoint ──▶ table builder ──▶ section file ──▶ table plan ──▶ Word / LaTeX / HTML / XML
                      bmdx_pipe.apical_report       tables/<name>_table     bm2_<platform>.json   rendering.render_common
                      (one TableRow each)           (rows + footnotes)      (plain values)        (cells, no markup)
```

1. **Statistics.** `bmdx_pipe.apical_report.build_table_data` makes one `TableRow`
   per endpoint and sex: the mean and standard error of each dose group, the
   trend and pairwise p-values and their marks, LOEL and NOEL, whether the
   endpoint is responsive, and the BMD and BMDL with their status.
2. **The builder.** One per kind of table (`tables.body_weight_table`,
   `tables.organ_weight_table`, `tables.clinical_pathology_table`,
   `tables.tissue_concentration_table`, `tables.blood_tissue_concentration_table`).
   It decides which rows the table has, in what order, what each cell says, and
   which footnotes the table carries. What the builders share is in
   `tables.table_builder_common`.
3. **The section file.** The builder's output is saved in the study's folder as
   plain values: rows of text cells and a list of footnote records. Nothing in
   it is Word or LaTeX. This is what a person reviews and approves.
4. **The table plan.** `rendering.render_common.apical_table_plan` turns a
   section into a grid: the columns, the rows of each sex, the marks on each
   cell, the footnotes. It is the same for every output.
5. **The emitters** (`rendering.docx_generator`, `latex_generator`,
   `html_generator`, `jats_generator`) draw the plan in their format. They make
   no decision about content.

So a wrong value is a matter for step 1, a wrong word or footnote for step 2,
and a wrong look for step 5.

## The shape of a table

- **Columns.** The row's label; one column per dose, ascending; then BMD and
  BMDL. A concentration table has no BMD columns, because no dose response is
  modeled there.
- **The dose grid.** The doses are the union of the doses of every row. A dose a
  group was not given shows `NA` (`rendering.render_common._on_grid`). This is
  how one table holds two studies with different dose levels.
- **Blocks by sex.** Male rows, then female rows, each block opening with its
  `n` row.
- **The `n` row** (`tables.table_builder_common.build_n_row`). The number of
  animals behind each dose group's statistics. Its BMD and BMDL are `NA`.
- **Which rows.** Every endpoint measured is printed, responsive or not. The
  statistics never remove a row.
- **Emphasis.** A row is set in bold when the endpoint is responsive or its BMD
  cell holds a modeled result (`is_reportable_bmd`).
- **The caption and the number.** The table's number is its position in the
  document tree (chapter 4). The caption's closing words (species, "Administered"
  or "Exposed to", the test article, the duration) are composed from the study's
  facts when the table is rendered, so a name corrected later shows everywhere.

## A numeric cell

A dose cell reads `mean ± SE`, followed by its asterisks.

- **The mean and standard error** are those of chapter 9, §9.
- **The asterisks** are attached when the statistics are computed: the control
  cell carries the trend test's mark, a dose cell its pairwise test's.
- **A group with one animal**, or with no spread, prints the mean alone.
- **Precision belongs to the endpoint, not to the value**
  (`tables.display_precision`). NTP's tables print a whole row at one precision,
  and that precision is the same in every published report: aspartate
  aminotransferase to 2 decimals, cholesterol to 1, platelets to none. The
  builder stamps each row with its endpoint's precision. An endpoint not on that
  list takes the precision its individual values were recorded with, at least 1
  decimal. Where no precision is stamped, the cell falls back to its magnitude:

| Mean | Decimals |
|---|---|
| 100 or more | 1 |
| 1 or more | 2 |
| 0.01 or more | 3 |
| smaller | 4 |

- **Concentrations** print at 3 significant figures instead.
- **Rounding** is half up (chapter 9, §9).
- **A BMD or BMDL** prints at the report's fixed number of decimals (1 in the
  2025 reports, 3 in NIEHS-10). A positive value that would round to zero keeps
  two significant figures, so `0.034` does not become `0.0`
  (`bmdx_pipe.apical_report.format_bmd`).

## When a cell holds a word instead of a number

Each entry is written by a rule, in one named place. None is typed by hand and
none is a default for something missing without saying so.

### In the BMD and BMDL columns

| Entry | Means | The rule | Written by |
|---|---|---|---|
| a number | the benchmark dose | the endpoint is responsive and the value passes every acceptance rule | `bmdx_pipe.apical_report.build_table_data` |
| `ND` | not determined | the endpoint is not responsive (the trend and a pairwise test are not both significant), or it is responsive and nothing was modeled for it | `tables.table_builder_common.bmd_display_from_stats` |
| `NVM` | no viable model | modeling ran and the result fails an acceptance rule: no BMD, $R^2 < 0.6$, BMD/BMDL $> 10$, or BMD above the highest dose. Also when modeling did not complete | `bmdx_pipe.bmd_acceptance.classify` |
| `<x` | not reportable | the BMD is below a third of the lowest nonzero dose; `x` is that third. The BMDL beside it is `—` | the same |
| `NA` | not applicable | the `n` row; a day-0 baseline row | `build_n_row`, `tables.body_weight_table` |
| `—` | nothing here | the endpoint was not modeled and the table does not gate on responsiveness | `build_table_data` |
| the value, with a footnote letter | reviewed and judged unreliable | a reviewer recorded the estimate as unreliable (chapter 9, §11). The row's status becomes `UREP`; the table prints the reviewed values and points both cells at the note | `pipeline.bmd_review.apply_reviews`, then `mark_reviewed_bmd` |

The order matters. Responsiveness is asked first, so a non-responsive endpoint
reads `ND` even when BMDExpress modeled it. Then the acceptance rules, in the
order of chapter 9, §10. Then the reviewer's decision.

### In a dose column

| Entry | Means | The rule | Written by |
|---|---|---|---|
| `—` | no value | no animal of that group has a value for the endpoint | `build_table_data` |
| `NA` | not applicable | the dose is on the table's grid and this row's group was not given it | `rendering.render_common._on_grid` |
| `BD` | below detection | no more than 20 % of the group's values are above the limit of detection (chapter 9, §13) | `tables.blood_tissue_concentration_table` |
| `–` | not sampled | the matrix was not sampled for that group on that day | the same |
| `−` | not applicable | a normalized concentration for the control group | the same |
| `3/10` | incidence | animals with the finding over animals examined; clinical observations are counts, not means | `bmdx_pipe.clinical_observations` |

When a renderer meets one of these words it prints it as it stands. Only a cell
shaped like `mean ± SE` is touched at render time, to set its precision
(`format_mean_se_display`).

## Where the footnotes come from

A footnote is a record, not a sentence stored with a letter
(`tables.table_builder_common`, "Typed footnote model"). There are three kinds:

| Kind | Printed | Example |
|---|---|---|
| legend | above the lettered notes, no letter | the meaning of the asterisks |
| definition | above the lettered notes, no letter | what BMD and BMDL stand for |
| lettered | with a letter, in order | everything else |

A lettered note has a stable identity (`data_format`, `attrition`…) and says
where its letter also appears: on the first column's header, on the caption, on
particular cells, or nowhere in the table. A row that carries a mark names the
note by its identity, never by a letter.

### The notes every table opens with

`standard_apical_footnotes` builds them, in this order:

| Note | Its words come from |
|---|---|
| what a mark on a dose cell and on the control cell means | a fixed sentence, naming the study's control group ("vehicle control"; "chamber control" for an inhalation study) |
| "\*Statistically significant at p ≤ 0.05; \*\*p ≤ 0.01." | the method profile's two significance levels (`pipeline.method_profile.marker_legend`) |
| the definition of the BMD and BMDL columns, with "NA = not applicable; ND = not determined" | the benchmark response the table's BMDs were actually fit at (`tables.apical_bmds.bmd_terms`). The column header's subscript is read from this same record, so header and definition cannot disagree. If no benchmark response is recorded, none is named |
| (a) "Data are displayed as mean ± standard error of the mean." | fixed; marked on the first column's header |
| (b) "Statistical analysis performed by the Jonckheere (trend) and Williams or Dunnett (pairwise) tests." | the tests the method profile names for this platform (`statistics_sentence`). A platform with no tests gets no such note |

So the method footnote states the tests that ran. Change the method and the
footnote changes with it (ADR-0036).

### The notes derived from the data

Each of these appears only when the data call for it.

| Note | Appears when | How it is worded and marked | Built by |
|---|---|---|---|
| a sample was not received | some core animals of a group have no value for any endpoint of the table | one note per distinct *count* ("One sample…", "2 samples…"), its letter on every `n` cell with that count. Notes are created male first, lowest dose first | `build_sample_availability_footnotes` |
| a whole group has no data | a group had core animals and none has a usable value | one note naming every such group and the study day by which they were removed. The day is the latest recorded for those animals; if none is recorded the note says "before study termination" and no day is assumed | `build_attrition_footnote` |
| values were excluded | the study's package names a value of that cell as left out | "n = 9. One value was excluded as an outlier.", with the reason in the package's own terms; one note per distinct wording, its letter on the cell | `note_excluded_cell` |
| modeling used filled-in values | the modeling dataset had missing individual values replaced by the group mean | names how many values and which dose groups; no mark in the table, because the means shown are not affected | `imputation_footnote` |
| a benchmark dose is unreliable | a reviewer rejected a BMD of the table | a fixed sentence; its letter on the BMD and BMDL cells | `reviewed_bmd_footnotes` |
| fewer samples for a tissue, an outlier left out | a concentration table's group is short for some matrix | "n = 2 for lung" | `tables.blood_tissue_concentration_table` |

Body weight tables build their own attrition note, because an animal there is
missing from a day when it died before it, not because a sample was lost
(`tables.body_weight_table`).

### How the letters are assigned

`finalize_footnotes` is the one place letters are given.

1. It walks the table's footnotes in order. Each lettered note takes the next
   letter: a, b, c. Legends and definitions take none.
2. It walks the rows. For each cell that names notes by identity, it writes the
   letters those identities now have, sorted, as in `6`<sup>c,d</sup>.
3. A cell that names a note the table no longer has gets no mark, so a dangling
   letter cannot be printed.

Because the letters are worked out from the identities every time, the step can
be run again after a note is added later, and a note inserted early renumbers
everything after it, in the table and in the list together. It is the same idea
as table numbers and reference numbers.

## What can be changed where

| To change | Change |
|---|---|
| a value, a mark | nothing here: it follows from the data and the method |
| which tests a platform gets, a significance level, an acceptance threshold | a new method profile (`profiles/`), chosen for the study |
| an endpoint's printed precision | `tables.display_precision` |
| the wording of a derived note | the function that builds it |
| whether rule-made outlier exclusions are noted | the report definition's `table_notes: outlier_exclusions` |
| which tables a report has, and their order | the report definition (chapter 4) |
| how a table looks | the emitter for that output |
