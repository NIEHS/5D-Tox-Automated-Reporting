import { DownloadOutlined, UploadOutlined } from '@ant-design/icons'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Input, InputNumber, Select, Skeleton, Space, Table, Tag, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import type { ApiError } from '../../api/errors'
import { factsPaths, saveFacts, type Fact, type FactsView, type SavedFacts } from '../../api/facts'
import { runCheck } from '../../api/files'
import { ItemList } from '../../kit/ItemList'
import { Refusal } from '../../kit/Refusal'
import { Wait } from '../../kit/Wait'
import { studyKey } from '../../kit/useStudyState'
import { factsKey, useFacts } from './queries'
import {
  CHECK_BUTTON,
  CHECK_NOTE,
  CHECK_RUNNING,
  CONTRADICTION_TITLE,
  DESIGNATION_ONLY,
  FORM_TITLE,
  FORM_WHY,
  DOWNLOAD,
  DOWNLOAD_SAY,
  IMPORT,
  IMPORT_LATER,
  LEDE,
  NOT_SAVED,
  NOT_STATED,
  NO_VALUE,
  SAVE,
  SAVE_NOTE,
  TITLE,
  WORKBOOK_TITLE,
  detailsTitle,
  markOf,
  recordedSay,
  workbookStates,
} from './words'

/**
 * M4 "Study facts": what the report says about the study itself — species,
 * strain, route, vehicle, duration, dosing days and schedule, dose unit — and
 * where each fact comes from.
 *
 * A fact no data file records is filled in here (the maintainer, 2026-12-02),
 * with the details the Materials and Methods print. Taking the facts from a
 * study team's workbook is for later: its control is shown and off. What can
 * be filled in, the allowed values and every word of a refusal are the
 * backend's (GET and PUT /api/v2/studies/{id}/facts).
 */
export function FactsPage() {
  const { id = '' } = useParams()
  const facts = useFacts(id)
  const [checking, setChecking] = useState(false)

  if (facts.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (facts.error) {
    return <Refusal error={facts.error} studyId={id} title="The study facts could not be read" />
  }

  const view = facts.data
  if (!view.applies.allowed) {
    return (
      <>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Alert type="info" showIcon message={view.applies.say} data-testid="facts-do-not-apply" />
      </>
    )
  }

  return (
    <>
      {/* Beside the page, never among its parts: a moved wait starts the act again. */}
      {checking && (
        <Wait
          studyId={id}
          title={CHECK_RUNNING}
          note={CHECK_NOTE}
          start={() => runCheck(id)}
          onFinish={() => undefined}
          onClose={() => setChecking(false)}
        />
      )}
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <div>
          <Typography.Title level={3}>{TITLE}</Typography.Title>
          <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
        </div>

        <Alert
          type={view.complete ? 'success' : 'warning'}
          showIcon
          message={view.say}
          description={
            <Typography.Text>
              <Typography.Text strong>Next: </Typography.Text>
              <Typography.Text data-testid="facts-next">{view.next.say}</Typography.Text>
            </Typography.Text>
          }
          action={
            view.pending ? (
              <Button type="primary" onClick={() => setChecking(true)} data-testid="facts-check">
                {CHECK_BUTTON}
              </Button>
            ) : undefined
          }
          data-testid="facts-summary"
        />

        {view.contradictions.length > 0 && (
          <Alert
            type="error"
            showIcon
            message={CONTRADICTION_TITLE}
            description={
              <ItemList
                dense
                items={view.contradictions}
                rowKey={(one) => one.key}
                render={(one) => <Typography.Text>{one.say}</Typography.Text>}
              />
            }
            data-testid="facts-contradictions"
          />
        )}

        <Facts view={view} />
        {/* A new read of the facts fills the form again. */}
        <FactsForm key={view.id} view={view} />
        <Workbook view={view} />
      </Space>
    </>
  )
}

function Facts({ view }: { view: FactsView }) {
  return (
    <Card size="small" title={`The study’s facts (${view.facts.length})`} data-testid="facts">
      <Table<Fact>
        aria-label="The study’s facts"
        size="small"
        rowKey="key"
        dataSource={view.facts}
        pagination={false}
        scroll={{ x: true }}
        columns={[
          { title: 'Fact', dataIndex: 'label' },
          {
            title: 'Value',
            key: 'value',
            render: (_: unknown, fact) =>
              fact.value_say ? (
                <Typography.Text strong data-testid={`fact-${fact.key}`}>
                  {fact.value_say}
                </Typography.Text>
              ) : (
                <Typography.Text type="secondary" data-testid={`fact-${fact.key}`}>
                  {fact.status === 'not_applicable' ? '—' : NO_VALUE}
                </Typography.Text>
              ),
          },
          {
            title: 'Where it comes from',
            key: 'source',
            render: (_: unknown, fact) => {
              const mark = markOf(fact)
              return (
                <Space orientation="vertical" size={2}>
                  <Tag color={mark.tone} data-testid={`fact-mark-${fact.key}`}>
                    {mark.label}
                  </Tag>
                  <Typography.Text type="secondary">{fact.source_say}</Typography.Text>
                </Space>
              )
            },
          },
        ]}
      />
    </Card>
  )
}

/**
 * The facts a person fills in: what no data file records, and the details
 * the Materials and Methods print. One statement, saved whole. A fact the
 * study's own files record is shown and not asked for. While a study facts
 * workbook among the study's files is the statement, the form only shows.
 */
function FactsForm({ view }: { view: FactsView }) {
  const form = view.form
  const client = useQueryClient()
  const [fields, setFields] = useState<Record<string, string | number | null>>(() =>
    Object.fromEntries((form?.fields ?? []).map((f) => [f.key, f.value])),
  )
  const [details, setDetails] = useState<Record<string, string | null>>(() =>
    Object.fromEntries((form?.details ?? []).map((d) => [d.key, d.value])),
  )
  // the strain's supplier designation: chosen with the strain, from the one list
  const strainField = form?.fields.find((f) => f.choices)
  const [designation, setDesignation] = useState<string | null>(strainField?.designation ?? null)
  const [said, setSaid] = useState<string | null>(null)
  const save = useMutation<SavedFacts, ApiError>({
    mutationFn: () => saveFacts(view.id, { fields, details, ...(strainField ? { designation } : {}) }),
    onSuccess: (saved) => {
      setSaid(saved.say)
      // The save answers with the page as it now stands; the study's other reads follow.
      client.setQueryData(factsKey(view.id), saved.view)
      void client.invalidateQueries({ queryKey: studyKey(view.id) })
    },
  })
  if (!form) return null
  const off = !form.editable || save.isPending
  const stated = form.details.filter((d) => (details[d.key] ?? '').trim()).length

  return (
    <Card size="small" title={FORM_TITLE} data-testid="facts-form">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text type="secondary">{FORM_WHY}</Typography.Text>
        {form.locked_say && <Alert type="info" showIcon message={form.locked_say} data-testid="facts-form-locked" />}

        <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
          {form.fields.map((f) => {
            const labelId = `fact-label-${f.key}`
            return (
              <div key={f.key} data-testid={`fill-${f.key}`}>
                <Typography.Text strong id={labelId}>
                  {f.label}
                </Typography.Text>
                <div>
                  {f.choices && (f.recorded === null || f.choices.length > 1) ? (
                    // the strain: one list names each strain with its supplier designation
                    <Select
                      aria-labelledby={labelId}
                      style={{ minWidth: 340 }}
                      allowClear
                      disabled={off}
                      placeholder={NOT_STATED}
                      value={
                        f.choices.find(
                          (c) => c.strain === (f.recorded ?? fields[f.key]) && (c.designation ?? null) === (designation ?? null),
                        )?.label
                      }
                      options={f.choices.map((c) => ({ value: c.label, label: c.label }))}
                      onChange={(label: string | undefined) => {
                        const picked = f.choices?.find((c) => c.label === label)
                        setSaid(null)
                        setDesignation(picked?.designation ?? null)
                        // a strain the study's own files record is not stated again
                        if (f.recorded === null) setFields((was) => ({ ...was, [f.key]: picked?.strain ?? null }))
                      }}
                    />
                  ) : f.recorded !== null ? (
                    <Typography.Text type="secondary">{recordedSay(f.recorded)}</Typography.Text>
                  ) : f.kind === 'choice' ? (
                    <Select
                      aria-labelledby={labelId}
                      style={{ minWidth: 280 }}
                      allowClear
                      disabled={off}
                      placeholder={NOT_STATED}
                      value={fields[f.key] ?? undefined}
                      options={(f.allowed ?? []).map((v) => ({ value: v, label: String(v) }))}
                      onChange={(v: string | number | undefined) => {
                        setSaid(null)
                        setFields((was) => ({ ...was, [f.key]: v ?? null }))
                      }}
                    />
                  ) : f.kind === 'number' ? (
                    <InputNumber
                      aria-labelledby={labelId}
                      min={1}
                      max={365}
                      precision={0}
                      disabled={off}
                      placeholder={NOT_STATED}
                      value={typeof fields[f.key] === 'number' ? (fields[f.key] as number) : null}
                      onChange={(v) => {
                        setSaid(null)
                        setFields((was) => ({ ...was, [f.key]: v }))
                      }}
                    />
                  ) : (
                    <Input
                      aria-labelledby={labelId}
                      style={{ maxWidth: 280 }}
                      disabled={off}
                      placeholder={NOT_STATED}
                      value={fields[f.key] === null || fields[f.key] === undefined ? '' : String(fields[f.key])}
                      onChange={(e) => {
                        setSaid(null)
                        setFields((was) => ({ ...was, [f.key]: e.target.value || null }))
                      }}
                    />
                  )}
                </div>
                <Typography.Text type="secondary">
                  {f.choices && f.recorded !== null && f.choices.length > 1 ? `${recordedSay(f.recorded)} ${DESIGNATION_ONLY}` : f.help}
                </Typography.Text>
              </div>
            )
          })}
        </Space>

        {form.details.length > 0 && (
          <div data-testid="facts-details">
            <Typography.Title level={5} style={{ marginTop: 0 }}>
              {detailsTitle(stated, form.details.length)}
            </Typography.Title>
            {view.details_say && <Typography.Paragraph type="secondary">{view.details_say}</Typography.Paragraph>}
            <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
              {form.details.map((d) => {
                const labelId = `detail-label-${d.key}`
                return (
                  <div key={d.key} data-testid={`fill-detail-${d.key}`}>
                    <Typography.Text strong id={labelId}>
                      {d.label}
                    </Typography.Text>{' '}
                    <Typography.Text type="secondary">({d.prints_in})</Typography.Text>
                    <Input.TextArea
                      aria-labelledby={labelId}
                      autoSize={{ minRows: 1, maxRows: 8 }}
                      disabled={off}
                      placeholder={d.help}
                      value={details[d.key] ?? ''}
                      onChange={(e) => {
                        setSaid(null)
                        setDetails((was) => ({ ...was, [d.key]: e.target.value || null }))
                      }}
                    />
                  </div>
                )
              })}
            </Space>
          </div>
        )}

        {save.error && <Refusal error={save.error} studyId={view.id} title={NOT_SAVED} />}
        {said && <Alert type="success" showIcon message={said} data-testid="facts-saved" />}
        <Space wrap>
          <Button type="primary" disabled={off} loading={save.isPending} onClick={() => save.mutate()} data-testid="facts-save">
            {SAVE}
          </Button>
          <Typography.Text type="secondary">{SAVE_NOTE}</Typography.Text>
        </Space>
      </Space>
    </Card>
  )
}

/**
 * The study facts workbook: for a study team that provides the facts as a
 * file. Not offered yet, so the control is there and off; a workbook already
 * among the study's files is named, since it is then the statement.
 */
function Workbook({ view }: { view: FactsView }) {
  const say = view.form?.import.say ?? IMPORT_LATER
  return (
    <Card size="small" title={WORKBOOK_TITLE} data-testid="facts-workbook">
      <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
        {view.workbook && (
          <Alert
            type="info"
            showIcon
            message={workbookStates(view.workbook.name, view.workbook.states.length)}
            description={view.workbook.states.map((one) => `${one.label}: ${String(one.value)}`).join(' · ')}
            data-testid="facts-workbook-taken"
          />
        )}
        <Space wrap>
          {/* the study's facts as a workbook, to read in a spreadsheet: what is stated is filled in */}
          <Button icon={<DownloadOutlined aria-hidden />} href={factsPaths.workbook(view.id)} download data-testid="facts-download">
            {DOWNLOAD}
          </Button>
          <Typography.Text type="secondary">{DOWNLOAD_SAY}</Typography.Text>
        </Space>
        <Space wrap>
          <Button icon={<UploadOutlined aria-hidden />} disabled data-testid="facts-import">
            {IMPORT}
          </Button>
          <Typography.Text type="secondary" data-testid="facts-import-say">
            {say}
          </Typography.Text>
        </Space>
      </Space>
    </Card>
  )
}
