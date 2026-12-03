import { API_V2, getJson, sendJson } from './client'
import type { DefinitionChoices } from './types'

/**
 * The "Method and report definition" page (M5). The backend is
 * web_routes/v2_pins_routes.py (ui_api.pins).
 *
 * The application proposes an analysis method and never applies it: a person
 * chooses. The report definition is given by the study; a person chooses only
 * whether the study follows it as it is revised.
 */

const enc = encodeURIComponent

export const pinsPaths = {
  pins: (id: string) => `${API_V2}/studies/${enc(id)}/pins`,
  method: (id: string) => `${API_V2}/studies/${enc(id)}/pins/method`,
  definition: (id: string) => `${API_V2}/studies/${enc(id)}/pins/definition`,
  sections: (id: string) => `${API_V2}/studies/${enc(id)}/pins/definition/sections`,
  workbook: (id: string) => `${API_V2}/studies/${enc(id)}/pins/definition/workbook`,
}

export interface Allowed {
  allowed: boolean
  say: string | null
}

/** One analysis method on offer. */
export interface MethodChoice {
  name: string
  describes: string
  reference: string | null
  newest: boolean
  current: boolean
  suggested: boolean
  /** in how many places it differs from the analysis settings the study's files record; null with no dataset */
  differences: number | null
  differences_say: string | null
}

export interface MethodPin {
  chosen: boolean
  name: string | null
  mode: 'fixed' | 'track' | null
  series: string
  pinned_at: string | null
  say: string
  suggestion: { name: string; why: string } | null
  choices: MethodChoice[]
  follow: { name: string; now: string; current: boolean; say: string }
  mismatches: string[]
  deviations: unknown[]
  error?: { say?: string; message?: string } | null
}

export interface DefinitionPin {
  name: string | null
  title: string | null
  source: string | null
  source_say: string | null
  mode: 'fixed' | 'track' | (string & {})
  chosen: boolean
  pinned_at: string | null
  drift: string | null
  say: string
  modes: { mode: string; label: string; say: string; current: boolean }[]
  error?: { say?: string; message?: string } | null
  /** which sections the report has, and whether they can be changed here; absent from a backend that predates it */
  sections?: DefinitionSections
}

export interface DefinitionSections extends DefinitionChoices {
  /** whether a person created a definition for this report */
  stated: boolean
  say: string
  act: Allowed & { fix_study?: string | null }
  /** the report definition workbook the statement came from, and the study whose files hold it */
  workbook?: { file: string; study?: string | null } | null
  /** the sections as a workbook to download; absent from a backend that predates it, null where not offered */
  download?: { study: string; say: string } | null
}

export interface PinsView {
  id: string
  phase: string | null
  kind: string | null
  method: MethodPin | null
  method_applies: Allowed
  definition: DefinitionPin
  acts: { choose_method: Allowed; pin_definition: Allowed }
  processed: boolean
  /** what choosing another method means for a study already processed */
  consequence: string | null
  complete: boolean
  say: string
  next: { say: string; fix: string | null }
}

export function getPins(id: string, signal?: AbortSignal): Promise<PinsView> {
  return getJson<PinsView>(pinsPaths.pins(id), signal)
}

export function chooseMethod(id: string, name: string) {
  return sendJson<{ id: string; name: string; mode: string; say: string }>('POST', pinsPaths.method(id), { name })
}

export function stateSections(id: string, sections: string[]) {
  return sendJson<{ id: string; changed: boolean; say: string }>('PUT', pinsPaths.sections(id), { sections })
}

export function pinDefinition(id: string, mode: string) {
  return sendJson<{ id: string; mode: string; say: string }>('POST', pinsPaths.definition(id), { mode })
}
