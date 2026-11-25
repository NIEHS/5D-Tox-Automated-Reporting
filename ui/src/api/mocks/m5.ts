import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { PinsView } from '../pins'
import type { ErrorEnvelope } from '../types'
import PINS_CHOSEN from './fixtures/m5/pins.chosen.json'
import PINS_NOT_CHOSEN from './fixtures/m5/pins.not_chosen.json'
import PINS_REPORT from './fixtures/m5/pins.report.json'

/**
 * The Method and report definition page (M5). The answers are real ones,
 * taken from the backend: a study with no method chosen, one whose method is
 * chosen and whose definition is fixed, and a report over several studies
 * (which has no method of its own).
 */

const START: Record<string, PinsView> = {
  DTXSID9000001: { ...(PINS_NOT_CHOSEN as PinsView), id: 'DTXSID9000001' },
  DTXSID6020430_rat: { ...(PINS_CHOSEN as PinsView), id: 'DTXSID6020430_rat' },
  DTXSID6020430: { ...(PINS_REPORT as PinsView), id: 'DTXSID6020430' },
}

export let PINS_BY_ID: Record<string, PinsView> = structuredClone(START)

/** Forget every choice made in the mock; called between tests. */
export function resetM5Db(): void {
  PINS_BY_ID = structuredClone(START)
}

function refusal(code: string, status: number, say: string): Response {
  const body: ErrorEnvelope = { error: { code, status, message: say, say, fix: 'M5', details: {} } }
  return HttpResponse.json(body, { status })
}

function found(id: string): PinsView | Response {
  return PINS_BY_ID[id] ?? refusal('study_not_found', 404, `There is no study ${id}. It may have been deleted.`)
}

export function createM5Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/pins`, ({ params }) => {
      const view = found(String(params.id))
      return view instanceof Response ? view : HttpResponse.json(view)
    }),

    // The choice is the server's to record; the mock marks it the way the
    // backend's view would read afterwards.
    http.post(`${API_V2}/studies/:id/pins/method`, async ({ params, request }) => {
      const view = found(String(params.id))
      if (view instanceof Response) return view
      const { name } = (await request.json()) as { name: string }
      const method = view.method
      if (!method) return refusal('report_has_no_data', 409, view.say)
      const follows = name === method.follow.name
      const named = follows ? method.follow.now : name
      if (!method.choices.some((one) => one.name === named)) {
        return refusal('method_unknown', 422, `${name} is not an analysis method this application has.`)
      }
      PINS_BY_ID[view.id] = {
        ...view,
        complete: true,
        say: `The analysis method is chosen: ${named}.`,
        method: {
          ...method,
          chosen: true,
          name: named,
          mode: follows ? 'track' : 'fixed',
          suggestion: null,
          say: follows ? `The study follows the newest method, now ${named}.` : `The study is fixed on ${named}.`,
          follow: { ...method.follow, current: follows },
          choices: method.choices.map((one) => ({ ...one, current: !follows && one.name === named })),
        },
      }
      return HttpResponse.json({ id: view.id, name: named, mode: follows ? 'track' : 'fixed', say: 'Chosen.' })
    }),

    http.post(`${API_V2}/studies/:id/pins/definition`, async ({ params, request }) => {
      const view = found(String(params.id))
      if (view instanceof Response) return view
      const { mode } = (await request.json()) as { mode: string }
      PINS_BY_ID[view.id] = {
        ...view,
        definition: {
          ...view.definition,
          mode,
          chosen: true,
          modes: view.definition.modes.map((one) => ({ ...one, current: one.mode === mode })),
        },
      }
      return HttpResponse.json({ id: view.id, mode, say: 'Set.' })
    }),
  ]
}
