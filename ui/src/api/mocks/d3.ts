import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { DeliverablesView } from '../preview'
import RAW_MEMBER from './fixtures/d3/deliverables.member.json'
import RAW_PUBLISHED from './fixtures/d3/deliverables.published.json'
import RAW_REPORT from './fixtures/d3/deliverables.report.json'

/**
 * Preview and downloads (D3). The three answers are real ones, taken from the
 * backend (ui_api.preview) on 2026-12-02 for the finished NIEHS-12 report
 * over its rat and mouse studies (after its Word document, its PDF and its
 * LaTeX PDF had been rendered once, so those three are kept and current and
 * the rest are not), for its rat study, and for the published book's
 * content. The last is served under the id of the companion the shared mock
 * knows (DTXSID1020431_published), with the ids in it changed to match and
 * nothing else. Every other study answers as one that has not been processed,
 * in the backend's words.
 *
 * A file fetched from the mock is a few bytes; once fetched, the deliverable
 * reads as kept and current, as it does on the backend after a render.
 */

export const PREVIEW_REPORT = 'DTXSID6020430'
export const PREVIEW_MEMBER = 'DTXSID6020430_rat'
export const PREVIEW_PUBLISHED = 'DTXSID1020431_published'
export const PREVIEW_NOT_PROCESSED = 'DTXSID9000001'

export const DELIVERABLES_REPORT = RAW_REPORT as unknown as DeliverablesView
export const DELIVERABLES_MEMBER = RAW_MEMBER as unknown as DeliverablesView
export const DELIVERABLES_PUBLISHED = JSON.parse(JSON.stringify(RAW_PUBLISHED).replaceAll('DTXSID6020430', 'DTXSID1020431')) as DeliverablesView

const BY_ID: Record<string, DeliverablesView> = {
  [PREVIEW_REPORT]: DELIVERABLES_REPORT,
  [PREVIEW_MEMBER]: DELIVERABLES_MEMBER,
  [PREVIEW_PUBLISHED]: DELIVERABLES_PUBLISHED,
}

const MEDIA: Record<string, string> = {
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  pdf: 'application/pdf',
  latex_pdf: 'application/pdf',
  html: 'text/html; charset=utf-8',
  jats: 'application/xml',
  bits: 'application/zip',
}

/** What was fetched since the mock started (or was reset): "<study>:<key>". */
const rendered = new Set<string>()

export function resetD3Db() {
  rendered.clear()
}

function notProcessed(id: string): DeliverablesView {
  return {
    id,
    kind: 'study',
    role: 'none',
    report: null,
    parent: null,
    say: 'There is no report to render yet: the study has not been processed.',
    related: [],
    waits: [{ id, key: null, fix: 'P1', say: 'The study has not been processed.' }],
    label: null,
    deliverables: [],
    not_built: DELIVERABLES_REPORT.not_built,
  }
}

function viewOf(id: string): DeliverablesView {
  const view = BY_ID[id]
  if (!view) return notProcessed(id)
  const current = DELIVERABLES_REPORT.deliverables.find((d) => d.kept.state === 'current')!.kept
  return {
    ...view,
    deliverables: view.deliverables.map((d) =>
      rendered.has(`${id}:${d.key}`)
        ? { ...d, kept: { ...d.kept, state: 'current', say: current.say, size: 12, rendered_at: '2026-12-02T12:40:21+00:00', took_seconds: 1 } }
        : d,
    ),
  }
}

export function createD3Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/deliverables`, ({ params }) => HttpResponse.json(viewOf(String(params.id)))),
    http.get(`${API_V2}/studies/:id/deliverables/:key/file`, ({ params }) => {
      const id = String(params.id)
      const key = String(params.key)
      const view = BY_ID[id]
      const one = view?.deliverables.find((d) => d.key === key && d.opens === 'file')
      if (!one) {
        return HttpResponse.json(
          {
            error: {
              code: 'deliverable_unknown',
              status: 404,
              message: `no deliverable '${key}'`,
              say: `The report has no deliverable named ${key}. The Preview and downloads page lists the ones it has.`,
              fix: null,
              details: { key },
            },
          },
          { status: 404 },
        )
      }
      rendered.add(`${id}:${key}`)
      return new HttpResponse(`mock ${key} of ${id}`, {
        headers: { 'Content-Type': MEDIA[key] ?? 'application/octet-stream', 'Content-Disposition': `attachment; filename="${one.filename}"` },
      })
    }),
  ]
}
