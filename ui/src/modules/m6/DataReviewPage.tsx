import { Alert, Card, Collapse, Descriptions, Input, Skeleton, Space, Table, Tag, Typography, type TableColumnsType } from 'antd'
import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import type { DataReview, LeftOutValue, ReviewAnimal, ReviewAssay } from '../../api/dataReview'
import { ItemList } from '../../kit/ItemList'
import { moduleById, moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useStudyState } from '../../kit/useStudyState'
import { StudyChoice } from '../m3'
import { useDataReview } from './queries'
import {
  ANIMALS_TITLE,
  ANIMALS_WHY,
  ASSAYS_TITLE,
  ASSAYS_WHY,
  CHECKLIST_TITLE,
  GROUPS_TITLE,
  GROUPS_WHY,
  GROUPS_WHY_NO_WORKBOOK,
  LEDE,
  LEFT_OUT_TITLE,
  LEFT_OUT_WHY,
  NOT_ACCOUNTED,
  PROBLEMS_TITLE,
  SAMPLES_TITLE,
  STATE_WORDS,
  TITLE,
  doseWords,
} from './words'

/**
 * M6 "Data review": is the data right, before anything is computed from it.
 *
 * Everything shown is the backend's (GET /api/v2/studies/{id}/data-review),
 * derived from what the file check and the combining wrote: the study's
 * animals and the gene expression samples (which the record counts together;
 * the page does not), each assay's coverage by group and by set, an animal
 * the files disagree about, the values the package left out, and a checklist
 * of what the earlier steps settled. The page informs and stops nothing; it
 * has no act.
 */

function Checklist({ view }: { view: DataReview }) {
  return (
    <Card size="small" title={CHECKLIST_TITLE} data-testid="checklist">
      <ItemList
        dense
        aria-label={CHECKLIST_TITLE}
        items={view.checklist}
        rowKey={(c) => c.id}
        rowProps={(c) => ({ 'data-testid': `check-${c.id}`, 'data-state': c.state })}
        render={(c) => {
          const m = moduleById(c.fix)
          // an item settled on this page links nowhere
          const to = m && m.id !== 'M6' ? moduleRoute(m.id, view.id) : undefined
          return (
            <Space wrap size="small">
              <Tag color={STATE_WORDS[c.state].color}>{STATE_WORDS[c.state].label}</Tag>
              <Typography.Text>{c.say}</Typography.Text>
              {m && to && c.state !== 'ok' && <Link to={to}>Go to {m.title}</Link>}
            </Space>
          )
        }}
      />
    </Card>
  )
}

function Groups({ view }: { view: DataReview }) {
  const sets = view.summary.sets.map((s) => s.set)
  return (
    <Card size="small" title={GROUPS_TITLE} data-testid="groups">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{view.summary.from_workbooks ? GROUPS_WHY : GROUPS_WHY_NO_WORKBOOK}</Typography.Text>
        <Table
          size="small"
          aria-label={GROUPS_TITLE}
          rowKey={(g) => `${g.dose_key}:${g.sex ?? ''}`}
          pagination={false}
          dataSource={view.groups}
          columns={[
            { title: 'Group', key: 'dose', render: (_, g) => doseWords(g.dose_key, view.dose_unit) },
            { title: 'Sex', key: 'sex', render: (_, g) => g.sex ?? 'not recorded' },
            { title: 'Animals', key: 'animals', render: (_, g) => g.animals },
            ...sets.map((name) => ({ title: name, key: name, render: (_: unknown, g: DataReview['groups'][number]) => g.sets[name] ?? 0 })),
          ]}
        />
      </Space>
    </Card>
  )
}

function Assays({ view }: { view: DataReview }) {
  const columns: TableColumnsType<ReviewAssay> = [
    {
      title: 'Assay',
      key: 'assay',
      render: (_, a) => (
        <Space orientation="vertical" size={0}>
          <Typography.Text strong>{a.title}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {a.kinds.map((k) => k.say).join(', ') || 'no file'}
          </Typography.Text>
        </Space>
      ),
    },
    ...view.groups.map((g) => ({
      title: `${doseWords(g.dose_key, view.dose_unit)}${view.groups.some((o) => o.sex !== g.sex) ? ` ${g.sex ?? ''}` : ''}`,
      key: `${g.dose_key}:${g.sex ?? ''}`,
      render: (_: unknown, a: ReviewAssay) => {
        const cell = a.by_group.find((c) => c.dose_key === g.dose_key && c.sex === g.sex)
        if (!cell) return null
        const whole = cell.with_data === cell.of
        return (
          <Typography.Text type={cell.with_data === 0 ? 'secondary' : undefined} strong={!whole && cell.with_data > 0}>
            {cell.with_data} of {cell.of}
          </Typography.Text>
        )
      },
    })),
    {
      title: 'Which animals',
      key: 'say',
      render: (_, a) => (
        <Space orientation="vertical" size={0}>
          <Typography.Text>{a.say}</Typography.Text>
          {a.note && <Typography.Text type="secondary">{a.note}</Typography.Text>}
        </Space>
      ),
    },
  ]
  return (
    <Card size="small" title={ASSAYS_TITLE} data-testid="assays">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{ASSAYS_WHY}</Typography.Text>
        <Table<ReviewAssay>
          size="small"
          aria-label={ASSAYS_TITLE}
          rowKey="assay"
          pagination={false}
          dataSource={view.assays}
          columns={columns}
          scroll={{ x: 900 }}
          onRow={(a) => ({ 'data-testid': `assay-${a.assay}` }) as React.HTMLAttributes<HTMLElement>}
        />
      </Space>
    </Card>
  )
}

function Animals({ view }: { view: DataReview }) {
  const [query, setQuery] = useState('')
  const assays = view.assays.filter((a) => a.assay !== 'Gene Expression')
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return view.animals
    return view.animals.filter((a) => [a.id, a.sex, a.set_say, a.dose === null ? '' : String(a.dose), a.removal_day].some((v) => (v ?? '').toLowerCase().includes(q)))
  }, [view.animals, query])
  const columns: TableColumnsType<ReviewAnimal> = [
    { title: 'Animal', key: 'id', render: (_, a) => <Typography.Text code>{a.id}</Typography.Text> },
    { title: 'Group', key: 'dose', render: (_, a) => (a.dose === null ? 'not recorded' : doseWords(String(a.dose), view.dose_unit)) },
    { title: 'Sex', key: 'sex', render: (_, a) => a.sex ?? 'not recorded' },
    { title: 'Set', key: 'set', render: (_, a) => a.set_say ?? 'not recorded' },
    { title: 'Removed', key: 'removed', render: (_, a) => a.removal_day ?? '' },
    ...assays.map((assay) => ({
      title: assay.title,
      key: assay.assay,
      render: (_: unknown, a: ReviewAnimal) => (a.assays[assay.assay] ? <Tag color="green">data</Tag> : <Typography.Text type="secondary">none</Typography.Text>),
    })),
    ...(view.summary.samples > 0 ? [{ title: 'Gene expression samples', key: 'samples', render: (_: unknown, a: ReviewAnimal) => a.samples.length || '' }] : []),
  ]
  return (
    <Collapse
      data-testid="animals"
      items={[
        {
          key: 'animals',
          label: (
            <span data-testid="animals-heading">
              <Typography.Text strong>{ANIMALS_TITLE}</Typography.Text> <Typography.Text type="secondary">({view.animals.length})</Typography.Text>
            </span>
          ),
          children: (
            <Space orientation="vertical" size="small" style={{ width: '100%' }}>
              <Typography.Text type="secondary">{ANIMALS_WHY}</Typography.Text>
              <Input.Search
                allowClear
                aria-label="Find an animal"
                placeholder="Find by animal number, group, sex or set"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                style={{ maxWidth: 420 }}
              />
              <Table<ReviewAnimal>
                size="small"
                aria-label={ANIMALS_TITLE}
                rowKey="id"
                dataSource={rows}
                columns={columns}
                pagination={{ pageSize: 25, hideOnSinglePage: true, showSizeChanger: false }}
                scroll={{ x: 1000 }}
              />
            </Space>
          ),
        },
      ]}
    />
  )
}

function LeftOut({ view }: { view: DataReview }) {
  if (view.left_out.length === 0) return null
  const columns: TableColumnsType<LeftOutValue> = [
    { title: 'Animal', key: 'animal', render: (_, v) => <Typography.Text code>{v.animal_id}</Typography.Text> },
    { title: 'Assay', key: 'assay', render: (_, v) => v.assay ?? '' },
    { title: 'Endpoint', key: 'endpoint', render: (_, v) => [v.endpoint, v.day].filter(Boolean).join(', ') },
    { title: 'Group', key: 'dose', render: (_, v) => (v.dose === null ? '' : doseWords(String(v.dose), view.dose_unit)) },
    { title: 'Value as recorded', key: 'value', render: (_, v) => (typeof v.value === 'string' || typeof v.value === 'number' ? String(v.value) : '') },
    { title: 'Why', key: 'why', render: (_, v) => v.reason_say ?? v.reason ?? '' },
    { title: 'Named by', key: 'file', render: (_, v) => (v.stated_in ? <Typography.Text code>{v.stated_in}</Typography.Text> : '') },
  ]
  return (
    <Card size="small" title={LEFT_OUT_TITLE} data-testid="left-out">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{LEFT_OUT_WHY}</Typography.Text>
        <Table<LeftOutValue>
          size="small"
          aria-label={LEFT_OUT_TITLE}
          rowKey={(v) => `${v.animal_id}:${v.endpoint ?? ''}:${v.day ?? ''}`}
          pagination={false}
          dataSource={view.left_out}
          columns={columns}
          expandable={{ rowExpandable: (v) => Boolean(v.note), expandedRowRender: (v) => <Typography.Text>{v.note}</Typography.Text> }}
          scroll={{ x: 900 }}
        />
      </Space>
    </Card>
  )
}

export function DataReviewPage() {
  const { id = '' } = useParams()
  const { data: state } = useStudyState(id)
  const isStudy = Boolean(state?.exists && state.kind !== 'report')
  const read = useDataReview(isStudy ? id : undefined)

  if (!state?.exists) return null
  if (state.kind === 'report') return <StudyChoice state={state} slug="data-review" />
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title="The data review could not be read" />
  const view = read.data
  const attention = view.checklist.some((c) => c.state !== 'ok')
  const next = view.next
  const nextModule = moduleById(next?.fix)
  const nextTo = nextModule ? moduleRoute(nextModule.id, id) : undefined
  const s = view.summary

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      <Alert
        type={!view.accounted ? 'info' : attention ? 'warning' : 'success'}
        showIcon
        data-testid="review-summary"
        title={view.say}
        description={
          <Space orientation="vertical" size={2}>
            <Typography.Text>{view.gate_say}</Typography.Text>
            {next && (
              <Typography.Text data-testid="review-next">
                <Typography.Text strong>Next: </Typography.Text>
                {nextTo ? <Link to={nextTo}>{next.say}</Link> : next.say}
              </Typography.Text>
            )}
          </Space>
        }
      />

      <Checklist view={view} />

      {!view.accounted ? (
        <Alert type="info" showIcon title={NOT_ACCOUNTED} data-testid="not-accounted" />
      ) : (
        <>
          <Descriptions size="small" bordered column={1} data-testid="counts">
            <Descriptions.Item label="Animals">
              <Space wrap size="small">
                <Typography.Text strong>{s.animals}</Typography.Text>
                {s.sets.map((x) => (
                  <Tag key={x.set}>
                    {x.set}: {x.animals}
                  </Tag>
                ))}
              </Space>
            </Descriptions.Item>
            {s.samples > 0 && (
              <Descriptions.Item label="Gene expression samples">
                <Space wrap size="small">
                  <Typography.Text strong>{s.samples}</Typography.Text>
                  <Typography.Text type={s.samples_traced === s.samples ? undefined : 'warning'}>
                    {s.samples_traced === s.samples ? 'each traced to its animal' : `${s.samples_traced} traced to an animal, ${s.samples - s.samples_traced} not`}
                  </Typography.Text>
                </Space>
              </Descriptions.Item>
            )}
            {view.study_number && <Descriptions.Item label="Study number">{view.study_number}</Descriptions.Item>}
          </Descriptions>
          {s.recorded_total !== null && s.samples > 0 && s.recorded_total !== s.animals && (
            <Typography.Text type="secondary" data-testid="recorded-total">
              The animal accounting on record counts {s.recorded_total}: it lists each gene expression sample as if it were an animal. The counts above keep the two
              apart.
            </Typography.Text>
          )}

          {view.problems.length > 0 && (
            <Alert
              type="error"
              showIcon
              data-testid="problems"
              title={PROBLEMS_TITLE}
              description={<ItemList dense aria-label={PROBLEMS_TITLE} items={view.problems} rowKey={(_, i) => `p-${i}`} render={(say) => <Typography.Text>{say}</Typography.Text>} />}
            />
          )}

          <Groups view={view} />
          <Assays view={view} />
          <Animals view={view} />

          {view.samples_untraced.length > 0 && (
            <Collapse
              data-testid="samples-untraced"
              items={[
                {
                  key: 'samples',
                  label: (
                    <span>
                      <Typography.Text strong>{SAMPLES_TITLE}</Typography.Text> <Typography.Text type="secondary">({view.samples_untraced.length})</Typography.Text>
                    </span>
                  ),
                  children: (
                    <Typography.Paragraph style={{ margin: 0, fontFamily: 'monospace', fontSize: 12 }}>{view.samples_untraced.join(', ')}</Typography.Paragraph>
                  ),
                },
              ]}
            />
          )}

          <LeftOut view={view} />
        </>
      )}
    </Space>
  )
}
