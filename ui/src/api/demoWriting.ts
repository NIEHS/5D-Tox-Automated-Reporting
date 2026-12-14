import { API_V2, getJson, sendJson, streamRun } from './client'
import type { RunEvent, WithNoop } from './types'

/**
 * The Written sections page and its Citations tab (the demo path, spec §4 S3
 * and S4): web_routes/v2_writing_routes.py. The types are the backend's
 * answers (ui_api.writing, ui_api.writing_references), kept in step by the
 * fixtures in mocks/fixtures/demo-writing/, which are real answers.
 */

const enc = encodeURIComponent

export const writingPaths = {
  writing: (id: string) => `${API_V2}/studies/${enc(id)}/writing`,
  part: (id: string, part: string) => `${API_V2}/studies/${enc(id)}/writing/${enc(part)}`,
  references: (id: string) => `${API_V2}/studies/${enc(id)}/references`,
  tableAsPrinted: (id: string, key: string) => `${API_V2}/studies/${enc(id)}/writing/results/tables/${enc(key)}`,
  checkCitations: (id: string) => `${API_V2}/studies/${enc(id)}/citations/check`,
  writeBackground: (id: string) => `${API_V2}/studies/${enc(id)}/writing/background`,
  runSummary: (id: string) => `${API_V2}/studies/${enc(id)}/writing/summary`,
  takeSummaryRun: (id: string, runId: string) =>
    `${API_V2}/studies/${enc(id)}/writing/summary/runs/${enc(runId)}/use`,
  addSource: (id: string) => `${API_V2}/studies/${enc(id)}/sources`,
  placeCitation: (id: string) => `${API_V2}/studies/${enc(id)}/citations/placed`,
  placedCitation: (id: string, placementId: string) =>
    `${API_V2}/studies/${enc(id)}/citations/placed/${enc(placementId)}`,
}

/** Who wrote a part: the program from the data, a language model, both, or the record does not say. */
export type WrittenBy = 'data' | 'model' | 'mixed' | 'unrecorded'

/**
 * How a served text relates to what the session recorded: sent to the model
 * as it stands; recorded with the result; built again from recorded inputs by
 * today's program; or not recorded (then there is no text).
 */
export type RecordKind = 'as_sent' | 'recorded' | 'rebuilt' | 'not_recorded'

export interface PartRecorded {
  prompt: RecordKind | (string & {})
  inputs: RecordKind | (string & {})
  say: string
}

export interface Subsection {
  key: string
  heading: string
  written_by: WrittenBy | (string & {})
}

export interface PartSummary {
  key: string
  /** the session that holds the part (a report for its Background, a study for the rest) */
  study: string
  title: string
  written_by: WrittenBy | (string & {})
  written_by_say: string
  model: string | null
  /** whether there is a text */
  exists: boolean
  approved: boolean
  /** null when no language model is involved */
  recorded: PartRecorded | null
  subsections?: Subsection[]
  /** the Summary: how many runs are recorded */
  run_count?: number
}

export interface ActVerdict {
  allowed: boolean
  say: string | null
  /** on the finished side of a demo pair: the live copy's session */
  counterpart?: string
}

export interface ApiPageLink {
  group: string
  title: string
  href: string
}

export interface StudyParts {
  key: string
  id: string
  exists: boolean
  parts: PartSummary[]
}

export interface WritingOverview {
  id: string
  kind: string
  /** what the citation check does and does not establish: shown as it stands */
  check_says: string
  api_page: ApiPageLink[]
  acts: { background: ActVerdict; summary: ActVerdict }
  parts: PartSummary[]
  /** a report over several studies: each study's parts */
  studies?: StudyParts[]
  /** a study of a report: where the Background is */
  report?: { id: string | null; part: { key: string; title: string } }
}

export interface TextBlock {
  key?: string
  heading: string | null
  written_by?: WrittenBy | (string & {})
  caption?: string | null
  paragraphs: string[]
  /** a group of paragraphs the report prints over several tables: the tables under it, in the report's order */
  tables?: { key: string; heading: string; caption: string | null }[]
  /** the data those paragraphs also word, for which the report prints no table */
  also?: { key: string; heading: string; say: string }[]
}

export interface GivenItem {
  id: string
  title: string
  record: RecordKind | (string & {})
  say: string
  /** null when nothing was recorded */
  text: string | null
  chars: number
}

export interface CheckItem {
  token: string | null
  sentence: string | null
  what: string | null
}

export interface PartCitationCheck {
  sources_supplied: number | null
  sources_cited: number
  untraced: number
  /** whether an untraced citation is removed from the printed text */
  removed: boolean
  say: string
  items: CheckItem[]
}

export interface PaperOffered {
  token: string
  title: string | null
  year: number | null
  venue: string | null
  doi: string | null
  citation_count: number | null
  genes: string[]
  cited: boolean
}

export interface SummaryRun {
  run_id: string
  at: string | null
  template_version: number | null
  model: string | null
  prompt: string | null
  paragraphs: string[]
  unmatched_numbers: string[]
  /** whether this run's text is the Summary now in the report */
  in_use: boolean
}

export interface PartDetail extends PartSummary {
  text: TextBlock[]
  /** how to read the text shown */
  text_say?: string
  /** why there is no text, when there is none */
  say?: string | null
  given: GivenItem[]
  /** the Background: its reference list as printed */
  references?: string[]
  citation_check?: PartCitationCheck | null
  /** the Background: the recorded run whose text this is */
  run?: { run_id: string; at: string | null } | null
  /** an interpretation: the knowledge base recorded with it */
  knowledge_base?: { name: string | null; sha256: string | null } | null
  papers_offered?: PaperOffered[]
  /**
   * the sources recorded with this part, each with the sentences of the part
   * that cite it and, for a paper, the knowledge base's statements; absent
   * from a backend that predates it, null for a part with none
   */
  sources?: {
    title: string
    cited: number
    /** citations that name no recorded source */
    unknown?: number
    /** how many are cited here and what the others are, in words */
    say?: string
    entries: ReferenceEntry[]
    /** placing a citation at a sentence of this part */
    placing?: Placing
  } | null
  /** the Summary */
  template?: { version: number; in_use_version: number | null }
  unmatched_numbers?: string[] | null
  unmatched_say?: string
  runs?: SummaryRun[]
}

export interface CitedIn {
  part: string
  part_title: string
  study: string | null
  study_id: string
  sentences: string[]
}

export interface ReferenceEntry {
  /** the number as the report prints it; null for a recorded source the report does not list */
  n: number | null
  slug: string | null
  /** where the source came from */
  kind: 'background_source' | 'paper' | 'boilerplate' | 'person_source' | 'unknown' | 'as_given' | (string & {})
  listed: boolean
  /** why a recorded source is not listed; null for a listed one */
  why_not_listed: string | null
  study: string | null
  study_id: string
  /** the entry as the list prints it */
  entry: string | null
  /** a paper offered to a model: the name that part's text cites it by ("P2") */
  token?: string | null
  /** what "Add this source" starts from; null or absent when it is not offered */
  prefill?: SourceToAdd | null
  /** the study already holds it among the sources added by hand */
  added_by_hand?: boolean
  /** a source recorded as one line */
  text: string | null
  url: string | null
  title: string | null
  year: number | null
  venue: string | null
  doi: string | null
  /** the genes a paper was offered for */
  genes: string[]
  knowledge_base: string | null
  /** what the DOI system or the address answered at the check */
  checked: string | null
  /** how many times the printed report cites it */
  cited: number
  cited_in: CitedIn[]
  /** the knowledge base's statements from a paper; null when there is none to read from */
  statements: string[] | null
}

export interface CitationFinding {
  severity: 'error' | 'warning' | 'note' | (string & {})
  code: string
  say: string
  sentences: string[]
}

/** Where the check of the report's citations stands, and what it found. */
export interface PrintedCheck {
  state: 'not_checked' | 'out_of_date' | 'failed' | 'passed' | (string & {})
  say: string
  checked_at: string | null
  checked_by: string | null
  counts: {
    citations: number
    cited_sources: number
    listed: number
    recorded_sources: number
    errors: number
    warnings: number
    notes: number
  } | null
  tracked: boolean | null
  findings: CitationFinding[]
  not_judged: string[]
  /** whether "Check the citations" is offered here, and why not */
  act: ActVerdict
}

export interface CheckPart {
  where: 'background' | 'interpretations' | (string & {})
  study: string | null
  study_id: string
  untraced: number
  removed: boolean
  say: string
  items: CheckItem[]
  edited_text_warnings: number
}

export interface KnowledgeBaseUsed {
  study: string | null
  study_id: string
  name: string | null
  recorded_name: string | null
  /** whether the knowledge base read now is the one recorded with the results */
  same: boolean
  usable: boolean
}

export interface References {
  id: string
  kind: string
  check_says: string
  numbering_say: string
  report?: { id: string | null }
  /** the check of the report as presented; null for a study of a report (the report prints the list) */
  printed: PrintedCheck | null
  /** the reference list as the last check derived it from the printed report */
  entries: ReferenceEntry[]
  /** the recorded sources the report does not list */
  not_listed: ReferenceEntry[]
  /** what the writers cited, against the sources offered to them */
  check: { untraced: number; removed: number; say: string; parts: CheckPart[] }
  knowledge_bases: KnowledgeBaseUsed[]
  /**
   * the sources recorded with the written parts, whether or not the report was
   * checked: unnumbered, each with the sentences that cite it as the writer
   * wrote them; absent from a backend that predates it
   */
  recorded?: {
    say: string
    count: number
    /** `written` false: a section that was never written (it is not said to cite nothing). */
    groups: { key: string; title: string; cited: number; written?: boolean; entries: ReferenceEntry[] }[]
  }
}

export interface TakeRunResult {
  ok: boolean
  version: number | null
  outcome: string
}

/** The written parts of a report or a study. No side effect. */
export function getWriting(id: string, signal?: AbortSignal): Promise<WritingOverview> {
  return getJson<WritingOverview>(writingPaths.writing(id), signal)
}

/** One written part in full, from the session that holds it. No side effect. */
export function getWritingPart(studyId: string, part: string, signal?: AbortSignal): Promise<PartDetail> {
  return getJson<PartDetail>(writingPaths.part(studyId, part), signal)
}

/** One results table as the report prints it: a page of its own, in the Bookshelf's form. */
export interface TableAsPrinted {
  id: string
  key: string
  title: string
  tables: number
  html: string
}

/** A results table as printed, with the sentences printed with it. No side effect. */
export function getTableAsPrinted(studyId: string, key: string, signal?: AbortSignal): Promise<TableAsPrinted> {
  return getJson<TableAsPrinted>(writingPaths.tableAsPrinted(studyId, key), signal)
}

/** Check the report's citations as it is presented and record the result: a run's events (§4.4). */
export function checkCitations(id: string): AsyncGenerator<RunEvent> {
  return streamRun(writingPaths.checkCitations(id))
}

/** Where the citation check stands, the list it derived, the sources not listed. No side effect. */
export function getReferences(id: string, signal?: AbortSignal): Promise<References> {
  return getJson<References>(writingPaths.references(id), signal)
}

/** Write the Background and save it as a draft: a run's events (§4.4). */
export function writeBackground(id: string): AsyncGenerator<RunEvent> {
  return streamRun(writingPaths.writeBackground(id))
}

/** Have the model word the Summary, as a run: a run's events (§4.4). The report is not changed. */
export function runSummary(id: string): AsyncGenerator<RunEvent> {
  return streamRun(writingPaths.runSummary(id))
}

/** Make a recorded Summary run's text the report's Summary. */
export function takeSummaryRun(id: string, runId: string): Promise<WithNoop<TakeRunResult>> {
  return sendJson<TakeRunResult>('POST', writingPaths.takeSummaryRun(id, runId))
}

/** A source a person adds: its kind and the parts of its entry. */
export interface SourceToAdd {
  kind: string
  /** the entry as one line, for a source recorded that way */
  text?: string
  /** the name text already cites it by, for a citation that named no source */
  slug?: string
  authors?: string
  title?: string
  container?: string
  year?: string
  volume?: string
  issue?: string
  pages?: string
  doi?: string
  url?: string
}

export interface AddedSource {
  ok: boolean
  slug: string
  /** what text cites it by */
  token: string
  entry: string
  /** false: the study already had this source */
  added: boolean
  say: string
}

/** Record a source a person adds, so that text can cite it. */
export function addSource(id: string, source: SourceToAdd): Promise<WithNoop<AddedSource>> {
  return sendJson<AddedSource>('POST', writingPaths.addSource(id), source)
}

/** What the page needs to place a citation at a sentence of a part. */
export interface Placing {
  say: string
  allowed: boolean
  /** why not, in words; null when it can be done */
  why_not: string | null
  /** set for an approved section: the change carries the approval */
  approved_say?: string | null
  /** the sources that can be placed by hand */
  sources: { slug: string; label: string; kind: string }[]
  /** the part's sentences, as its text stands */
  sentences: string[]
  placed: PlacedCitation[]
}

export interface PlacedCitation {
  id: string
  slug: string
  sentence: string | null
  /** the source, in words */
  source: string
  by: string | null
  at: string | null
  /** false: the sentence is no longer in the text, so the citation is not printed */
  applied: boolean
}

export interface PlacedResult {
  ok: boolean
  id?: string
  added?: boolean
  say: string
}

/** Cite a source at a sentence of a written part. */
export function placeCitation(id: string, part: string, sentence: string, slug: string): Promise<WithNoop<PlacedResult>> {
  return sendJson<PlacedResult>('POST', writingPaths.placeCitation(id), { part, sentence, slug })
}

/** Take back a citation placed by hand. */
export function removePlacedCitation(id: string, placementId: string): Promise<WithNoop<PlacedResult>> {
  return sendJson<PlacedResult>('DELETE', writingPaths.placedCitation(id, placementId))
}
