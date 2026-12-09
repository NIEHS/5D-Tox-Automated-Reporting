import type { TourStop } from './stops'

/** Where a stop stands in its digression: its place, the digression's length, and the stop after it. */
export interface Side {
  name: string
  n: number
  of: number
  after: number | null
}

/** The digression the stop at `i` belongs to, or null when it is on the main path. */
export function sideOf(stops: readonly TourStop[], i: number): Side | null {
  const name = stops[i]?.digression
  if (!name) return null
  let first = i
  while (first > 0 && stops[first - 1]?.digression === name) first -= 1
  let last = i
  while (last + 1 < stops.length && stops[last + 1]?.digression === name) last += 1
  return { name, n: i - first + 1, of: last - first + 1, after: last + 1 < stops.length ? last + 1 : null }
}
