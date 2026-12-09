/**
 * How a count and a recorded time are written, in one place.
 *
 * Counts are grouped the American way (1,234) on every page. A time is shown
 * to the minute; which calendar and clock words it uses is the caller's
 * `locale` (the pages do not yet agree on one: some follow the reader's
 * browser, some are American).
 */

/** A whole number with its thousands grouped: 1,234. */
export function count(n: number): string {
  return n.toLocaleString('en-US')
}

/** A count with its noun: "1 paper", "1,234 papers". `many` when adding an s is not the plural. */
export function plural(n: number, one: string, many = `${one}s`): string {
  return `${count(n)} ${n === 1 ? one : many}`
}

interface WhenOptions {
  /** the locale of the words; the reader's own when not given */
  locale?: string
  /** what stands for no time at all */
  absent?: string
  /** what stands for a text that is not a time; the text as recorded when not given */
  unreadable?: string
}

/** A recorded time as a person reads it: the date in words and the time to the minute. */
export function formatWhen(at: string | null | undefined, { locale, absent = '', unreadable }: WhenOptions = {}): string {
  if (!at) return absent
  const t = Date.parse(at)
  if (Number.isNaN(t)) return unreadable ?? at
  return new Date(t).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' })
}
