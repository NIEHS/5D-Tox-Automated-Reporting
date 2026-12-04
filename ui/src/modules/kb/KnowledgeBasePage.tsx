import { ArrowLeftOutlined } from '@ant-design/icons'
import { Skeleton, Space, Tabs, Tag, Typography } from 'antd'
import { Link, useParams, useSearchParams } from 'react-router'
import { Refusal } from '../../kit/Refusal'
import { KB_TITLE, TAB_COMPARE, TAB_OVERVIEW, TAB_PAPERS } from './browseWords'
import { KbCompare } from './KbCompare'
import { KbOverviewTab } from './KbOverview'
import { KbPapers } from './KbPapers'
import { here, queryRoute } from './helpers'
import { useKbOverview } from './queries'
import { BACK, DEFAULT_TAG, MADE_FROM } from './words'

/**
 * One finished knowledge base, to look at: what it holds, its papers, and how
 * another differs from it. Everything is read; nothing here changes a
 * knowledge base.
 *
 * The tab and everything a tab is asked for (a filter, a sort, the page, the
 * paper that is open, the knowledge base compared with) are in the page's
 * address, so a view can be linked to and the browser's Back goes back one
 * step of looking.
 */

const TABS = ['overview', 'papers', 'compare'] as const
type TabKey = (typeof TABS)[number]

export function KnowledgeBasePage() {
  const { name = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const read = useKbOverview(name)
  const asked = params.get('tab')
  const tab: TabKey = TABS.includes(asked as TabKey) ? (asked as TabKey) : 'overview'

  const back = (
    <Link to="/crawl-queries">
      <ArrowLeftOutlined /> {BACK}
    </Link>
  )
  if (read.isPending) return <Skeleton active paragraph={{ rows: 10 }} />
  if (read.error) {
    return (
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        {back}
        <Refusal error={here(read.error)} title="This knowledge base cannot be looked at" />
      </Space>
    )
  }
  const view = read.data
  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        {back}
        <Typography.Title level={3} style={{ marginTop: 8, marginBottom: 4 }}>
          {KB_TITLE}: {name} {view.default && <Tag color="blue">{DEFAULT_TAG}</Tag>}
        </Typography.Title>
        {view.query.name && (
          <Typography.Text type="secondary">
            {MADE_FROM} <Link to={queryRoute(view.query.name)}>{view.query.name}</Link>.
          </Typography.Text>
        )}
      </div>
      <Tabs
        activeKey={tab}
        onChange={(key) => setParams(key === 'overview' ? {} : { tab: key })}
        items={[
          { key: 'overview', label: TAB_OVERVIEW, children: <KbOverviewTab view={view} /> },
          { key: 'papers', label: TAB_PAPERS, children: <KbPapers view={view} active={tab === 'papers'} /> },
          { key: 'compare', label: TAB_COMPARE, children: <KbCompare view={view} active={tab === 'compare'} /> },
        ]}
      />
    </Space>
  )
}
