import { fireEvent, screen, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'
import {
  BOOKSHELF_COMPANION,
  BOOKSHELF_MEMBER,
  BOOKSHELF_NO_BOOK,
  BOOKSHELF_REPORT,
  PUBLISHED_STAND_IN,
  SHELF_COMPANION,
  SHELF_MEMBER,
  SHELF_NO_BOOK,
  SHELF_REPORT,
  SHELF_TWIN,
} from '../../api/mocks/d6'
import { server } from '../../api/mocks/node'
import { renderApp, renderWithApp } from '../../test/render'
import { BookshelfPage } from './BookshelfPage'
import { OPEN_NEW_TAB, PREPARING, VIEW_NOT_SHOWN } from './words'

/**
 * The Bookshelf page (D6), against the backend's own answers for the finished
 * NIEHS-12 report, its rat study, the published book's content, and a study
 * that was not processed.
 */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/bookshelf`)
  await screen.findByRole('heading', { level: 3, name: 'Bookshelf' })
  return r
}

describe('a report whose studies are processed', () => {
  it('says the view is a draft, what stops publishing and where each block is cleared', async () => {
    await open(SHELF_REPORT)
    const notice = screen.getByTestId('notice')
    expect(notice).toHaveAttribute('data-status', 'draft')
    expect(notice).toHaveTextContent(BOOKSHELF_REPORT.notice!.title)
    expect(notice).toHaveTextContent('3 things stop publishing')
    const blocks = within(screen.getByTestId('blocks'))
    expect(blocks.getByText('Summary, Rat study:')).toBeInTheDocument()
    // a block found in a study is cleared on that study's page
    const links = blocks.getAllByRole('link', { name: 'Go to Review the report' })
    expect(links.map((a) => a.getAttribute('href'))).toEqual([
      '/studies/DTXSID6020430_rat/review',
      '/studies/DTXSID6020430_mouse/review',
    ])
    expect(blocks.getByRole('link', { name: 'Go to Written sections' })).toHaveAttribute('href', `/studies/${SHELF_REPORT}/writing`)
    // the check is partial, and the page says what it looked at
    expect(screen.getByTestId('partial-check')).toHaveTextContent('Not checked yet')
    expect(within(notice).getByRole('link', { name: 'Review the report' })).toHaveAttribute('href', `/studies/${SHELF_REPORT}/review`)
  })

  it('says how many sections are approved, by who owns them', async () => {
    await open(SHELF_REPORT)
    const approval = screen.getByTestId('approval')
    expect(approval).toHaveTextContent(BOOKSHELF_REPORT.notice!.approval!.say)
    expect(approval).toHaveTextContent('Rat study: 6 of 8')
    expect(approval).toHaveTextContent('The report: 1 of 1')
  })

  it('shows the wait while the Bookshelf prepares the view, then the view in a frame', async () => {
    await open(SHELF_REPORT)
    expect(screen.getByTestId('view-wait')).toHaveTextContent(PREPARING)
    expect(screen.getByTestId('view-wait')).toHaveTextContent('up to a minute')
    // the notice is there before the view is
    expect(screen.getByTestId('notice')).toBeInTheDocument()
    const frame = await screen.findByTestId<HTMLIFrameElement>('view-frame')
    expect(frame).toHaveAttribute('src', `/Bookshelf/${SHELF_REPORT}`)
    const view = within(screen.getByTestId('view'))
    expect(view.getByRole('link', { name: OPEN_NEW_TAB })).toHaveAttribute('href', `/Bookshelf/${SHELF_REPORT}`)
    expect(view.getByRole('link', { name: OPEN_NEW_TAB })).toHaveAttribute('target', '_blank')
    expect(view.getByTestId('status-tag')).toHaveTextContent('Draft')
  })

  it('offers the Word document and the PDF as links, labeled as the view is', async () => {
    await open(SHELF_REPORT)
    const word = within(screen.getByTestId('download-docx'))
    expect(word.getByRole('link', { name: 'Word document (Draft)' })).toHaveAttribute('href', `/Bookshelf/${SHELF_REPORT}/report.docx`)
    const pdf = within(screen.getByTestId('download-pdf'))
    expect(pdf.getByRole('link', { name: 'PDF (Draft)' })).toHaveAttribute('href', `/Bookshelf/${SHELF_REPORT}/report.pdf`)
    expect(pdf.getByTestId('status-tag')).toHaveTextContent('Draft')
  })

  it('links the published book beside it, on the Bookshelf and in the app', async () => {
    await open(SHELF_REPORT)
    const companion = within(screen.getByTestId('related-companion'))
    expect(companion.getByText(/NIEHS-12 as it was published/)).toBeInTheDocument()
    expect(companion.getByRole('link', { name: 'Open the published content on the Bookshelf' })).toHaveAttribute(
      'href',
      '/Bookshelf/DTXSID6020430_published',
    )
    // the app's frame offers no page on published content, so none is linked
    expect(companion.queryByRole('link', { name: /page here/ })).not.toBeInTheDocument()
  })

  it('has no act, links to no other comparison, and says what it does not do', async () => {
    await open(SHELF_REPORT)
    expect(screen.queryByRole('button', { name: /approve|publish|save|run/i })).not.toBeInTheDocument()
    expect(document.body.innerHTML).not.toMatch(/\/Compare/i)
    expect(screen.getByTestId('bookshelf-not-built')).toHaveTextContent(BOOKSHELF_REPORT.not_built[1] ?? 'missing')
  })

  it('says why when the Bookshelf does not show the view, and offers to ask again', async () => {
    server.use(
      http.get('/Bookshelf/:id', () =>
        new HttpResponse('<!doctype html><html><body><h1>This report cannot be shown yet</h1><p>Run Process again.</p></body></html>', {
          status: 409,
          headers: { 'Content-Type': 'text/html; charset=utf-8' },
        }),
      ),
    )
    await open(SHELF_REPORT)
    const refused = await screen.findByTestId('view-refused')
    expect(refused).toHaveTextContent(VIEW_NOT_SHOWN)
    expect(within(refused).getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByTestId('view-frame')).not.toBeInTheDocument()
    // the notice and the downloads do not depend on the view
    expect(screen.getByTestId('notice')).toBeInTheDocument()
  })
})

describe('a study of a report', () => {
  it('says it is part of the report’s book and links to the report’s page; shows no view', async () => {
    await open(SHELF_MEMBER)
    const none = screen.getByTestId('no-book')
    expect(none).toHaveAttribute('data-role', 'part')
    expect(none).toHaveTextContent(BOOKSHELF_MEMBER.say)
    expect(within(none).getByRole('link', { name: BOOKSHELF_MEMBER.report?.page_say ?? '' })).toHaveAttribute('href', `/studies/${SHELF_REPORT}/bookshelf`)
    expect(within(none).getByRole('link', { name: 'Open the report on the Bookshelf' })).toHaveAttribute('href', `/Bookshelf/${SHELF_REPORT}`)
    expect(screen.queryByTestId('view')).not.toBeInTheDocument()
    expect(screen.queryByTestId('notice')).not.toBeInTheDocument()
    expect(screen.queryByTestId('downloads')).not.toBeInTheDocument()
  })
})

/**
 * The app's frame offers no page on a published book's content (the shell
 * hides them all), so the page is rendered by itself here.
 */
async function openAlone(id: string) {
  const r = renderWithApp(<BookshelfPage />, { path: `/studies/${id}/bookshelf`, routePath: '/studies/:id/bookshelf' })
  await screen.findByRole('heading', { level: 3, name: 'Bookshelf' })
  return r
}

describe('a published book’s content', () => {
  it('is shown as the published book: no draft notice, a link back to the generated report', async () => {
    await openAlone(SHELF_COMPANION)
    expect(screen.getByTestId('published-say')).toHaveTextContent(BOOKSHELF_COMPANION.say)
    expect(screen.queryByTestId('notice')).not.toBeInTheDocument()
    expect(within(screen.getByTestId('view')).getByTestId('status-tag')).toHaveTextContent('Published book')
    expect(within(screen.getByTestId('download-docx')).getByRole('link', { name: 'Word document (As published)' })).toBeInTheDocument()
    expect(screen.getByTestId('download-docx')).toHaveTextContent("not the publisher's own file")
    const twin = within(screen.getByTestId('related-twin'))
    expect(twin.getByRole('link', { name: 'Its Bookshelf page here' })).toHaveAttribute('href', `/studies/${SHELF_TWIN}/bookshelf`)
  })

  it('takes the comparison link out of what the frame shows', async () => {
    await openAlone(SHELF_COMPANION)
    const frame = await screen.findByTestId<HTMLIFrameElement>('view-frame')
    // stand in for the browser: the frame has loaded the Bookshelf's page
    const doc = frame.contentDocument!
    doc.open()
    doc.write(PUBLISHED_STAND_IN)
    doc.close()
    expect(doc.querySelector('a[href^="/Compare"]')).not.toBeNull()
    fireEvent.load(frame)
    expect(doc.querySelector('a[href^="/Compare"]')).toBeNull()
    expect(doc.querySelectorAll('ul.rail-links li')).toHaveLength(1)
  })
})

describe('a study that was not processed', () => {
  it('says there is no view yet and sends to Process', async () => {
    await open(SHELF_NO_BOOK)
    const none = screen.getByTestId('no-book')
    expect(none).toHaveTextContent(BOOKSHELF_NO_BOOK.say)
    expect(within(none).getByRole('link', { name: 'Go to Process' })).toHaveAttribute('href', `/studies/${SHELF_NO_BOOK}/process`)
    expect(screen.queryByTestId('view')).not.toBeInTheDocument()
    expect(screen.queryByTestId('downloads')).not.toBeInTheDocument()
    expect(screen.queryByTestId('bookshelf-not-built')).not.toBeInTheDocument()
  })
})
