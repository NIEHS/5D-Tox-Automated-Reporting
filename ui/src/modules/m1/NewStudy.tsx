import { ArrowRightOutlined } from '@ant-design/icons'
import { SectionsChoice } from '../../kit/SectionsChoice'
import { sectionsChosen } from '../../kit/sectionsChosen'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Form, Result, Space, Spin, Steps, Typography } from 'antd'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router'
import { createStudy } from '../../api/m1'
import type { ApiError } from '../../api/errors'
import type { ChemicalLookup, CreationCheck, StudyDetail, StudyRow } from '../../api/types'
import { IdField } from '../../kit/IdField'
import { moduleById, moduleRoute, studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useVocabularies } from '../../kit/useVocabularies'
import { ChemicalCard, ConfirmChemical } from './ChemicalCard'
import { CoverageCard } from './CoverageCard'
import { FactsAtCreation } from './FactsAtCreation'
import { NO_FACTS, coveredBy } from './factsStated'
import { coverageChoice } from './coverage'
import { identityNeed, identityToSend, type IdentityNeed } from './identityGap'
import { FormatNotice } from './FormatNotice'
import { PendingCreate } from './PendingCreate'
import { STUDIES_KEY, useChemicalLookup, useCreationCheck, useStudyDetail } from './queries'
import { kindLabel } from './words'

/**
 * S2 New study (M1 spec §3; reordered 2026-12-02): 1 the chemical's DTXSID,
 * the first study fact → 2 the study facts, whose species say what the report
 * covers → 3 the report definition and the confirmation → 4 created. Nothing
 * is written before step 4; reloading
 * returns to step 1 (the steps live only in this page). Whether the id may be
 * used, which chemical it is and which format it brings are the backend's
 * answers; the page only refuses to go on until they are in and confirmed.
 */

const CHECK_DEBOUNCE_MS = 350

function existingIdOf(err: ApiError): string | null {
  const v = err.details.existing_id
  return typeof v === 'string' ? v : null
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

function ExistsAlert({ check }: { check: CreationCheck }) {
  const id = check.existing?.id ?? check.dtxsid
  const { data } = useStudyDetail(id)
  const name = data?.identity.name
  return (
    <Alert
      type="warning"
      showIcon
      data-testid="study-exists"
      title={`A study of this chemical already exists: ${id}${name ? `, ${name}` : ''}.`}
      action={
        <Link to={studyRoute(id)}>
          <Button size="small">Open it</Button>
        </Link>
      }
    />
  )
}

function RelatedAlert({ check }: { check: CreationCheck }) {
  if (check.related_sessions.length === 0) return null
  return (
    <Alert
      type="info"
      showIcon
      data-testid="related-sessions"
      title="Already here for this chemical:"
      description={
        <ul style={{ margin: 0, paddingInlineStart: 20 }}>
          {check.related_sessions.map((r) => (
            <li key={r.id}>
              <Typography.Text style={{ fontFamily: 'monospace' }}>{r.id}</Typography.Text> ({r.say})
            </li>
          ))}
        </ul>
      }
    />
  )
}

/** Step 1: the id, checked as typed, then by the backend. */
function StepId({
  value,
  onChange,
  onNext,
}: {
  value: string
  onChange: (v: string) => void
  onNext: (id: string) => void
}) {
  const [ok, setOk] = useState(false)
  const [nexting, setNexting] = useState(false)
  const settled = useDebounced(ok ? value : null, CHECK_DEBOUNCE_MS)
  const checkId = ok && settled === value ? value : null
  const check = useCreationCheck(checkId)
  const canNext = ok && checkId !== null && check.data?.dtxsid === value && !check.data.exists && !check.isFetching

  const next = async () => {
    if (!canNext) return
    setNexting(true)
    // the check runs again at Next: the id must still be free
    const r = await check.refetch()
    setNexting(false)
    if (r.data && !r.data.exists) onNext(value)
  }

  return (
    <Form layout="vertical" onFinish={() => void next()} style={{ maxWidth: 560 }}>
      <Form.Item
        label="The chemical's DTXSID"
        htmlFor="m1-dtxsid"
        extra="Find it on the CompTox Chemicals Dashboard. The study's id is this DTXSID, and it can't be changed later."
      >
        <div data-tour="new-study-id">
          <IdField
            kind="dtxsid"
            id="m1-dtxsid"
            label="The chemical's DTXSID"
            value={value}
            onChange={onChange}
            onCheck={setOk}
          />
        </div>
      </Form.Item>
      <Space orientation="vertical" size="small" style={{ width: '100%', marginBottom: 16 }}>
        {checkId && check.isFetching && !check.data && <Typography.Text type="secondary">Checking the id…</Typography.Text>}
        {checkId && check.error && <Refusal error={check.error} title="This id cannot be used" />}
        {checkId && check.data?.dtxsid === value && check.data.exists && <ExistsAlert check={check.data} />}
        {checkId && check.data?.dtxsid === value && <RelatedAlert check={check.data} />}
      </Space>
      <Button type="primary" htmlType="submit" disabled={!canNext} loading={nexting} icon={<ArrowRightOutlined />} iconPlacement="end">
        Next
      </Button>
    </Form>
  )
}

/** What the create sends for the coverage in force: the species of a report over several studies, else nothing. */
function coversOf(check: CreationCheck, picked: string | null): { covers?: string[] } {
  const covers = coverageChoice(check.coverage, picked)?.covers
  return covers?.length ? { covers } : {}
}

/**
 * Steps 2 and 3, over one lookup and one creation check: the study facts
 * (the test article the DTXSID names, the species, the facts the studies
 * share), then the report definition (the format, what the report covers as
 * the species stated make it, the confirmation) and the create. A backend
 * that asks no facts shows the definition at once, with the choice of what
 * the report covers.
 */
function StepConfirm({
  dtxsid,
  page,
  onPage,
  onBack,
  onCreated,
}: {
  dtxsid: string
  /** which of the two steps is shown */
  page: 'facts' | 'definition'
  onPage: (page: 'facts' | 'definition') => void
  onBack: () => void
  onCreated: (row: StudyRow, format: CreationCheck['format']) => void
}) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const lookup = useChemicalLookup(dtxsid)
  const check = useCreationCheck(dtxsid)
  const [confirmed, setConfirmed] = useState(false)
  const [checked, setChecked] = useState(false)
  const [formatChanged, setFormatChanged] = useState(false)
  // what the report covers: the person's pick; until then the one its own definition is written for
  const [cover, setCover] = useState<string | null>(null)
  // the study facts filled in: their species decide what is created
  const [stated, setStated] = useState(NO_FACTS)
  // the sections ticked for the report's definition; until a tick, the basic layout's own
  const [ticked, setTicked] = useState<string[] | null>(null)
  const casrnRule = useVocabularies().data?.patterns.casrn

  const [casrn, setCasrn] = useState('')
  // the CAS number field is optional: empty is acceptable once its rule has loaded
  const [casrnOk, setCasrnOk] = useState(false)

  const create = useMutation<StudyRow, ApiError, { lookup: ChemicalLookup; check: CreationCheck; need: IdentityNeed }>({
    mutationFn: ({ lookup: l, check: c, need: n }) =>
      createStudy({
        dtxsid,
        identity: identityToSend(l, n, casrn),
        confirmed: true,
        dtxsid_checked_by_person: checked,
        format_seen: { definition: c.format.definition, hash: c.format.hash ?? null },
        ...(c.facts ? { facts: stated } : coversOf(c, cover)),
        ...(c.definition ? { definition: { sections: ticked ?? sectionsChosen(c.definition) } } : {}),
      }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: STUDIES_KEY }),
    onSuccess: (row) => onCreated(row, check.data!.format),
    onError: (err) => {
      if (err.code === 'format_changed') {
        setConfirmed(false)
        setFormatChanged(true)
        void check.refetch()
      }
      if (err.code === 'identity_changed') {
        setConfirmed(false)
        setChecked(false)
        void lookup.refetch()
      }
    },
  })

  if (lookup.isPending || (lookup.isFetching && !lookup.data)) {
    return (
      <Spin size="large" description={`Looking up ${dtxsid} in PubChem…`} data-testid="lookup-wait">
        <div style={{ minHeight: 160 }} />
      </Spin>
    )
  }

  const backButton = (
    <Button onClick={onBack} disabled={create.isPending}>
      Back to the id
    </Button>
  )
  // never a dead end (2026-10-16, revised): the study may be created with its chemical pending
  const pendingNote = (
    <Typography.Text type="secondary">
      If the DTXSID is certain, the study can be created now with its chemical's name and CAS number pending, and the
      chemical looked up later from the study's page.
    </Typography.Text>
  )

  if (lookup.error) {
    const e = lookup.error
    if (e.code === 'identity_lookup_unreachable') {
      return (
        <Alert
          type="warning"
          showIcon
          data-testid="lookup-unreachable"
          title={e.say}
          description={pendingNote}
          action={
            <Space orientation="vertical">
              <Button type="primary" onClick={() => void lookup.refetch()} loading={lookup.isFetching}>
                Try again
              </Button>
              <PendingCreate dtxsid={dtxsid} reason="unreachable" onCreated={onCreated} />
              {backButton}
            </Space>
          }
        />
      )
    }
    if (e.code === 'identity_not_found') {
      return (
        <Alert
          type="error"
          showIcon
          data-testid="lookup-not-found"
          title={e.say}
          description={pendingNote}
          action={
            <Space orientation="vertical">
              {backButton}
              <PendingCreate dtxsid={dtxsid} reason="not_found" onCreated={onCreated} />
            </Space>
          }
        />
      )
    }
    return <Refusal error={e} title="The chemical could not be looked up" action={backButton} />
  }

  const l = lookup.data
  const c = check.data
  // a backend that has the definition created here assumes no format: the basic layout and the sections ticked
  const creates = c?.definition
  const formatWords = c ? (creates ? 'the basic layout' : c.format.title) : null
  const confirmNeeds = !l.dtxsid_matched && !checked
  // never send what the backend would refuse (identity_incomplete, invalid_casrn); a missing CAS number is allowed
  const need = identityNeed(l, casrnRule)
  // a backend that offers the choice gets an answer; one that does not creates one study, as before
  const asked = c?.facts
  const covered = asked ? stated.species.length > 0 : !c?.coverage || coverageChoice(c.coverage, cover) !== null
  const made = asked ? coveredBy(dtxsid, asked, stated) : null
  // said, never applied: what the chemical's own definition is written for, when the species stated differ
  const writtenFor = c?.coverage?.written_for
  const differs =
    asked && writtenFor && stated.species.length > 0 && (writtenFor === 'several') !== stated.species.length > 1
      ? c.coverage?.expects_say
      : null

  if (asked && page === 'facts') {
    return (
      <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 880 }}>
        <ChemicalCard lookup={l} />
        <FactsAtCreation asked={asked} value={stated} onChange={setStated} />
        <Space>
          <Button onClick={onBack}>Back</Button>
          <Button
            type="primary"
            disabled={stated.species.length === 0}
            icon={<ArrowRightOutlined />}
            iconPlacement="end"
            onClick={() => onPage('definition')}
          >
            Next
          </Button>
        </Space>
      </Space>
    )
  }

  const canCreate =
    need.kind !== 'no_name' &&
    (need.kind !== 'casrn' || casrnOk) &&
    Boolean(c) &&
    covered &&
    confirmed &&
    !confirmNeeds &&
    !check.isFetching &&
    !create.isPending

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 880 }}>
      {!asked && <ChemicalCard lookup={l} />}
      <Card title={asked ? 'The report definition' : 'The report format'} size="small">
        {check.error ? (
          <Refusal error={check.error} title="The format could not be read" />
        ) : !c ? (
          <Spin description="Reading the format" />
        ) : (
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            {formatChanged && (
              <Alert type="warning" showIcon title="The format this id brings changed since it was last shown. It is shown again below; review it." />
            )}
            {creates ? (
              <SectionsChoice
                choices={creates}
                value={ticked ?? sectionsChosen(creates)}
                onChange={setTicked}
                disabled={create.isPending}
              />
            ) : (
              <FormatNotice format={c.format} />
            )}
          </Space>
        )}
      </Card>
      {made && (
        <Card title="What the report covers" size="small" data-testid="covered">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text data-testid="covered-say">{made.say}</Typography.Text>
            <Typography.Text type="secondary">This follows from the species stated among the study facts.</Typography.Text>
            {differs && (
              <Alert
                type="info"
                showIcon
                data-testid="covered-differs"
                title={`${differs} The species stated are what is created.`}
              />
            )}
          </Space>
        </Card>
      )}
      {!asked && c?.coverage && <CoverageCard coverage={c.coverage} picked={cover} onPick={setCover} disabled={create.isPending} />}
      {c && formatWords && (
        <ConfirmChemical
          lookup={l}
          confirmed={confirmed}
          checked={checked}
          onConfirmed={setConfirmed}
          onChecked={setChecked}
          need={need}
          casrn={casrn}
          casrnOk={casrnOk}
          onCasrn={setCasrn}
          onCasrnOk={setCasrnOk}
          noName={
            <Space orientation="vertical" size="small">
              {pendingNote}
              <PendingCreate dtxsid={dtxsid} reason="no_name" service={l.service} onCreated={onCreated} />
            </Space>
          }
          label={
            <span data-testid="confirm-label">
              {creates ? (
                <>This is the chemical I am studying, and the report has the basic layout with the sections ticked above.</>
              ) : (
                <>
                  This is the chemical I am studying, and the study will be written in <em>{formatWords}</em>.
                </>
              )}
            </span>
          }
        />
      )}
      {create.error && create.error.code !== 'format_changed' && (
        <Refusal
          error={create.error}
          title="The study was not created"
          action={
            create.error.code === 'study_exists' ? (
              <Button onClick={() => void navigate(studyRoute(existingIdOf(create.error) ?? dtxsid))}>Open it</Button>
            ) : undefined
          }
        />
      )}
      <Space>
        <Button onClick={asked ? () => onPage('facts') : onBack} disabled={create.isPending}>
          Back
        </Button>
        <Button type="primary" disabled={!canCreate} loading={create.isPending} onClick={() => c && canCreate && create.mutate({ lookup: l, check: c, need })}>
          Create study
        </Button>
      </Space>
    </Space>
  )
}

function StepCreated({ row, formatTitle }: { row: StudyRow; formatTitle: string | null }) {
  const next = row.stands.next
  const m = moduleById(next?.fix)
  const to = m ? (m.id === 'M1' ? studyRoute(row.id) : moduleRoute(m.id, row.id)) : undefined
  return (
    <Result
      status="success"
      title={
        row.identity.name
          ? `Study ${row.id} created: ${row.identity.name}${row.identity.casrn ? ` (${row.identity.casrn})` : ''}`
          : `Study ${row.id} created, with its chemical pending`
      }
      subTitle={
        <Space orientation="vertical" size={2}>
          {!row.identity.name && (
            <span data-testid="created-pending">
              Its name and CAS number show as "[name pending]" and "[CASRN pending]" until the chemical is looked up from
              the study's page.
            </span>
          )}
          {row.identity.name && !row.identity.casrn && (
            <span data-testid="created-casrn-pending">Its CAS number shows as "[CASRN pending]" until it is added.</span>
          )}
          {formatTitle && <span>It will be written in {formatTitle.replace(/^The /, 'the ')}.</span>}
          {row.relations.members.length > 0 && (
            <span data-testid="created-members">
              It is a report over {row.relations.members.length} studies, created with it:{' '}
              {row.relations.members.map((one, i) => (
                <span key={one.id}>
                  {i > 0 && ', '}
                  <Link to={studyRoute(one.id)}>{one.id}</Link>
                </span>
              ))}
              . Each takes its own files and is prepared on its own pages.
            </span>
          )}
          <span>
            Where it stands: {row.stands.say} ({kindLabel(row)}).
          </span>
        </Space>
      }
      extra={[
        next && to ? (
          <Link key="next" to={to}>
            <Button type="primary" icon={<ArrowRightOutlined />} iconPlacement="end">
              {next.say}
            </Button>
          </Link>
        ) : (
          <Link key="open" to={studyRoute(row.id)}>
            <Button type="primary">Open the study</Button>
          </Link>
        ),
        <Link key="list" to="/studies">
          <Button>Back to studies</Button>
        </Link>,
      ]}
    />
  )
}

/** What the create hands the success view, so it shows at once (the address alone is enough: it re-reads). */
interface CreatedState {
  created?: { row: StudyRow; formatTitle: string }
}

/**
 * Step 3, at its own address (`/studies/new?created=<id>`): the study as the
 * backend now serves it. Reached only by a create, which replaced the form's
 * place in the history with the list: Back goes to the studies, and neither
 * Back, Forward nor a reload brings the filled-in form back.
 */
function CreatedView({ id }: { id: string }) {
  const handed = (useLocation().state as CreatedState | null)?.created
  const detail = useStudyDetail(id)
  const d: StudyDetail | undefined = detail.data
  if (d) return <StepCreated row={d} formatTitle={d.detail.format?.title ?? d.format?.title ?? null} />
  if (handed && handed.row.id === id) return <StepCreated row={handed.row} formatTitle={handed.formatTitle} />
  if (detail.error) {
    return (
      <Refusal
        error={detail.error}
        title="The new study could not be read"
        action={
          <Link to="/studies">
            <Button>Back to studies</Button>
          </Link>
        }
      />
    )
  }
  return <Spin description="Reading the new study" />
}

export function NewStudy() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const created = params.get('created')
  const [value, setValue] = useState(() => (params.get('dtxsid') ?? '').trim().toUpperCase())
  const [step, setStep] = useState<{ at: 0 } | { at: 1; dtxsid: string; page: 'facts' | 'definition' }>({ at: 0 })

  const onCreated = async (row: StudyRow, format: CreationCheck['format']) => {
    // The form's place in the history becomes the list, and the success view gets its own
    // address: Back from it goes to the studies, and the filled-in form can't be reached again.
    await navigate('/studies', { replace: true })
    // the study's own format once it has one: a definition created with it is not the one its id would bring
    const state: CreatedState = { created: { row, formatTitle: row.format?.title ?? format.title } }
    await navigate(`/studies/new?created=${encodeURIComponent(row.id)}`, { state })
  }

  return (
    <Space orientation="vertical" size="large" style={{ width: '100%' }}>
      <Space orientation="vertical" size={0}>
        <Link to="/studies">← Studies</Link>
        <Typography.Title level={2} style={{ margin: 0 }}>
          New study
        </Typography.Title>
      </Space>
      <Steps
        current={created ? 3 : step.at === 0 ? 0 : step.page === 'facts' ? 1 : 2}
        items={[{ title: "The chemical's DTXSID" }, { title: 'Study facts' }, { title: 'Report definition' }, { title: 'Created' }]}
        style={{ maxWidth: 880 }}
      />
      {created ? (
        <CreatedView id={created} />
      ) : (
        <>
          {step.at === 0 && <StepId value={value} onChange={setValue} onNext={(dtxsid) => setStep({ at: 1, dtxsid, page: 'facts' })} />}
          {step.at === 1 && (
            <StepConfirm
              key={step.dtxsid}
              dtxsid={step.dtxsid}
              page={step.page}
              onPage={(page) => setStep({ at: 1, dtxsid: step.dtxsid, page })}
              onBack={() => setStep({ at: 0 })}
              onCreated={(row, format) => void onCreated(row, format)}
            />
          )}
        </>
      )}
    </Space>
  )
}
