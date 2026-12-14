import { API_V2, getJson, sendJson } from './client'

/**
 * The "Report setup" page (D5, first version): who wrote the report and how
 * it is published. The backend is web_routes/v2_setup_routes.py
 * (ui_api.setup).
 *
 * These are details of the report, not of the data, so a person types them.
 * Which of them a session states, what is wrong with a save, and the lines
 * the report prints are the backend's.
 */

const enc = encodeURIComponent

export const setupPaths = {
  details: (id: string) => `${API_V2}/studies/${enc(id)}/report-details`,
}

export type PersonKey = 'name' | 'role' | 'affiliation' | 'contribution'
export type Person = Record<PersonKey, string>
export type Roster = 'authors' | 'contributors'
export type PublicationKey = 'report_number' | 'doi' | 'report_date'
export type Part = Roster | 'publication'

/** What a session states; a part that is not the session's is absent. */
export interface ReportDetails {
  authors?: Person[]
  contributors?: Person[]
  publication?: Partial<Record<PublicationKey, string>>
}

export interface FieldHelp<K extends string = string> {
  key: K
  label: string
  help: string
}

export interface ReportDetailsView {
  id: string
  /** whose details these are: a study alone, a report over studies, a study of one, published content */
  role: 'study' | 'report' | 'member' | 'companion'
  whose_say: string | null
  /** for a study of a report: the report */
  report: string | null
  /** for a report: its studies */
  members: { key: string; id: string }[]
  parts: Part[]
  details: ReportDetails
  /** the lines the report prints from what is on record */
  printed: {
    authors: string[]
    contributors: string[]
    publication: { key: PublicationKey; label: string; value: string | null }[]
  }
  /** what the report shows as empty because it is not stated */
  missing: { part: Part; say: string }[]
  stated: boolean
  earlier_versions: number
  /** the people stated on the other reports of this server, to pick from instead of typing them again */
  people_elsewhere?: (Person & { roster: Roster; from: string })[]
  person_fields: FieldHelp<PersonKey>[]
  publication_fields: FieldHelp<PublicationKey>[]
  acts: { save: { allowed: boolean; say: string | null; counterpart?: string } }
  not_built: string
  say: string
}

/** One thing wrong with a save, and where (the refusal's `details.items`). */
export interface DetailsProblem {
  part: Part
  row: number | null
  field: string
  say: string
}

export function getReportDetails(id: string, signal?: AbortSignal): Promise<ReportDetailsView> {
  return getJson<ReportDetailsView>(setupPaths.details(id), signal)
}

export function saveReportDetails(id: string, details: ReportDetails) {
  return sendJson<{ id: string; changed: boolean; say: string; view: ReportDetailsView }>('PUT', setupPaths.details(id), details)
}
