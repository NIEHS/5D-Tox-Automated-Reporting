import { Button, Card, Col, Row, Skeleton, Space, Tag, Typography } from 'antd'
import { Link, useSearchParams } from 'react-router'
import type { KbOverview } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import {
  CONSENSUS,
  GO_ON_MAP,
  GO_TERMS,
  GROUPED_BY,
  LIST_CLAIMS,
  LIST_PAPERS,
  MORE,
  PATHWAYS,
  VALUE_SOURCES,
  VALUE_WHY,
  VALUE_YEARS,
} from './browseWords'
import { BarList, Columns } from './charts'
import { here, kbRoute } from './helpers'
import { useKbValue } from './queries'

/**
 * One value read out of the papers (a gene, an organ, whatever the query
 * named): how many papers it came from, per crawl and per year; the values
 * most often read out of the same papers, each leading to its own page; and
 * for a gene its place in the consensus, its GO terms and its pathways.
 * From here the papers and their claims are one step away.
 */

const SHOWN = 24

export function KbValue({ view }: { view: KbOverview }) {
  const name = view.name
  const [params] = useSearchParams()
  const field = params.get('field')
  const value = params.get('value')
  const read = useKbValue(name, field, value)

  if (!field || !value) return <Typography.Text type="secondary">{VALUE_WHY}</Typography.Text>
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={here(read.error)} title="This value cannot be shown" />
  const v = read.data
  const years = v.by_year
  const span = years.length > 0 ? years[years.length - 1]!.year - years[0]!.year : 0
  const every = span > 30 ? 10 : span > 12 ? 5 : 1

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-value">
      <div>
        <Typography.Title level={4} style={{ margin: 0 }}>
          <Typography.Text type="secondary" style={{ fontSize: 'inherit', fontWeight: 400 }}>
            {v.field}:
          </Typography.Text>{' '}
          {v.value}
        </Typography.Title>
        <Typography.Paragraph style={{ margin: '4px 0 0' }}>{v.say}</Typography.Paragraph>
      </div>
      <Space wrap>
        <Link to={kbRoute(name, { tab: 'papers', field: v.field, value: v.value })}>
          <Button type="primary">{LIST_PAPERS}</Button>
        </Link>
        {v.claims > 0 && (
          <Link to={kbRoute(name, { tab: 'claims', field: v.field, value: v.value })}>
            <Button>{LIST_CLAIMS}</Button>
          </Link>
        )}
      </Space>

      {v.consensus && (
        <Card size="small" title={CONSENSUS} data-testid="value-consensus">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text>{v.consensus.say}</Typography.Text>
            {v.consensus.by.length > 0 && (
              <div>
                <Typography.Text type="secondary">{GROUPED_BY} </Typography.Text>
                {v.consensus.by.slice(0, SHOWN).map((b) => (
                  <Tag key={b}>{b}</Tag>
                ))}
                {v.consensus.by.length > SHOWN && <Typography.Text type="secondary">{MORE(v.consensus.by.length - SHOWN)}</Typography.Text>}
              </div>
            )}
          </Space>
        </Card>
      )}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card size="small" title={VALUE_SOURCES} style={{ height: '100%' }} data-testid="value-sources">
            <BarList
              label={VALUE_SOURCES}
              rows={v.by_source.map((s) => ({
                key: s.source,
                label: s.source,
                value: s.papers,
                tip: `${s.source}: ${s.papers.toLocaleString('en-US')} ${s.papers === 1 ? 'paper' : 'papers'} with “${v.value}”`,
                to: kbRoute(name, { tab: 'papers', field: v.field, value: v.value, source: s.source }),
              }))}
            />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card size="small" title={VALUE_YEARS} style={{ height: '100%' }} data-testid="value-years">
            <Columns
              label={VALUE_YEARS}
              unit="papers"
              cols={years.map((y) => ({
                key: String(y.year),
                label: String(y.year),
                value: y.papers,
                tip: `${y.year}: ${y.papers.toLocaleString('en-US')} ${y.papers === 1 ? 'paper' : 'papers'}`,
                tick: y.year % every === 0 || years.length <= 12,
              }))}
            />
          </Card>
        </Col>
      </Row>

      {v.together.map((t) => (
        <Card key={t.field} size="small" title={t.say} data-testid={`together-${t.field}`}>
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{VALUE_WHY}</Typography.Text>
            <BarList
              label={t.say}
              rows={t.top.map((o) => ({
                key: o.value,
                label: o.value,
                value: o.papers,
                tip: `${o.value}: read out of ${o.papers.toLocaleString('en-US')} of the papers with “${v.value}”`,
                to: kbRoute(name, { tab: 'value', field: t.field, value: o.value }),
              }))}
            />
          </Space>
        </Card>
      ))}

      {v.go_terms !== null && (
        <Card size="small" title={GO_TERMS} data-testid="value-go">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{v.go_say}</Typography.Text>
            {v.go_terms.length > 0 && view.holds.includes('go') && (
              <Link to={kbRoute(name, { tab: 'go', gene: v.value })} data-testid="go-on-map">
                {GO_ON_MAP}
              </Link>
            )}
            {v.go_terms.length > 0 && (
              <ul style={{ margin: 0, paddingInlineStart: 20, columns: v.go_terms.length > 8 ? 2 : 1 }}>
                {v.go_terms.map((g) => (
                  <li key={g.go_id}>
                    {g.go_term ?? g.go_id} <Typography.Text type="secondary">{g.go_term ? g.go_id : ''}</Typography.Text>
                  </li>
                ))}
              </ul>
            )}
          </Space>
        </Card>
      )}

      {v.pathways !== null && (
        <Card size="small" title={PATHWAYS} data-testid="value-pathways">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{v.pathways_say}</Typography.Text>
            {v.pathways.length > 0 && (
              <ul style={{ margin: 0, paddingInlineStart: 20, columns: v.pathways.length > 8 ? 2 : 1 }}>
                {v.pathways.map((p) => (
                  <li key={`${p.db}|${p.id}`}>
                    {p.name && p.name !== p.id ? p.name : p.id}{' '}
                    <Typography.Text type="secondary">
                      {p.db}
                      {p.species ? `, ${p.species}` : ''}
                    </Typography.Text>
                  </li>
                ))}
              </ul>
            )}
          </Space>
        </Card>
      )}
    </Space>
  )
}
