import { API_V2, getJson, sendJson } from './client'

/**
 * The check that a report's sections agree with each other (the Review page).
 * The backend is web_routes/v2_writing_routes.py (ui_api.coherence): a model
 * reads the report as printed and lists the statements that contradict each
 * other; a person answers each finding. Where the check stands and every
 * sentence about it are the backend's.
 */

const enc = encodeURIComponent

export const coherencePaths = {
  view: (id: string) => `${API_V2}/studies/${enc(id)}/coherence`,
  check: (id: string) => `${API_V2}/studies/${enc(id)}/coherence/check`,
  answer: (id: string, finding: string) => `${API_V2}/studies/${enc(id)}/coherence/findings/${enc(finding)}/answer`,
}

export interface Statement {
  /** the heading of the section the statement is in */
  section: string
  quote: string
}

export interface CoherenceFinding {
  id: string
  a: Statement
  b: Statement
  why: string
  /** a person's answer: the two stand as written, and why; null: none yet */
  answer: { note: string; at: string | null; by: string | null } | null
}

export interface CoherenceView {
  id: string
  kind: string
  /** of_report: checked on the report's page; not_asked: a published book */
  state: 'not_checked' | 'out_of_date' | 'agrees' | 'disagrees' | 'of_report' | 'not_asked'
  say: string
  what_say: string
  findings: CoherenceFinding[]
  checked_at?: string | null
  checked_by?: string | null
  model?: string | null
  sections_read?: number | null
  /** what the model gave that could not be found word for word in the report */
  dropped?: number | null
  report?: { id: string }
  act: { allowed: boolean; say: string | null }
}

export function getCoherence(id: string, signal?: AbortSignal): Promise<CoherenceView> {
  return getJson<CoherenceView>(coherencePaths.view(id), signal)
}

export function checkCoherence(id: string) {
  return sendJson<{ ok: boolean; say: string; findings: number; sections: number }>('POST', coherencePaths.check(id))
}

export function answerFinding(id: string, finding: string, note: string) {
  return sendJson<{ ok: boolean; say: string }>('PUT', coherencePaths.answer(id, finding), { note })
}

export function takeBackAnswer(id: string, finding: string) {
  return sendJson<{ ok: boolean; say: string }>('DELETE', coherencePaths.answer(id, finding))
}
