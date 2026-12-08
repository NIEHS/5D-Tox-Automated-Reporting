import { useMutation } from '@tanstack/react-query'
import { Alert, Card, Input, Select, Skeleton, Space, Table, Tag, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { ApiError } from '../../api/errors'
import { assignStep, type Act, type Responsibilities, type Step } from '../../api/people'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useResponsibilities } from './queries'
import {
  ABOUT_FILTER,
  ACTS_TITLE,
  ADD_PEOPLE_FIRST,
  APPROVING,
  ASSIGNED_TO,
  ASSIGN_NOBODY,
  BUILDING,
  BY_OTHERS,
  NOBODY_IN_PARTICULAR,
  NO_ACTS,
  PICK_FIRST,
  WHO_TITLE,
  aboutWords,
  whenWords,
} from './words'

/**
 * A study's or report's steps, each with the person it is assigned to and
 * who did it (ADR-0044). Assigning stops nobody; the page shows where someone
 * other than the assigned person acted. Everything shown is the backend's
 * (GET /api/v2/studies/{id}/responsibilities).
 */

function Steps({ studyId, view, kind, title }: { studyId: string; view: Responsibilities; kind: Step['kind']; title: string }) {
  const invalidate = useInvalidateStudy()
  const assign = useMutation<unknown, ApiError, { step: string; person: string | null }>({
    mutationFn: (v) => assignStep(studyId, v.step, v.person),
    onSettled: () => invalidate(studyId),
  })
  const people = view.people ?? []
  return (
    <Card size="small" title={title} data-testid={`steps-${kind}`}>
      {assign.error && <Refusal error={assign.error} />}
      <Table<Step>
        size="small"
        rowKey="key"
        pagination={false}
        dataSource={view.steps.filter((s) => s.kind === kind)}
        columns={[
          {
            title: 'Step',
            key: 'step',
            width: '34%',
            render: (_, s) => (
              <Space orientation="vertical" size={0}>
                <Typography.Text strong>{s.title}</Typography.Text>
                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                  {s.say}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: ASSIGNED_TO,
            key: 'assigned',
            width: 220,
            render: (_, s) => (
              <Select<string>
                aria-label={`${ASSIGNED_TO}: ${s.title}`}
                size="small"
                allowClear
                placeholder={ASSIGN_NOBODY}
                style={{ width: 200 }}
                value={s.assigned?.id ?? null}
                // a person set aside stays named on the step they hold
                options={[
                  ...people.map((p) => ({ value: p.id, label: p.name })),
                  ...(s.assigned && !people.some((p) => p.id === s.assigned?.id) ? [{ value: s.assigned.id, label: `${s.assigned.name} (set aside)` }] : []),
                ]}
                loading={assign.isPending && assign.variables?.step === s.key}
                onChange={(id) => assign.mutate({ step: s.key, person: id ?? null })}
                data-testid={`assign-${s.key}`}
              />
            ),
          },
          {
            title: 'Done by',
            key: 'done',
            render: (_, s) => (
              <Space orientation="vertical" size={2} data-testid={`done-${s.key}`}>
                {s.done_by.length === 0 ? (
                  <Typography.Text type="secondary">Nothing done yet</Typography.Text>
                ) : (
                  <Space wrap size={4}>
                    {s.done_by.map((d) => (
                      <Tag key={d.id ?? 'nobody'} color={s.assigned && d.id !== s.assigned.id ? 'gold' : 'blue'} style={{ margin: 0 }}>
                        {d.name ?? NOBODY_IN_PARTICULAR}: {d.acts}
                      </Tag>
                    ))}
                  </Space>
                )}
                {s.last && (
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    Last: {s.last.act}, {s.last.person?.name ?? NOBODY_IN_PARTICULAR}, {whenWords(s.last.at)}
                  </Typography.Text>
                )}
                {s.by_others > 0 && (
                  <Typography.Text type="warning" style={{ fontSize: 12 }}>
                    {s.by_others} {BY_OTHERS}
                  </Typography.Text>
                )}
              </Space>
            ),
          },
        ]}
      />
    </Card>
  )
}

export function WhoDoesWhat() {
  const { id } = useParams()
  const read = useResponsibilities(id)
  const view = read.data
  const titles = new Map(view?.steps.map((s) => [s.key, s.title]) ?? [])
  const [about, setAbout] = useState('')
  const wanted = about.trim().toLowerCase()
  const shown = (view?.acts ?? []).filter((a) => !wanted || aboutWords(a.about).toLowerCase().includes(wanted))

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="who-does-what">
      <Typography.Title level={3} style={{ margin: 0 }}>
        {WHO_TITLE}
      </Typography.Title>
      {read.isPending && <Skeleton active />}
      {read.error && <Refusal error={read.error} title="Who does what could not be read" />}
      {view && id && (
        <>
          <Typography.Paragraph style={{ margin: 0 }}>{view.what_say}</Typography.Paragraph>
          <Typography.Text type="secondary">{view.identity_say}</Typography.Text>
          <Alert type={view.steps.every((s) => s.assigned) ? 'success' : 'info'} showIcon title={view.say} data-testid="who-say" />
          {!view.me && <Alert type="warning" showIcon title={PICK_FIRST} data-testid="nobody-picked" />}
          {(view.people ?? []).length === 0 && <Alert type="info" showIcon title={ADD_PEOPLE_FIRST} action={<Link to="/people">People</Link>} />}
          <Steps studyId={id} view={view} kind="build" title={BUILDING} />
          <Steps studyId={id} view={view} kind="approve" title={APPROVING} />
          <Card
            size="small"
            title={`${ACTS_TITLE} (${view.acts_total ?? view.acts.length})`}
            extra={<Input allowClear size="small" style={{ width: 360 }} aria-label={ABOUT_FILTER} placeholder={ABOUT_FILTER} value={about} onChange={(e) => setAbout(e.target.value)} data-testid="acts-about" />}
            data-testid="acts"
          >
            <Table<Act>
              size="small"
              rowKey={(a) => `${a.at}-${a.act}`}
              pagination={shown.length > 25 ? { pageSize: 25, showSizeChanger: false } : false}
              locale={{ emptyText: NO_ACTS }}
              dataSource={shown}
              columns={[
                { title: 'When', key: 'at', width: 190, render: (_, a) => whenWords(a.at) },
                { title: 'Who', key: 'who', width: 200, render: (_, a) => a.person?.name ?? <Typography.Text type="secondary">{NOBODY_IN_PARTICULAR}</Typography.Text> },
                { title: 'Step', key: 'step', width: 240, render: (_, a) => (a.step ? (titles.get(a.step) ?? a.step) : '') },
                { title: 'What', dataIndex: 'act', key: 'act' },
                { title: 'About', key: 'about', width: '24%', render: (_, a) => aboutWords(a.about) },
              ]}
            />
          </Card>
        </>
      )}
    </Space>
  )
}
