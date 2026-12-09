import { Alert, Button, Card, Space, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import { type CitationFinding, type PrintedCheck } from '../../api/demoWriting'
import { ItemList } from '../../kit/ItemList'
import { studyRoute } from '../../kit/modules'
import { CHECK_CITATIONS, CHECK_CITATIONS_AGAIN, FINISHED_LINK, NOT_JUDGED_TITLE, PRINTED_TITLE } from './words'
import { count, plural } from '../../kit/format'

const STATE_ALERT: Record<string, 'success' | 'info' | 'warning' | 'error'> = {
  passed: 'success',
  not_checked: 'info',
  out_of_date: 'warning',
  failed: 'error',
}

const SEVERITY: Record<string, { label: string; color: string }> = {
  error: { label: 'Error', color: 'red' },
  warning: { label: 'Not checked or to look at', color: 'gold' },
  note: { label: 'Note', color: 'blue' },
}

function Finding({ f }: { f: CitationFinding }) {
  const mark = SEVERITY[f.severity] ?? { label: f.severity, color: 'default' }
  return (
    <Space orientation="vertical" size={2} style={{ width: '100%' }} data-finding={f.code}>
      <Space align="start">
        <Tag color={mark.color}>{mark.label}</Tag>
        <Typography.Text>{f.say}</Typography.Text>
      </Space>
      {f.sentences.length > 0 && (
        <ul style={{ margin: 0, paddingInlineStart: 28 }}>
          {f.sentences.map((s) => (
            <li key={s}>
              <Typography.Text type="secondary">{s}</Typography.Text>
            </li>
          ))}
        </ul>
      )}
    </Space>
  )
}

export function Printed({ printed, onCheck }: { printed: PrintedCheck; onCheck: () => void }) {
  const counts = printed.counts
  return (
    <Card
      size="small"
      title={PRINTED_TITLE}
      data-testid="printed-check"
      data-state={printed.state}
      extra={
        printed.act.allowed ? (
          <Button type={printed.state === 'passed' ? 'default' : 'primary'} onClick={onCheck} data-testid="check-citations">
            {printed.state === 'not_checked' ? CHECK_CITATIONS : CHECK_CITATIONS_AGAIN}
          </Button>
        ) : null
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Alert type={STATE_ALERT[printed.state] ?? 'info'} showIcon title={printed.say} data-testid="printed-state" />
        {!printed.act.allowed && printed.act.say && (
          <Typography.Text type="secondary" data-testid="check-not-offered">
            {printed.act.say}{' '}
            {printed.act.counterpart && <Link to={`${studyRoute(printed.act.counterpart)}/writing?tab=citations`}>{FINISHED_LINK}</Link>}
          </Typography.Text>
        )}
        {counts && (
          <Typography.Text data-testid="printed-counts">
            The printed report cites {plural(counts.cited_sources, 'source', 'sources')} in {plural(counts.citations, 'place', 'places')} and
            lists {count(counts.listed)}. {plural(counts.recorded_sources, 'source is', 'sources are')} recorded for it.
          </Typography.Text>
        )}
        {printed.findings.length > 0 && (
          <ItemList
            dense
            aria-label="What the check found"
            items={printed.findings}
            rowKey={(f, i) => `${f.code}-${i}`}
            render={(f) => <Finding f={f} />}
          />
        )}
        <section aria-label={NOT_JUDGED_TITLE} data-testid="not-judged">
          <Typography.Text strong>{NOT_JUDGED_TITLE}</Typography.Text>
          <ul style={{ margin: '2px 0 0', paddingInlineStart: 20 }}>
            {printed.not_judged.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </section>
      </Space>
    </Card>
  )
}
