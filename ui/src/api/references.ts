import { API_V2, getJson, sendJson } from './client'

/**
 * Validating the report's references (D7; ADR-0043). The backend is
 * web_routes/v2_writing_routes.py (ui_api.reference_validation).
 *
 * The work is the citation check's: every reference the report lists and
 * every sentence that cites it. A person gives a verdict on each; whether a
 * verdict still holds, the counts and every sentence about them are the
 * backend's.
 */

const enc = encodeURIComponent

export const referencePaths = {
  validation: (id: string) => `${API_V2}/studies/${enc(id)}/references/validation`,
  verdicts: (id: string) => `${API_V2}/studies/${enc(id)}/references/verdicts`,
  verdict: (id: string, slug: string, sentence?: string, question?: Question) =>
    `${API_V2}/studies/${enc(id)}/references/verdicts/${enc(slug)}${sentence ? `?sentence=${enc(sentence)}` : question ? `?question=${enc(question)}` : ''}`,
  reading: (id: string, slug: string) => `${API_V2}/studies/${enc(id)}/references/${enc(slug)}/reading`,
}

export type Verdict = 'validated' | 'rejected'
/** the third question, asked only of a source that does not name the test article */
export type Question = 'chemical'
/** where a reference or a sentence stands; `out_of_date`: a verdict was given on an earlier entry */
export type VerdictState = Verdict | 'not_given' | 'out_of_date'

export interface Given {
  state: VerdictState
  verdict?: Verdict
  note?: string | null
  at?: string | null
  by?: string | null
}

/** A model's reading of a citing sentence against its source: a suggestion, never a verdict. */
export interface ModelReading {
  about: 'yes' | 'no' | 'cannot_tell'
  why: string | null
  model: string | null
  at: string | null
}

export interface CitingSentence extends Given {
  id: string
  text: string
  reading?: ModelReading | null
}

/** Whether a source names the test article, and what was searched to say so. */
export interface NamesTestArticle {
  named: boolean
  by: { what: string; term: string }[]
  searched: string[]
  text_on_record: boolean
  say: string
}

export interface ReferenceToValidate {
  n: number | null
  slug: string
  /** paper, background_source, boilerplate, person_source, as_given */
  kind: string
  entry: string | null
  title: string | null
  url: string | null
  doi: string | null
  knowledge_base: string | null
  genes: string[]
  /** what a knowledge base extracted from a paper; null: not a paper, or not readable */
  statements: string[] | null
  identity: Given
  sentences: CitingSentence[]
  /** null: not asked of a source of this origin */
  names_test_article?: NamesTestArticle | null
  /** the verdict on its use for this chemical; null unless the source does not name the test article */
  chemical?: Given | null
  /** whether a model can be asked to read the sentences against the source; null: not offered */
  reading?: { allowed: boolean; say: string | null } | null
  settled: boolean
  rejected: boolean
}

export interface ValidationCounts {
  references: number
  references_settled: number
  /** the references that do not name the test article */
  not_naming?: number
  verdicts: number
  validated: number
  rejected: number
  to_give: number
}

export interface ValidationView {
  id: string
  kind: string
  /** waits: no citation check holds; of_report: the references are the report's; not_asked: a published book */
  state: 'waits' | 'of_report' | 'not_asked' | 'nothing' | 'to_give' | 'rejected' | 'complete'
  check_state?: string
  say: string
  check_failed_say?: string | null
  what_say: string
  identity_say: string
  support_say: string
  holds_say: string
  chemical_say?: string
  report?: { id: string }
  references: ReferenceToValidate[]
  counts: ValidationCounts | null
  act: { allowed: boolean; say: string | null }
}

export function getValidation(id: string, signal?: AbortSignal): Promise<ValidationView> {
  return getJson<ValidationView>(referencePaths.validation(id), signal)
}

export interface VerdictToGive {
  slug: string
  verdict: Verdict
  /** the sentence's id; absent: the verdict is on the reference */
  sentence?: string
  /** 'chemical': the verdict is on the source's use for this chemical */
  question?: Question
  note?: string
}

export function giveVerdict(id: string, body: VerdictToGive) {
  return sendJson<{ ok: boolean; say: string }>('PUT', referencePaths.verdicts(id), body)
}

export function takeBackVerdict(id: string, slug: string, sentence?: string, question?: Question) {
  return sendJson<{ ok: boolean; say: string }>('DELETE', referencePaths.verdict(id, slug, sentence, question))
}

/** Ask a model to read the sentences that cite a reference against the source's text. */
export function askReading(id: string, slug: string) {
  return sendJson<{ ok: boolean; say: string; asked: number; answered: number; model: string }>('POST', referencePaths.reading(id, slug))
}
