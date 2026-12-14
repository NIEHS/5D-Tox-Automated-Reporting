# 9. The formulas

Every calculation the application does itself, written out as the mathematics it
computes, with the function that computes it. Written for the statistician who
signs off on a report. [Back to the guide](README.md).

## What is here, and what is not

**Here:** the statistics and rules this application's own code computes: the
NTP trend and pairwise tests, the summary statistics in the tables, the rules
that decide which benchmark doses are printed, the screen for a reviewer, the
internal dose half-life, the empirical false discovery rate.

**Not here:** what BMDExpress computes. The dose-response model fits, the
benchmark dose (BMD) and its lower bound (BMDL), model averaging, and the gene
set category analysis are BMDExpress's own code, run through Java, and are
documented with BMDExpress. Where the application fills in an apical benchmark
dose that BMDExpress left unmodeled, it calls the same engine with the settings
recorded in the study's `.bm2` (`tables.apical_bmds`); it does not have a model
of its own.

Each formula below was written from the code named beside it. If the two ever
disagree, the code is what ran, and the disagreement is a defect in this
chapter.

Notation throughout: dose groups are numbered $0, 1, \dots, k$ in order of dose,
group $0$ being the vehicle control. Group $i$ has $n_i$ animals with values
$x_{i1}, \dots, x_{i n_i}$ and mean $\bar{x}_i$. $N = \sum_i n_i$.
$\Phi$ is the standard normal distribution function.

## When each calculation is used

The rules of use in one place. Each row's section below gives the mathematics.

| Calculation | Used for | Used when | Not used |
|---|---|---|---|
| Jonckheere trend (§3) | every continuous apical endpoint: body weight, organ weight (absolute and relative), clinical chemistry, hematology, hormones, urinalysis; internal concentrations | always, when the control group has values and at least one treatment group enters | clinical observations (incidence, no test); the `n` row |
| Williams (§4) | body weight, organ weight | the Jonckheere $p_J \le 0.01$ | clinical pathology |
| Dunnett (§6) | body weight, organ weight | the Jonckheere $p_J > 0.01$ | clinical pathology |
| Shirley (§5) | clinical chemistry, hematology, hormones, urinalysis, internal concentrations | $p_J \le 0.01$ | weights |
| Dunn (§7) | the same | $p_J > 0.01$ | weights |
| Asterisks | every tested cell | $p \le 0.05$ one, $p \le 0.01$ two; the control cell shows the trend, a dose cell its pairwise test | a group left out of the tests carries none |
| LOEL, NOEL (§8) | every tested endpoint | from the pairwise p-values | |
| Responsive (§10) | every tested endpoint | trend $p_J \le 0.05$ **and** at least one dose with pairwise $p \le 0.05$ | does not decide whether a row is printed: every endpoint measured is printed |
| BMD and BMDL printed (§10) | responsive endpoints | the value passes the acceptance rules | a non-responsive endpoint prints ND whatever was modeled |
| ToxicR fill (BMDExpress's engine) | an endpoint the study's `.bm2` did not model | at Process, with the benchmark response recorded in the `.bm2`, else the method's | never replaces a value the `.bm2` holds; it only cross-checks those |
| Reviewer screen (§11) | every printed numeric BMD | the BMD is more than 10 times below the NOEL (else the LOEL) | an endpoint with neither |
| Half-life (§12) | plasma concentration at two sampled times | both group means are positive and the later is lower | |
| Dixon's outlier test (§13) | internal concentrations only | groups of 3 to 7 values | apical endpoints: no outlier is removed by a rule there. A value is left out of an apical endpoint only when the study's package names it (ADR-0037) |
| Half the limit (§13) | concentrations below the limit of detection | the group is not "BD" | |
| eFDR (§14) | the genomic analysis | the synthetic-null analyses are among the study's files | |
| Fisher and Benjamini-Hochberg (§15) | ranking terms for the written interpretation | | no table value |

Three rules sit above the table:

- **The method decides, not the code.** Which family a platform gets, the two
  significance levels, the level at which the trend picks the pairwise test, the
  smallest group, and the acceptance thresholds are read from the study's
  pinned method profile. The functions below take them as arguments.
- **Significance and modeling are separate.** The statistics here decide the
  asterisks, the LOEL and NOEL, and whether an endpoint is responsive.
  BMDExpress decides the BMD. The two meet only in the printed cell: a BMD is
  shown for a responsive endpoint.
- **One implementation for apical endpoints.** These Python functions are the
  only apical tests. A Java Williams and Dunnett also exists
  (`bmdx_pipe.apical_stats.run_java_prefilter`); it reproduces BMDExpress's own
  prefilter for gene probes and is never used for an apical endpoint.

## 1. Which animals and groups enter a test

`bmdx_pipe.ntp_stats._clean`.

- Only finite numeric values enter. A missing value is left out.
- The control group enters with any number of animals.
- A treatment group enters only with at least 2 animals
  (`MIN_GROUP_N`). A lone survivor is shown in the table and left out of the
  trend and pairwise tests. NTP's published marks reproduce only this way
  (788 of 790 cells, against 760 with the lone animal included).
- If the lowest group is not the control, no test is run.

Which values an endpoint has to begin with is decided earlier, when the tables
are built from the dataset; the values the study's package says were excluded
are left out there (chapter 3).

## 2. Which test an endpoint gets

`bmdx_pipe.ntp_stats.ntp_pairwise`. The family is read from the study's method
profile (`pipeline.method_profile`), not decided here.

| Family | Platforms | Trend seen | No trend seen |
|---|---|---|---|
| parametric | body weight, organ weight | Williams | Dunnett |
| nonparametric | clinical chemistry, hematology, hormones, urinalysis | Shirley | Dunn |

"Trend seen" means the Jonckheere test below gives $p_J \le 0.01$ and a
direction. The trend-sensitive test (Williams or Shirley) is then run in that
direction; otherwise Dunnett or Dunn.

How a value, a mark or a word such as ND reaches the printed cell, and how the
footnotes follow from these rules, is [chapter 10](10-the-tables.md).

**The marks.** One asterisk for $p \le 0.05$, two for $p \le 0.01$. The mark in
the control column is the Jonckheere trend test; the mark in a dose column is
that dose's pairwise test.

## 3. Jonckheere's trend test

`bmdx_pipe.ntp_stats.jonckheere`. **Used when:** always, for every tested endpoint; its p-value marks the control cell and picks the pairwise test. Over all pairs of groups with the lower dose
first, count the pairs of animals in which the higher-dose animal has the larger
value; a tie counts one half:

$$
J = \sum_{i<j} \; \sum_{a=1}^{n_i} \sum_{b=1}^{n_j} \left( \mathbf{1}[x_{jb} > x_{ia}] + \tfrac{1}{2}\,\mathbf{1}[x_{jb} = x_{ia}] \right)
$$

Under no trend its mean is

$$
E[J] = \frac{N^2 - \sum_i n_i^2}{4}
$$

and its variance, corrected for ties (Hollander and Wolfe), with $t_g$ the number
of animals sharing the $g$-th distinct value:

$$
\mathrm{Var}[J] = A + B + C
$$

$$
A = \frac{N(N-1)(2N+5) - \sum_i n_i(n_i-1)(2n_i+5) - \sum_g t_g(t_g-1)(2t_g+5)}{72}
$$

$$
B = \frac{\left[\sum_i n_i(n_i-1)(n_i-2)\right]\left[\sum_g t_g(t_g-1)(t_g-2)\right]}{36\,N(N-1)(N-2)}
$$

$$
C = \frac{\left[\sum_i n_i(n_i-1)\right]\left[\sum_g t_g(t_g-1)\right]}{8\,N(N-1)}
$$

($B$ is taken as zero when $N \le 2$.)

The statistic and its two-sided p-value:

$$
z = \frac{J - E[J]}{\sqrt{\mathrm{Var}[J]}}, \qquad p_J = 2\,\bigl(1 - \Phi(|z|)\bigr)
$$

The direction is UP when $z > 0$ and DOWN when $z < 0$. If the variance is zero
or $z = 0$, $p_J = 1$ and there is no direction.

## 4. Williams' test

`bmdx_pipe.ntp_stats.williams`. **Used when:** the endpoint is a body or organ weight and $p_J \le 0.01$. If the
direction is DOWN every value is multiplied by $-1$ first, so the test always
looks for an increase.

The pooled within-group variance, over all groups that entered, and its degrees
of freedom:

$$
s^2 = \frac{\sum_{i=0}^{k} \sum_{a=1}^{n_i} (x_{ia} - \bar{x}_i)^2}{\nu}, \qquad \nu = N - (k+1)
$$

The test steps down from the highest dose. At step $i$ only groups $0, \dots, i$
are used. The estimate of group $i$'s mean under an ordered response is the
largest weighted average of the means from some group $u$ up to $i$:

$$
M_i = \max_{1 \le u \le i} \; \frac{\sum_{v=u}^{i} n_v\,\bar{x}_v}{\sum_{v=u}^{i} n_v}
$$

and the statistic is

$$
t_i = \frac{M_i - \bar{x}_0}{\sqrt{s^2\left(\dfrac{1}{n_i} + \dfrac{1}{n_0}\right)}}
$$

Its p-value is one-sided in the trend direction and then doubled, which is the
scale NTP reports on:

$$
p_i = \min\bigl(1,\; 2 \cdot P(T_i \ge t_i)\bigr)
$$

where $T_i$ is the same statistic under no effect, for this exact design
$(n_0, \dots, n_i)$ and $\nu$.

**How $P(T_i \ge t_i)$ is obtained** (`_null_p`, `_williams_null`):

- With one treatment group in the step ($i = 1$), $T_1$ is Student's $t$ with
  $\nu$ degrees of freedom, and the probability is exact.
- Otherwise the published tables are not used, because they assume equal group
  sizes. The distribution is simulated for the exact group sizes: 200,000
  draws, each of group means $\bar{x}_v \sim \mathcal{N}(0, 1/n_v)$ and of
  $s^2 \sim \chi^2_\nu / \nu$, with $T$ computed as above. Then

$$
P(T_i \ge t_i) \approx \frac{\#\{\text{draws with } T \ge t_i\} + 1}{200{,}000 + 1}
$$

  The random seed is derived from the design itself, so the same study gives
  the same p-value on every run and on every machine.

**Stepping down.** Starting at $i = k$: if $p_i \le 0.05$ the dose is
significant and the test moves to $i - 1$. At the first $p_i > 0.05$ it stops;
that dose and every lower dose get $p = 1$.

## 5. Shirley's test

`bmdx_pipe.ntp_stats.shirley`. **Used when:** the endpoint is clinical pathology or an internal concentration and $p_J \le 0.01$.
Shirley's test with Williams' 1986 modification: the ranks are recomputed at
every step. As with Williams, a DOWN trend is handled by negating the values.

At step $i$, the values of groups $0, \dots, i$ together ($N_i = \sum_{v \le i} n_v$
animals) are ranked, ties sharing the average of their ranks. $\bar{R}_v$ is the
mean rank of group $v$. The variance of a rank, corrected for ties:

$$
V_i = \frac{N_i(N_i+1)}{12} - \frac{\sum_g (t_g^3 - t_g)}{12\,(N_i - 1)}
$$

The ordered estimate and the statistic are Williams' with mean ranks in place of
means:

$$
M_i = \max_{1 \le u \le i} \; \frac{\sum_{v=u}^{i} n_v\,\bar{R}_v}{\sum_{v=u}^{i} n_v},
\qquad
t_i = \frac{M_i - \bar{R}_0}{\sqrt{V_i\left(\dfrac{1}{n_i} + \dfrac{1}{n_0}\right)}}
$$

$t_i$ is referred to Williams' distribution with infinite degrees of freedom
(the variance is known, so $s = 1$ in the simulation; with one treatment group
the reference is the standard normal). The p-value is doubled and the test
steps down exactly as Williams' does.

## 6. Dunnett's test

`bmdx_pipe.ntp_stats.dunnett`. **Used when:** the endpoint is a body or organ weight and $p_J > 0.01$. Each
treatment group against the control, two-sided, with the pooled variance $s^2$
of section 4:

$$
t_i = \frac{\bar{x}_i - \bar{x}_0}{\sqrt{s^2\left(\dfrac{1}{n_i} + \dfrac{1}{n_0}\right)}}
$$

The p-value of group $i$ is the probability, under no effect, that the largest
$|t|$ among the $k$ comparisons is at least $|t_i|$. That distribution is the
$k$-variate Student $t$ with the correlations the shared control induces. It is
computed by SciPy (`scipy.stats.dunnett`), with a fixed seed for its numerical
integration. If every value in the endpoint is identical, every $p = 1$.

## 7. Dunn's test

`bmdx_pipe.ntp_stats.dunn`. **Used when:** the endpoint is clinical pathology or an internal concentration and $p_J > 0.01$.
All groups are ranked together once. With $\bar{R}_i$ the mean rank of group $i$
and

$$
V = \frac{N(N+1)}{12} - \frac{\sum_g (t_g^3 - t_g)}{12\,(N - 1)}
$$

the statistic and its p-value, two-sided and multiplied by the number of
treatment groups $k$ (Bonferroni):

$$
z_i = \frac{\bar{R}_i - \bar{R}_0}{\sqrt{V\left(\dfrac{1}{n_i} + \dfrac{1}{n_0}\right)}},
\qquad
p_i = \min\Bigl(1,\; k \cdot 2\,\bigl(1 - \Phi(|z_i|)\bigr)\Bigr)
$$

## 8. LOEL and NOEL

`bmdx_pipe.apical_report` (where the summary rows are built). From the pairwise
p-values of an endpoint:

- **LOEL**: the lowest dose with $p_i \le 0.05$.
- **NOEL**: the highest tested dose below the LOEL.
- Neither is determined ("ND") when no dose is significant. The NOEL is not
  determined when the LOEL is the lowest dose tested.
- The direction (up or down) is Jonckheere's, shown only when the trend is
  significant.

## 9. What the tables print

**Mean and standard error** (`tables.table_builder_common.mean_se`), for a
group of $n$ values:

$$
\bar{x} = \frac{1}{n}\sum_{a=1}^{n} x_a, \qquad
\mathrm{SE} = \frac{1}{\sqrt{n}}\sqrt{\frac{\sum_{a=1}^{n}(x_a - \bar{x})^2}{n-1}}
$$

With a single value the standard error is given as zero.

**Relative organ weight** (`tables.organ_weight_table`), computed per animal
from that animal's own organ weight $w$ and terminal body weight $b$, then
summarized and tested like any other endpoint:

$$
r = \frac{w}{b} \times 1000
$$

so an organ weighed in grams against a body weight in grams reads in mg/g.

**Rounding** (`tables.table_builder_common._round_half_up`). A printed value is
rounded half up at its last printed place (1.175 prints as 1.18), as the
published tables do, and a value that rounds to zero prints without a sign.

## 10. Which benchmark doses are printed

`bmdx_pipe.bmd_acceptance`. The BMD and BMDL are BMDExpress's. Whether one is
printed is decided here. The thresholds are read from the method profile; the
values below are those of the 2025 method (`profiles/ntp-5day-2025.yaml`).

**Which endpoints have a benchmark dose reported at all.** Under the 2025 method
(`trend_and_pairwise`), an endpoint whose Jonckheere trend is significant ($p_J \le 0.05$) *and*
which has at least one dose with a significant pairwise test
(`bmdx_pipe.apical_report`, the row's `responsive`).

**The benchmark response when the analysis records none.** One standard
deviation of the control group. A benchmark response recorded in the `.bm2` is
used in preference.

**Goodness of fit** (`r_squared`), with $m_j$ the mean response of dose group
$j$, $\hat{m}_j$ the fitted curve's value at that dose, and $\bar{m}$ the mean
of the group means:

$$
R^2 = 1 - \frac{\sum_j (m_j - \hat{m}_j)^2}{\sum_j (m_j - \bar{m})^2}
$$

**The rules** (`classify`), applied in this order; the first that fails decides:

| Rule | Printed as |
|---|---|
| there is no BMD | NVM (no viable model) |
| $R^2 < 0.6$ | NVM |
| $\mathrm{BMD}/\mathrm{BMDL} > 10$ | NVM |
| $\mathrm{BMD} >$ the highest dose tested | NVM |
| $\mathrm{BMD} < \tfrac{1}{3} \times$ the lowest nonzero dose | NR, printed as "<(lowest dose)/3" |
| otherwise | the value |

A rule whose input is missing (no BMDL, no $R^2$) is not applied.

## 11. The screen for a reviewer

`pipeline.bmd_review.screen`. A printed BMD is flagged for a reviewer when it is
more than ten times below the endpoint's NOEL, or below its LOEL when there is
no NOEL:

$$
\mathrm{BMD} < \frac{D}{10}, \qquad D = \begin{cases} \mathrm{NOEL} & \text{if determined} \\ \mathrm{LOEL} & \text{otherwise} \end{cases}
$$

The flag carries how far below, as two whole numbers:
$\mathrm{NOEL}/\mathrm{BMD}$ and $\mathrm{LOEL}/\mathrm{BMD}$, each rounded. The
screen only proposes. Whether the estimate is unreliable is the reviewer's
recorded decision (ADR-0033).

## 12. Internal dose: the half-life

`tables.toxicokinetics`. From the group mean plasma concentrations at the two
sampled times, $C_1$ at $t_1$ hours and $C_2$ at $t_2$ hours after dosing,
assuming first-order elimination:

$$
k_e = \frac{\ln\left(C_1 / C_2\right)}{t_2 - t_1}, \qquad t_{1/2} = \frac{\ln 2}{k_e}
$$

A half-life above 24 hours is marked as a screening-level sign of accumulation.
Dose proportionality is read as the ratio of concentrations between two dose
groups against the ratio of their doses.

## 13. Internal concentrations in blood and tissue

`tables.blood_tissue_concentration_table`, with the rules of the method profile's
`internal_dose` block.

**Below the limit of detection.** A value below the limit enters as half the
limit:

$$
x = \frac{\mathrm{LOD}}{2}
$$

**Outliers: Dixon's test.** In a group of 3 to 7 values, sorted
$x_{(1)} \le \dots \le x_{(n)}$, the ratio of the gap at each end to the range:

$$
r_{\text{high}} = \frac{x_{(n)} - x_{(n-1)}}{x_{(n)} - x_{(1)}}, \qquad
r_{\text{low}} = \frac{x_{(2)} - x_{(1)}}{x_{(n)} - x_{(1)}}
$$

The value at the end with the larger ratio is left out when that ratio exceeds
the critical value of Dixon and Massey at $\alpha = 0.01$:

| $n$ | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|
| critical value | 0.988 | 0.889 | 0.780 | 0.698 | 0.637 |

At most one value per group is left out. Larger groups are not tested. This
reproduces every exclusion in the published tables of NIEHS-12 and NIEHS-13.

**A group below detection.** After the outlier test, a group in which no more
than 20 % of the values are above the limit is printed as "BD" and has no mean.

**The mean and standard error** are those of section 9, printed at 3 significant
figures. **The tests** are Jonckheere with Shirley or Dunn (sections 3, 5, 7),
over the groups that have a mean, and only when the control has one.

**Normalized concentration.** Each animal's concentration divided by its
group's nominal exposure $E$:

$$
c_{\text{norm}} = \frac{c}{E}
$$

with no statistics, and not applicable to the control.

## 14. The empirical false discovery rate

`genomics.efdr`. The study team runs BMDExpress on synthetic null data: 20
experiments per species and tissue, built from control animals only. For each
null experiment:

**Genes.** With $K$ the number of genes that pass every gene-level filter and $U$
the number of genes analyzed:

$$
\mathrm{eFDR}_{\text{gene}} = \frac{K}{U} \times 100\,\%
$$

BMDExpress's export does not state $U$. It is recovered exactly from any
category of one gene whose gene passed: that category's Fisher right-tail
probability is $p_F = K/U$, so

$$
U = \frac{K}{p_F}
$$

**Gene sets.** A GO biological process counts as active by the report's own
criteria, read from the method profile (2025 method: at least 3 genes with a
BMD, between 20 and 500 genes in the set, at least 5 % of the set's genes with
a BMD). The number of active processes per null experiment is reported.

**Per species and tissue** the report gives the mean, the minimum and the
maximum over the null experiments.

## 15. Enrichment, for the genomic interpretation

`knowledge_base.enrichment_stats`. Used to rank pathways and GO terms for the
written interpretation, not for any table value. Each term is tested with
Fisher's exact test on a 2 × 2 table (`scipy.stats.fisher_exact`), and the
p-values of the $m$ terms tested are adjusted by Benjamini and Hochberg. With
$p_{(1)} \le \dots \le p_{(m)}$ the ordered p-values:

$$
\tilde{p}_{(r)} = \min_{s \ge r} \; \min\left(1,\; \frac{m}{s}\,p_{(s)}\right)
$$

## The same formulas with a study's own values

The formulas of sections 3 to 7 are general. For any row of a study's results
tables the application also writes the calculation out with that experiment's
values: on the Combined data page, under "Follow a table back", each row has
**Show the calculation**. It lists the values of each dose group, then every
step of the trend test, the choice of the pairwise test and that test, each
step as its formula, the formula with the values, and the result. Beside it,
each cell of the row as printed is held against the mark and the mean computed
now.

How it is made, so that it cannot say something other than what ran:

- Each test in `bmdx_pipe.ntp_stats` takes an optional `trace` and fills it,
  as it computes, with its intermediate values. There is one implementation;
  the trace is written by it, not by a second copy
  (`packages/bmdx-pipe/tests/test_ntp_stats_trace.py` holds that asking for
  the trace changes no result).
- `bmdx_pipe.apical_report.collect_endpoints` is the one place that turns the
  dataset into the groups the tests take. Process and the written-out
  calculation both read it.
- `tables.worked_statistic.work_row` finds the endpoint of a row and runs the
  test with a trace; `tables.worked_steps.written_steps` turns the trace into
  the steps. `ui_api.calculation` serves both.

The internal concentration table (section 13) is written out the same way,
with three steps before the tests: the samples as recorded and the values
below the limit, Dixon's test with both ratios and the critical value, and the
groups below detection. Its groups come from the samples, not from the
dataset's endpoints, so it has an account of its own that the table builder
and the written-out calculation both read:
`tables.blood_tissue_concentration_table.concentration_endpoints`, with
`prepare_group` for one dose group. A normalized row carries no statistic; the
concentration table laid out by hours prints means only.

Not written out: the benchmark doses, which are BMDExpress's.

## How these are kept from changing unnoticed

- **Pinned settings.** The significance levels, the test per platform, the
  minimum group size, the acceptance thresholds, the internal concentration
  rules and the gene set criteria are values in the study's method profile,
  pinned to the study by a hash of the profile's content. A changed profile is
  a different method, and the publish gate says so. Two thresholds are
  constants in the code instead: the reviewer screen's factor of 10
  (`ANOMALY_RATIO_THRESHOLD`) and the 24-hour half-life mark
  (`BIOACCUM_HALF_LIFE_H`).
- **Tests against published reports.** `tooling/ntp_stats_conformance.py`
  recomputes the marks of the published tables and counts the cells that agree.
  The benchmark dose rules reproduce every published NVM of NIEHS-13. The
  half-life reproduces NIEHS-10's published values.
- **A kept copy of Process's whole output**
  (`tests/integration/test_process_integrated_golden.py`) is compared byte for
  byte on every test run, so a change to any of these calculations fails a test
  rather than passing silently.
- **A check a person can run on any study.** On the Combined data page, "Check
  the statistics against the tables" computes the statistic of every row of
  every results table again, with the software as it is, and holds each cell
  against the table as printed: the mark exactly, the mean to the printed
  precision (`tables.worked_statistic.check_tables`). After an update of the
  software it says whether the tables of a finished study would still come out
  the same, and lists each cell that would not.
- **Reproducible simulation.** The seeds are derived from the design, so there
  is no run-to-run variation to hide a change behind.
