import { Popover, Space, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import type { Act, Step } from '../../api/people'
import { studyRoute } from '../../kit/modules'
import { useResponsibilities } from './queries'
import { NOBODY_IN_PARTICULAR, aboutWords, whenWords } from './words'

/**
 * On a step's page: who the step is assigned to, who worked on it last, and
 * its history (ADR-0044). The steps a page stands for are `PAGE_STEPS`;
 * everything shown is the backend's
 * (GET /api/v2/studies/{id}/responsibilities, shared with "Who does what").
 */

/** The workflow steps each page of a study is the place of. */
const PAGE_STEPS: Record<string, string[]> = {
  facts: ['facts'],
  definition: ['definition'],
  files: ['files'],
  dataset: ['dataset'],
  pins: ['method'],
  process: ['process'],
  writing: ['writing', 'citations'],
  references: ['references'],
  setup: ['setup'],
  review: ['sections'],
  handoff: ['release'],
}

function History({ acts }: { acts: Act[] }) {
  return (
    <div style={{ maxWidth: 520, maxHeight: 360, overflowY: 'auto' }} data-testid="step-history">
      <ul style={{ margin: 0, paddingInlineStart: 18 }}>
        {acts.map((a) => (
          <li key={`${a.at}-${a.act}`}>
            <Typography.Text strong>{a.person?.name ?? NOBODY_IN_PARTICULAR}</Typography.Text>, {whenWords(a.at)}: {a.act}
            {a.about?.length ? <Typography.Text type="secondary"> ({aboutWords(a.about)})</Typography.Text> : null}
          </li>
        ))}
      </ul>
    </div>
  )
}

function OneStep({ step, acts, several, to }: { step: Step; acts: Act[]; several: boolean; to: string }) {
  return (
    <Space wrap size="small" data-testid={`step-who-${step.key}`}>
      {several && <Typography.Text strong>{step.title}:</Typography.Text>}
      <Typography.Text type="secondary">Assigned to</Typography.Text>
      <Tag color={step.assigned ? 'blue' : 'default'} style={{ margin: 0 }}>
        {step.assigned?.name ?? 'nobody'}
      </Tag>
      {step.last ? (
        <Typography.Text type="secondary">
          Last worked on by {step.last.person?.name ?? NOBODY_IN_PARTICULAR}, {whenWords(step.last.at)}
        </Typography.Text>
      ) : (
        <Typography.Text type="secondary">No act recorded yet</Typography.Text>
      )}
      {step.by_others > 0 && <Tag color="gold" style={{ margin: 0 }}>{step.by_others} by someone else</Tag>}
      {acts.length > 0 && (
        <Popover trigger="click" placement="bottomLeft" title={`${step.title}: what was done`} content={<History acts={acts} />}>
          <Typography.Link data-testid={`step-history-open-${step.key}`}>History ({acts.length})</Typography.Link>
        </Popover>
      )}
      <Link to={to}>Who does what</Link>
    </Space>
  )
}

export function StepWho({ studyId, page }: { studyId: string; page: string | undefined }) {
  const keys = page ? PAGE_STEPS[page] : undefined
  const read = useResponsibilities(keys ? studyId : undefined)
  if (!keys || !read.data) return null
  const steps = read.data.steps.filter((s) => keys.includes(s.key))
  if (steps.length === 0) return null
  return (
    <Space orientation="vertical" size={2} style={{ width: '100%', marginBottom: 12 }} data-testid="step-who">
      {steps.map((s) => (
        <OneStep key={s.key} step={s} several={steps.length > 1} acts={read.data.acts.filter((a) => a.step === s.key)} to={`${studyRoute(studyId)}/people`} />
      ))}
    </Space>
  )
}
