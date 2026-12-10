import type { ApiError } from '../../api/errors'
import type { ErrorBody } from '../../api/types'
import { formatDay, formatWhen } from '../../kit/format'

export function queryRoute(name: string): string {
  return `/crawl-queries/${encodeURIComponent(name)}`
}

/**
 * A refusal as these pages show it: the pages are where a crawl query or a
 * knowledge base is put right, so the refusal points nowhere else.
 */
export function here(error: ApiError): ErrorBody {
  return { ...error.body, fix: null }
}

/** A date and time as a person reads them; the text itself when it is not a time. */
export function when(iso: string | null): string | null {
  if (!iso) return null
  // A day alone (an older record) is shown as a day, in the calendar it was written in.
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) return formatDay(iso, { utc: true })
  return formatWhen(iso)
}

/** A knowledge base's page, at a tab, with what the tab is asked for (the kit's, so a study's pages can link here too). */
export { knowledgeBaseRoute as kbRoute } from '../../kit/modules'
