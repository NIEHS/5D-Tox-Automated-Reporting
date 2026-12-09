import { Alert, Button, Card, Collapse, Space, Tooltip, Typography } from 'antd'
import type { Finding, FilesView } from '../../api/files'
import { ItemList } from '../../kit/ItemList'
import { CHECK_AGAIN, CHECK_BUTTON, CHECK_NOTE, checkRanWords, GROUPS, NOT_CHECKED, SETTLED_OUTSIDE, checkSummary } from './words'

export function Check({
  view,
  lastCheck,
  onCheck,
}: {
  view: FilesView
  lastCheck: Record<string, unknown> | null
  onCheck: () => void
}) {
  const summary = checkSummary(view.check?.counts)
  const act = view.acts.check
  return (
    <Card
      size="small"
      title="The file check"
      data-testid="check"
      extra={
        act.allowed ? (
          <Button type="primary" onClick={onCheck} data-testid="check-run">
            {view.check === null ? CHECK_BUTTON : CHECK_AGAIN}
          </Button>
        ) : (
          <Tooltip title={act.say}>
            <Button disabled data-testid="check-run">
              {CHECK_BUTTON}
            </Button>
          </Tooltip>
        )
      }
    >
      {lastCheck && (
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 12 }}
          message={checkRanWords(lastCheck)}
          data-testid="check-ran"
        />
      )}
      {view.check === null ? (
        <Typography.Paragraph type="secondary" data-testid="check-not-run">
          {NOT_CHECKED} {CHECK_NOTE}
        </Typography.Paragraph>
      ) : (
        <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
          <Typography.Text type="secondary">Checked {view.check.run_at}</Typography.Text>
          {!view.check.current && (
            <Alert
              type="warning"
              showIcon
              message={view.check.why_not_current}
              data-testid="check-stale"
            />
          )}
          <Alert type={summary.tone} showIcon message={summary.say} data-testid="check-summary" />
          {view.check.not_shown && (
            <Typography.Text type="secondary">{view.check.not_shown.say}</Typography.Text>
          )}
          <Findings issues={view.issues} />
        </Space>
      )}
    </Card>
  )
}

export function Findings({ issues }: { issues: Finding[] }) {
  const groups = GROUPS.map((group) => ({
    ...group,
    found: issues.filter((one) => one.group === group.key),
  })).filter((group) => group.found.length)
  if (!groups.length) return null

  return (
    <Collapse
      size="small"
      defaultActiveKey={groups.filter((g) => g.key !== 'expected').map((g) => g.key)}
      data-testid="findings"
      items={groups.map((group) => ({
        key: group.key,
        label: `${group.title} (${group.found.length})`,
        children: (
          <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
            <Typography.Text type="secondary">{group.explain}</Typography.Text>
            <ItemList
              items={group.found}
              rowKey={(one: Finding) => one.id}
              rowProps={(one: Finding) => ({ 'data-testid': `finding-${one.id}` })}
              render={(one: Finding) => <Found one={one} />}
            />
          </Space>
        ),
      }))}
    />
  )
}

export function Found({ one }: { one: Finding }) {
  return (
    <Space orientation="vertical" size={2}>
      <Typography.Text>{one.say}</Typography.Text>
      {one.what_to_do && <Typography.Text strong>{one.what_to_do}</Typography.Text>}
      {one.settle === 'outside' && (
        <Typography.Text type="secondary">{SETTLED_OUTSIDE}</Typography.Text>
      )}
      {one.feeds === 'M6' && (
        <Typography.Text type="secondary">
          The data review accounts for these animals.
        </Typography.Text>
      )}
      {!one.known && (
        <Typography.Text type="secondary">
          This is a kind of finding the page has no words for; the check’s own message is shown.
        </Typography.Text>
      )}
    </Space>
  )
}

// ---------------------------------------------------------------------------
// What the report would be built from
// ---------------------------------------------------------------------------
