/**
 * Who this browser is working as (ADR-0044): the id of a person of the
 * server's list, picked in the header and kept in this browser. The client
 * sends it with every request. Nothing checks it.
 */

const KEY = 'bmdx-person'
const LATER = 'bmdx-person-later'
export const PERSON_HEADER = 'X-Bmdx-Person'

function store(): Storage | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

export const whoIAm = {
  get(): string | null {
    return store()?.getItem(KEY) || null
  },
  set(id: string | null): void {
    if (id) store()?.setItem(KEY, id)
    else store()?.removeItem(KEY)
  },
}

function today(): string {
  return new Date().toISOString().slice(0, 10)
}

/**
 * "Not now" to the question of who is working: it holds for the rest of the
 * day in this browser, in every tab, so that the question is asked once a day
 * at most and not on every page that is opened.
 */
export const askLater = {
  holds(): boolean {
    return store()?.getItem(LATER) === today()
  },
  set(on: boolean): void {
    if (on) store()?.setItem(LATER, today())
    else store()?.removeItem(LATER)
  },
}
