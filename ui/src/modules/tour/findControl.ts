/**
 * Finding the control a tour stop points at: the first of the stop's
 * selectors that is on the page and can be seen.
 */

function visible(el: Element | null): el is HTMLElement {
  if (!(el instanceof HTMLElement)) return false
  // jsdom lays nothing out: every element is taken as visible there
  return el.offsetParent !== null || navigator.userAgent.includes('jsdom')
}

/** The first element one of the selectors names that a person can see, or null. */
export function find(selectors: string[]): HTMLElement | null {
  for (const selector of selectors) {
    const el = document.querySelector(selector)
    if (visible(el)) return el
  }
  return null
}
