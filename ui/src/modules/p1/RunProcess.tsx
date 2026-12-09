import { Alert, Button, Card, Descriptions, Space, Typography } from 'antd'
import { Link } from 'react-router'
import { type ProcessSummary, type StudyParameters } from '../../api/demoData'
import type { ExistingStudyState } from '../../api/types'
import { ItemList } from '../../kit/ItemList'
import { moduleById, moduleRoute } from '../../kit/modules'
import { RUN_LABEL, RUN_NOTE, reviewWhyWords } from './words'

export function NextStep({ state }: { state: ExistingStudyState }) {
  const next = state.stands.next
  const m = moduleById(next?.fix)
  const to = m ? moduleRoute(m.id, state.id) : undefined
  if (!next) return null
  return (
    <Typography.Text data-testid="next-step">
      Next step: {to && m?.id !== 'P1' ? <Link to={to}>{next.say}</Link> : next.say}
    </Typography.Text>
  )
}

function UnitList({ title, units }: { title: string; units: { unit: string; say: string }[] }) {
  return (
    <div>
      <Typography.Text strong>
        {title} ({units.length})
      </Typography.Text>
      {units.length === 0 ? (
        <div>
          <Typography.Text type="secondary">Nothing.</Typography.Text>
        </div>
      ) : (
        <ItemList dense aria-label={title} items={units} rowKey={(u) => u.unit} render={(u) => <Typography.Text>{u.say}</Typography.Text>} />
      )}
    </div>
  )
}

export function Outcome({ summary, state }: { summary: ProcessSummary; state: ExistingStudyState }) {
  const units = summary.units
  const written = summary.result_sections?.written ?? []
  const unchanged = summary.result_sections?.unchanged ?? []
  const review = summary.approvals_affected?.needs_review ?? []
  const held = summary.approvals_affected?.held ?? []
  const writing = moduleRoute('D2', state.id)
  const titleOf = (key: string) => state.sections.find((s) => s.key === key)?.title ?? key
  return (
    <Card size="small" title="What the analysis did" data-testid="process-outcome">
      <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
        <Alert type="success" showIcon title="The analysis ran to its end." />
        {units?.recorded ? (
          <Space size="large" align="start" wrap>
            <UnitList title="Computed in this run" units={units.computed ?? []} />
            <UnitList title="Unchanged, reused" units={units.reused ?? []} />
          </Space>
        ) : (
          <Typography.Text type="secondary" data-testid="units-not-recorded">
            What was computed and what was reused was not recorded for this run.
          </Typography.Text>
        )}
        <Descriptions size="small" column={1} bordered>
          <Descriptions.Item label="Results sections written">
            {written.length === 0 ? 'None' : written.map(titleOf).join(', ')}
            {unchanged.length > 0 && (
              <div>
                <Typography.Text type="secondary">Unchanged, left as they were: {unchanged.map(titleOf).join(', ')}</Typography.Text>
              </div>
            )}
          </Descriptions.Item>
          <Descriptions.Item label="Approvals affected">
            {review.length === 0 && held.length === 0 ? (
              'None'
            ) : (
              <Space orientation="vertical" size={2}>
                {review.map((r) => (
                  <Typography.Text key={r.key} type="warning">
                    {titleOf(r.key)}: its approval was withdrawn because {reviewWhyWords(r.why)}; it has to be approved again.
                  </Typography.Text>
                ))}
                {held.map((key) => (
                  <Typography.Text key={key}>{titleOf(key)}: it belongs to a person, so the new text was not put in its place.</Typography.Text>
                ))}
              </Space>
            )}
          </Descriptions.Item>
          <Descriptions.Item label="Summary">
            {summary.summary?.written
              ? `Written (${summary.summary.paragraphs} paragraphs)`
              : summary.summary?.held
                ? 'Left as it was: it was written or approved by a person'
                : 'Not rewritten'}
          </Descriptions.Item>
          <Descriptions.Item label="Citations the check removed">
            {summary.citations_removed === null || summary.citations_removed === undefined ? (
              <Typography.Text type="secondary">The run wrote no reference list.</Typography.Text>
            ) : (
              <Space size="small" wrap>
                <Typography.Text strong data-testid="citations-removed">
                  {summary.citations_removed}
                </Typography.Text>
                <Typography.Text type="secondary">citations in the drafted text could not be traced to a paper that was supplied, and were removed.</Typography.Text>
                {writing && <Link to={writing}>See the citations</Link>}
              </Space>
            )}
          </Descriptions.Item>
        </Descriptions>
        <NextStep state={state} />
      </Space>
    </Card>
  )
}

/** The one act, offered only where the backend allows it, with the reason where it does not. */
export function RunAct({
  state,
  parameters,
  parametersFailed,
  onStart,
}: {
  state: ExistingStudyState
  parameters: StudyParameters | undefined
  parametersFailed: boolean
  onStart: () => void
}) {
  const legal = state.legal_actions.includes('PROCESS')
  const unchosen = state.pins.method?.suggestion !== undefined
  const why = !legal
    ? `Not available now: ${state.stands.say}.`
    : parametersFailed
      ? "Not available now: the study's parameters could not be read, so it is not known whether any is missing."
      : !parameters
        ? "Reading the study's parameters."
        : !parameters.complete
          ? 'Not available now: a study parameter is missing or in conflict (above).'
          : unchosen
            ? 'Not available now: no person has chosen the analysis method (above).'
            : null
  const next = state.stands.next
  const m = moduleById(next?.fix)
  const to = m ? moduleRoute(m.id, state.id) : undefined
  return (
    <Space orientation="vertical" size="small" data-testid="run-act">
      <Button type="primary" size="large" disabled={why !== null} onClick={onStart}>
        {RUN_LABEL}
      </Button>
      {why === null ? (
        <Typography.Text type="secondary">
          {RUN_NOTE} The run goes on if this page is closed or reloaded; it cannot be stopped.
          {state.processed ? ' The analysis has been run before: running it again computes what changed since and reuses the rest.' : ''}
        </Typography.Text>
      ) : (
        <Typography.Text data-testid="run-why-not">
          {why}
          {!legal && next ? <> Next step: {to && m?.id !== 'P1' ? <Link to={to}>{next.say}</Link> : next.say}.</> : null}
        </Typography.Text>
      )}
    </Space>
  )
}
