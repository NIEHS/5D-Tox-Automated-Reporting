import { useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'

/**
 * The page's address as what a tab is asked for, with changes that never
 * lose one another.
 *
 * A change is worked out from the address as it will be, not as the last
 * render saw it: two changes made before the page has drawn the first (a
 * filter ticked, then a column chosen, in quick succession) both take
 * effect. `change` is given the parameters to edit in place.
 */
export function useAddress(): [URLSearchParams, (edit: (next: URLSearchParams) => void) => void] {
  const [params, setParams] = useSearchParams()
  const pending = useRef(params)
  useEffect(() => {
    pending.current = params
  }, [params])
  const change = (edit: (next: URLSearchParams) => void) => {
    const next = new URLSearchParams(pending.current)
    edit(next)
    pending.current = next
    setParams(next)
  }
  return [params, change]
}

/** Keep only the tab: every filter of it is dropped. */
export function only(tab: string): (next: URLSearchParams) => void {
  return (next) => {
    for (const key of [...next.keys()]) next.delete(key)
    next.set('tab', tab)
  }
}
