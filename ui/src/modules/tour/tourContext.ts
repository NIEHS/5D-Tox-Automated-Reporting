import { createContext, useContext } from 'react'

/** What the app's pages may ask of the tour: start it, and whether it is running. */
export interface TourControl {
  /** open the tour's first question (which study to walk through) */
  begin: () => void
  running: boolean
}

export const TourContext = createContext<TourControl>({ begin: () => undefined, running: false })

export function useTour(): TourControl {
  return useContext(TourContext)
}

/** The study whose page is open, read from the address; null outside a study. */
export function studyOfPath(pathname: string): string | null {
  const found = /^\/studies\/([^/]+)/.exec(pathname)
  if (!found || found[1] === 'new') return null
  return decodeURIComponent(found[1] as string)
}

/** How long a stop waits for its control to appear on the page, in milliseconds. */
export const WAIT_FOR_CONTROL = 4000
