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
export function paperQuery(filters: PaperFilters): string {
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
