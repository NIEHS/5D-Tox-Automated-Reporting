import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { RunThroughPlan } from '../runThrough'
import type { RunEvent } from '../types'
import { envelope, ndjsonResponse } from './respond'

/**
 * The steps of a study taken one after another. Every study answers a plan
 * with nothing to run (it is processed) until a test says otherwise
 * (setRunThroughPlan); a run then ends as the test says (setRunThroughEnd)
 * and leaves every step done.
 */

const AFTER =
  'After the run a person reads what it made: the data review, the results sections, the benchmark doses the screen flags, the written sections, the citations. Nothing the run makes is approved by it.'

const REPORT_DONE: RunThroughPlan['steps'] = [
  { step: 'background', title: 'Write the Background', state: 'done', say: 'The Background is written.', fix: null },
  { step: 'citations', title: 'Check the citations', state: 'done', say: 'The citations were checked on the report as it stands.', fix: null },
  { step: 'coherence', title: 'Check the sections against each other', state: 'done', say: 'The sections were checked against each other on the report as it stands.', fix: null },
  { step: 'word', title: 'Make the Word file', state: 'done', say: 'The Word file of the report as it stands is kept, on the Preview and downloads page.', fix: 'D3' },
]

const REPORT_TO_RUN: RunThroughPlan['steps'] = [
  { step: 'background', title: 'Write the Background', state: 'will_run', say: 'A language model writes the Background, as a draft.', fix: null },
  { step: 'citations', title: 'Check the citations', state: 'will_run', say: 'Every citation is held against the recorded sources.', fix: null },
  { step: 'coherence', title: 'Check the sections against each other', state: 'will_run', say: 'A language model reads the report as printed.', fix: null },
  { step: 'word', title: 'Make the Word file', state: 'will_run', say: 'The report is rendered as a Word file and kept, marked as a draft.', fix: 'D3' },
]

const DONE: RunThroughPlan['steps'] = [
  { step: 'check', title: 'Check the files', state: 'done', say: 'The files were checked.', fix: null },
  { step: 'confirm', title: 'Confirm what each file is', state: 'done', say: 'Every file is confirmed.', fix: null },
  { step: 'combine', title: 'Combine the files and account for every animal', state: 'done', say: 'The files are combined into one dataset.', fix: null },
  { step: 'process', title: 'Process', state: 'done', say: 'The study is processed under the method and the facts as they stand.', fix: null },
  ...REPORT_DONE,
]

export const RUN_THROUGH_READY: RunThroughPlan['steps'] = [
  { step: 'check', title: 'Check the files', state: 'will_run', say: 'Each file is read, and the files are held against each other and against the workbook of study facts.', fix: null },
  { step: 'confirm', title: 'Confirm what each file is', state: 'not_run', say: "The run does not confirm what each file was read as: that is a person's word, given on the Study files page. Combining does not wait for it.", fix: 'M2' },
  { step: 'combine', title: 'Combine the files and account for every animal', state: 'will_run', say: 'The files are combined into one dataset, and every animal is accounted for.', fix: null },
  { step: 'process', title: 'Process', state: 'will_run', say: 'The statistics, the benchmark doses and the genomic results are computed.', fix: null },
  ...REPORT_TO_RUN,
]

export const RUN_THROUGH_NO_METHOD: RunThroughPlan['steps'] = [
  ...RUN_THROUGH_READY.slice(0, 3),
  { step: 'process', title: 'Process', state: 'waits', say: 'No person has chosen the analysis method. It is never chosen by the application: it is chosen on the Method and layout page.', fix: 'M5' },
  ...REPORT_TO_RUN.map((s) => ({ ...s, state: 'after' as const })),
]

/** A report over two studies: one is run, the other waits; the report's own steps come after. */
export const RUN_THROUGH_REPORT: RunThroughPlan['steps'] = [
  { step: 'study:R_rat', title: 'The rat study', state: 'will_run', say: 'Its steps are run: check the files, process.', fix: null, study: 'R_rat' },
  { step: 'study:R_mouse', title: 'The mouse study', state: 'waits', say: 'The check found problems to fix in the files.', fix: 'M2', study: 'R_mouse' },
  ...REPORT_TO_RUN.map((s) => ({ ...s, state: 'after' as const })),
]

export const RUN_THROUGH_STOPPED = {
  error: {
    code: 'method_not_chosen',
    status: 409,
    message: 'no person chose the method',
    say: 'No person has chosen the analysis method of this study.',
    fix: 'M5',
    details: {},
  },
}

let steps: RunThroughPlan['steps'] | null = null
let end: typeof RUN_THROUGH_STOPPED | null = null

export function resetRunThroughDb() {
  steps = null
  end = null
}

/** The plan every study answers until the next reset. */
export function setRunThroughPlan(next: RunThroughPlan['steps']) {
  steps = structuredClone(next)
}

/** The refusal the next run stops at; none: it runs to its end. */
export function setRunThroughEnd(refusal: typeof RUN_THROUGH_STOPPED | null) {
  end = refusal
}

function planOf(id: string): RunThroughPlan {
  const now = steps ?? DONE
  const toRun = now.some((s) => s.state === 'will_run')
  const waits = now.find((s) => s.state === 'waits')
  return {
    id,
    kind: 'study',
    member_say: null,
    steps: structuredClone(now),
    act: toRun ? { allowed: true, say: null } : { allowed: false, say: waits?.say ?? 'Every step is done: there is nothing to run.' },
    after_say: AFTER,
  }
}

export function createRunThroughHandlers() {
  return [
    http.get(`${API_V2}/studies/:id/run-through`, ({ params }) => HttpResponse.json(planOf(String(params.id)))),

    http.post(`${API_V2}/studies/:id/run-through`, ({ params }) => {
      const plan = planOf(String(params.id))
      if (!plan.act.allowed) {
        return envelope({
          error: { code: 'run_through_nothing_to_run', status: 409, message: 'nothing to run', say: `No step can be run now. ${plan.act.say}`, fix: null, details: {} },
        })
      }
      const events: RunEvent[] = [
        { event: 'step', unit: 'check', status: 'computing', say: "Checking the study's files" },
        { event: 'step', unit: 'check', status: 'done', say: "Checking the study's files", ms: 900 },
      ]
      if (end) {
        events.push({ event: 'error', ...end } as RunEvent)
      } else {
        events.push({ event: 'step', unit: 'process', status: 'done', say: 'The analysis', ms: 2000 })
        events.push({ event: 'result', ok: true, summary: { ran: ['check', 'combine', 'process', 'citations', 'coherence', 'word'], word: { filename: 'DRAFT-report.docx', bytes: 1000 }, after_say: AFTER } })
        steps = null
      }
      return ndjsonResponse(events)
    }),
  ]
}
