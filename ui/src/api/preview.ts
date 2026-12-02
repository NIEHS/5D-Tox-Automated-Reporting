import { API_V2, getJson } from './client'
import { ApiError, SAY_UNREACHABLE, errorFromResponse } from './errors'
import type { ModuleId, Readiness, SessionKind } from './types'

/**
 * The "Preview and downloads" page (D3). The backend is
 * web_routes/v2_preview_routes.py (ui_api.preview).
 *
 * The read lists each form the report is delivered in, says whether a
 * rendered copy is kept and still matches the report, and labels all of them
 * a draft or final. It renders nothing: a file is rendered when it is
 * fetched, which takes a minute or more for a report over several studies.
 */

const enc = encodeURIComponent

export const previewPaths = {
  deliverables: (id: string) => `${API_V2}/studies/${enc(id)}/deliverables`,
  file: (id: string, key: string) => `${API_V2}/studies/${enc(id)}/deliverables/${enc(key)}/file`,
}

export type KeptState = 'current' | 'out_of_date' | 'none'

export interface KeptCopy {
  /** current: served at once; out_of_date and none: rendered when asked for */
  state: KeptState
  /** the backend's words, with how long the last render took when it was timed */
  say: string
  rendered_at: string | null
  size: number | null
  took_seconds: number | null
}

export interface Deliverable {
  key: string
  title: string
  what: string
  /** a page is opened at `url`; a file is downloaded from it */
  opens: 'page' | 'file'
  url: string
  /** where a browser shows it instead of downloading it; null when it cannot */
  view_url: string | null
  /** whether the page shows it in itself (the PDF) */
  embed: boolean
  /** the downloaded file's name, which carries the label; null for a page */
  filename: string | null
  kept: KeptCopy
}

export interface DeliverablesLabel {
  status: 'draft' | 'final' | 'published'
  /** the word shown on every deliverable: "DRAFT", "FINAL", "PUBLISHED BOOK" */
  word: string
  say: string
  /** what stops publishing, the report's and each of its studies'; null for a published book */
  readiness: Readiness | null
}

export interface DeliverablesView {
  id: string
  kind: SessionKind
  /** report: listed; published: a published book's, read-only; member: on its report; none: nothing to render yet */
  role: 'report' | 'published' | 'member' | 'none'
  /** the session whose report the deliverables are of */
  report: string | null
  /** for a study of a report: the report */
  parent: string | null
  say: string | null
  /** the sessions that belong with this one: the published book's content, or the generated report */
  related: { id: string; say: string }[]
  /** what has to happen before there is a report to render */
  waits: { id: string; key: string | null; say: string; fix: ModuleId | null }[]
  label: DeliverablesLabel | null
  deliverables: Deliverable[]
  not_built: string
}

export function getDeliverables(id: string, signal?: AbortSignal): Promise<DeliverablesView> {
  return getJson<DeliverablesView>(previewPaths.deliverables(id), signal)
}

/**
 * One deliverable's file, fetched whole: the request is answered when the
 * render is done. Rejects with an ApiError (the backend's refusal) and with
 * nothing else.
 */
export async function fetchDeliverable(url: string, signal?: AbortSignal): Promise<Blob> {
  let res: Response
  try {
    res = await fetch(url, { method: 'GET', signal })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError({
      code: 'unreachable',
      status: 0,
      message: err instanceof Error ? err.message : String(err),
      say: SAY_UNREACHABLE,
      fix: null,
      details: {},
    })
  }
  if (!res.ok) throw await errorFromResponse(res)
  return res.blob()
}
