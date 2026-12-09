import { ArrowRightOutlined } from '@ant-design/icons'
import { Alert, Button, Form, Space, Typography } from 'antd'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { CreationCheck } from '../../api/types'
import { IdField } from '../../kit/IdField'
import { studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useCreationCheck, useStudyDetail } from './queries'

const CHECK_DEBOUNCE_MS = 350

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
export function StepId({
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
