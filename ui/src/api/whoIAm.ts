/**
 * Who this browser is working as (ADR-0044): the id of a person of the
 * server's list, picked in the header and kept in this browser. The client
 * sends it with every request. Nothing checks it.
 */

const KEY = 'bmdx-person'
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
