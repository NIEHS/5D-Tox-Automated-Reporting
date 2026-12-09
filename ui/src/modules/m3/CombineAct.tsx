import { Alert, Button, Space, Typography } from 'antd'
import { Link } from 'react-router'
import { type IntegrateSummary } from '../../api/demoData'
import type { ExistingStudyState } from '../../api/types'
import { moduleById, moduleRoute } from '../../kit/modules'

export const COMBINE_LABEL = 'Combine the files into one dataset'

/** The one act of the page, offered only where the backend allows it, with the reason where it does not. */
export function CombineAct({ state, onStart }: { state: ExistingStudyState; onStart: () => void }) {
  const legal = state.legal_actions.includes('INTEGRATE')
  const next = state.stands.next
  const nextModule = moduleById(next?.fix)
  const nextPath = nextModule ? moduleRoute(nextModule.id, state.id) : undefined
  return (
    <Space orientation="vertical" size="small" data-testid="combine-act">
      <Button type="primary" size="large" disabled={!legal} onClick={onStart}>
        {COMBINE_LABEL}
      </Button>
      {legal ? (
        <Typography.Text type="secondary">
          It takes about half a minute. Every animal is then accounted for across the files, as part of the same step.
        </Typography.Text>
      ) : (
        <Typography.Text data-testid="combine-why-not">
          Not available now: {state.stands.say}.
          {next ? (
            <>
              {' '}
              Next step: {nextPath && nextModule?.id !== 'M3' ? <Link to={nextPath}>{next.say}</Link> : next.say}.
            </>
          ) : null}
        </Typography.Text>
      )}
    </Space>
  )
}

export function RunOutcome({ summary, state }: { summary: IntegrateSummary; state: ExistingStudyState }) {
  const next = state.stands.next
  const nextModule = moduleById(next?.fix)
  const nextPath = nextModule ? moduleRoute(nextModule.id, state.id) : undefined
  return (
    <Alert
      type="success"
      showIcon
      closable
      data-testid="combine-outcome"
      title="The files were combined into one dataset."
      description={
        <Space orientation="vertical" size={2}>
          <Typography.Text>
            {summary.experiments ?? 0} experiments; {summary.own_bmd_analyses ?? 0} result sets of the study&apos;s own benchmark dose analysis; the
            animals accounted for, with {summary.accounting_problems ?? 0} {summary.accounting_problems === 1 ? 'inconsistency' : 'inconsistencies'} found.
          </Typography.Text>
          {summary.data_approval_withdrawn && (
            <Typography.Text>The earlier review of the data no longer holds: it was made on the dataset this one replaces.</Typography.Text>
          )}
          {next && nextPath && nextModule?.id !== 'M3' && (
            <Typography.Text>
              Next step: <Link to={nextPath}>{next.say}</Link>
            </Typography.Text>
          )}
        </Space>
      }
    />
  )
}
