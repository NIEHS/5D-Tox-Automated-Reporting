import { API_V2, getJson } from './client'
import type { ModuleId, SessionKind } from './types'

/**
 * The "Bookshelf" page (D6): a study's own page for its Bookshelf view. The
 * backend is web_routes/v2_bookshelf_page_routes.py (ui_api.bookshelf_page).
 *
 * The Bookshelf itself is kept code: `/Bookshelf/<id>` is the report as NCBI
 * Bookshelf would show it, with its Word document and PDF. This read says
 * what a person needs to read that view knowingly (is it a draft, what stops
 * publishing, how many sections are approved, what is beside it) and renders
 * nothing: the page asks the Bookshelf for the view afterwards.
 */

const enc = encodeURIComponent

export const bookshelfPagePaths = {
  page: (id: string) => `${API_V2}/studies/${enc(id)}/bookshelf-page`,
}

/** What the view is: a draft, a report nothing stops, or the published book. */
export type BookStatus = 'draft' | 'final' | 'published'

/** A step to take elsewhere: the words, the page, and the session whose page it is. */
export interface BookshelfStep {
  say: string
  fix: ModuleId | null
  study: string | null
}

/** One thing that stops publishing, with where it is cleared. */
export interface BookshelfBlock {
  id: string
  say: string
  fix: ModuleId | null
  /** the session whose page clears it */
  study: string
  /** for a report: the study the block was found in ("Rat study") */
  where: string | null
  /** the section it is about, by its title */
  what: string | null
}

export interface BookshelfApproval {
  approved: number
  of: number
  say: string
  /** for a report over several studies: the count by who owns the sections */
  parts: { owner: string; title: string; approved: number; of: number }[]
}

export interface BookshelfNotice {
  status: 'draft' | 'final'
  title: string
  say: string
  /** whether the publish check covers everything publishing needs */
  complete: boolean
  checks: { id: string; say: string }[]
  not_checked_say: string | null
  blocks: BookshelfBlock[]
  approval: BookshelfApproval | null
  approval_unread_say: string | null
  review: BookshelfStep
}

export interface BookshelfDownload {
  format: 'docx' | 'pdf'
  title: string
  /** "Draft", "Final", "As published": as the view is */
  label: string
  status: BookStatus
  url: string
  filename: string
  say: string
}

/** A session beside this one that has a place on the Bookshelf. */
export interface BookshelfRelated {
  role: 'companion' | 'twin'
  /** null when the session is not in the store */
  id: string | null
  say: string
  open_say: string
  /** its view on the Bookshelf; null when it has none */
  url: string | null
  /** the words of the link to its page in the app; null when the app offers none */
  page_say: string | null
}

export interface BookshelfPageView {
  id: string
  kind: SessionKind
  /** what the page shows: the session's book, that it is part of another, the published book, or no book */
  role: 'book' | 'part' | 'published' | 'none'
  say: string
  published: { report: string; date: string | null; nbk?: string | null } | null
  /** what the studies list says of this session and the Bookshelf */
  shelf: { on_shelf: boolean; url: string | null; say: string }
  shelf_url: string
  book: { shown: boolean; id: string | null; url: string | null; prepare_say: string | null }
  status: BookStatus | null
  notice: BookshelfNotice | null
  downloads: BookshelfDownload[]
  related: BookshelfRelated[]
  /** for a study of a report: the report whose book it is part of */
  report: { id: string; on_shelf: boolean; say: string; page_say: string; url: string | null; open_say: string } | null
  /** for a session with no book: where the report comes from */
  next: BookshelfStep[]
  /** what the page does not do, said on it */
  not_built: string[]
}

export function getBookshelfPage(id: string, signal?: AbortSignal): Promise<BookshelfPageView> {
  return getJson<BookshelfPageView>(bookshelfPagePaths.page(id), signal)
}
