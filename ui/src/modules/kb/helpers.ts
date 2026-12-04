import type { ApiError } from '../../api/errors'
import type { ErrorBody } from '../../api/types'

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

/** A date and time in the person's locale; the text itself when it is not a time. */
export function when(iso: string | null): string | null {
  if (!iso) return null
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return iso
  // A day alone (an older record) is shown as a day, in the calendar it was written in.
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) return new Date(t).toLocaleDateString(undefined, { dateStyle: 'medium', timeZone: 'UTC' })
  return new Date(t).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

/** A knowledge base's page, at a tab, with what the tab is asked for. */
export function kbRoute(name: string, params: Record<string, string | number | boolean | undefined> = {}): string {
  const q = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== '') q.set(key, String(value))
  const tail = q.toString()
  return `/knowledge-bases/${encodeURIComponent(name)}${tail ? `?${tail}` : ''}`
}
