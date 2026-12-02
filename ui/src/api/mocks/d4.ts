import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { Comparison, Handout, HandoffView, HandoutKind } from '../handoff'
import type { ErrorEnvelope } from '../types'
import COMPARISON from './fixtures/d4/comparison.json'
import MEMBER from './fixtures/d4/member.json'
import REPORT from './fixtures/d4/report.json'

/**
 * Word and Overleaf (D4, first version). The answers are real ones, taken
 * from the backend (ui_api.handoff) for the NIEHS-12 report over its rat and
 * mouse studies: the view after two hand-outs, a study of that report, and
 * the comparison of an edited report.tex with the body as handed out. The
 * mock starts the report with no hand-out, records the ones a test makes, and
 * refuses what the backend refuses, in its words.
 */

export const HANDOFF_REPORT = 'DTXSID6020430'
export const HANDOFF_MEMBER = 'DTXSID6020430_rat'
/** A published book's content the shared mock has a state for. */
export const HANDOFF_COMPANION = 'DTXSID1020431_published'
export const HANDOFF_NOT_PROCESSED = 'DTXSID9000001'

export const HANDOFF_VIEW = REPORT as unknown as HandoffView
export const HANDOFF_COMPARISON = COMPARISON as unknown as Comparison
const MEMBER_VIEW = MEMBER as unknown as HandoffView

const NO_REPORT = "There is no report to hand out yet: the study's analysis has not been run. The report is written when Process is run."
const PUBLISHED =
  "This is the published book's own content. It is read on the Bookshelf; nothing is handed out for editing and nothing is brought back."
const WORD_NOT_READ =
  'A returned Word document cannot be read yet: nothing in the application compares a Word document with the report as generated. Only the report body of the LaTeX source (report.tex, or the source archive from Overleaf) can be compared.'
const NOTHING_HANDED_OUT =
  'No LaTeX source has been handed out for this report, so there is nothing to compare a returned version with. Hand out the LaTeX source first.'

let handouts: Record<string, Handout[]> = {}

/** Forget every hand-out made in the mock; called between tests. */
export function resetD4Db(): void {
  handouts = {}
}

function handsNothingOut(id: string, role: HandoffView['role'], say: string, waitsOn: string[]): HandoffView {
  return {
    ...MEMBER_VIEW,
    id,
    role,
    say,
    whose_say: say,
    report: null,
    waits_on: waitsOn,
    acts: { hand_out: { allowed: false, say } },
    returned: { ...MEMBER_VIEW.returned, latex: { ...MEMBER_VIEW.returned.latex, say } },
  }
}

function recordOf(id: string): Handout[] {
  return (handouts[id] ??= [])
}

function viewOf(id: string): HandoffView {
  if (id === HANDOFF_MEMBER) return MEMBER_VIEW
  if (id.endsWith('_published')) return handsNothingOut(id, 'companion', PUBLISHED, [])
  if (id === HANDOFF_NOT_PROCESSED) return handsNothingOut(id, 'study', NO_REPORT, [id])
  const made = recordOf(id)
  const against = made.find((h) => h.compares) ?? null
  const last = made[0]
  return {
    ...HANDOFF_VIEW,
    id,
    handouts: made,
    say: last
      ? `The report was last handed out as a ${last.title}. ${last.say}`
      : 'The report has not been handed out yet.',
    returned: {
      ...HANDOFF_VIEW.returned,
      latex: against
        ? {
            allowed: true,
            against: against.n,
            accepts: ['.tex', '.zip'],
            say: `The report body edited in Overleaf (report.tex, or the source archive Overleaf gives) is compared with the report as handed out in hand-out ${against.n}, section by section. Nothing is changed by it.`,
          }
        : {
            allowed: false,
            against: null,
            accepts: ['.tex', '.zip'],
            say: 'A returned version can be compared once the LaTeX source has been handed out: it is compared with the report as it was handed out.',
          },
    },
  }
}

function refusal(code: string, status: number, say: string, fix: string | null = null, details: Record<string, unknown> = {}): Response {
  const body = { error: { code, status, message: say, say, fix, details } } as ErrorEnvelope
  return HttpResponse.json(body, { status })
}

export function createD4Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/handoff`, ({ params }) => HttpResponse.json(viewOf(String(params.id)))),

    http.post(`${API_V2}/studies/:id/handoff/handouts`, async ({ params, request }) => {
      const id = String(params.id)
      const view = viewOf(id)
      if (!view.acts.hand_out.allowed) {
        return view.role === 'study'
          ? refusal('handoff_no_report', 409, NO_REPORT, 'P1')
          : refusal('handoff_from_report', 409, view.acts.hand_out.say ?? '')
      }
      const { kind } = (await request.json()) as { kind?: HandoutKind }
      const like = HANDOFF_VIEW.handouts.find((h) => h.kind === kind)
      if (!like) {
        return refusal(
          'handoff_kind_unknown',
          422,
          'The report is handed out as a Word document or as LaTeX source for Overleaf. Nothing else is offered.',
        )
      }
      const made = recordOf(id)
      const n = made.length + 1
      const handout: Handout = {
        ...like,
        n,
        file: like.file && { ...like.file, href: `${API_V2}/studies/${id}/handoff/handouts/${n}/file` },
      }
      made.unshift(handout)
      return HttpResponse.json({ id, handout, say: `Recorded as hand-out ${n}. The file is ready to download.`, view: viewOf(id) })
    }),

    http.post(`${API_V2}/studies/:id/handoff/returned`, async ({ params, request }) => {
      const id = String(params.id)
      const form = await request.formData()
      const file = form.get('file')
      if (!file || typeof file === 'string') return refusal('returned_unreadable', 422, 'The file could not be read as a report body: the file is empty.')
      if (/\.(docx?|docm|dotx)$/i.test(file.name)) return refusal('returned_word_not_read', 422, WORD_NOT_READ)
      const against = recordOf(id).find((h) => h.compares)
      if (!against) return refusal('returned_nothing_handed_out', 409, NOTHING_HANDED_OUT)
      const text = await file.text()
      if (!text.includes('%% rlm:begin')) {
        return refusal(
          'returned_other_document',
          422,
          'The file carries none of the section marks of the report that was handed out, so it cannot be compared with it. The file to bring back is report.tex of the project that was handed out (or the source archive downloaded from Overleaf).',
        )
      }
      const head = { ...HANDOFF_COMPARISON, id, name: file.name, against: { ...HANDOFF_COMPARISON.against, n: against.n } }
      if (text.includes('unchanged')) {
        return HttpResponse.json({
          ...head,
          identical: true,
          changes: [],
          structure: [],
          say: 'The returned version reads the same as the report as it was handed out.',
        })
      }
      return HttpResponse.json(head)
    }),
  ]
}
