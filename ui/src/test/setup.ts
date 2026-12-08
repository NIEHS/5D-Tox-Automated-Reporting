import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { resetMockDb } from '../api/mocks/handlers'
import { TEST_PERSON } from '../api/mocks/people'
import { whoIAm } from '../api/whoIAm'
import { server } from '../api/mocks/node'

// A page's first render takes over a second when every test file runs at
// once (the first test of a file loads the whole application): the wait for
// what a page shows allows for that. A thing that never appears still fails.
configure({ asyncUtilTimeout: 5000 })

// antd needs these, which jsdom lacks.
if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList
}
if (!('ResizeObserver' in window)) {
  class RO {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  ;(window as unknown as { ResizeObserver: typeof RO }).ResizeObserver = RO
}
// antd measures the scrollbar with getComputedStyle on pseudo-elements, which jsdom does not support.
const gcs = window.getComputedStyle.bind(window)
window.getComputedStyle = (elt: Element) => gcs(elt)

// A request no handler answers fails the test: every call must be in the contract.
// Every test works as a person who is on the list, so no page asks who is working (ADR-0044).
beforeAll(() => whoIAm.set(TEST_PERSON.id))
beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  server.resetHandlers()
  resetMockDb()
  whoIAm.set(TEST_PERSON.id)
})
afterAll(() => server.close())
