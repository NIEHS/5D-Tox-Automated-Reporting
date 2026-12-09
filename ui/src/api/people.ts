import { API_V2, getJson, sendJson } from './client'

/**
 * People, assignments and the record of acts (ADR-0044). The backend is
 * web_routes/v2_people_routes.py (ui_api.people).
 *
 * Rudimentary on purpose: a person picks their name (kept in this browser,
 * sent with every request by the client) and an assignment stops nobody.
 * People are always kept track of; the `enabled` the answers still carry is
 * always true.
 */

const enc = encodeURIComponent

export const peoplePaths = {
  people: () => `${API_V2}/people`,
  person: (id: string) => `${API_V2}/people/${enc(id)}`,
  responsibilities: (id: string) => `${API_V2}/studies/${enc(id)}/responsibilities`,
  step: (id: string, step: string) => `${API_V2}/studies/${enc(id)}/responsibilities/${enc(step)}`,
}

export interface Person {
  id: string
  name: string
  active?: boolean
}

export interface PeopleState {
  enabled: boolean
  say: string
  people: Person[]
  /** who the server took this request to be from */
  me: { id: string; name: string } | null
}

export interface Act {
  at: string
  person: { id: string; name: string } | null
  step: string | null
  act: string
  /** what the act was about: the file, the section, the reference */
  about?: { kind: string; name: string }[]
}

export interface Step {
  key: string
  kind: 'build' | 'approve'
  title: string
  say: string
  /** the study page the step is done on (its slug), null when it has none */
  page: string | null
  assigned: { id: string; name: string; active: boolean; at?: string | null } | null
  acts: number
  last: Act | null
  done_by: { id: string | null; name: string | null; acts: number }[]
  /** acts by someone other than the assigned person */
  by_others: number
  state_say: string
}

export interface Responsibilities {
  id: string
  enabled: boolean
  say: string
  what_say?: string
  identity_say?: string
  me?: { id: string; name: string } | null
  people?: Person[]
  steps: Step[]
  acts: Act[]
  acts_total?: number
}

export function getPeople(signal?: AbortSignal): Promise<PeopleState> {
  return getJson<PeopleState>(peoplePaths.people(), signal)
}

export function addPerson(name: string) {
  return sendJson<{ ok: boolean; person: Person; say: string }>('POST', peoplePaths.people(), { name })
}

export function setPersonActive(id: string, active: boolean) {
  return sendJson<{ ok: boolean; person: Person; say: string }>('PUT', peoplePaths.person(id), { active })
}

export function getResponsibilities(id: string, signal?: AbortSignal): Promise<Responsibilities> {
  return getJson<Responsibilities>(peoplePaths.responsibilities(id), signal)
}

export function assignStep(id: string, step: string, person: string | null) {
  return sendJson<{ ok: boolean; say: string }>('PUT', peoplePaths.step(id, step), { person })
}
