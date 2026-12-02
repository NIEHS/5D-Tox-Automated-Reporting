import { API_V2, getJson } from './client'

/**
 * The "What a change affects" page (P2). The backend is
 * web_routes/v2_impact_routes.py (ui_api.impact).
 *
 * For the study as it stands now: each kind of change a person can make, and
 * what it would redo or undo. Every statement is the backend's, read from the
 * derivation the act itself uses; the page has no act and computes nothing.
 */

const enc = encodeURIComponent

export const impactPaths = {
  impact: (id: string) => `${API_V2}/studies/${enc(id)}/impact`,
}

export type ChangeId = 'bring_in' | 'remove_file' | 'start_over' | 'fact' | 'method' | 'definition' | 'process' | 'delete'

/** A section as the page names it (the title the Review page shows). */
export interface ImpactSection {
  /** null where the backend's dry run names the section by its title alone */
  key: string | null
  title: string
  approved: boolean
}

/** One part of a report over several studies that may be deleted. */
export interface ImpactPart {
  id: string
  role: 'umbrella' | 'sub_study'
  key: string | null
  label: string
  deletes: string[]
  approvals: string[]
  kept_say: string
  cost_say: string | null
  allowed: boolean
  why_not: string | null
}

export interface ImpactChange {
  id: ChangeId
  title: string
  /** what the change is, in one line */
  what: string
  /** the module where the change is made */
  where: string
  /** whether the change can be made now, and if not, why (the act's own refusal) */
  can: { allowed: boolean; say: string | null; fix?: string | null }
  /** whether it would redo or undo anything on the study as it stands */
  affects: boolean
  say: string
  cleared: { what: string; say: string }[]
  run_again: { say: string; fix: string }[]
  /** approved sections whose approval is to be given again */
  approvals: ImpactSection[]
  /** written sections that would be marked out of date */
  out_of_date: ImpactSection[]
  kept: string[]
  undo: { possible: 'yes' | 'no' | 'partly'; say: string }
  /** what the application cannot say in advance */
  cannot_say: string[]
  /** Process again: approved results sections whose approval goes if the run changes them */
  approvals_at_risk?: ImpactSection[]
  /** starting over: the sections that go (each archived first) */
  sections_removed?: ImpactSection[]
  /** deleting a report: the parts a person may choose */
  parts?: ImpactPart[]
}

export interface ImpactView {
  id: string
  kind: string
  phase: string | null
  processed: boolean
  /** false for a published book's content: nothing can be changed */
  applies: { allowed: boolean; say: string | null }
  say: string
  /** what the study holds now that a change could touch */
  standing: { id: string; there: boolean; fix: string; say: string }[]
  changes: ImpactChange[]
  /** a report over several studies: its studies */
  studies: { id: string; key: string; exists: boolean }[]
  /** a study of a report: the report */
  report: string | null
  /** what the specified page would also say, and this one does not yet */
  not_built: string[]
}

export function getImpact(id: string, signal?: AbortSignal): Promise<ImpactView> {
  return getJson<ImpactView>(impactPaths.impact(id), signal)
}
