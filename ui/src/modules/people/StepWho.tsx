import { Alert, Popover, Space, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import type { Act, Step } from '../../api/people'
import { studyRoute } from '../../kit/modules'
import { useResponsibilities } from './queries'
import { NOBODY_IN_PARTICULAR, NOT_MINE, aboutWords, whenWords } from './words'

/**
 * On a step's page: who the step is assigned to, who worked on it last, and
 * its history (ADR-0044). Which steps a page is the place of is the
 * backend's (`Step.page`), as is everything shown
 * (GET /api/v2/studies/{id}/responsibilities, shared with "Who does what").
 */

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
  const read = useResponsibilities(page ? studyId : undefined)
  if (!page || !read.data) return null
  const steps = read.data.steps.filter((s) => s.page === page)
  if (steps.length === 0) return null
  return (
    <Space orientation="vertical" size={2} style={{ width: '100%', marginBottom: 12 }} data-testid="step-who">
      {steps
        .filter((s) => s.mine && !s.mine.allowed)
        .map((s) => (
          <Alert key={`mine-${s.key}`} type="warning" showIcon title={NOT_MINE} description={s.mine?.say} data-testid={`step-not-mine-${s.key}`} />
        ))}
      {steps.map((s) => (
        <OneStep key={s.key} step={s} several={steps.length > 1} acts={read.data.acts.filter((a) => a.step === s.key)} to={`${studyRoute(studyId)}/people`} />
      ))}
    </Space>
  )
}
