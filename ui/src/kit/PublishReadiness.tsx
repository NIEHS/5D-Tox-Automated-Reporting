import { Alert, Space, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import type { Readiness } from '../api/types'
import { ItemList } from './ItemList'
import { moduleById, moduleRoute } from './modules'

/**
 * What stops the report being published, as the backend's readiness lists
 * it, AND what that readiness looked at (the backend's own list). Were the
 * check ever served partial (`complete` not true), an empty list never reads
 * as "ready to publish": the page says the check is not a full one.
 */
export function PublishReadiness({ readiness, studyId }: { readiness?: Readiness; studyId: string }) {
  if (!readiness) {
    return <Typography.Text type="secondary">The application did not say what stops publishing.</Typography.Text>
  }
  const checked = readiness.checks ?? []
  const partial = readiness.complete !== true
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }}>
      {readiness.items.length > 0 ? (
        <ItemList
          dense
          aria-label="What stops publishing"
          items={readiness.items}
          rowKey={(item, i) => `${item.id}-${item.study ?? ''}-${item.section ?? ''}-${i}`}
          render={(item) => {
            const m = moduleById(item.fix)
            // A report's item found in one of its studies is cleared in that study.
            const to = m ? moduleRoute(m.id, item.study ?? studyId) : undefined
            return (
              <Space orientation="vertical" size={0}>
                <Space>
                  <Tag color={item.level === 'block' ? 'red' : 'gold'}>{item.level === 'block' ? 'Blocks' : 'Check'}</Tag>
                  <Typography.Text>
                    {item.section && item.id.startsWith('section.') ? <Typography.Text strong>{item.section}: </Typography.Text> : null}
                    {item.study ? <Typography.Text strong>{item.study}: </Typography.Text> : null}
                    {item.say}
                  </Typography.Text>
                </Space>
                {m && to && <Link to={to}>Go to {m.title}</Link>}
              </Space>
            )
          }}
        />
      ) : (
        <Typography.Text data-testid="publish-nothing-found">
          {partial ? 'Nothing found by the checks below.' : 'Nothing stops the report being published.'}
        </Typography.Text>
      )}
      {partial && (
        <Alert
          type="warning"
          showIcon
          data-testid="publish-partial"
          title="This is not a full check of whether the report can be published."
          description="Only what is listed under “What was checked” was looked at. The report is to be read before it is handed on."
        />
      )}
      <details data-testid="publish-checked">
        <summary>What was checked</summary>
        {checked.length > 0 ? (
          <ul style={{ margin: 0, paddingInlineStart: 20 }}>
            {checked.map((c) => (
              <li key={c.id}>{c.say}</li>
            ))}
          </ul>
        ) : (
          <Typography.Text type="secondary">The application did not say.</Typography.Text>
        )}
      </details>
    </Space>
  )
}
