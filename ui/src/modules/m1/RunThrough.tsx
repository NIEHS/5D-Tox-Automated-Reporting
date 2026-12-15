import { CheckCircleOutlined, ClockCircleOutlined, MinusCircleOutlined, PauseCircleOutlined, PlayCircleOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import type { ApiError } from '../../api/errors'
import { getRunThroughPlan, runThrough, type RunThroughPlan, type RunThroughStep } from '../../api/runThrough'
import { ItemList } from '../../kit/ItemList'
import { MODULES, moduleRoute, studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { studyKey } from '../../kit/useStudyState'
import { Wait } from '../../kit/Wait'

/**
 * "Run the steps through": the study's steps from the file check to Process
 * taken one after another, in one act. The run decides nothing: it uses the
 * steps the pages use and stops at the first one that is refused, with that
 * refusal. Which steps it would take, and what is known now to stop it, are
 * the backend's (GET /api/v2/studies/{id}/run-through).
 */

export const RUN_THROUGH_TITLE = 'Run the steps through'
export const RUN_THROUGH_BUTTON = 'Run the steps through'
export const RUN_THROUGH_WHAT =
  'For a study whose files and study facts are complete: every step from the file check to the Word file is taken in turn, with no page in between. The run decides nothing, and it speaks for nobody. It stops at the first step that is refused, and says why and where that is settled.'
export const RUN_THROUGH_DONE = 'The steps were run through.'

const STATE_WORDS: Record<RunThroughStep['state'], string> = {
  done: 'done',
  will_run: 'will be run',
  waits: 'waits for a person',
  after: 'reached when the steps before it are done',
  not_run: 'not part of the run',
}

function StateIcon({ state }: { state: RunThroughStep['state'] }) {
  switch (state) {
    case 'done':
      return <CheckCircleOutlined aria-hidden style={{ color: '#52c41a' }} />
    case 'will_run':
      return <PlayCircleOutlined aria-hidden style={{ color: '#1677ff' }} />
    case 'waits':
      return <PauseCircleOutlined aria-hidden style={{ color: '#fa8c16' }} />
    case 'after':
      return <ClockCircleOutlined aria-hidden style={{ color: '#8c8c8c' }} />
    case 'not_run':
      return <MinusCircleOutlined aria-hidden style={{ color: '#8c8c8c' }} />
  }
}

function Step({ studyId, s }: { studyId: string; s: RunThroughStep }) {
  // a study's step on a report's page leads to that study's pages
  const to = s.fix ? moduleRoute(s.fix, s.study ?? studyId) : s.study ? studyRoute(s.study) : undefined
  const page = s.fix ? MODULES.find((m) => m.id === s.fix)?.title : s.study ? 'the study' : undefined
  return (
    <Space orientation="vertical" size={0} data-testid={`run-step-${s.step}`} data-state={s.state}>
      <Space wrap>
        <StateIcon state={s.state} />
        <Typography.Text strong>{s.title}</Typography.Text>
        <Typography.Text type="secondary">{STATE_WORDS[s.state]}</Typography.Text>
      </Space>
      <Typography.Text type={s.state === 'done' ? 'secondary' : undefined}>{s.say}</Typography.Text>
      {(s.state === 'waits' || s.state === 'not_run' || (s.state === 'done' && s.fix)) && to && page && <Link to={to}>Go to {page}</Link>}
    </Space>
  )
}

export function RunThrough({ studyId }: { studyId: string }) {
  const [running, setRunning] = useState(false)
  const [ended, setEnded] = useState<'done' | null>(null)
  const plan = useQuery<RunThroughPlan, ApiError>({
    queryKey: [...studyKey(studyId), 'run-through'],
    queryFn: ({ signal }) => getRunThroughPlan(studyId, signal),
  })
  const p = plan.data
  return (
    <>
      {running && (
        <Wait
          studyId={studyId}
          title="Running the steps, one after another"
          note="This takes minutes; the analysis is most of it, and a language model is asked where text is to be written or read. If a step is refused, the run stops there and says why."
          start={() => runThrough(studyId)}
          onFinish={(outcome) => setEnded(outcome.ok ? 'done' : null)}
          onClose={() => setRunning(false)}
        />
      )}
      <Card title={RUN_THROUGH_TITLE} size="small" data-testid="run-through">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text type="secondary">{RUN_THROUGH_WHAT}</Typography.Text>
          {plan.error && <Refusal error={plan.error} studyId={studyId} title="The steps could not be read" />}
          {p && (
            <>
              {p.member_say && (
                <Typography.Text type="secondary" data-testid="run-through-member">
                  {p.member_say}
                </Typography.Text>
              )}
              <ItemList dense aria-label="The steps of a run" items={p.steps} rowKey={(s) => s.step} render={(s) => <Step studyId={studyId} s={s} />} />
              {ended === 'done' && (
                <Alert
                  type="success"
                  showIcon
                  title={RUN_THROUGH_DONE}
                  description={
                    <Space orientation="vertical" size={4}>
                      <span>{p.after_say}</span>
                      {p.kind !== 'member' && <Link to={moduleRoute('D3', studyId) ?? '.'}>Go to Preview and downloads for the Word file</Link>}
                    </Space>
                  }
                  data-testid="run-through-done"
                />
              )}
              {!p.act.allowed && p.act.say && ended !== 'done' && (
                <Typography.Text type="secondary" data-testid="run-through-why-not">
                  {p.act.say}
                </Typography.Text>
              )}
              <Space wrap>
                <Button
                  type="primary"
                  disabled={!p.act.allowed}
                  onClick={() => {
                    setEnded(null)
                    setRunning(true)
                  }}
                >
                  {RUN_THROUGH_BUTTON}
                </Button>
                {p.act.allowed && <Typography.Text type="secondary">{p.after_say}</Typography.Text>}
              </Space>
            </>
          )}
        </Space>
      </Card>
    </>
  )
}
