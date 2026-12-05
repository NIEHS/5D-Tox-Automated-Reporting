import { API_V2, getJson } from './client'

/**
 * Looking at a knowledge base: what it holds, its papers, one paper, and how
 * it differs from another. The backend is web_routes/v2_crawl_routes.py
 * (ui_api.kb_browse over knowledge_base.browse). Everything is read.
 *
 * A field of values read out of the papers carries the name its query gave
 * it; nothing here knows what a knowledge base is about.
 */

const enc = encodeURIComponent

export interface Tile {
  key: string
  label: string
  value: number
  say: string
}

export interface SourceRow {
  source: string
  papers: number
  seeds: number
  with_claims: number
  say: string
}

export interface RelevanceBin {
  from: number
  to: number
  papers: number
}

export interface FieldValues {
  field: string
  distinct: number
  papers: number
  top: { value: string; papers: number }[]
  say: string
}

export interface KbOverview {
  name: string
  say: string
  tiles: Tile[]
  notice: string[]
  query: { name: string | null }
  default: boolean
  finished: string | null
  /** the other finished knowledge bases, to compare with */
  others: string[]
  by_source: SourceRow[]
  by_year: { year: number; papers: number }[]
  year_unknown: number
  relevance: { bins: RelevanceBin[]; unknown: number; threshold: number | null; say: string }
  fields: FieldValues[]
  evidence: { evidence: string; label: string; values: number }[]
  holds: string[]
  /** the two fields the grid is drawn between; null when the knowledge base has fewer than two */
  grid: { rows_field: string; cols_field: string } | null
}

export type PaperSort = 'relevance' | 'year' | 'citations' | 'title' | 'claims'

/** What a page of papers is asked for; the page's address carries the same. */
export interface PaperFilters {
  search?: string
  source?: string
  year_from?: number
  year_to?: number
  field?: string
  value?: string
  /** a second value the paper must have beside the first: one cell of the grid */
  also_field?: string
  also_value?: string
  with_claims?: boolean
  seeds?: boolean
  not_in?: string
  sort?: PaperSort
  descending?: boolean
  offset?: number
  limit?: number
}

export interface PaperRow {
  paper_id: string
  title: string | null
  year: number | null
  venue: string | null
  doi: string | null
  citation_count: number | null
  relevance_score: number | null
  is_seed: boolean
  is_review: boolean
  source: string
  claims: number
}

export interface PaperPage {
  name: string
  total: number
  offset: number
  limit: number
  rows: PaperRow[]
  say: string
}

export interface PaperLink {
  paper_id: string
  title: string | null
  year: number | null
}

export interface PaperDetail extends Omit<PaperRow, 'claims'> {
  name: string
  abstract: string | null
  reference_count: number | null
  claims: string[]
  values: { field: string; values: string[] }[]
  cites: PaperLink[]
  cited_by: PaperLink[]
  doi_url: string | null
  claims_say: string
  links_say: string
}

export interface KbComparison {
  a: string
  b: string
  say: string
  default: string | null
  papers: { a: number; b: number; shared: number; only_a: number; only_b: number }
  by_source: { source: string; a: { papers: number; shared: number } | null; b: { papers: number; shared: number } | null }[]
  fields: {
    field: string
    a: number
    b: number
    shared: number
    only_a: { value: string; papers: number }[]
    only_b: { value: string; papers: number }[]
    say: string
  }[]
  evidence: { from: string | null; to: string | null; values: number; examples: string[]; say: string }[]
  tables: { table: string; a: number | null; b: number | null }[]
  query: { a: string | null; b: string | null; same_text: boolean; diff: string; say: string }
}

export const kbPaths = {
  overview: (kb: string) => `${API_V2}/knowledge-bases/${enc(kb)}/overview`,
  papers: (kb: string) => `${API_V2}/knowledge-bases/${enc(kb)}/papers`,
  paper: (kb: string, id: string) => `${API_V2}/knowledge-bases/${enc(kb)}/papers/${enc(id)}`,
  compare: (kb: string, other: string) => `${API_V2}/knowledge-bases/${enc(kb)}/compare/${enc(other)}`,
}

export function getKbOverview(kb: string, signal?: AbortSignal): Promise<KbOverview> {
  return getJson<KbOverview>(kbPaths.overview(kb), signal)
}

/** The filters as the request's query string; what is not set is left out. */
export function paperQuery(filters: PaperFilters | ClaimFilters): string {
  const q = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === '') continue
    q.set(key, String(value))
  }
  return q.toString()
}

export function getKbPapers(kb: string, filters: PaperFilters, signal?: AbortSignal): Promise<PaperPage> {
  const q = paperQuery(filters)
  return getJson<PaperPage>(`${kbPaths.papers(kb)}${q ? `?${q}` : ''}`, signal)
}

export function getKbPaper(kb: string, id: string, signal?: AbortSignal): Promise<PaperDetail> {
  return getJson<PaperDetail>(kbPaths.paper(kb, id), signal)
}

export function getKbComparison(kb: string, other: string, signal?: AbortSignal): Promise<KbComparison> {
  return getJson<KbComparison>(kbPaths.compare(kb, other), signal)
}

// ---------------------------------------------------------------------------
// The counts beside the filters, the claims, one value
// ---------------------------------------------------------------------------

export interface ValueCount {
  value: string
  papers: number
}

/** How many papers each choice of a filter would leave, under the other filters in force. */
export interface KbFacets {
  name: string
  total: number
  sources: { source: string; papers: number }[]
  fields: { field: string; values: ValueCount[] }[]
  claims: { with: number; without: number }
  seeds: number
  years: { from: number | null; to: number | null }
}

export interface ClaimFilters {
  search?: string
  source?: string
  field?: string
  value?: string
  offset?: number
  limit?: number
}

export interface ClaimRow {
  paper_id: string
  claim: string
  title: string | null
  year: number | null
  source: string
  relevance_score: number | null
}

export interface ClaimPage {
  name: string
  total: number
  papers: number
  offset: number
  limit: number
  rows: ClaimRow[]
  say: string
  search_say: string
}

export interface KbValue {
  name: string
  field: string
  value: string
  papers: number
  claims: number
  say: string
  by_source: { source: string; papers: number }[]
  by_year: { year: number; papers: number }[]
  together: { field: string; say: string; top: ValueCount[] }[]
  consensus: { evidence: string | null; label: string | null; count: number | null; by: string[]; say: string } | null
  go_terms: { go_id: string; go_term: string | null }[] | null
  go_say?: string
  pathways: { db: string; id: string; name: string | null; species: string | null }[] | null
  pathways_say?: string
}

export function getKbFacets(kb: string, filters: PaperFilters, signal?: AbortSignal): Promise<KbFacets> {
  const q = paperQuery(filters)
  return getJson<KbFacets>(`${API_V2}/knowledge-bases/${enc(kb)}/facets${q ? `?${q}` : ''}`, signal)
}

export function getKbClaims(kb: string, filters: ClaimFilters, signal?: AbortSignal): Promise<ClaimPage> {
  const q = paperQuery(filters)
  return getJson<ClaimPage>(`${API_V2}/knowledge-bases/${enc(kb)}/claims${q ? `?${q}` : ''}`, signal)
}

export function getKbValue(kb: string, field: string, value: string, signal?: AbortSignal): Promise<KbValue> {
  const q = new URLSearchParams({ field, value })
  return getJson<KbValue>(`${API_V2}/knowledge-bases/${enc(kb)}/value?${q.toString()}`, signal)
}

// ---------------------------------------------------------------------------
// Two fields side by side
// ---------------------------------------------------------------------------

export interface GridRow {
  value: string
  /** the papers the value was read out of, in all */
  papers: number
  evidence: string | null
  label: string | null
  /** one count per column, in the columns' order */
  cells: number[]
}

export interface KbGrid {
  name: string
  rows_field: string
  cols_field: string
  fields: string[]
  cols: ValueCount[]
  rows: GridRow[]
  rows_available: number
  sort: string | null
  evidence: string[]
  level_options: { evidence: string; label: string }[]
  max: number
  say: string
  cell_say: string
  spelling_say: string
}

export interface GridAsk {
  rows?: number
  sort?: string
  evidence?: string[]
}

export function getKbGrid(kb: string, ask: GridAsk, signal?: AbortSignal): Promise<KbGrid> {
  const q = new URLSearchParams()
  if (ask.rows) q.set('rows', String(ask.rows))
  if (ask.sort) q.set('sort', ask.sort)
  for (const e of ask.evidence ?? []) q.append('evidence', e)
  const tail = q.toString()
  return getJson<KbGrid>(`${API_V2}/knowledge-bases/${enc(kb)}/grid${tail ? `?${tail}` : ''}`, signal)
}

// ---------------------------------------------------------------------------
// The GO terms as a map
// ---------------------------------------------------------------------------

export interface GoPoint {
  go_id: string
  term: string | null
  /** null: outside every cluster */
  cluster: number | null
  x: number
  y: number
  /** the genes annotated to the term, and how many of them the papers name */
  genes: number
  named: number
}

export interface GoCluster {
  cluster: number
  terms: number
  x: number
  y: number
  top: string[]
  label: string
  say: string
}

export interface KbGoMap {
  name: string
  terms: GoPoint[]
  clusters: GoCluster[]
  unclustered: number
  extent: { x: [number, number]; y: [number, number] }
  max_named: number
  say: string
  read_say: string
  shade_say: string
}

export interface KbGoTerm {
  name: string
  go_id: string
  term: string | null
  cluster: number | null
  genes_annotated: number
  genes_named: number
  genes: { gene: string; papers: number; evidence: string | null; label: string | null }[]
  nearby: { go_id: string; term: string | null; named: number }[]
  say: string
  cluster_say: string
}

export function getKbGoMap(kb: string, signal?: AbortSignal): Promise<KbGoMap> {
  return getJson<KbGoMap>(`${API_V2}/knowledge-bases/${enc(kb)}/go-map`, signal)
}

export function getKbGoTerm(kb: string, goId: string, signal?: AbortSignal): Promise<KbGoTerm> {
  return getJson<KbGoTerm>(`${API_V2}/knowledge-bases/${enc(kb)}/go-terms/${enc(goId)}`, signal)
}
