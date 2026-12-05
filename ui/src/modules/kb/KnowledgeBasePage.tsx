import { ArrowLeftOutlined } from '@ant-design/icons'
import { Skeleton, Space, Tabs, Tag, Typography } from 'antd'
import { useEffect } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { Refusal } from '../../kit/Refusal'
import { only, useAddress } from './address'
import { KB_TITLE, TAB_CLAIMS, TAB_COMPARE, TAB_GO, TAB_OVERVIEW, TAB_PAPERS, TAB_VALUE, gridTab } from './browseWords'
import { KbClaims } from './KbClaims'
import { KbCompare } from './KbCompare'
import { KbGoMapTab } from './KbGoMap'
import { KbGridTab } from './KbGrid'
import { KbOverviewTab } from './KbOverview'
import { KbPapers } from './KbPapers'
import { KbValue } from './KbValue'
import { PaperDrawer } from './PaperDrawer'
import { here, kbRoute, queryRoute } from './helpers'
import { useKbOverview } from './queries'
import { BACK, DEFAULT_TAG, MADE_FROM } from './words'

/**
 * One finished knowledge base, to look at: what it holds, its papers, its
 * claims, one value read out of the papers, and how another differs from it. Everything is read; nothing here changes a
 * knowledge base.
 *
 * The tab and everything a tab is asked for (a filter, a sort, the page, the
 * paper that is open, the knowledge base compared with) are in the page's
 * address, so a view can be linked to and the browser's Back goes back one
 * step of looking.
 */

const TABS = ['overview', 'papers', 'claims', 'grid', 'go', 'value', 'compare'] as const
type TabKey = (typeof TABS)[number]

export function KnowledgeBasePage() {
  const { name = '' } = useParams()
  const [params, change] = useAddress()
  const navigate = useNavigate()
  const read = useKbOverview(name)
  const asked = params.get('tab')
  const tab: TabKey = TABS.includes(asked as TabKey) ? (asked as TabKey) : 'overview'

  // A tab, or another value's page, is a new place: it is read from its top, wherever the last one was left.
  const place = `${name}|${tab}|${tab === 'value' ? `${params.get('field')}=${params.get('value')}` : ''}`
  useEffect(() => {
    document.documentElement.scrollTop = 0
  }, [place])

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
  const value = params.get('value')
  /** Open another paper, or close the one that is open, leaving the rest of the address as it is. */
  function withPaper(id: string | undefined) {
    change((next) => {
      if (id) next.set('paper', id)
      else next.delete('paper')
    })
  }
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
        onChange={(key) => change(key === 'overview' ? (next) => [...next.keys()].forEach((k) => next.delete(k)) : only(key))}
        items={[
          { key: 'overview', label: TAB_OVERVIEW, children: <KbOverviewTab view={view} /> },
          { key: 'papers', label: TAB_PAPERS, children: <KbPapers view={view} active={tab === 'papers'} /> },
          { key: 'claims', label: TAB_CLAIMS, children: <KbClaims view={view} active={tab === 'claims'} /> },
          ...(view.grid ? [{ key: 'grid', label: gridTab(view.grid.rows_field, view.grid.cols_field), children: <KbGridTab view={view} active={tab === 'grid'} /> }] : []),
          ...(view.holds.includes('go') ? [{ key: 'go', label: TAB_GO, children: <KbGoMapTab view={view} active={tab === 'go'} /> }] : []),
          // A value's page is reached from a value, never from an empty tab.
          ...(tab === 'value' && value ? [{ key: 'value', label: `${TAB_VALUE}: ${value}`, children: <KbValue view={view} /> }] : []),
          { key: 'compare', label: TAB_COMPARE, children: <KbCompare view={view} active={tab === 'compare'} /> },
        ]}
      />
      <PaperDrawer
        kb={name}
        id={params.get('paper')}
        onClose={() => withPaper(undefined)}
        onOpen={(id) => withPaper(id)}
        onValue={(field, v) => void navigate(kbRoute(name, { tab: 'value', field, value: v }))}
      />
    </Space>
  )
}
