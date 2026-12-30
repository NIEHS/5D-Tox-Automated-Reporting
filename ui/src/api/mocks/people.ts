import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { Act, ManagedPeople, PeopleState, Person, Responsibilities, Role, RoleRequest, Step } from '../people'
import { refusal } from './respond'

/**
 * People, assignments and acts (ADR-0044). Every test starts with one person
 * on the list, whom the test setup has picked (`TEST_PERSON`), so no page asks
 * who is working; a test of the people pages sets its own list. The mock keeps
 * what a test adds and assigns and answers in the backend's words
 * (ui_api.people).
 */

const STEPS: Pick<Step, 'key' | 'kind' | 'title' | 'say' | 'page'>[] = [
  { key: 'facts', kind: 'build', page: 'facts', title: 'State the study facts', say: 'The species, the design, the dosing and the details the Methods print.' },
  { key: 'process', kind: 'build', page: 'process', title: 'Run the analysis', say: 'Process: the statistics, the benchmark doses, the tables and the draft text.' },
  { key: 'sections', kind: 'approve', page: 'review', title: 'Approve the sections', say: 'Reading each section and approving it, reopening it, or bringing back a version.' },
]
/** The person every test works as unless it says otherwise (src/test/setup.ts). */
export const TEST_PERSON: Person = { id: 'p0', name: 'Test Person', active: true }
const IDENTITY_SAY = 'A person says who they are by picking their name at the top of the page. Nothing checks it: this keeps track, it does not protect.'

const START_ROLES: Role[] = [
  { id: 'administrator', name: 'Administrator', say: 'Manages the people and the roles, and may work on every step.', admin: true, steps: STEPS.map((s) => s.key) },
  { id: 'study-conduct', name: 'Study conduct', say: 'The facts of the study as the protocol states them.', admin: false, steps: ['facts'] },
]
let roles: Role[] = START_ROLES.map((r) => ({ ...r }))
let held: Record<string, string[]> = {}
let requestTo: string[] = []
let asked: Record<string, RoleRequest> = {}
const requestSay = (r: RoleRequest) => (r.mailed ? `A request for a role was sent to the administrators (${r.at}), naming ${r.name}.` : `A request for a role is recorded (${r.at}). No message could be sent: ${r.why_not}.`)
const rolesOf = (id: string | undefined) => roles.filter((r) => id && (held[id] ?? []).includes(r.id))
const inForce = () => people.some((p) => p.active !== false && rolesOf(p.id).length > 0)
const admins = () => people.filter((p) => p.active !== false && rolesOf(p.id).some((r) => r.admin))
const mayManage = (request: Request) => admins().length === 0 || admins().some((p) => p.id === request.headers.get('x-bmdx-person'))
const adminsOnly = () => refusal('administrators_only', 403, `Nothing was changed: the people and the roles are managed by an administrator (${admins().map((p) => p.name).join(', ')}).`)

let people: Person[] = [TEST_PERSON]
let assigned: Record<string, string> = {}
let acts: Act[] = []

export function resetPeopleDb() {
  people = [TEST_PERSON]
  assigned = {}
  acts = []
  roles = START_ROLES.map((r) => ({ ...r }))
  held = {}
  requestTo = []
  asked = {}
}

/** Set the list of people and the acts a test starts from. */
export function peopleOn(start: { people?: Person[]; acts?: Act[]; held?: Record<string, string[]> } = {}) {
  people = (start.people ?? []).map((p) => ({ active: true, ...p }))
  acts = start.acts ?? []
  held = start.held ?? {}
  requestTo = []
  asked = {}
}

function me(request: Request) {
  const who = people.find((p) => p.id === request.headers.get('x-bmdx-person') && p.active !== false)
  return who ? { id: who.id, name: who.name } : null
}

function view(id: string, request: Request): Responsibilities {
  const steps: Step[] = STEPS.map((s) => {
    const mine = acts.filter((a) => a.step === s.key)
    const who = people.find((p) => p.id === assigned[s.key])
    const by = new Map<string | null, { id: string | null; name: string | null; acts: number }>()
    for (const a of mine) {
      const key = a.person?.id ?? null
      const entry = by.get(key) ?? { id: key, name: a.person?.name ?? null, acts: 0 }
      entry.acts += 1
      by.set(key, entry)
    }
    const others = who ? [...by.values()].filter((d) => d.id !== who.id).reduce((n, d) => n + d.acts, 0) : 0
    const asking = me(request)
    const allowed = !inForce() || rolesOf(asking?.id).some((r) => r.admin || r.steps.includes(s.key))
    const within = people.filter((p) => p.active !== false && rolesOf(p.id).some((r) => r.admin || r.steps.includes(s.key))).map((p) => p.name)
    return {
      ...s,
      mine: { allowed, say: allowed ? null : `Nothing was changed: \u201c${s.title}\u201d is not within the roles of ${asking?.name ?? 'nobody'}.` },
      within,
      assigned: who ? { id: who.id, name: who.name, active: who.active !== false } : null,
      acts: mine.length,
      last: mine[mine.length - 1] ?? null,
      done_by: [...by.values()],
      by_others: others,
      state_say: who ? `Assigned to ${who.name}.` : 'Assigned to nobody.',
    }
  })
  const open = steps.filter((s) => !s.assigned).length
  return {
    id,
    enabled: true,
    what_say: 'Each step of building and approving the report can be assigned to a person. An assignment says who is expected to do the step; it stops nobody.',
    identity_say: IDENTITY_SAY,
    say: open ? `${open} of ${steps.length} steps are assigned to nobody.` : 'Every step is assigned.',
    me: me(request),
    people: people.filter((p) => p.active !== false),
    steps,
    acts: [...acts].reverse(),
    acts_total: acts.length,
  }
}

export function createPeopleHandlers() {
  return [
    http.get(`${API_V2}/people`, ({ request }) => {
      const who = me(request)
      const sees = !inForce() || rolesOf(who?.id).length > 0
      const mine = who ? asked[who.id] : undefined
      const reading = {
        allowed: sees,
        code: sees ? null : who ? 'no_role_yet' : 'no_name_picked',
        say: sees ? null : who ? `${who.name} holds no role yet, so nothing can be seen or changed under this name. An administrator gives the roles.` : 'No name is picked at the top of the page.',
        request: !sees && mine ? { ...mine, say: requestSay(mine) } : null,
      }
      const state: PeopleState = { enabled: true, say: IDENTITY_SAY, people, me: who, roles_in_force: inForce(), my_roles: rolesOf(who?.id).map((r) => r.name), may_manage: mayManage(request), reading }
      return HttpResponse.json(state)
    }),
    http.post(`${API_V2}/people`, async ({ request }) => {
      const { name } = (await request.json()) as { name: string }
      if (people.some((p) => p.name.toLowerCase() === name.trim().toLowerCase())) return refusal('person_exists', 409, 'That name is already on the list.')
      const person = { id: `p${people.length + 1}`, name: name.trim(), active: true }
      people = [...people, person]
      return HttpResponse.json({ ok: true, person, say: `${person.name} is on the list.` })
    }),
    http.put(`${API_V2}/people/:person`, async ({ params, request }) => {
      const { active } = (await request.json()) as { active: boolean }
      people = people.map((p) => (p.id === params.person ? { ...p, active } : p))
      return HttpResponse.json({ ok: true, person: people.find((p) => p.id === params.person), say: 'Recorded.' })
    }),
    http.post(`${API_V2}/people/role-request`, ({ request }) => {
      const who = me(request)
      if (!who) return refusal('no_name_picked', 403, 'No name is picked at the top of the page.')
      const made: RoleRequest = asked[who.id] ?? { at: '2026-12-30T12:00:00Z', name: who.name, to: requestTo, mailed: requestTo.length > 0, why_not: requestTo.length ? null : 'no address is stated on the Admin page' }
      asked = { ...asked, [who.id]: made }
      return HttpResponse.json({ ok: true, request: { ...made, say: requestSay(made) }, say: requestSay(made) })
    }),
    http.put(`${API_V2}/admin/role-request-addresses`, async ({ request }) => {
      if (!mayManage(request)) return adminsOnly()
      const given = ((await request.json()) as { addresses: string[] }).addresses.map((a) => a.trim()).filter(Boolean)
      const bad = given.find((a) => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(a))
      if (bad) return refusal('address_invalid', 422, 'That is not an email address. Nothing was saved.')
      requestTo = given
      return HttpResponse.json({ ok: true, addresses: given, say: given.length ? `A request for a role is sent to: ${given.join(', ')}.` : 'No address is stated: a request for a role is recorded and not sent.' })
    }),
    http.put(`${API_V2}/people/:person/roles`, async ({ params, request }) => {
      if (!mayManage(request)) return adminsOnly()
      const given = ((await request.json()) as { roles: string[] }).roles
      if (!inForce() && given.length && !roles.some((r) => r.admin && given.includes(r.id)))
        return refusal('first_role_is_administrator', 409, 'Nothing was changed: nobody holds a role yet, and the first role given is one that manages the people and the roles (Administrator).')
      held = { ...held, [String(params.person)]: given }
      const who = people.find((p) => p.id === params.person)
      const names = rolesOf(who?.id).map((r) => r.name)
      return HttpResponse.json({ ok: true, say: names.length ? `${who?.name} holds: ${names.join(', ')}.` : `${who?.name} holds no role.` })
    }),
    http.post(`${API_V2}/admin/roles`, async ({ request }) => {
      if (!mayManage(request)) return adminsOnly()
      const body = (await request.json()) as { name: string; steps: string[]; admin: boolean }
      if (roles.some((r) => r.name.toLowerCase() === body.name.trim().toLowerCase())) return refusal('role_exists', 409, 'There is already a role of that name.')
      const role: Role = { id: `r${roles.length + 1}`, name: body.name.trim(), say: '', admin: Boolean(body.admin), steps: body.steps ?? [] }
      roles = [...roles, role]
      return HttpResponse.json({ ok: true, role, say: `The role ${role.name} is on the list.` })
    }),
    http.put(`${API_V2}/admin/roles/:role`, async ({ params, request }) => {
      if (!mayManage(request)) return adminsOnly()
      const change = (await request.json()) as Partial<Role>
      roles = roles.map((r) => (r.id === params.role ? { ...r, ...Object.fromEntries(Object.entries(change).filter(([, v]) => v != null)) } : r))
      const role = roles.find((r) => r.id === params.role)
      return HttpResponse.json({ ok: true, role, say: `The role ${role?.name} is changed.` })
    }),
    http.delete(`${API_V2}/admin/roles/:role`, ({ params, request }) => {
      if (!mayManage(request)) return adminsOnly()
      const role = roles.find((r) => r.id === params.role)
      roles = roles.filter((r) => r.id !== params.role)
      return HttpResponse.json({ ok: true, role, say: `The role ${role?.name} is no longer on the list. Whoever held it no longer does.` })
    }),
    http.get(`${API_V2}/admin/people`, ({ request }) => {
      const answer: ManagedPeople = {
        roles: roles.map((r) => ({ ...r, held_by: Object.values(held).filter((mine) => mine.includes(r.id)).length })),
        roles_say: 'A role is a set of steps a person may work on.',
        steps: STEPS.map((s) => ({ key: s.key, title: s.title, kind: s.kind })),
        in_force: inForce(),
        force_say: inForce() ? 'The roles are in force: a change to a step is made by a person whose roles it is within.' : 'The roles are not in force: nobody active holds one, so anybody may work on any step.',
        may_manage: mayManage(request),
        request_to: requestTo,
        mail_set_up: true,
        mail_say: 'A person who picks a name that holds no role sees nothing, and a request for a role is sent to these addresses, naming the person.',
        say: 'Everyone on the list, with what the studies record of each.',
        people: people.map((p) => {
          const mine = acts.filter((a) => a.person?.id === p.id)
          const steps = Object.values(assigned).filter((id) => id === p.id).length
          return { ...p, roles: held[p.id] ?? [], asked: (held[p.id] ?? []).length ? null : (asked[p.id] ?? null), added_at: '2026-12-08T10:00:00Z', assigned: steps, assigned_in: steps ? ['DTXSID9000001'] : [], acts: mine.length, last_at: mine[mine.length - 1]?.at ?? null, removable: !mine.length && !steps }
        }),
      }
      return HttpResponse.json(answer)
    }),
    http.put(`${API_V2}/people/:person/name`, async ({ params, request }) => {
      const name = ((await request.json()) as { name: string }).name.trim().replace(/\s+/g, ' ')
      if (!name) return refusal('person_name_missing', 422, 'A person has a name. Type the name, then add.')
      if (people.some((p) => p.id !== params.person && p.name.toLowerCase() === name.toLowerCase())) return refusal('person_exists', 409, 'That name is already on the list.')
      people = people.map((p) => (p.id === params.person ? { ...p, name } : p))
      return HttpResponse.json({ ok: true, person: people.find((p) => p.id === params.person), say: `The name is now ${name}.` })
    }),
    http.delete(`${API_V2}/people/:person`, ({ params }) => {
      const who = people.find((p) => p.id === params.person)
      if (!who) return refusal('person_unknown', 404, 'There is no such person on the list.')
      if (acts.some((a) => a.person?.id === who.id) || Object.values(assigned).includes(who.id))
        return refusal('person_recorded', 409, 'A study\u2019s record names this person, so the name stays on the list. It can be set aside.')
      people = people.filter((p) => p.id !== who.id)
      return HttpResponse.json({ ok: true, person: who, say: `${who.name} is no longer on the list.` })
    }),
    http.get(`${API_V2}/studies/:id/responsibilities`, ({ params, request }) => HttpResponse.json(view(String(params.id), request))),
    http.put(`${API_V2}/studies/:id/responsibilities/:step`, async ({ params, request }) => {
      const { person } = (await request.json()) as { person: string | null }
      if (person) assigned[String(params.step)] = person
      else delete assigned[String(params.step)]
      return HttpResponse.json({ ok: true, say: 'Recorded.' })
    }),
  ]
}
