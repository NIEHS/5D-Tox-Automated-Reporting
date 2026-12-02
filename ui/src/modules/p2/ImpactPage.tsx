import { Alert, Card, Skeleton, Space, Tag, Typography } from 'antd'
import { Link, useParams } from 'react-router'
import type { ImpactChange, ImpactPart, ImpactSection, ImpactView } from '../../api/impact'
import { ItemList } from '../../kit/ItemList'
import { moduleById, moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useStudyState } from '../../kit/useStudyState'
import { StudyChoice } from '../m3'
import { useImpact } from './queries'
import {
  AFFECTS,
  APPROVALS,
  APPROVALS_AT_RISK,
  APPROVALS_LOST,
  CANNOT_SAY,
  CHANGES_TITLE,
  CLEARED,
  KEPT,
  LEDE,
  NOTHING_NOW,
  NOT_BUILT_TITLE,
  NOT_NOW,
  OUT_OF_DATE,
  OUT_OF_DATE_WHY,
  PARTS,
  REPORT_CHANGES_TITLE,
  RUN_AGAIN,
  SECTIONS_REMOVED,
  STANDING_TITLE,
  TITLE,
  UNDO,
  UNDO_WORDS,
} from './words'

/**
 * P2 "What a change affects": for the study as it stands now, what each kind
 * of change would redo or undo, read before the change is made.
 *
 * Everything shown is the backend's (GET /api/v2/studies/{id}/impact), read
 * from the derivation each act itself uses. The page has no act: each change
 * is made on its own page, linked here, which asks again before anything is
 * cleared. A report over several studies offers the choice of its studies and
 * lists what can be changed on the report itself; a published book's content
 * says that nothing in it can be changed.
 */

function ModuleLink({ fix, studyId, children }: { fix: string | null | undefined; studyId: string; children?: React.ReactNode }) {
  const m = moduleById(fix)
  const to = m ? moduleRoute(m.id, studyId) : undefined
  if (!m || !to) return <>{children}</>
  return <Link to={to}>{children ?? m.title}</Link>
}

function Part({ label, testid, children }: { label: string; testid: string; children: React.ReactNode }) {
  return (
    <div data-testid={testid}>
      <Typography.Text strong>{label}</Typography.Text>
      <div>{children}</div>
    </div>
  )
}

function Lines({ label, items }: { label: string; items: readonly string[] }) {
  return <ItemList dense aria-label={label} items={items} rowKey={(_, i) => `l-${i}`} render={(say) => <Typography.Text>{say}</Typography.Text>} />
}

function Sections({ label, items }: { label: string; items: readonly ImpactSection[] }) {
  return (
    <Space wrap size={[4, 4]} aria-label={label} role="list">
      {items.map((s, i) => (
        <Tag key={s.key ?? `${s.title}-${i}`} role="listitem">
          {s.title}
        </Tag>
      ))}
    </Space>
  )
}

function DeleteParts({ parts }: { parts: readonly ImpactPart[] }) {
  return (
    <ItemList
      aria-label={PARTS}
      items={parts}
      rowKey={(p) => p.id}
      rowProps={(p) => ({ 'data-testid': `part-${p.id}` })}
      render={(p) => (
        <Space orientation="vertical" size={2} style={{ width: '100%' }}>
          <Typography.Text strong>{p.label}</Typography.Text>
          {!p.allowed && p.why_not && <Typography.Text type="warning">{p.why_not}</Typography.Text>}
          <Lines label={`${p.label}: what goes`} items={p.deletes} />
          {p.approvals.length > 0 && (
            <Typography.Text>
              {APPROVALS_LOST}: {p.approvals.join(', ')}
            </Typography.Text>
          )}
          <Typography.Text type="secondary">{p.kept_say}</Typography.Text>
          {p.cost_say && <Typography.Text type="secondary">{p.cost_say}</Typography.Text>}
        </Space>
      )}
    />
  )
}

function Change({ change, studyId }: { change: ImpactChange; studyId: string }) {
  const where = moduleById(change.where)
  const atRisk = change.approvals_at_risk ?? []
  const removed = change.sections_removed ?? []
  const parts = change.parts ?? []
  return (
    <Card
      size="small"
      data-testid={`change-${change.id}`}
      data-affects={String(change.affects)}
      title={
        <Space wrap size="small">
          <Typography.Text strong>{change.title}</Typography.Text>
          <Tag color={change.affects ? 'orange' : undefined}>{change.affects ? AFFECTS : NOTHING_NOW}</Tag>
        </Space>
      }
      extra={
        where && (
          <Typography.Text data-testid={`where-${change.id}`}>
            Made on <ModuleLink fix={change.where} studyId={studyId} />
          </Typography.Text>
        )
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{change.what}</Typography.Text>
        <Typography.Text data-testid={`say-${change.id}`}>{change.say}</Typography.Text>

        {!change.can.allowed && (
          <Alert
            type="info"
            showIcon
            data-testid={`cannot-${change.id}`}
            title={NOT_NOW}
            description={
              <Space orientation="vertical" size={2}>
                {change.can.say && <Typography.Text>{change.can.say}</Typography.Text>}
                {change.can.fix && (
                  <Typography.Text>
                    Settled on <ModuleLink fix={change.can.fix} studyId={studyId} />
                  </Typography.Text>
                )}
              </Space>
            }
          />
        )}

        {change.cleared.length > 0 && (
          <Part label={CLEARED} testid={`cleared-${change.id}`}>
            <Lines label={`${change.title}: ${CLEARED}`} items={change.cleared.map((c) => c.say)} />
          </Part>
        )}
        {change.run_again.length > 0 && (
          <Part label={RUN_AGAIN} testid={`run-again-${change.id}`}>
            <ItemList
              dense
              aria-label={`${change.title}: ${RUN_AGAIN}`}
              items={change.run_again}
              rowKey={(_, i) => `r-${i}`}
              render={(r) => (
                <Typography.Text>
                  {r.say} (<ModuleLink fix={r.fix} studyId={studyId} />)
                </Typography.Text>
              )}
            />
          </Part>
        )}
        {change.out_of_date.length > 0 && (
          <Part label={OUT_OF_DATE} testid={`out-of-date-${change.id}`}>
            <Sections label={`${change.title}: ${OUT_OF_DATE}`} items={change.out_of_date} />
            <Typography.Text type="secondary">{OUT_OF_DATE_WHY}</Typography.Text>
          </Part>
        )}
        {change.approvals.length > 0 && (
          <Part label={change.id === 'delete' || change.id === 'start_over' ? APPROVALS_LOST : APPROVALS} testid={`approvals-${change.id}`}>
            <Sections label={`${change.title}: ${APPROVALS}`} items={change.approvals} />
          </Part>
        )}
        {atRisk.length > 0 && (
          <Part label={APPROVALS_AT_RISK} testid={`at-risk-${change.id}`}>
            <Sections label={`${change.title}: ${APPROVALS_AT_RISK}`} items={atRisk} />
          </Part>
        )}
        {removed.length > 0 && (
          <Part label={SECTIONS_REMOVED} testid={`removed-${change.id}`}>
            <Sections label={`${change.title}: ${SECTIONS_REMOVED}`} items={removed} />
          </Part>
        )}
        {parts.length > 0 && (
          <Part label={PARTS} testid={`parts-${change.id}`}>
            <DeleteParts parts={parts} />
          </Part>
        )}
        {change.kept.length > 0 && (
          <Part label={KEPT} testid={`kept-${change.id}`}>
            <Lines label={`${change.title}: ${KEPT}`} items={change.kept} />
          </Part>
        )}
        <Part label={UNDO} testid={`undo-${change.id}`}>
          <Typography.Text>
            <Typography.Text strong>{UNDO_WORDS[change.undo.possible]}. </Typography.Text>
            {change.undo.say}
          </Typography.Text>
        </Part>
        {change.cannot_say.length > 0 && (
          <Part label={CANNOT_SAY} testid={`cannot-say-${change.id}`}>
            <Lines label={`${change.title}: ${CANNOT_SAY}`} items={change.cannot_say} />
          </Part>
        )}
      </Space>
    </Card>
  )
}

function Standing({ view }: { view: ImpactView }) {
  if (view.standing.length === 0) return null
  return (
    <Card size="small" title={STANDING_TITLE} data-testid="standing">
      <ItemList
        dense
        aria-label={STANDING_TITLE}
        items={view.standing}
        rowKey={(s) => s.id}
        rowProps={(s) => ({ 'data-testid': `standing-${s.id}`, 'data-there': String(s.there) })}
        render={(s) => (
          <Space size="small" wrap>
            <Tag color={s.there ? 'blue' : undefined}>{s.there ? 'Done' : 'Not yet'}</Tag>
            <Typography.Text>{s.say}</Typography.Text>
            <ModuleLink fix={s.fix} studyId={view.id} />
          </Space>
        )}
      />
    </Card>
  )
}

export function ImpactPage() {
  const { id = '' } = useParams()
  const { data: state } = useStudyState(id)
  const read = useImpact(state?.exists ? id : undefined)

  if (!state?.exists) return null
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title="What a change affects could not be read" />
  const view = read.data
  const isReport = state.kind === 'report'

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      <Alert type="info" showIcon data-testid="impact-summary" title={view.say} />

      {isReport && <StudyChoice state={state} slug="impact" />}

      <Standing view={view} />

      {view.changes.length > 0 && (
        <Typography.Title level={5} style={{ margin: 0 }}>
          {isReport ? REPORT_CHANGES_TITLE : CHANGES_TITLE}
        </Typography.Title>
      )}
      {view.changes.map((c) => (
        <Change key={c.id} change={c} studyId={id} />
      ))}

      {view.not_built.length > 0 && (
        <Alert
          type="info"
          showIcon
          data-testid="impact-not-built"
          title={NOT_BUILT_TITLE}
          description={<Lines label={NOT_BUILT_TITLE} items={view.not_built} />}
        />
      )}
    </Space>
  )
}
