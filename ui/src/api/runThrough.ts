import { API_V2, getJson, streamRun } from './client'
import type { ModuleId, RunEvent } from './types'

/**
 * The steps of a study taken one after another, in one act (the study's
 * page). The backend is ui_api.run_through: it takes each next step by the
 * same guarded steps the pages use and stops at the first refusal. Which
 * steps a run would take, and what is known now to stop it, are the
 * backend's (GET /api/v2/studies/{id}/run-through).
 */

const enc = encodeURIComponent

export const runThroughPaths = {
  plan: (id: string) => `${API_V2}/studies/${enc(id)}/run-through`,
}

export interface RunThroughStep {
  /** a study's steps, then its report's; on a report over several studies, `study:<id>` for each study */
  step: 'check' | 'confirm' | 'combine' | 'process' | 'background' | 'citations' | 'coherence' | 'word' | (string & {})
  title: string
  /** after: later than a step that waits, or decided when the run reaches it */
  /** not_run: a person's word the run does not give, and nothing waits for */
  state: 'done' | 'will_run' | 'waits' | 'after' | 'not_run'
  say: string
  /** the page where what the step waits for is cleared */
  fix: ModuleId | null
  /** on a report over several studies: the study this step is the steps of */
  study?: string
}

export interface RunThroughPlan {
  id: string
  kind: string
  steps: RunThroughStep[]
  /** on a study of a report: where the report's own steps are run */
  member_say: string | null
  act: { allowed: boolean; say: string | null }
  after_say: string
}

export function getRunThroughPlan(id: string, signal?: AbortSignal): Promise<RunThroughPlan> {
  return getJson<RunThroughPlan>(runThroughPaths.plan(id), signal)
}

export function runThrough(id: string): AsyncGenerator<RunEvent> {
  return streamRun(runThroughPaths.plan(id))
}
