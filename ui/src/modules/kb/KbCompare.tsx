import { Card, Col, Collapse, Row, Select, Skeleton, Space, Statistic, Table, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import type { KbComparison, KbOverview } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import { useAddress } from './address'
import {
  COMPARE_EVIDENCE,
  COMPARE_EVIDENCE_WHY,
  COMPARE_FIELDS,
  COMPARE_PICK,
  COMPARE_QUERY,
  COMPARE_SOURCES,
  COMPARE_TABLES,
  COMPARE_WHY,
  COMPARE_WITH,
  IN_BOTH,
  NONE,
  NO_OTHERS,
  SEE_PAPERS,
  onlyIn,
} from './browseWords'
import { PairedBars } from './charts'
import { DiffView } from './common'
import { here, kbRoute } from './helpers'
import { useKbComparison } from './queries'
import { DEFAULT_TAG } from './words'

/**
 * How another finished knowledge base differs from this one: the papers each
 * holds that the other does not (with the way to list them), per crawl; the
 * values read out of the papers that only one has; the agreement that
 * changed; and the two query texts. Read before one is made the default.
 */
export function KbCompare({ view, active }: { view: KbOverview; active: boolean }) {
  const name = view.name
  const [params, change] = useAddress()
  const asked = params.get('with')
  const other = asked && view.others.includes(asked) ? asked : null
  const read = useKbComparison(name, active ? other : null)

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-compare">
      <Typography.Text type="secondary">{COMPARE_WHY}</Typography.Text>
      {view.others.length === 0 ? (
        <Typography.Text data-testid="no-others">{NO_OTHERS}</Typography.Text>
      ) : (
        <label>
          <Typography.Text strong>{COMPARE_WITH} </Typography.Text>
          <Select
            aria-label={COMPARE_WITH}
            style={{ minWidth: 260 }}
            placeholder={COMPARE_PICK}
            value={other ?? undefined}
            onChange={(v) => change((next) => {
              next.set('tab', 'compare')
              next.set('with', v)
            })}
            options={view.others.map((o) => ({ value: o, label: o }))}
          />
        </label>
      )}
      {other && read.isPending && <Skeleton active paragraph={{ rows: 8 }} />}
      {read.error && <Refusal error={here(read.error)} title="The two could not be compared" />}
      {other && read.data && <Comparison c={read.data} />}
    </Space>
  )
}

const number = (n: number | null) => (n === null ? '—' : n.toLocaleString('en-US'))

function Comparison({ c }: { c: KbComparison }) {
  const tag = (name: string) => (c.default === name ? <Tag color="blue">{DEFAULT_TAG}</Tag> : null)
  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="comparison">
      <Typography.Paragraph style={{ margin: 0 }} strong>
        {c.say}
      </Typography.Paragraph>

      <Row gutter={[16, 16]}>
        <Col xs={24} md={8}>
          <Card size="small" style={{ height: '100%' }} data-testid="only-a">
            <Statistic title={<>{onlyIn(c.a)} {tag(c.a)}</>} value={c.papers.only_a} />
            {c.papers.only_a > 0 && <Link to={kbRoute(c.a, { tab: 'papers', not_in: c.b })}>{SEE_PAPERS}</Link>}
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card size="small" style={{ height: '100%' }} data-testid="shared">
            <Statistic title={IN_BOTH} value={c.papers.shared} />
            <Typography.Text type="secondary">
              {number(c.papers.a)} in {c.a}; {number(c.papers.b)} in {c.b}.
            </Typography.Text>
          </Card>
        </Col>
        <Col xs={24} md={8}>
          <Card size="small" style={{ height: '100%' }} data-testid="only-b">
            <Statistic title={<>{onlyIn(c.b)} {tag(c.b)}</>} value={c.papers.only_b} />
            {c.papers.only_b > 0 && <Link to={kbRoute(c.b, { tab: 'papers', not_in: c.a })}>{SEE_PAPERS}</Link>}
          </Card>
        </Col>
      </Row>

      <Card size="small" title={COMPARE_QUERY} data-testid="compare-query">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text>{c.query.say}</Typography.Text>
          {c.query.diff && <Collapse items={[{ key: 'diff', label: `From ${c.a} (−) to ${c.b} (+)`, children: <DiffView diff={c.query.diff} label={COMPARE_QUERY} /> }]} />}
        </Space>
      </Card>

      <Card size="small" title={COMPARE_SOURCES} data-testid="compare-sources">
        <PairedBars
          label={COMPARE_SOURCES}
          a={c.a}
          b={c.b}
          rows={c.by_source.map((s) => ({
            key: s.source,
            label: s.source,
            a: s.a?.papers ?? null,
            b: s.b?.papers ?? null,
            tipA: s.a ? `${s.source} in ${c.a}: ${number(s.a.papers)} papers, ${number(s.a.shared)} of them also in ${c.b}` : `${c.a} has no crawl named ${s.source}`,
            tipB: s.b ? `${s.source} in ${c.b}: ${number(s.b.papers)} papers, ${number(s.b.shared)} of them also in ${c.a}` : `${c.b} has no crawl named ${s.source}`,
          }))}
        />
      </Card>

      {c.fields.length > 0 && (
        <Card size="small" title={COMPARE_FIELDS} data-testid="compare-fields">
          <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
            {c.fields.map((f) => (
              <div key={f.field} data-testid={`compare-field-${f.field}`}>
                <Typography.Text strong>{f.say}</Typography.Text>
                <Row gutter={[16, 8]} style={{ marginTop: 4 }}>
                  {(
                    [
                      [c.a, f.only_a, c.b],
                      [c.b, f.only_b, c.a],
                    ] as const
                  ).map(([mine, values, theirs]) => (
                    <Col key={mine} xs={24} md={12}>
                      <Typography.Text type="secondary">{onlyIn(mine)}, most frequent first:</Typography.Text>
                      <div>
                        {values.length === 0 ? (
                          <Typography.Text type="secondary">{NONE}</Typography.Text>
                        ) : (
                          values.map((v) => (
                            <Link key={v.value} to={kbRoute(mine, { tab: 'value', field: f.field, value: v.value })} title={`Not read out of any paper of ${theirs}`}>
                              <Tag style={{ cursor: 'pointer' }}>
                                {v.value} ({number(v.papers)})
                              </Tag>
                            </Link>
                          ))
                        )}
                      </div>
                    </Col>
                  ))}
                </Row>
              </div>
            ))}
          </Space>
        </Card>
      )}

      {c.evidence.length > 0 && (
        <Card size="small" title={COMPARE_EVIDENCE} data-testid="compare-evidence">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">
              {COMPARE_EVIDENCE_WHY} From {c.a} to {c.b}.
            </Typography.Text>
            <Table
              size="small"
              pagination={false}
              rowKey="say"
              dataSource={c.evidence}
              columns={[
                { title: 'Change', dataIndex: 'say' },
                { title: 'Values', dataIndex: 'values', align: 'right', width: 100, render: (v: number) => number(v) },
                { title: 'For example', dataIndex: 'examples', render: (v: string[]) => v.join(', ') },
              ]}
            />
          </Space>
        </Card>
      )}

      <Card size="small" title={COMPARE_TABLES} data-testid="compare-tables">
        <Table
          size="small"
          pagination={false}
          rowKey="table"
          dataSource={c.tables}
          columns={[
            { title: 'Table', dataIndex: 'table' },
            { title: c.a, dataIndex: 'a', align: 'right', render: (v: number | null) => number(v) },
            { title: c.b, dataIndex: 'b', align: 'right', render: (v: number | null) => number(v) },
          ]}
        />
      </Card>
    </Space>
  )
}
