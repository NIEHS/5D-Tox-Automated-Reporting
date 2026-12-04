import { Alert, Card, Col, Row, Space, Statistic, Typography } from 'antd'
import type { KbOverview } from '../../api/kbBrowse'
import {
  BY_SOURCE_TITLE,
  BY_SOURCE_WHY,
  BY_YEAR_TITLE,
  EVIDENCE_TITLE,
  EVIDENCE_WHY,
  FIELD_WHY,
  NOTICE_TITLE,
  RELEVANCE_TITLE,
  THRESHOLD,
  fieldTitle,
} from './browseWords'
import { BarList, Columns } from './charts'
import { kbRoute } from './helpers'

/**
 * What a knowledge base holds: the headline numbers, what to notice, the
 * papers per crawl of the query, per year and per relevance score against
 * the query's threshold, and the values read out of the papers. A crawl's
 * name and a value lead to the papers behind them.
 */
export function KbOverviewTab({ view }: { view: KbOverview }) {
  const name = view.name
  const years = view.by_year
  const span = years.length > 0 ? years[years.length - 1]!.year - years[0]!.year : 0
  const every = span > 30 ? 10 : span > 12 ? 5 : 1
  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-overview">
      <Typography.Paragraph style={{ margin: 0 }}>{view.say}</Typography.Paragraph>

      <Row gutter={[16, 16]}>
        {view.tiles.map((t) => (
          <Col key={t.key} xs={12} lg={6}>
            <Card size="small" style={{ height: '100%' }} data-testid={`tile-${t.key}`}>
              <Statistic title={t.label} value={t.value} />
              <Typography.Text type="secondary">{t.say}</Typography.Text>
            </Card>
          </Col>
        ))}
      </Row>

      {view.notice.length > 0 && (
        <Alert
          type="warning"
          showIcon
          data-testid="kb-notice"
          title={NOTICE_TITLE}
          description={
            <ul style={{ margin: 0, paddingInlineStart: 20 }}>
              {view.notice.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          }
        />
      )}

      <Card size="small" title={BY_SOURCE_TITLE} data-testid="by-source">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text type="secondary">{BY_SOURCE_WHY}</Typography.Text>
          <BarList
            label={BY_SOURCE_TITLE}
            rows={view.by_source.map((s) => ({ key: s.source, label: s.source, value: s.papers, tip: `${s.source}: ${s.say}`, to: kbRoute(name, { tab: 'papers', source: s.source }) }))}
          />
        </Space>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card size="small" title={BY_YEAR_TITLE} style={{ height: '100%' }} data-testid="by-year">
            <Columns
              label={BY_YEAR_TITLE}
              unit="papers"
              cols={years.map((y, i) => ({
                key: String(y.year),
                label: String(y.year),
                value: y.papers,
                tip: `${y.year}: ${y.papers.toLocaleString('en-US')} ${y.papers === 1 ? 'paper' : 'papers'}`,
                tick: y.year % every === 0 || (years.length <= 12 && i >= 0),
              }))}
            />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card size="small" title={RELEVANCE_TITLE} style={{ height: '100%' }} data-testid="relevance">
            <Space orientation="vertical" size="small" style={{ width: '100%' }}>
              <Columns
                label={RELEVANCE_TITLE}
                unit="papers"
                marker={view.relevance.threshold === null ? undefined : { at: view.relevance.threshold, label: `${THRESHOLD} ${view.relevance.threshold}` }}
                cols={view.relevance.bins.map((b) => ({
                  key: String(b.from),
                  label: `${b.from.toFixed(1)}–${b.to.toFixed(1)}`,
                  value: b.papers,
                  tip: `Scores from ${b.from.toFixed(1)} to ${b.to.toFixed(1)}: ${b.papers.toLocaleString('en-US')} ${b.papers === 1 ? 'paper' : 'papers'}`,
                  tick: true,
                }))}
              />
              <Typography.Text type="secondary">{view.relevance.say}</Typography.Text>
            </Space>
          </Card>
        </Col>
      </Row>

      {view.fields.map((f) => (
        <Card key={f.field} size="small" title={fieldTitle(f.field)} data-testid={`field-${f.field}`}>
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">
              {f.say} {FIELD_WHY}
            </Typography.Text>
            <BarList
              label={fieldTitle(f.field)}
              rows={f.top.map((v) => ({
                key: v.value,
                label: v.value,
                value: v.papers,
                tip: `${v.value}: read out of ${v.papers.toLocaleString('en-US')} ${v.papers === 1 ? 'paper' : 'papers'}`,
                to: kbRoute(name, { tab: 'papers', field: f.field, value: v.value }),
              }))}
            />
          </Space>
        </Card>
      ))}

      {view.evidence.length > 0 && (
        <Card size="small" title={EVIDENCE_TITLE} data-testid="evidence">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{EVIDENCE_WHY}</Typography.Text>
            <BarList
              label={EVIDENCE_TITLE}
              rows={view.evidence.map((e) => ({ key: e.evidence, label: e.label, value: e.values, tip: `${e.label}: ${e.values.toLocaleString('en-US')} values` }))}
            />
          </Space>
        </Card>
      )}
    </Space>
  )
}
