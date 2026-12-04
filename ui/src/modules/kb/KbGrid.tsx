import { Button, Checkbox, Select, Skeleton, Space, Tooltip, Typography } from 'antd'
import { Link } from 'react-router'
import type { KbOverview } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import { useAddress } from './address'
import { GRID_ALL, GRID_LEVELS, GRID_NONE, GRID_ROWS, GRID_SCALE, GRID_SORTED, GRID_SORT_ALL, GRID_SORT_BY, GRID_UNSORTED } from './browseWords'
import { here, kbRoute } from './helpers'
import { Labeled } from './KbPapers'
import { useKbGrid } from './queries'

/**
 * Two kinds of value read out of the papers, side by side (genes by organs,
 * for a toxicogenomics knowledge base): each cell is the number of papers
 * both values were read out of.
 *
 * It is a table, so every number is on the page. The shade is one hue, light
 * to dark, on a square-root scale, because a few cells hold far more papers
 * than the rest. A cell opens its papers; a row's name opens that value's
 * page; a column's name orders the rows by that column. What is asked for is
 * the page's address.
 */

// One hue, light to dark (the sequential ramp); the ink on a shade is dark
// on the light steps and white on the rest.
const RAMP = ['#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281', '#0d366b']
const DARK_INK_UNTIL = 4
const ROW_CHOICES = [20, 30, 50, 100]

function shade(n: number, max: number): { background: string; color: string } | null {
  if (n <= 0 || max <= 0) return null
  const i = Math.min(RAMP.length - 1, Math.floor(Math.sqrt(n / max) * RAMP.length))
  return { background: RAMP[i]!, color: i <= DARK_INK_UNTIL ? '#0b0b0b' : '#ffffff' }
}

const number = (n: number) => n.toLocaleString('en-US')
const papers = (n: number) => `${number(n)} ${n === 1 ? 'paper' : 'papers'}`

export function KbGridTab({ view, active }: { view: KbOverview; active: boolean }) {
  const name = view.name
  const [params, change] = useAddress()
  const rawRows = Number(params.get('rows'))
  const rows = ROW_CHOICES.includes(rawRows) ? rawRows : 30
  const sort = params.get('sort') ?? undefined
  const evidence = params.getAll('evidence')
  const read = useKbGrid(name, { rows, sort, evidence }, active)

  /** Change one thing asked of the grid; the rest stays as it is. */
  function ask(patch: { rows?: number; sort?: string | null; evidence?: string[] }) {
    change((next) => {
      next.set('tab', 'grid')
      if (patch.rows !== undefined) {
        if (patch.rows === 30) next.delete('rows')
        else next.set('rows', String(patch.rows))
      }
      if (patch.sort !== undefined) {
        if (patch.sort === null) next.delete('sort')
        else next.set('sort', patch.sort)
      }
      if (patch.evidence !== undefined) {
        next.delete('evidence')
        for (const e of patch.evidence) next.append('evidence', e)
      }
    })
  }

  if (read.isPending) return <Skeleton active paragraph={{ rows: 10 }} />
  if (read.error) return <Refusal error={here(read.error)} title="The grid cannot be shown" />
  const g = read.data
  const scale = [1, Math.round(g.max / 4), Math.round(g.max / 2), g.max].filter((n, i, all) => n >= 1 && all.indexOf(n) === i)

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-grid">
      <div>
        <Typography.Paragraph style={{ margin: 0 }}>{g.say}</Typography.Paragraph>
        <Typography.Text type="secondary">
          {g.cell_say} {g.spelling_say}
        </Typography.Text>
      </div>

      <Space wrap align="end">
        <Labeled label={GRID_ROWS}>
          <Select aria-label={GRID_ROWS} style={{ width: 100 }} value={rows} onChange={(v) => ask({ rows: v })} options={ROW_CHOICES.map((n) => ({ value: n, label: String(n) }))} />
        </Labeled>
        {g.level_options.length > 0 && (
          <Labeled label={GRID_LEVELS}>
            <Checkbox.Group
              value={evidence}
              onChange={(v) => ask({ evidence: v })}
              options={g.level_options.map((o) => ({ value: o.evidence, label: o.label }))}
            />
          </Labeled>
        )}
      </Space>

      <Space wrap>
        <Typography.Text strong data-testid="grid-order">
          {g.sort ? GRID_SORTED(g.sort) : GRID_UNSORTED}
        </Typography.Text>
        {g.sort && (
          <Button size="small" onClick={() => ask({ sort: null })}>
            {GRID_SORT_ALL}
          </Button>
        )}
      </Space>

      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }} data-testid="grid-scale">
        <Typography.Text type="secondary">{GRID_SCALE}:</Typography.Text>
        {scale.map((n) => {
          const s = shade(n, g.max)!
          return (
            <span key={n} style={{ ...s, display: 'inline-block', minWidth: 40, textAlign: 'center', borderRadius: 3, padding: '1px 6px', fontVariantNumeric: 'tabular-nums' }}>
              {number(n)}
            </span>
          )
        })}
      </div>

      {g.rows.length === 0 ? (
        <Typography.Text type="secondary">{GRID_NONE}</Typography.Text>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ borderCollapse: 'separate', borderSpacing: 2, fontVariantNumeric: 'tabular-nums' }} aria-label={`${g.rows_field} by ${g.cols_field}`}>
            <thead>
              <tr>
                <th scope="col" style={{ textAlign: 'left', padding: '2px 8px', fontWeight: 600 }}>
                  {g.rows_field}
                </th>
                <th scope="col" style={{ textAlign: 'right', padding: '2px 8px', fontWeight: 400 }}>
                  <Typography.Text type="secondary">{GRID_ALL}</Typography.Text>
                </th>
                {g.cols.map((c) => (
                  <th key={c.value} scope="col" style={{ width: 68, minWidth: 68, verticalAlign: 'bottom', padding: 0, fontWeight: g.sort === c.value ? 700 : 400 }}>
                    <Tooltip title={`${GRID_SORT_BY(c.value)} (${papers(c.papers)} in all)`}>
                      <Button
                        type="text"
                        size="small"
                        aria-label={GRID_SORT_BY(c.value)}
                        aria-pressed={g.sort === c.value}
                        style={{ width: '100%', height: 'auto', whiteSpace: 'normal', overflowWrap: 'anywhere', fontWeight: 'inherit', padding: '2px 2px' }}
                        onClick={() => ask({ sort: sort === c.value ? null : c.value })}
                      >
                        {c.value}
                      </Button>
                    </Tooltip>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {g.rows.map((r) => (
                <tr key={r.value} data-testid={`grid-row-${r.value}`}>
                  <th scope="row" style={{ textAlign: 'left', padding: '2px 8px', fontWeight: 400, whiteSpace: 'nowrap' }}>
                    <Link to={kbRoute(name, { tab: 'value', field: g.rows_field, value: r.value })}>{r.value}</Link>
                    {r.label && (
                      <Typography.Text type="secondary" style={{ fontSize: 12, marginInlineStart: 8 }}>
                        {r.label}
                      </Typography.Text>
                    )}
                  </th>
                  <td style={{ textAlign: 'right', padding: '2px 8px' }}>
                    <Typography.Text type="secondary">{number(r.papers)}</Typography.Text>
                  </td>
                  {r.cells.map((n, i) => {
                    const col = g.cols[i]!.value
                    const s = shade(n, g.max)
                    const say = `${r.value} and ${col}: ${papers(n)}`
                    return (
                      <td key={col} style={{ padding: 0, textAlign: 'center', height: 26 }} aria-label={say}>
                        {s ? (
                          <Tooltip title={say}>
                            <Link
                              to={kbRoute(name, { tab: 'papers', field: g.rows_field, value: r.value, also_field: g.cols_field, also_value: col })}
                              aria-label={say}
                              style={{ ...s, display: 'block', lineHeight: '26px', borderRadius: 3 }}
                            >
                              {number(n)}
                            </Link>
                          </Tooltip>
                        ) : null}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Space>
  )
}
