import { ArrowDownOutlined, ArrowUpOutlined, DeleteOutlined, PlusOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Input, Select, Skeleton, Space, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../api/errors'
import {
  saveReportDetails,
  type DetailsProblem,
  type Person,
  type PersonKey,
  type PublicationKey,
  type ReportDetails,
  type ReportDetailsView,
  type Roster,
} from '../../api/setup'
import { moduleRoute, studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useReportDetails } from './queries'
import {
  DISCARD,
  LEDE,
  NOTHING_TO_SAVE,
  NOT_BUILT_TITLE,
  PICK_PERSON,
  PICK_PERSON_WHY,
  PRINTED_TITLE,
  PRINTED_WHY,
  PUBLICATION_TITLE,
  PUBLICATION_WHY,
  ROSTER_WORDS,
  SAVE,
  TITLE,
  TO_BE_ASSIGNED,
  UNSAVED,
} from './words'

/**
 * D5 "Report setup", first version: who wrote the report and how it is
 * published.
 *
 * A person types the authors, the contributors, the publication details and
 * the strain designation of the title. Which of them the session states (a
 * report over several studies: the people and the publication; each of its
 * studies: its strain designation), what is wrong with a save and where, and
 * the lines the report prints from what is on record are the backend's
 * (GET and PUT /api/v2/studies/{id}/report-details). The save is whole or
 * not at all.
 */

const BLANK: Person = { name: '', role: '', affiliation: '', contribution: '' }

function rosterOf(details: ReportDetails, roster: Roster): Person[] {
  return (details[roster] ?? []).map((p) => ({ ...BLANK, ...p }))
}

/** What the form holds, in the shape the backend takes; rows with nothing in them left out. */
function asDetails(form: ReportDetails, parts: string[]): ReportDetails {
  const out: ReportDetails = {}
  for (const roster of ['authors', 'contributors'] as const) {
    if (parts.includes(roster)) out[roster] = rosterOf(form, roster).filter((p) => Object.values(p).some((v) => v.trim()))
  }
  if (parts.includes('publication')) {
    out.publication = Object.fromEntries(Object.entries(form.publication ?? {}).filter(([, v]) => (v ?? '').trim()))
  }
  return out
}

function same(a: ReportDetails, b: ReportDetails): boolean {
  const norm = (d: ReportDetails) =>
    JSON.stringify({
      authors: (d.authors ?? []).map((p) => [p.name, p.role, p.affiliation, p.contribution].map((v) => (v ?? '').trim())),
      contributors: (d.contributors ?? []).map((p) => [p.name, p.role, p.affiliation, p.contribution].map((v) => (v ?? '').trim())),
      publication: ['report_number', 'doi', 'report_date'].map((k) => ((d.publication ?? {})[k as PublicationKey] ?? '').trim()),
    })
  return norm(a) === norm(b)
}

function RosterCard({
  roster,
  view,
  rows,
  problems,
  disabled,
  onChange,
}: {
  roster: Roster
  view: ReportDetailsView
  rows: Person[]
  problems: DetailsProblem[]
  disabled: boolean
  onChange: (rows: Person[]) => void
}) {
  const words = ROSTER_WORDS[roster]
  const mine = problems.filter((p) => p.part === roster)
  const set = (i: number, key: PersonKey, value: string) => onChange(rows.map((r, j) => (j === i ? { ...r, [key]: value } : r)))
  const move = (i: number, by: number) => {
    const next = [...rows]
    const [row] = next.splice(i, 1)
    next.splice(i + by, 0, row!)
    onChange(next)
  }
  // the people of other reports who are not on this list yet: this roster's first
  const listed = new Set(rows.map((r) => r.name.trim().toLowerCase()))
  const elsewhere = (view.people_elsewhere ?? [])
    .filter((p) => !listed.has(p.name.trim().toLowerCase()))
    .sort((a, b) => Number(b.roster === roster) - Number(a.roster === roster))
    .filter((p, i, all) => all.findIndex((q) => q.name.toLowerCase() === p.name.toLowerCase()) === i)
  return (
    <Card size="small" title={words.title} data-testid={`roster-${roster}`}>
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {rows.length === 0 ? (
          <Typography.Text type="secondary" data-testid={`none-${roster}`}>
            {words.none}
          </Typography.Text>
        ) : (
          <>
            <Typography.Text type="secondary">{words.order}</Typography.Text>
            <div style={{ display: 'grid', gridTemplateColumns: '28px repeat(4, minmax(120px, 1fr)) 104px', gap: 8, alignItems: 'center' }}>
              <span />
              {view.person_fields.map((f) => (
                <Tooltip key={f.key} title={f.help}>
                  <Typography.Text strong style={{ cursor: 'help' }}>
                    {f.label}
                  </Typography.Text>
                </Tooltip>
              ))}
              <span />
              {rows.map((row, i) => {
                const bad = mine.filter((p) => p.row === i)
                return [
                  <Typography.Text key={`n${i}`} type="secondary">
                    {i + 1}.
                  </Typography.Text>,
                  ...view.person_fields.map((f) => (
                    <Input
                      key={`${f.key}${i}`}
                      aria-label={`${words.title} ${i + 1}: ${f.label}`}
                      value={row[f.key]}
                      disabled={disabled}
                      status={bad.some((p) => p.field === f.key) ? 'error' : undefined}
                      onChange={(e) => set(i, f.key, e.target.value)}
                    />
                  )),
                  <Space key={`a${i}`} size={2}>
                    <Button size="small" icon={<ArrowUpOutlined />} aria-label={`Move ${words.one} ${i + 1} up`} disabled={disabled || i === 0} onClick={() => move(i, -1)} />
                    <Button
                      size="small"
                      icon={<ArrowDownOutlined />}
                      aria-label={`Move ${words.one} ${i + 1} down`}
                      disabled={disabled || i === rows.length - 1}
                      onClick={() => move(i, 1)}
                    />
                    <Button
                      size="small"
                      icon={<DeleteOutlined />}
                      aria-label={`Take ${words.one} ${i + 1} off the list`}
                      disabled={disabled}
                      onClick={() => onChange(rows.filter((_, j) => j !== i))}
                    />
                  </Space>,
                ]
              })}
            </div>
          </>
        )}
        {mine.map((p) => (
          <Typography.Text key={p.say} type="danger">
            {p.say}
          </Typography.Text>
        ))}
        <Space wrap>
          <Button icon={<PlusOutlined />} disabled={disabled} onClick={() => onChange([...rows, { ...BLANK }])}>
            {words.add}
          </Button>
          {elsewhere.length > 0 && (
            <Tooltip title={PICK_PERSON_WHY}>
              <Select<string>
                aria-label={`${words.title}: ${PICK_PERSON}`}
                placeholder={PICK_PERSON}
                style={{ minWidth: 340 }}
                disabled={disabled}
                showSearch={{ optionFilterProp: 'label' }}
                // a pick adds a row and leaves the control empty for the next
                value={null}
                onChange={(name) => {
                  const p = elsewhere.find((q) => q.name === name)
                  if (p) onChange([...rows, { name: p.name, role: p.role, affiliation: p.affiliation, contribution: p.contribution }])
                }}
                options={elsewhere.map((p) => ({
                  value: p.name,
                  label: `${p.name}${p.affiliation ? `, ${p.affiliation}` : ''} (${p.roster === 'authors' ? 'an author' : 'a contributor'} of ${p.from})`,
                }))}
                data-testid={`pick-${roster}`}
              />
            </Tooltip>
          )}
        </Space>
      </Space>
    </Card>
  )
}

function Printed({ view }: { view: ReportDetailsView }) {
  const lists: [Roster, string[]][] = [
    ['authors', view.printed.authors],
    ['contributors', view.printed.contributors],
  ]
  return (
    <Card size="small" title={PRINTED_TITLE} data-testid="printed">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{PRINTED_WHY}</Typography.Text>
        {lists
          .filter(([roster]) => view.parts.includes(roster))
          .map(([roster, lines]) => (
            <div key={roster} data-testid={`printed-${roster}`}>
              <Typography.Text strong>{ROSTER_WORDS[roster].title}</Typography.Text>
              {lines.length === 0 ? (
                <div>
                  <Tag color="gold">[{ROSTER_WORDS[roster].title.toLowerCase()} pending]</Tag>
                </div>
              ) : (
                <ul style={{ margin: '4px 0 0' }}>
                  {lines.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        {view.parts.includes('publication') && (
          <div data-testid="printed-publication">
            <Typography.Text strong>{PUBLICATION_TITLE}</Typography.Text>
            <ul style={{ margin: '4px 0 0' }}>
              {view.printed.publication.map((p) => (
                <li key={p.key}>
                  {p.label}: {p.value ?? <Typography.Text type="secondary">{p.key === 'report_date' ? 'not stated' : TO_BE_ASSIGNED}</Typography.Text>}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Space>
    </Card>
  )
}

export function SetupPage() {
  const { id = '' } = useParams()
  const read = useReportDetails(id)
  // What the last save said, kept beside the form: the form is made anew once the save is read back.
  const [said, setSaid] = useState<{ id: string; say: string } | null>(null)
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title="The report's details could not be read" />
  // A fresh form for each state of what is on record: after a save, and for another study.
  return (
    <SetupOf
      key={`${id}:${JSON.stringify(read.data.details)}`}
      id={id}
      view={read.data}
      said={said?.id === id ? said.say : null}
      onSaid={(say) => setSaid(say === null ? null : { id, say })}
    />
  )
}

function SetupOf({ id, view, said, onSaid }: { id: string; view: ReportDetailsView; said: string | null; onSaid: (say: string | null) => void }) {
  const invalidate = useInvalidateStudy()
  const [form, setForm] = useState<ReportDetails>(() => ({
    authors: rosterOf(view.details, 'authors'),
    contributors: rosterOf(view.details, 'contributors'),
    publication: { ...(view.details.publication ?? {}) },
  }))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const save = view.acts.save
  const disabled = !save.allowed || busy
  const stated = asDetails(form, view.parts)
  const dirty = !same(stated, asDetails(view.details, view.parts))
  const problems = ((error?.code === 'report_details_invalid' ? error.details.items : null) ?? []) as DetailsProblem[]
  const change = (next: ReportDetails) => {
    setForm(next)
    onSaid(null)
  }

  async function submit() {
    setBusy(true)
    setError(null)
    onSaid(null)
    try {
      const out = await saveReportDetails(id, stated)
      onSaid(out.changed ? out.say : NOTHING_TO_SAVE)
      await invalidate(id)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      {view.whose_say && (
        <Alert
          type="info"
          showIcon
          data-testid="whose"
          title={view.whose_say}
          description={
            view.role === 'member' && view.report ? (
              <Link to={moduleRoute('D5', view.report) ?? studyRoute(view.report)}>Open Report setup of the report {view.report}</Link>
            ) : view.role === 'report' && view.members.length > 0 ? (
              <Space wrap>
                {view.members.map((m) => (
                  <Link key={m.id} to={moduleRoute('M4', m.id) ?? studyRoute(m.id)}>
                    Open Study facts of the {m.key} study (its strain and designation)
                  </Link>
                ))}
              </Space>
            ) : undefined
          }
        />
      )}

      {view.parts.length > 0 && (
        <Alert type={view.missing.length > 0 ? 'warning' : 'success'} showIcon title={view.say} data-testid="setup-summary" />
      )}

      {!save.allowed && save.say && view.parts.length > 0 && <Alert type="info" showIcon title={save.say} data-testid="save-why-not" />}

      {(['authors', 'contributors'] as const)
        .filter((roster) => view.parts.includes(roster))
        .map((roster) => (
          <RosterCard
            key={roster}
            roster={roster}
            view={view}
            rows={rosterOf(form, roster)}
            problems={problems}
            disabled={disabled}
            onChange={(rows) => change({ ...form, [roster]: rows })}
          />
        ))}

      {view.parts.includes('publication') && (
        <Card size="small" title={PUBLICATION_TITLE} data-testid="publication">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{PUBLICATION_WHY}</Typography.Text>
            {view.publication_fields.map((f) => {
              const bad = problems.filter((p) => p.part === 'publication' && p.field === f.key)
              return (
                <label key={f.key} style={{ display: 'block', maxWidth: 520 }}>
                  <Typography.Text strong>{f.label}</Typography.Text>
                  <Input
                    aria-label={f.label}
                    value={form.publication?.[f.key] ?? ''}
                    disabled={disabled}
                    status={bad.length > 0 ? 'error' : undefined}
                    onChange={(e) => change({ ...form, publication: { ...form.publication, [f.key]: e.target.value } })}
                  />
                  {bad.map((p) => (
                    <Typography.Text key={p.say} type="danger">
                      {p.say}
                    </Typography.Text>
                  ))}
                  {bad.length === 0 && <Typography.Text type="secondary">{f.help}</Typography.Text>}
                </label>
              )
            })}
          </Space>
        </Card>
      )}

      {view.parts.length > 0 && (
        <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="save-act">
          <Space wrap>
            <Button type="primary" loading={busy} disabled={!save.allowed || !dirty} onClick={() => void submit()}>
              {SAVE}
            </Button>
            <Button
              disabled={disabled || !dirty}
              onClick={() => {
                setError(null)
                change({
                  authors: rosterOf(view.details, 'authors'),
                  contributors: rosterOf(view.details, 'contributors'),
                  publication: { ...(view.details.publication ?? {}) },
                })
              }}
            >
              {DISCARD}
            </Button>
            {dirty && (
              <Typography.Text type="warning" data-testid="unsaved">
                {UNSAVED}
              </Typography.Text>
            )}
            {!dirty && said && (
              <Typography.Text type="success" role="status" data-testid="saved">
                {said}
              </Typography.Text>
            )}
          </Space>
          {error && <Refusal error={error} studyId={id} title="Nothing was saved" />}
        </Space>
      )}

      {view.parts.length > 0 && <Printed view={view} />}

      <Alert type="info" showIcon title={NOT_BUILT_TITLE} description={view.not_built} data-testid="setup-not-built" />
    </Space>
  )
}
