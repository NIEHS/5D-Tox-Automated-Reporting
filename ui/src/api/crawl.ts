import { API_V2, getJson, sendJson } from './client'

/**
 * The Crawl queries pages: the named crawl queries and the knowledge bases
 * made from them (ADR-0034). The backend is web_routes/v2_crawl_routes.py
 * (ui_api.crawl).
 *
 * A query is text a person edits; a crawl runs the saved text into a named
 * knowledge base, in the background. Where a knowledge base stands, what a
 * run of a text does, whether an act is allowed and why not: every sentence
 * is the backend's.
 */

const enc = encodeURIComponent

export const crawlPaths = {
  list: () => `${API_V2}/crawl-queries`,
  query: (name: string) => `${API_V2}/crawl-queries/${enc(name)}`,
  check: (name: string) => `${API_V2}/crawl-queries/${enc(name)}/check`,
  archived: (name: string, entry: string) => `${API_V2}/crawl-queries/${enc(name)}/archived/${enc(entry)}`,
  proposal: (name: string) => `${API_V2}/crawl-queries/${enc(name)}/proposal`,
  crawls: (name: string) => `${API_V2}/crawl-queries/${enc(name)}/crawls`,
  defaultPreview: (kb: string) => `${API_V2}/knowledge-bases/${enc(kb)}/default`,
  makeDefault: () => `${API_V2}/knowledge-bases/default`,
}

export interface Act {
  allowed: boolean
  say: string | null
}

/** One stage of a crawl, as a text would run it. */
export interface PlannedStage {
  stage: string
  label: string
  runs: boolean
  say: string
}

/** One stage of a crawl, as a knowledge base's record has it. */
export interface RecordedStage {
  stage: string
  label: string
  status: 'ran' | 'skipped' | 'could_not_run' | 'failed' | 'not_run' | (string & {})
  status_say: string
  detail: string
  counts: string[]
}

export type KnowledgeBaseState = 'finished' | 'running' | 'stopped' | 'interrupted'

export interface KnowledgeBase {
  name: string
  state: KnowledgeBaseState
  say: string
  default: boolean
  /** the query it was made from; whether the query's saved text is still the one it ran (null: the query is gone) */
  query: { name: string | null; saved_text_is_its: boolean | null }
  started: string | null
  finished: string | null
  stages: RecordedStage[]
  /** what its database can answer, and what a report's interpretation needs that it lacks */
  holds: string[]
  lacking: string[]
  tables: Record<string, number>
  note: string
  acts: { resume: Act; make_default: Act }
}

export interface QueryEntry {
  name: string
  description: string
  usable: boolean
  problem: string | null
  knowledge_bases: string[]
}

export interface CrawlPageView {
  queries: QueryEntry[]
  knowledge_bases: KnowledgeBase[]
  default: string | null
  default_say: string
  running: boolean
  name_rule: string
  sent_say: string
  not_built: string
}

/** Whether a text can be saved, in plain words, and what a run of it does. */
export interface TextCheck {
  valid: boolean
  problem: string | null
  plan: PlannedStage[]
}

export interface ArchivedEntry {
  entry: string
  replaced_at: string
}

export interface QueryView {
  name: string
  text: string
  hash: string
  check: TextCheck
  archived: ArchivedEntry[]
  knowledge_bases: KnowledgeBase[]
  names_taken: string[]
  running: boolean
  format: string
  name_rule: string
  sent_say: string
  acts: { run: Act }
}

export interface ArchivedText {
  name: string
  entry: string
  text: string
  /** how the saved text differs from this one */
  diff: string
}

/** One turn with the query agent: what was asked, what it answered. */
export interface Turn {
  request: string
  explanation: string
}

export interface Proposal extends Turn {
  text: string
  diff: string
  changed: boolean
  check: TextCheck
}

export interface DefaultPreview {
  name: string
  default_now: string | null
  studies: string[]
  say: string
}

/** The one rule for a name that becomes a file or a folder (knowledge_base.crawl_queries). */
export const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/

export function getCrawlPage(signal?: AbortSignal): Promise<CrawlPageView> {
  return getJson<CrawlPageView>(crawlPaths.list(), signal)
}

export function getQuery(name: string, signal?: AbortSignal): Promise<QueryView> {
  return getJson<QueryView>(crawlPaths.query(name), signal)
}

export function checkQueryText(name: string, text: string) {
  return sendJson<TextCheck & { name: string; hash: string }>('POST', crawlPaths.check(name), { text })
}

export function saveQueryText(name: string, text: string, how: { readHash: string } | { new: true }) {
  const body = 'new' in how ? { text, new: true } : { text, read_hash: how.readHash }
  return sendJson<{ name: string; changed: boolean; say: string; view: QueryView }>('PUT', crawlPaths.query(name), body)
}

export function getArchivedText(name: string, entry: string, signal?: AbortSignal): Promise<ArchivedText> {
  return getJson<ArchivedText>(crawlPaths.archived(name, entry), signal)
}

export function proposeEdit(name: string, text: string, request: string, earlier: Turn[]) {
  return sendJson<Proposal>('POST', crawlPaths.proposal(name), { request, text, earlier })
}

export function startCrawl(query: string, kb: string, opts: { resume?: boolean; readHash?: string } = {}) {
  return sendJson<{ started: boolean; query: string; name: string; resumed: boolean; say: string; view: QueryView }>(
    'POST',
    crawlPaths.crawls(query),
    { name: kb, resume: Boolean(opts.resume), read_hash: opts.readHash ?? null },
  )
}

export function getDefaultPreview(kb: string, signal?: AbortSignal): Promise<DefaultPreview> {
  return getJson<DefaultPreview>(crawlPaths.defaultPreview(kb), signal)
}

export function makeDefault(kb: string) {
  return sendJson<{ default: string; changed: boolean; say: string; view: CrawlPageView }>('PUT', crawlPaths.makeDefault(), { name: kb })
}
