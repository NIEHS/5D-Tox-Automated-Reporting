import { HttpResponse, http } from 'msw'
import { API_V2 } from '../client'
import type { DetailsProblem, Part, Person, ReportDetails, ReportDetailsView } from '../setup'
import type { ErrorEnvelope } from '../types'

/**
 * Report setup (D5, first version). CONSTRUCTED in the backend's shape and
 * words (ui_api.setup): a study that is a report by itself, a report over two
 * studies, a study of that report, and a published book's content. The mock
 * keeps what is saved, checks it as the backend does (a row names its person,
 * a DOI is a DOI), and prints the same lines from it.
 */

const PERSON_FIELDS: ReportDetailsView['person_fields'] = [
  { key: 'name', label: 'Name', help: 'As the report prints it, for example "J.A. Smith".' },
  { key: 'role', label: 'Role', help: 'The person\'s part in the study, for example "Study Scientist". May be left empty.' },
  { key: 'affiliation', label: 'Affiliation', help: 'Where the person works, as the report prints it.' },
  { key: 'contribution', label: 'Contribution', help: 'What the person did, in the words the published reports use.' },
]
const PUBLICATION_FIELDS: ReportDetailsView['publication_fields'] = [
  { key: 'report_number', label: 'Report series number', help: 'The number in the NIEHS Report Series, for example 12. Assigned at publication.' },
  { key: 'doi', label: 'DOI', help: 'For example 10.22427/NIEHS-12. Assigned at publication.' },
  { key: 'report_date', label: 'Publication date', help: 'As the report prints it, for example April 2026.' },
]

export const SETUP_STUDY = 'DTXSID9000001'
export const SETUP_REPORT = 'DTXSID6020430'
export const SETUP_MEMBER = 'DTXSID6020430_rat'
export const SETUP_COMPANION = 'DTXSID6020430_published'

interface Kept {
  role: ReportDetailsView['role']
  parts: Part[]
  whose_say: string | null
  report: string | null
  members: { key: string; id: string }[]
  saved: Required<ReportDetails>
  versions: number
}

const EMPTY = (): Required<ReportDetails> => ({ authors: [], contributors: [], publication: {}, strain_designation: '' })

function start(): Record<string, Kept> {
  return {
    [SETUP_STUDY]: { role: 'study', parts: ['authors', 'contributors', 'publication', 'strain_designation'], whose_say: null, report: null, members: [], saved: EMPTY(), versions: 0 },
    [SETUP_REPORT]: {
      role: 'report',
      parts: ['authors', 'contributors', 'publication'],
      whose_say:
        "This report covers several studies. Its authors, contributors and publication details are stated here. The strain designation is stated on each study's own Report setup page.",
      report: null,
      members: [
        { key: 'rat', id: `${SETUP_REPORT}_rat` },
        { key: 'mouse', id: `${SETUP_REPORT}_mouse` },
      ],
      saved: { ...EMPTY(), authors: [{ name: 'A. Author', role: 'Study Scientist', affiliation: 'NIEHS', contribution: '' }] },
      versions: 0,
    },
    [SETUP_MEMBER]: {
      role: 'member',
      parts: ['strain_designation'],
      whose_say: `This study is part of the report ${SETUP_REPORT}. Only its strain designation is stated here; the authors, contributors and publication details are the report's.`,
      report: SETUP_REPORT,
      members: [],
      saved: EMPTY(),
      versions: 0,
    },
    [SETUP_COMPANION]: {
      role: 'companion',
      parts: [],
      whose_say: "This is the published book's own content. Its authors and publication details are the book's, and are not stated here.",
      report: null,
      members: [],
      saved: EMPTY(),
      versions: 0,
    },
  }
}

let db = start()

/** Forget everything saved in the mock; called between tests. */
export function resetD5Db(): void {
  db = start()
}

function viewOf(id: string, k: Kept): ReportDetailsView {
  const missing: ReportDetailsView['missing'] = []
  if (k.parts.includes('authors') && k.saved.authors.length === 0) missing.push({ part: 'authors', say: "No author is stated: the report's Authors part is empty." })
  if (k.parts.includes('contributors') && k.saved.contributors.length === 0)
    missing.push({ part: 'contributors', say: "No contributor is stated: the report's Contributors part is empty." })
  const line = (p: Person, withRest: boolean) => [p.name, ...(withRest ? [p.role, p.affiliation] : [])].filter(Boolean).join(', ')
  return {
    id,
    role: k.role,
    whose_say: k.whose_say,
    report: k.report,
    members: k.members,
    parts: k.parts,
    details: Object.fromEntries(Object.entries(k.saved).filter(([part]) => k.parts.includes(part as Part))),
    printed: {
      authors: k.saved.authors.map((p) => line(p, true)),
      contributors: k.saved.contributors.map((p) => (p.role ? `${p.name} — ${p.role}` : p.name)),
      publication: [
        { key: 'report_number', label: 'Report Series Number', value: k.saved.publication.report_number ?? null },
        { key: 'doi', label: 'DOI', value: k.saved.publication.doi ?? null },
        { key: 'report_date', label: 'Publication Date', value: k.saved.publication.report_date ?? null },
      ],
    },
    missing,
    stated: k.versions > 0,
    earlier_versions: Math.max(0, k.versions - 1),
    person_fields: PERSON_FIELDS,
    publication_fields: PUBLICATION_FIELDS,
    strain_help: "The supplier's designation of the animals' strain, as the report's title prints it in parentheses, for example (Hsd:Sprague Dawley® SD®).",
    acts: { save: k.parts.length > 0 ? { allowed: true, say: null } : { allowed: false, say: k.whose_say } },
    not_built:
      "Which sections the report has is stated on the Report definition page, not here. The report's layout styles and its saved views are not set in this interface yet.",
    say: k.parts.length === 0 ? (k.whose_say ?? '') : missing.length > 0 ? missing.map((m) => m.say).join(' ') : "The report's details are stated.",
  }
}

function refusal(code: string, status: number, say: string, details: Record<string, unknown> = {}): Response {
  const body: ErrorEnvelope = { error: { code, status, message: say, say, fix: null, details } }
  return HttpResponse.json(body, { status })
}

function check(given: ReportDetails, parts: Part[]): { stated: ReportDetails; problems: DetailsProblem[] } {
  const stated: ReportDetails = {}
  const problems: DetailsProblem[] = []
  for (const roster of ['authors', 'contributors'] as const) {
    if (!parts.includes(roster)) continue
    const rows = (given[roster] ?? []).filter((p) => Object.values(p).some((v) => (v ?? '').trim()))
    rows.forEach((p, i) => {
      if (!(p.name ?? '').trim()) problems.push({ part: roster, row: i, field: 'name', say: `Row ${i + 1} of the ${roster} names no person.` })
    })
    stated[roster] = rows
  }
  if (parts.includes('publication')) {
    const pub = { ...(given.publication ?? {}) }
    if (pub.doi) {
      pub.doi = pub.doi.replace(/^https?:\/\/(dx\.)?doi\.org\//i, '')
      if (!/^10\.\d{4,9}\/\S+$/.test(pub.doi)) {
        problems.push({
          part: 'publication',
          row: null,
          field: 'doi',
          say: `"${pub.doi}" is not a DOI. A DOI begins with "10.", then the publisher's number, a slash and the item, for example 10.22427/NIEHS-12.`,
        })
      }
    }
    stated.publication = pub
  }
  if (parts.includes('strain_designation')) stated.strain_designation = (given.strain_designation ?? '').trim()
  return { stated, problems }
}

export function createD5Handlers() {
  const kept = (id: string): Kept => (db[id] ??= { ...start()[SETUP_STUDY]!, saved: EMPTY() })
  return [
    http.get(`${API_V2}/studies/:id/report-details`, ({ params }) => {
      const id = String(params.id)
      return HttpResponse.json(viewOf(id, kept(id)))
    }),

    http.put(`${API_V2}/studies/:id/report-details`, async ({ params, request }) => {
      const id = String(params.id)
      const k = kept(id)
      if (k.parts.length === 0) {
        return refusal('read_only_session', 409, "This is the published book's own content, made by a tool. It can't be changed or deleted here.")
      }
      const { stated, problems } = check((await request.json()) as ReportDetails, k.parts)
      if (problems.length > 0) {
        const said = problems.map((p) => p.say).join(' ')
        return refusal('report_details_invalid', 422, `The details were not saved: ${said}`, { problems: said, items: problems })
      }
      const before = JSON.stringify(k.saved)
      k.saved = { ...k.saved, ...stated }
      const changed = JSON.stringify(k.saved) !== before
      if (changed) k.versions += 1
      return HttpResponse.json({
        id,
        changed,
        say: changed ? 'Saved. The report prints these from now on.' : 'Nothing was changed.',
        view: viewOf(id, k),
      })
    }),
  ]
}
