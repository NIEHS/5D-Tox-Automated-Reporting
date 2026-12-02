import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { API_V2 } from '../../api/client'
import {
  DELIVERABLES_PUBLISHED,
  DELIVERABLES_REPORT,
  PREVIEW_MEMBER,
  PREVIEW_NOT_PROCESSED,
  PREVIEW_PUBLISHED,
  PREVIEW_REPORT,
  resetD3Db,
} from '../../api/mocks/d3'
import { server } from '../../api/mocks/node'
import { renderApp, renderWithApp } from '../../test/render'
import { PreviewPage } from './PreviewPage'

/**
 * Preview and downloads (D3), against the backend's own answers for the
 * finished NIEHS-12 report, its rat study and the published book's content.
 */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/preview`)
  await screen.findByRole('heading', { level: 3, name: 'Preview and downloads' })
  return r
}

const saved: { name: string; href: string }[] = []

beforeEach(() => {
  // jsdom has neither; the page hands a fetched file to the browser through them.
  URL.createObjectURL = vi.fn(() => 'blob:fetched')
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved.push({ name: this.download, href: this.href })
  })
})
afterEach(() => {
  saved.length = 0
  resetD3Db()
  vi.restoreAllMocks()
})

describe('a report', () => {
  it('lists every deliverable, each marked a draft, with what it is', async () => {
    await open(PREVIEW_REPORT)
    expect(DELIVERABLES_REPORT.deliverables.map((d) => d.key)).toEqual(['docx', 'pdf', 'latex_pdf', 'bookshelf', 'html', 'jats', 'bits'])
    for (const d of DELIVERABLES_REPORT.deliverables) {
      const card = screen.getByTestId(`deliverable-${d.key}`)
      expect(card).toHaveTextContent(d.title)
      expect(card).toHaveTextContent(d.what)
      expect(card).toHaveTextContent(d.kept.say)
      expect(screen.getByTestId(`label-${d.key}`)).toHaveTextContent('DRAFT')
    }
    expect(screen.queryByText(/final/i, { selector: '.ant-tag' })).not.toBeInTheDocument()
  })

  it('says what makes it a draft, with the page that settles each thing and a link to Review the report', async () => {
    await open(PREVIEW_REPORT)
    const label = screen.getByTestId('label')
    expect(label).toHaveAttribute('data-status', 'draft')
    expect(label).toHaveTextContent(DELIVERABLES_REPORT.label!.say)
    const why = within(screen.getByTestId('why-draft'))
    for (const item of DELIVERABLES_REPORT.label!.readiness!.items) expect(why.getAllByText(item.say, { exact: false }).length).toBeGreaterThan(0)
    // a study's out-of-date section is settled in that study
    expect(why.getAllByRole('link', { name: 'Go to Review the report' }).map((a) => a.getAttribute('href'))).toEqual(
      expect.arrayContaining([`/studies/${PREVIEW_MEMBER}/review`, `/studies/${PREVIEW_REPORT}/review`]),
    )
    // the partial check never reads as "ready"
    expect(why.getByTestId('publish-partial')).toBeInTheDocument()
  })

  it('offers a kept copy as a plain download under a name that carries the label', async () => {
    await open(PREVIEW_REPORT)
    const card = screen.getByTestId('deliverable-docx')
    expect(card).toHaveAttribute('data-kept', 'current')
    const link = within(card).getByRole('link', { name: /Download/ })
    expect(link).toHaveAttribute('href', `/api/v2/studies/${PREVIEW_REPORT}/deliverables/docx/file`)
    expect(link).toHaveAttribute('download', `${PREVIEW_REPORT}-report-DRAFT.docx`)
    expect(screen.getByTestId('filename-docx')).toHaveTextContent(`${PREVIEW_REPORT}-report-DRAFT.docx`)
    expect(within(card).queryByRole('button', { name: /Render/ })).not.toBeInTheDocument()
  })

  it('shows the kept PDF in the page when asked, and hides it again', async () => {
    const { user } = await open(PREVIEW_REPORT)
    const card = within(screen.getByTestId('deliverable-pdf'))
    expect(screen.queryByTestId('embedded-pdf')).not.toBeInTheDocument()
    await user.click(card.getByRole('button', { name: /Show it on this page/ }))
    const frame = screen.getByTestId('embedded-pdf')
    expect(frame).toHaveAttribute('src', `/api/v2/studies/${PREVIEW_REPORT}/deliverables/pdf/file?inline=1`)
    expect(frame).toHaveAttribute('title', 'PDF of the Word document (DRAFT)')
    await user.click(card.getByRole('button', { name: /Hide it/ }))
    expect(screen.queryByTestId('embedded-pdf')).not.toBeInTheDocument()
  })

  it('renders a file that is not kept when asked, saves it, and then reads it as kept', async () => {
    const { user } = await open(PREVIEW_REPORT)
    const card = screen.getByTestId('deliverable-jats')
    expect(card).toHaveAttribute('data-kept', 'none')
    expect(card).toHaveTextContent('rendered when asked for')
    await user.click(within(card).getByRole('button', { name: /Render and download/ }))
    await waitFor(() => expect(saved).toEqual([{ name: `${PREVIEW_REPORT}-book-DRAFT.xml`, href: 'blob:fetched' }]))
    await waitFor(() => expect(screen.getByTestId('deliverable-jats')).toHaveAttribute('data-kept', 'current'))
    expect(within(screen.getByTestId('deliverable-jats')).getByRole('link', { name: /Download/ })).toBeInTheDocument()
  })

  it('waits in the open while a file is rendered', async () => {
    let release: () => void = () => {}
    const held = new Promise<void>((resolve) => (release = resolve))
    server.use(
      http.get(`${API_V2}/studies/:id/deliverables/:key/file`, async () => {
        await held
        return new HttpResponse('late', { headers: { 'Content-Type': 'application/zip' } })
      }),
    )
    const { user } = await open(PREVIEW_REPORT)
    await user.click(within(screen.getByTestId('deliverable-bits')).getByRole('button', { name: /Render and download/ }))
    const waiting = await screen.findByTestId('rendering')
    expect(waiting).toHaveTextContent('Rendering: 0 s so far')
    expect(waiting).toHaveTextContent('The render goes on if this page is left')
    release()
    await waitFor(() => expect(screen.queryByTestId('rendering')).not.toBeInTheDocument())
    expect(saved).toHaveLength(1)
  })

  it('says why a render was refused, in the backend’s words, and saves nothing', async () => {
    server.use(
      http.get(`${API_V2}/studies/:id/deliverables/:key/file`, () =>
        HttpResponse.json(
          {
            error: {
              code: 'latex_failed',
              status: 503,
              message: 'LaTeX failed',
              say: 'The report could not be typeset with LaTeX on the server.',
              fix: null,
              details: { why: 'the engine stopped with an error' },
            },
          },
          { status: 503 },
        ),
      ),
    )
    const { user } = await open(PREVIEW_REPORT)
    const card = within(screen.getByTestId('deliverable-html'))
    await user.click(card.getByRole('button', { name: /Render and download/ }))
    const alert = await card.findByRole('alert')
    expect(alert).toHaveTextContent('The file could not be rendered')
    expect(alert).toHaveTextContent('The report could not be typeset with LaTeX on the server.')
    expect(saved).toEqual([])
  })

  it('opens the Bookshelf page and the content view in a tab of their own, and never names the Compare page', async () => {
    await open(PREVIEW_REPORT)
    const shelf = within(screen.getByTestId('deliverable-bookshelf')).getByRole('link', { name: /Open in a new tab/ })
    expect(shelf).toHaveAttribute('href', `/Bookshelf/${PREVIEW_REPORT}`)
    expect(shelf).toHaveAttribute('target', '_blank')
    expect(within(screen.getByTestId('deliverable-html')).getByRole('link', { name: /Open in a new tab/ })).toHaveAttribute(
      'href',
      `/api/v2/studies/${PREVIEW_REPORT}/deliverables/html/file?inline=1`,
    )
    expect(document.body.innerHTML).not.toMatch(/\/Compare/)
    // the published book's content is one link away
    expect(within(screen.getByTestId('whose')).getByRole('link', { name: `Open Preview and downloads of ${PREVIEW_REPORT}_published` })).toHaveAttribute(
      'href',
      `/studies/${PREVIEW_REPORT}_published/preview`,
    )
  })

  it('names what is not built', async () => {
    await open(PREVIEW_REPORT)
    expect(screen.getByTestId('preview-not-built')).toHaveTextContent(DELIVERABLES_REPORT.not_built)
  })
})

describe('the other kinds of session', () => {
  it('sends a study of a report to its report, and lists nothing', async () => {
    await open(PREVIEW_MEMBER)
    const whose = screen.getByTestId('whose')
    expect(whose).toHaveTextContent(`This study is part of the report ${PREVIEW_REPORT}.`)
    expect(within(whose).getByRole('link', { name: `Open Preview and downloads of the report ${PREVIEW_REPORT}` })).toHaveAttribute(
      'href',
      `/studies/${PREVIEW_REPORT}/preview`,
    )
    expect(screen.queryByTestId('label')).not.toBeInTheDocument()
    expect(screen.queryByTestId('deliverable-docx')).not.toBeInTheDocument()
  })

  it('shows a published book’s own pages and files, neither draft nor final, without the LaTeX PDF', async () => {
    // The page alone: the shell does not offer any page on a published book's
    // content yet (shell/StudyFrame.tsx), so the page is not reached through it.
    renderWithApp(<PreviewPage />, { path: `/studies/${PREVIEW_PUBLISHED}/preview`, routePath: '/studies/:id/preview' })
    await screen.findByRole('heading', { level: 3, name: 'Preview and downloads' })
    expect(screen.getByTestId('whose')).toHaveTextContent('It is read-only')
    const label = screen.getByTestId('label')
    expect(label).toHaveAttribute('data-status', 'published')
    expect(label).toHaveTextContent(DELIVERABLES_PUBLISHED.label!.say)
    expect(screen.queryByTestId('why-draft')).not.toBeInTheDocument()
    expect(screen.getByTestId('label-docx')).toHaveTextContent('PUBLISHED BOOK')
    expect(screen.getByTestId('filename-docx')).toHaveTextContent(`${PREVIEW_PUBLISHED}-report.docx`)
    expect(screen.queryByTestId('deliverable-latex_pdf')).not.toBeInTheDocument()
    expect(screen.getByTestId('preview-not-built')).toHaveTextContent('LaTeX is not offered for a published book')
    expect(screen.getByTestId('deliverable-bookshelf')).toHaveAttribute('data-kept', 'current')
  })

  it('says a study not processed yet has no report to render, and links to Process', async () => {
    await open(PREVIEW_NOT_PROCESSED)
    const whose = screen.getByTestId('whose')
    expect(whose).toHaveTextContent('There is no report to render yet: the study has not been processed.')
    expect(within(screen.getByTestId('waits')).getByRole('link', { name: 'Go to Process' })).toHaveAttribute(
      'href',
      `/studies/${PREVIEW_NOT_PROCESSED}/process`,
    )
    expect(screen.queryByTestId('deliverable-docx')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Render|Download/ })).not.toBeInTheDocument()
  })
})
