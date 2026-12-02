import { API_V2, getJson } from './client'

/**
 * The "Study facts" page (M4). The backend is web_routes/v2_facts_routes.py
 * (ui_api.facts).
 *
 * A fact no data file records is data all the same, so it arrives as a file:
 * this page hands the study facts workbook out and the Study files step takes
 * it back in. Nothing is typed here, and both endpoints only read.
 */

const enc = encodeURIComponent

export const factsPaths = {
  facts: (id: string) => `${API_V2}/studies/${enc(id)}/facts`,
  workbook: (id: string) => `${API_V2}/studies/${enc(id)}/facts/workbook`,
}

/** One thing a report asserts about the study, and where it comes from. */
export interface Fact {
  key: string
  label: string
  value: string | number | null
  value_say: string | null
  status:
    | 'recorded'
    | 'stated'
    | 'inferred'
    | 'missing'
    | 'conflicting'
    | 'not_applicable'
    | (string & {})
  source_say: string
  stated_by: string[]
}

/** A detail the Materials and Methods print that no data file records. */
export interface MethodsDetail {
  key: string
  label: string
  /** the Methods subsection that prints it */
  prints_in: string
  /** what to enter */
  what: string
  stated: boolean
  /** the stated sentences, as the Methods print them */
  value: string | null
}

export interface FactsView {
  id: string
  phase: string | null
  applies: { allowed: boolean; say: string | null }
  complete: boolean
  say: string
  facts: Fact[]
  /** the study facts workbook the study's statement came from */
  workbook: { name: string; states: { key: string; label: string; value: string | number }[] } | null
  /** the files changed since the check: a workbook among them is not taken yet */
  pending: boolean
  contradictions: { key: string; label: string; stated: string; recorded: string; say: string }[]
  combined: boolean
  /** stated in the same workbook; absent from a backend that predates them */
  details?: MethodsDetail[]
  details_say?: string | null
  bring_in?: { allowed: boolean; say: string | null }
  download?: { path: string; name: string; say: string }
  next: { say: string; fix: string }
}

export function getFacts(id: string, signal?: AbortSignal): Promise<FactsView> {
  return getJson<FactsView>(factsPaths.facts(id), signal)
}
