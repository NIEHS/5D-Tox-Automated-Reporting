import { API_V2, getJson, sendJson } from './client'
import type { StrainChoice } from './types'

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

/** One fact a person may fill in. */
export interface FormField {
  key: string
  label: string
  help: string
  kind: 'choice' | 'number' | 'text'
  allowed: (string | number)[] | null
  /** what is stated now */
  value: string | number | null
  /** what the study's own files record: then nothing is stated */
  recorded: string | number | null
  /**
   * the strain's list, as a report names its strains: one with a supplier
   * designation is listed in full, and choosing it states the strain and
   * that designation
   */
  choices?: StrainChoice[]
  /** the strain's supplier designation on record (the title's) */
  designation?: string | null
}

/** What the page's form holds, and whether it can be filled in here. */
export interface FactsForm {
  editable: boolean
  /** why not: a study facts workbook among the files is the statement */
  locked_say: string | null
  fields: FormField[]
  details: { key: string; label: string; prints_in: string; help: string; value: string | null }[]
  /** taking a workbook from a study team: not available yet */
  import: { allowed: boolean; say: string }
}

/** What a save sends: the whole statement. */
export interface FactsStatement {
  fields: Record<string, string | number | null>
  details: Record<string, string | null>
  /** the strain's supplier designation; left out, it stays as it is */
  designation?: string | null
}

export interface SavedFacts {
  id: string
  changed: boolean
  say: string
  view: FactsView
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
  /** absent from a backend that predates it; null for a report or published content */
  form?: FactsForm | null
  bring_in?: { allowed: boolean; say: string | null }
  download?: { path: string; name: string; say: string }
  next: { say: string; fix: string }
}

export function saveFacts(id: string, statement: FactsStatement): Promise<SavedFacts> {
  return sendJson<SavedFacts>('PUT', factsPaths.facts(id), statement)
}

export function getFacts(id: string, signal?: AbortSignal): Promise<FactsView> {
  return getJson<FactsView>(factsPaths.facts(id), signal)
}
