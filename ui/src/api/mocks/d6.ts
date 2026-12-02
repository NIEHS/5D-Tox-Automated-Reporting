import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { BookshelfPageView } from '../bookshelfPage'
import COMPANION from './fixtures/d6/DTXSID6020430_published.json'
import MEMBER from './fixtures/d6/DTXSID6020430_rat.json'
import NO_BOOK from './fixtures/d6/DTXSID9000001.json'
import REPORT from './fixtures/d6/DTXSID6020430.json'

/**
 * The Bookshelf page (D6). The answers are real ones, taken from the backend
 * (ui_api.bookshelf_page) for the finished NIEHS-12 report over a rat and a
 * mouse study, its rat study, the published book's content beside it, and a
 * study that was not processed. Every other session answers as the study that
 * was not processed.
 *
 * The published content's answer is the real one RE-KEYED to the companion
 * the mock has a state for (DTXSID50469320_published): its ids are replaced,
 * its words are as the backend gave them.
 *
 * The Bookshelf's own page for the finished report is the review mock's; this
 * one adds the published content's, with the link the page must not show.
 */

export const SHELF_REPORT = 'DTXSID6020430'
export const SHELF_MEMBER = 'DTXSID6020430_rat'
export const SHELF_COMPANION = 'DTXSID50469320_published'
export const SHELF_TWIN = 'DTXSID50469320'
export const SHELF_NO_BOOK = 'DTXSID9000001'

export const BOOKSHELF_REPORT = REPORT as unknown as BookshelfPageView
export const BOOKSHELF_MEMBER = MEMBER as unknown as BookshelfPageView
export const BOOKSHELF_COMPANION = JSON.parse(JSON.stringify(COMPANION).replaceAll(SHELF_REPORT, SHELF_TWIN)) as BookshelfPageView
export const BOOKSHELF_NO_BOOK = NO_BOOK as unknown as BookshelfPageView

const ANSWERS: Record<string, BookshelfPageView> = {
  [SHELF_REPORT]: BOOKSHELF_REPORT,
  [SHELF_MEMBER]: BOOKSHELF_MEMBER,
  [SHELF_COMPANION]: BOOKSHELF_COMPANION,
}

function noBook(id: string): BookshelfPageView {
  return {
    ...BOOKSHELF_NO_BOOK,
    id,
    next: BOOKSHELF_NO_BOOK.next.map((n) => ({ ...n, study: id })),
  }
}

/** The published content's page as the Bookshelf serves it, cut to a stand-in. */
export const PUBLISHED_STAND_IN = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Published content</title></head>
<body><h1>The published book</h1><p>A stand-in for the published content's page.</p>
<ul class="rail-links"><li><a href="/Bookshelf/${SHELF_COMPANION}/report.pdf">PDF (preview)</a></li><li><a href="/Compare/${SHELF_TWIN}">Compare with the book</a></li></ul></body></html>`

export function createD6Handlers() {
  return [
    http.get(`${API_V2}/studies/:id/bookshelf-page`, ({ params }) => {
      const id = String(params.id)
      return HttpResponse.json(ANSWERS[id] ?? noBook(id))
    }),

    // The Bookshelf's page of the published content; any other report's is
    // answered by the review mock (which follows this one).
    http.get('/Bookshelf/:id', ({ params }) => {
      const id = String(params.id)
      if (id !== SHELF_COMPANION) return undefined
      return new HttpResponse(PUBLISHED_STAND_IN, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })
    }),
  ]
}
