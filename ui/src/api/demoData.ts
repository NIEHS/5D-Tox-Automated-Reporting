import { API_V2, getJson, streamRun } from './client'
import type { RunEvent } from './types'

/**
 * The demo path's "Combined data" (M3) and "Process" (P1) pages:
 * docs/ui-redesign/modules/demo/spec.md §4 S1 and S2. The backend is
 * web_routes/v2_data_routes.py (ui_api.dataset, ui_api.process_run). The two
 * reads at the end are routes that existed before the new interface; they
 * answer outside /api/v2, so a failure of theirs is not an envelope.
 */

const enc = encodeURIComponent

export const demoDataPaths = {
  dataset: (id: string) => `${API_V2}/studies/${enc(id)}/dataset`,
  integrate: (id: string) => `${API_V2}/studies/${enc(id)}/integrate`,
  tables: (id: string) => `${API_V2}/studies/${enc(id)}/tables`,
  tableSources: (id: string, key: string) => `${API_V2}/studies/${enc(id)}/tables/${enc(key)}/sources`,
  rowCalculation: (id: string, key: string, sex: string, row: string, index?: number) =>
    `${API_V2}/studies/${enc(id)}/tables/${enc(key)}/calculation?sex=${enc(sex)}&row=${enc(row)}${index === undefined ? '' : `&index=${index}`}`,
  statisticsCheck: (id: string) => `${API_V2}/studies/${enc(id)}/statistics-check`,
  comparisons: (id: string) => `${API_V2}/studies/${enc(id)}/comparisons`,
  process: (id: string) => `${API_V2}/studies/${enc(id)}/process`,
  studyParameters: (id: string) => `/api/workflow/${enc(id)}/study-parameters`,
  knowledgeBase: (id: string) => `/api/session/${enc(id)}/knowledge-base`,
}

// ---------------------------------------------------------------------------
// GET …/dataset
// ---------------------------------------------------------------------------

/** The workbook a converted table was made from, and which record says so. */
export interface ConvertedFrom {
  filename: string
  recorded_in: 'sidecar' | 'file_check' | (string & {})
}

/** One file of the study, as the file check recorded it. */
export interface DatasetFile {
  filename: string
  file_type: string | null
  assay: string | null
  data_type: string | null
  sexes: string[]
  /** 0: the file holds no per-animal values; null: not known */
  animals: number | null
  /** what a text file is, in words, when the backend can tell */
  recognized_say?: string | null
  dose_groups: number[]
  dose_unit: string | null
  converted_from: ConvertedFrom | null
}

/** The file the dataset says an assay's data was taken from. */
export interface TakenFrom {
  filename: string
  kind: 'xlsx' | 'txt_csv' | 'bm2' | (string & {}) | null
}

/** One assay's chain, as the file check recorded it. */
export interface AssayChain {
  key: string
  assay: string | null
  data_type: string | null
  workbook: string | null
  tables: { filename: string; converted_from: ConvertedFrom | null }[]
  bm2: string | null
  /** the study team's project of benchmark dose analyses that covers this assay */
  team_bm2?: string | null
  /** only once the files are combined; null: the dataset names no file */
  taken_from?: TakenFrom | null
}

export interface DatasetExperiment {
  name: string | null
  assay: string | null
  data_type: string | null
  sex: string | null
  organ: string | null
  endpoints: number
  animals: number
  taken_from: TakenFrom | null
  /** the study's own benchmark dose analysis of this experiment is in the dataset */
  own_benchmark_doses: boolean
}

export interface Accounting {
  study_number: string | null
  total_animals: number | null
  core_count: number | null
  biosampling_count: number | null
  dose_groups: number[]
  /** {dose: {sex: animals}} */
  dose_design: Record<string, Record<string, number>>
  /** {assay: ids seen per kind of file} */
  assay_coverage: Record<string, { xlsx?: number; txt_csv?: number; bm2?: number }>
  problems: unknown[]
}

/** One value the study's package says was left out of the analysis. */
export interface LeftOutValue {
  animal_id: string
  assay: string | null
  sex: string | null
  dose: number | null
  endpoint: string | null
  day: string | null
  /** the value as the workbook records it */
  value: string | null
  reason: string | null
  /** the reason in words; null for a reason the backend does not know */
  reason_say: string | null
  note: string | null
  /** the file of the package that names the value */
  stated_in: string | null
}

/** One benchmark dose of the study team's analysis, on the study's own endpoint. */
export interface TeamBenchmarkDose {
  assay: string | null
  sex: string | null
  /** the endpoint as the study's data names it */
  endpoint: string
  /** the endpoint as the team's project names it */
  team_endpoint: string
  analysis: string | null
  bmd: number | null
  bmdl: number | null
  bmdu: number | null
  /** values the project filled in for an animal the study's data has no value for */
  imputed: number
  imputed_doses: string[]
  /** values that differ from the study's data */
  differing: number
  /** false: there was nothing to hold the project's values against */
  compared?: boolean
  not_compared_say?: string | null
  /** its class under the study's acceptance rules; null when it cannot be told */
  prints?: 'viable' | 'NVM' | 'failure' | 'NR' | null | (string & {})
  prints_say?: string | null
}

/** One project of the study team's benchmark dose analyses, as it was combined. */
export interface TeamAnalyses {
  file: string
  study_number: string | null
  basis: string | null
  analyses: number
  results: TeamBenchmarkDose[]
  imputed: number
  differing: number
  unmatched: { endpoint: string; analysis: string | null; why: string }[]
  say: string
}

export interface Dataset {
  id: string
  files_checked: boolean
  files: DatasetFile[]
  assays: AssayChain[]
  /** the values left out of the analysis, as the converted tables mark them */
  left_out: LeftOutValue[]
  integrated: boolean
  integrated_at: string | null
  experiments: DatasetExperiment[] | null
  own_bmd_analysis: { analyses: number; experiments: string[] } | null
  /** the study team's benchmark dose analyses combined with the study's data */
  team_analyses?: TeamAnalyses[]
  accounting: Accounting | null
}

export function getDataset(id: string, signal?: AbortSignal): Promise<Dataset> {
  return getJson<Dataset>(demoDataPaths.dataset(id), signal)
}

/** What the integrate run's `result` carries. */
export interface IntegrateSummary {
  experiments?: number | null
  own_bmd_analyses?: number | null
  data_approval_withdrawn?: boolean
  accounting_problems?: number
}

/** Combine the files, then account for the animals: the §4.4 event stream. */
export function runIntegrate(id: string): AsyncGenerator<RunEvent> {
  return streamRun(demoDataPaths.integrate(id))
}

// ---------------------------------------------------------------------------
// GET …/tables, …/tables/{key}/sources
// ---------------------------------------------------------------------------

export interface ResultTable {
  key: string
  title: string | null
  assay: string | null
  caption: string | null
  sexes: string[]
  rows: number
  has_benchmark_doses: boolean
}

export interface ResultTables {
  id: string
  tables: ResultTable[]
}

export function getTables(id: string, signal?: AbortSignal): Promise<ResultTables> {
  return getJson<ResultTables>(demoDataPaths.tables(id), signal)
}

/** A benchmark response: standard deviations from the mean, or a relative deviation. */
export interface Bmr {
  type: 'SD' | 'RD' | (string & {})
  factor: number | null
}

/** The study's own BMDExpress analysis, as its notes record it (null: no such note). */
export interface RecordedAnalysis {
  software: string | null
  selection: string | null
  models: string[]
  constant_variance: boolean | null
}

/** Where a table's benchmark doses come from (the record of ADR-0036). */
export interface BenchmarkDoseSource {
  source: 'recorded' | 'inferred' | 'engine' | (string & {})
  bmr: Bmr | null
  constant_variance?: boolean | null
  models?: string[] | null
  analysis?: RecordedAnalysis
}

export interface SourceFile extends TakenFrom {
  file_type: string | null
  converted_from: ConvertedFrom | null
}

export interface SourceRow {
  label: string | null
  heading: boolean
  count_row: boolean
  /**
   * The endpoints of the experiment(s) the row is built from, and how where it
   * is computed ("the organ's weight divided by the terminal body weight");
   * null for a heading, a count row, a row of a counted table, and a row the
   * builders' naming gives no endpoint for.
   */
  built_from: { endpoints: string[]; how: string | null } | null
  /** whether the row is followed to an endpoint; null where the question does not arise */
  endpoint_in_dataset: boolean | null
  /** as printed; null when the table prints no benchmark dose */
  bmd: string | null
  bmdl: string | null
  /** set when the benchmark dose is the study team's and its analysis ran on filled-in values */
  values_filled_in?: number | null
  filled_in_doses?: number[] | null
}

/** The study team's analysis of one assay and sex, as it is in the dataset. */
export interface TeamAnalysisOfTable {
  file: string
  study_number: string | null
  benchmark_doses: number
  /** values the analysis ran on that were filled in for missing ones */
  values_filled_in: number
  values_differing: number
}

/** The first link of the chain that is not recorded; null when the chain is whole. */
export type ChainStop = 'dataset' | 'experiment' | 'file' | 'workbook'

export interface TableSexSources {
  sex: string
  experiments: { name: string | null; organ: string | null; endpoints: number; animals: number; endpoint_names: string[] | null }[]
  files: SourceFile[]
  /**
   * The dataset holds no experiment for this table and records the files it
   * is counted from instead (Clinical Observations): `files` are those.
   */
  counted_from_files: boolean
  stops: ChainStop | (string & {}) | null
  benchmark_dose: BenchmarkDoseSource | null
  team_analysis?: TeamAnalysisOfTable | null
  rows: SourceRow[]
}

export interface TableSources {
  id: string
  key: string
  title: string | null
  assay: string | null
  caption: string | null
  has_benchmark_doses: boolean
  /** false: the last analysis left no record of the benchmark dose method */
  benchmark_dose_recorded: boolean
  sexes: TableSexSources[]
}

export function getTableSources(id: string, key: string, signal?: AbortSignal): Promise<TableSources> {
  return getJson<TableSources>(demoDataPaths.tableSources(id, key), signal)
}

// ---------------------------------------------------------------------------
// GET …/tables/{key}/calculation, …/statistics-check
// ---------------------------------------------------------------------------

/** One line of a written-out step: what is computed, its formula, the formula with the experiment's values, the result. */
export interface CalculationLine {
  label: string
  formula: string | null
  values: string | null
  result: string | null
}

export interface CalculationStep {
  heading: string
  words: string
  lines: CalculationLine[]
}

/** One cell of the row: what the table prints beside what is computed now. */
export interface CalculationCell {
  dose: number
  printed: string
  printed_mark: string
  computed_mark: string
  computed_mean: number | null
  /** what the cell prints when the group has no mean: BD, or the mark of a group not sampled */
  computed_text?: string | null
  p: number | null
  test: string | null
  /** what differs between the printed cell and the computation: 'mark', 'mean' */
  differs: string[]
}

export interface RowCalculation {
  id: string
  key: string
  title: string | null
  label: string
  sex: string
  assay: string | null
  /** false: no rule follows the row to an endpoint; `why_words` says why */
  followed: boolean
  why?: string
  why_words?: string
  experiment?: string
  endpoint?: string
  /** false: the endpoint has no control group or no treatment group large enough */
  tested?: boolean
  trend_p?: number | null
  direction?: string | null
  test?: string | null
  cells?: CalculationCell[]
  agrees?: boolean
  steps?: CalculationStep[]
}

export function getRowCalculation(id: string, key: string, sex: string, row: string, index: number | undefined, signal?: AbortSignal): Promise<RowCalculation> {
  return getJson<RowCalculation>(demoDataPaths.rowCalculation(id, key, sex, row, index), signal)
}

export interface DifferingCell {
  key: string
  title: string | null
  sex: string
  label: string
  dose: number
  printed: string
  printed_mark: string
  computed_mark: string
  computed_mean: number | null
  differs: string[]
}

export interface StatisticsCheck {
  id: string
  tables: number
  say: string
  rows_checked: number
  cells_checked: number
  agrees: boolean
  differing: DifferingCell[]
  not_followed: { key: string; title: string | null; sex: string; label: string; why: string; why_words: string }[]
}

export function getStatisticsCheck(id: string, signal?: AbortSignal): Promise<StatisticsCheck> {
  return getJson<StatisticsCheck>(demoDataPaths.statisticsCheck(id), signal)
}

// ---------------------------------------------------------------------------
// POST …/process
// ---------------------------------------------------------------------------

export interface UnitSaid {
  unit: string
  say: string
}

/** What the Process run's `result` carries. Every field is what the run recorded. */
export interface ProcessSummary {
  test_article?: string
  units?: { recorded: boolean; computed?: UnitSaid[]; reused?: UnitSaid[] }
  analysis?: { apical_sections: number; genomics_sections: number; methods: boolean }
  result_sections?: { written: string[]; unchanged: string[] }
  approvals_affected?: { needs_review: { key: string; why: string }[]; held: string[] }
  summary?: { written: boolean; paragraphs: number; held: { why: string; version?: number | null } | null }
  /** null: the run wrote no reference list */
  citations_removed?: number | null
}

/** Run the analysis, then write its results sections and its Summary: the §4.4 event stream. */
export function runAnalysis(id: string): AsyncGenerator<RunEvent> {
  return streamRun(demoDataPaths.process(id))
}

// ---------------------------------------------------------------------------
// The pre-flight's reads (routes older than the new interface)
// ---------------------------------------------------------------------------

/** GET /api/workflow/{id}/study-parameters (pipeline.study_parameters). */
export interface StudyParameters {
  complete: boolean
  values: Record<string, string | number | null>
  /** where each value comes from: recorded (the data), stated (a person), inferred */
  sources: Record<string, string>
  missing: string[]
  conflicting: Record<string, unknown>
  not_applicable: string[]
  problems: string[]
}

export function getStudyParameters(id: string, signal?: AbortSignal): Promise<StudyParameters> {
  return getJson<StudyParameters>(demoDataPaths.studyParameters(id), signal)
}

/** GET /api/session/{id}/knowledge-base (knowledge_base.registry). */
export interface KnowledgeBaseUse {
  name: string | null
  /** who chose it: the study, its report definition, or the default */
  source: string | null
  usable: boolean
  problem: string | null
  capabilities?: string[]
  processed_with?: { name: string | null; sha256?: string | null } | null
}

/**
 * A table the analysis computed, held against the laboratory's own summary
 * of it among the study's files. Every sentence is the backend's.
 */
export interface Comparison {
  what: string
  title: string
  /** not_made: the summary is among the files and no analysis has run since it came */
  state: 'agrees' | 'differs' | 'not_made'
  say: string
  /** the file it was held against */
  against: string | null
  cells: number
  same: number
  /** each cell that differs, in a sentence */
  differences: string[]
  /** each cell that prints the same numbers with other figures */
  printed_otherwise: string[]
  blocks_publishing: boolean
}

export interface Comparisons {
  id: string
  comparisons: Comparison[]
}

export function getComparisons(id: string, signal?: AbortSignal): Promise<Comparisons> {
  return getJson<Comparisons>(demoDataPaths.comparisons(id), signal)
}

export function getKnowledgeBase(id: string, signal?: AbortSignal): Promise<KnowledgeBaseUse> {
  return getJson<KnowledgeBaseUse>(demoDataPaths.knowledgeBase(id), signal)
}
