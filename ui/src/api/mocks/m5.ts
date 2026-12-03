import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { DefinitionSections, PinsView } from '../pins'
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

/** The sections a report may have, as the backend lists them (shortened), with the basic layout's ticked. */
const SECTIONS: DefinitionSections = {
  stated: true,
  say: 'These are the sections stated for the report.',
  act: { allowed: true, say: null, fix_study: null },
  workbook: null,
  download: { study: 'DTXSID6020430', say: 'The sections as a workbook. Downloading changes nothing.' },
  layout_say: 'Every report has the basic layout: the title page and contents, the Background, the Materials and Methods, the Results, the Summary and the References.',
  choose_say: 'Tick the sections this report has. A section whose data never arrives is left out of the report.',
  groups: [
    {
      key: 'results',
      title: 'The Results',
      sections: [
        { id: 'apical-analysis', title: 'Apical Endpoint Analysis', parent: null, basic: true, note: null, chosen: true },
        { id: 'clinical-path', title: 'Clinical Pathology', parent: 'apical-analysis', basic: true, note: null, chosen: true },
        { id: 'gene-sets', title: 'Gene Set Benchmark Dose Analysis', parent: null, basic: true, note: null, chosen: true },
        { id: 'theoretical-inhaled-dose', title: 'Theoretical Inhaled Dose', parent: null, basic: false, note: 'Printed for an inhalation study.', chosen: false },
      ],
    },
    {
      key: 'appendix',
      title: 'Appendices',
      sections: [{ id: 'appendix-a', title: 'Internal Dose Assessment', parent: null, basic: false, note: null, chosen: false }],
    },
    {
      key: 'front',
      title: 'Front matter',
      sections: [{ id: 'foreword', title: 'Foreword', parent: null, basic: false, note: null, chosen: false }],
    },
  ],
}

function withSections(view: PinsView, id: string, sections: DefinitionSections): PinsView {
  return { ...view, id, definition: { ...view.definition, sections } }
}

const START: Record<string, PinsView> = {
  DTXSID9000001: withSections(PINS_NOT_CHOSEN, 'DTXSID9000001', {
    ...SECTIONS,
    stated: false,
    say: 'No definition was created for this report: it is written in the definition named above. Saving the sections below creates one, from the basic layout.',
  }),
  DTXSID6020430_rat: withSections(PINS_CHOSEN as PinsView, 'DTXSID6020430_rat', {
    ...SECTIONS,
    act: {
      allowed: false,
      fix_study: 'DTXSID6020430',
      say: 'This is a study of the report DTXSID6020430. Which sections the report has is stated for the report.',
    },
  }),
  DTXSID6020430: withSections(PINS_REPORT, 'DTXSID6020430', SECTIONS),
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

    http.put(`${API_V2}/studies/:id/pins/definition/sections`, async ({ params, request }) => {
      const view = found(String(params.id))
      if (view instanceof Response) return view
      const now = view.definition.sections
      if (!now?.act.allowed) return refusal('definition_is_the_reports', 409, now?.act.say ?? 'Not here.')
      const { sections } = (await request.json()) as { sections: string[] }
      PINS_BY_ID[view.id] = withSections(view, view.id, {
        ...now,
        stated: true,
        say: SECTIONS.say,
        groups: now.groups.map((g) => ({
          ...g,
          sections: g.sections.map((s) => ({ ...s, chosen: sections.includes(s.id) })),
        })),
      })
      return HttpResponse.json({ id: view.id, changed: true, say: 'Saved.' })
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
