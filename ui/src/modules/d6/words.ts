import type { BookStatus } from '../../api/bookshelfPage'

/** The Bookshelf page's own words; everything about a study is the backend's. */

export const TITLE = 'Bookshelf'
export const LEDE =
  'The report as NCBI Bookshelf would show it, with what is needed to read it knowingly: whether it is a draft, what stops publishing, and the published book beside it.'

export const READ_FAILED = 'The Bookshelf page could not be read'

export const STATUS_TAG: Record<BookStatus, { text: string; color: string }> = {
  draft: { text: 'Draft', color: 'gold' },
  final: { text: 'Final', color: 'green' },
  published: { text: 'Published book', color: 'blue' },
}

export const BLOCKS_TITLE = 'What stops publishing'
export const CHECKED_TITLE = 'What the check for publishing looked at'
export const APPROVAL_TITLE = 'Sections approved'

export const VIEW_TITLE = 'The Bookshelf view'
export const FRAME_TITLE = 'The report as the Bookshelf shows it'
export const OPEN_NEW_TAB = 'Open in a new tab'
export const WHOLE_SHELF = 'The whole Bookshelf'
export const PREPARING = 'The Bookshelf is preparing the view.'
export const VIEW_NOT_SHOWN = 'The Bookshelf did not show the view'
export const AGAIN = 'Try again'

export const DOWNLOADS_TITLE = 'Downloads of this view'
export const DOWNLOADS_WHY = 'Each opens in a new tab and is saved by the browser. If one cannot be made, the tab says why.'

export const RELATED_TITLE = 'Beside this report'
export const NO_BOOK_TITLE = 'There is no Bookshelf view to show'
export const NOT_BUILT_TITLE = 'Not on this page'
