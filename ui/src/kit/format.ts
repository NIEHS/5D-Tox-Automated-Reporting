/**
 * How a count and a recorded time are written, in one place.
 *
 * Counts, dates and times are American on every page, whatever the reader's
 * browser is set to (the maintainer, 2026-12-10): 1,234 and "Dec 9, 2026,
 * 2:03 PM". A time is shown to the minute, in the reader's own time zone.
 */

/** A whole number with its thousands grouped: 1,234. */
export function count(n: number): string {
  return n.toLocaleString(LOCALE)
}

/** A count with its noun: "1 paper", "1,234 papers". `many` when adding an s is not the plural. */
export function plural(n: number, one: string, many = `${one}s`): string {
  return `${count(n)} ${n === 1 ? one : many}`
}

/** The one locale of everything a person reads here. */
export const LOCALE = 'en-US'

interface WhenOptions {
  /** what stands for no time at all */
  absent?: string
  /** what stands for a text that is not a time; the text as recorded when not given */
  unreadable?: string
}

/** A recorded time as a person reads it: the date in words and the time to the minute. */
export function formatWhen(at: string | null | undefined, { absent = '', unreadable }: WhenOptions = {}): string {
  if (!at) return absent
  const t = Date.parse(at)
  if (Number.isNaN(t)) return unreadable ?? at
  return new Date(t).toLocaleString(LOCALE, { dateStyle: 'medium', timeStyle: 'short' })
}

/** A recorded day as a person reads it: "Dec 9, 2026". `utc`: a day written without a time, shown as written. */
export function formatDay(at: string | null | undefined, { absent = '', unreadable, utc = false }: WhenOptions & { utc?: boolean } = {}): string {
  if (!at) return absent
  const t = Date.parse(at)
  if (Number.isNaN(t)) return unreadable ?? at
  return new Date(t).toLocaleDateString(LOCALE, { dateStyle: 'medium', ...(utc ? { timeZone: 'UTC' } : {}) })
}
