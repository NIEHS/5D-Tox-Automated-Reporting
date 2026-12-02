import { DownloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Skeleton, Space, Table, Tag, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import type { Fact, FactsView, MethodsDetail } from '../../api/facts'
import { runCheck } from '../../api/files'
import { ItemList } from '../../kit/ItemList'
import { Refusal } from '../../kit/Refusal'
import { Wait } from '../../kit/Wait'
import { BringIn } from '../m2/BringIn'
import { useFacts } from './queries'
import {
  CHECK_BUTTON,
  CHECK_NOTE,
  CHECK_RUNNING,
  CONTRADICTION_TITLE,
  DETAILS_LABEL,
  DETAIL_NOT_STATED,
  DETAIL_STATED,
  DOWNLOAD,
  LEDE,
  NO_VALUE,
  NO_WORKBOOK,
  STEPS,
  TITLE,
  WORKBOOK_TITLE,
  WORKBOOK_WHY,
  detailsTitle,
  markOf,
  workbookStates,
} from './words'

/**
 * M4 "Study facts": what the report says about the study itself — species,
 * strain, route, vehicle, duration, dosing days and schedule, dose unit — and
 * where each fact comes from.
 *
 * Nothing is typed here. A fact no data file records is data, so it arrives
 * in the study facts workbook: this page hands the workbook out, takes it
 * back in through the same intake as every other file, and offers the file
 * check that makes it the study's statement. Everything shown is the
 * backend's (GET /api/v2/studies/{id}/facts).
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
        <Details view={view} />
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
 * What the Materials and Methods print that no data file records. Stated in
 * the same workbook; one left out prints as a placeholder, which holds
 * publishing. Nothing is typed here.
 */
function Details({ view }: { view: FactsView }) {
  const details = view.details ?? []
  if (details.length === 0) return null
  const stated = details.filter((d) => d.stated).length
  return (
    <Card size="small" title={detailsTitle(stated, details.length)} data-testid="facts-details">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {view.details_say && <Typography.Text type="secondary">{view.details_say}</Typography.Text>}
        <Table<MethodsDetail>
          aria-label={DETAILS_LABEL}
          size="small"
          rowKey="key"
          dataSource={details}
          pagination={false}
          scroll={{ x: true }}
          columns={[
            {
              title: 'Detail',
              key: 'label',
              render: (_: unknown, d) => (
                <Space orientation="vertical" size={0}>
                  <Typography.Text>{d.label}</Typography.Text>
                  <Typography.Text type="secondary">{d.prints_in}</Typography.Text>
                </Space>
              ),
            },
            {
              title: 'What the Methods print',
              key: 'value',
              render: (_: unknown, d) =>
                d.stated ? (
                  <Typography.Text data-testid={`detail-${d.key}`}>{d.value}</Typography.Text>
                ) : (
                  <Typography.Text type="secondary" data-testid={`detail-${d.key}`}>
                    {d.what}
                  </Typography.Text>
                ),
            },
            {
              title: 'Stated',
              key: 'stated',
              render: (_: unknown, d) => (
                <Tag color={d.stated ? 'green' : 'default'} data-testid={`detail-mark-${d.key}`}>
                  {d.stated ? DETAIL_STATED : DETAIL_NOT_STATED}
                </Tag>
              ),
            },
          ]}
        />
      </Space>
    </Card>
  )
}

function Workbook({ view }: { view: FactsView }) {
  return (
    <Card size="small" title={WORKBOOK_TITLE} data-testid="facts-workbook">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text type="secondary">{WORKBOOK_WHY}</Typography.Text>

        {view.workbook ? (
          <Alert
            type="info"
            showIcon
            message={workbookStates(view.workbook.name, view.workbook.states.length)}
            description={view.workbook.states
              .map((one) => `${one.label}: ${String(one.value)}`)
              .join(' · ')}
            data-testid="facts-workbook-taken"
          />
        ) : (
          <Typography.Text data-testid="facts-no-workbook">{NO_WORKBOOK}</Typography.Text>
        )}

        <ol style={{ margin: 0, paddingInlineStart: 20 }}>
          {STEPS.map((step) => (
            <li key={step}>
              <Typography.Text>{step}</Typography.Text>
            </li>
          ))}
        </ol>

        {view.download && (
          <Space wrap>
            <Button
              type="primary"
              icon={<DownloadOutlined aria-hidden />}
              href={view.download.path}
              download={view.download.name}
              data-testid="facts-download"
            >
              {DOWNLOAD}
            </Button>
            <Typography.Text type="secondary">{view.download.say}</Typography.Text>
          </Space>
        )}

        {view.bring_in && (
          <BringIn
            id={view.id}
            act={{ allowed: view.bring_in.allowed, code: null, say: view.bring_in.say }}
            filesToken={null}
          />
        )}
      </Space>
    </Card>
  )
}
