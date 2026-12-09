import { Button, Card, Input, Modal, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { NAME, type QueryView } from '../../api/crawl'
import type { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { Plan } from './common'
import { here } from './helpers'
import { NAME_TAKEN, RUN, RUN_CONFIRM_TITLE, RUN_DIRTY, RUN_LONG, RUN_NAME, RUN_NAME_NEEDED, RUN_TITLE, nameProblem } from './words'

/** A crawl of the saved text into a knowledge base a person names, confirmed with what it does. */
export function RunCrawl({
  view,
  dirty,
  busy,
  error,
  said,
  start,
}: {
  view: QueryView
  dirty: boolean
  busy: boolean
  error: ApiError | null
  said: string | null
  start: (kb: string) => Promise<boolean>
}) {
  const [kb, setKb] = useState('')
  const [confirm, setConfirm] = useState(false)
  const typed = kb.trim()
  const problem = typed === '' ? null : !NAME.test(typed) ? nameProblem(typed, view.name_rule) : view.names_taken.includes(typed) ? NAME_TAKEN : null
  const whyNot = !view.acts.run.allowed ? view.acts.run.say : dirty ? RUN_DIRTY : typed === '' ? RUN_NAME_NEEDED : null
  const runs = view.check.plan.filter((s) => s.runs)

  return (
    <Card title={RUN_TITLE} data-testid="run">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {view.check.plan.length > 0 && <Plan plan={view.check.plan} />}
        <label style={{ display: 'block', maxWidth: 420 }}>
          <Typography.Text strong>{RUN_NAME}</Typography.Text>
          <Input aria-label={RUN_NAME} value={kb} disabled={busy} status={problem ? 'error' : undefined} onChange={(e) => setKb(e.target.value)} />
        </label>
        {problem && (
          <Typography.Text type="danger" data-testid="run-name-problem">
            {problem}
          </Typography.Text>
        )}
        <Space wrap>
          <Button type="primary" loading={busy} disabled={whyNot !== null || problem !== null} onClick={() => setConfirm(true)}>
            {RUN}
          </Button>
          {whyNot && (
            <Typography.Text type="secondary" data-testid="run-why-not">
              {whyNot}
            </Typography.Text>
          )}
        </Space>
        {said && (
          <Typography.Text type="success" role="status" data-testid="run-started">
            {said}
          </Typography.Text>
        )}
        {error && <Refusal error={here(error)} title="No crawl was started" />}
      </Space>

      <Modal
        open={confirm}
        title={RUN_CONFIRM_TITLE}
        okText={RUN}
        confirmLoading={busy}
        onCancel={() => setConfirm(false)}
        onOk={() =>
          void start(typed).then((ok) => {
            setConfirm(false)
            if (ok) setKb('')
          })
        }
      >
        <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="run-confirm">
          <Typography.Paragraph style={{ margin: 0 }}>
            The saved text of <Typography.Text strong>{view.name}</Typography.Text> is run into a new knowledge base named{' '}
            <Typography.Text strong>{typed}</Typography.Text>, in {runs.length} {runs.length === 1 ? 'stage' : 'stages'}:
          </Typography.Paragraph>
          <Space wrap size={4}>
            {runs.map((s) => (
              <Tag key={s.stage}>{s.label}</Tag>
            ))}
          </Space>
          <Typography.Paragraph style={{ margin: 0 }}>{view.sent_say}</Typography.Paragraph>
          <Typography.Paragraph style={{ margin: 0 }}>{RUN_LONG}</Typography.Paragraph>
        </Space>
      </Modal>
    </Card>
  )
}
