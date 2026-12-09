import { ArrowRightOutlined } from '@ant-design/icons'
import { SectionsChoice } from '../../kit/SectionsChoice'
import { sectionsChosen } from '../../kit/sectionsChosen'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Space, Spin, Typography } from 'antd'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { createStudy } from '../../api/m1'
import type { ApiError } from '../../api/errors'
import type { ChemicalLookup, CreationCheck, StudyRow } from '../../api/types'
import { studyRoute } from '../../kit/modules'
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
import { STUDIES_KEY, useChemicalLookup, useCreationCheck } from './queries'
import { existingIdOf } from './existingId'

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
export function StepConfirm({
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
