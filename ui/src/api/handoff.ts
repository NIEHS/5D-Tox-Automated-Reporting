import { API_V2, getJson, sendForm, sendJson } from './client'
import type { Readiness } from './types'

/**
 * The "Word and Overleaf" page (D4, first version). The backend is
 * web_routes/v2_handoff_routes.py (ui_api.handoff).
 *
 * The report is handed out as a file (a Word document, or LaTeX source for
 * Overleaf), each hand-out is recorded, and a returned report body is compared
 * with the one handed out. What may be done, why not, and every sentence
 * about the report are the backend's.
 */

const enc = encodeURIComponent

export const handoffPaths = {
  view: (id: string) => `${API_V2}/studies/${enc(id)}/handoff`,
  handouts: (id: string) => `${API_V2}/studies/${enc(id)}/handoff/handouts`,
  returned: (id: string) => `${API_V2}/studies/${enc(id)}/handoff/returned`,
}

export type HandoutKind = 'word' | 'latex'

/** One recorded hand-out. */
export interface Handout {
  /** its number in the record, from 1 */
  n: number
  kind: HandoutKind
  title: string
  at: string | null
  /** the report was a draft when it was handed out */
  draft: boolean
  blocks: number
  bytes: number | null
  /** the first characters of the fingerprint of the report it was made from */
  report_mark: string
  file_mark: string
  /** the report is the same now as when it was handed out */
  current: boolean
  say: string
  /** where the file is downloaded; null once the report has changed */
  file: { href: string; name: string } | null
  /** a returned version can be compared with this hand-out */
  compares: boolean
}

export interface Verdict {
  allowed: boolean
  say: string | null
  counterpart?: string
}

export interface OverleafNeed {
  id: string
  met: boolean
  say: string
}

export interface HandoffView {
  id: string
  role: 'study' | 'report' | 'member' | 'companion'
  say: string | null
  /** why this session hands nothing out, when it does not */
  whose_say: string | null
  /** for a study of a report: the report */
  report: string | null
  members: { key: string; id: string }[]
  hands_out: boolean
  /** the studies whose analysis has not been run, when that is why there is no report */
  waits_on: string[]
  draft: { is_draft: boolean; blocks: number; say: string } | null
  publish: Readiness | null
  kinds: { kind: HandoutKind; title: string; describes: string }[]
  takes: string
  acts: { hand_out: Verdict }
  /** newest first */
  handouts: Handout[]
  returned: {
    latex: { allowed: boolean; say: string | null; against: number | null; accepts: string[] }
    word: { allowed: boolean; say: string }
  }
  overleaf: {
    available: boolean
    say: string
    needs: OverleafNeed[]
    by_file: string[]
    earlier_edits: { count: number; say: string } | null
  } | null
  not_built: string[]
}

export type LineOp = 'changed' | 'removed' | 'added'
export interface LinePart {
  op: 'same' | 'removed' | 'added'
  text: string
}

/** One part of the report whose text differs in the returned version. */
export interface ChangedPart {
  id: string
  title: string
  /** the headings the part is under, outermost first */
  within: string[]
  counts: { changed: number; removed: number; added: number }
  say: string
  lines: { op: LineOp; parts: LinePart[] }[]
  /** how many more differing lines were left out */
  more_lines: number
}

export interface Comparison {
  id: string
  name: string
  against: { n: number; at: string | null; report_mark: string }
  identical: boolean
  parts_compared: number
  changes: ChangedPart[]
  /** what could not be compared part by part */
  structure: { kind: string; id: string | null; say: string }[]
  say: string
  kept_say: string
  source_say: string
}

export function getHandoff(id: string, signal?: AbortSignal): Promise<HandoffView> {
  return getJson<HandoffView>(handoffPaths.view(id), signal)
}

export function handOut(id: string, kind: HandoutKind) {
  return sendJson<{ id: string; handout: Handout; say: string; view: HandoffView }>('POST', handoffPaths.handouts(id), { kind })
}

/** Compare a returned report body with the one handed out. Changes nothing. */
export function compareReturned(id: string, file: File, handout?: number | null): Promise<Comparison> {
  const form = new FormData()
  form.append('file', file, file.name)
  if (handout != null) form.append('handout', String(handout))
  return sendForm<Comparison>(handoffPaths.returned(id), form)
}
