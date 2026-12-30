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
  name: (id: string) => `${API_V2}/people/${enc(id)}/name`,
  admin: () => `${API_V2}/admin/people`,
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

/** A person as the page that manages the people shows them: with what the studies record of each. */
export interface ManagedPerson extends Person {
  added_at?: string
  /** the steps assigned to the person, over every study */
  assigned: number
  assigned_in: string[]
  /** the acts recorded under the person, over every study */
  acts: number
  last_at: string | null
  /** no study's record names the person, so the name can be taken off the list */
  removable: boolean
}

export interface ManagedPeople {
  say: string
  people: ManagedPerson[]
}

export function getManagedPeople(signal?: AbortSignal): Promise<ManagedPeople> {
  return getJson<ManagedPeople>(peoplePaths.admin(), signal)
}

export function renamePerson(id: string, name: string) {
  return sendJson<{ ok: boolean; person: Person; say: string }>('PUT', peoplePaths.name(id), { name })
}

export function removePerson(id: string) {
  return sendJson<{ ok: boolean; person: Person; say: string }>('DELETE', peoplePaths.person(id))
}

export function getResponsibilities(id: string, signal?: AbortSignal): Promise<Responsibilities> {
  return getJson<Responsibilities>(peoplePaths.responsibilities(id), signal)
}

export function assignStep(id: string, step: string, person: string | null) {
  return sendJson<{ ok: boolean; say: string }>('PUT', peoplePaths.step(id, step), { person })
}
