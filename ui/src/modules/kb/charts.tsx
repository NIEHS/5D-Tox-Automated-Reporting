import { Tooltip, Typography } from 'antd'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { NUMBERS } from './browseWords'

/**
 * The charts of the knowledge base pages: plain bars, drawn in the page.
 *
 * One series is one color; two series (a comparison) take the first two
 * categorical slots, checked for color-blind separation, and always carry a
 * legend. Text is never drawn in a series color. Every number a hover shows
 * is also on the page: at the bar's tip, or in the table under the chart.
 */

const SERIES = ['#2a78d6', '#eb6834'] as const
const AXIS = '#e3e3e0'
const BAR = 14

const number = (n: number) => n.toLocaleString('en-US')

export interface BarRow {
  key: string
  label: string
  value: number
  /** what a hover says */
  tip: string
  /** where the label leads */
  to?: string
}

/** Horizontal bars, one per row, the value at the tip. */
export function BarList({ rows, label }: { rows: BarRow[]; label: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <div role="list" aria-label={label} style={{ display: 'grid', gridTemplateColumns: 'minmax(96px, max-content) 1fr', columnGap: 12, rowGap: 6, alignItems: 'center' }}>
      {rows.map((r) => [
        <div key={`l${r.key}`} style={{ textAlign: 'right', maxWidth: 280, overflowWrap: 'anywhere' }}>
          {r.to ? <Link to={r.to}>{r.label}</Link> : <Typography.Text>{r.label}</Typography.Text>}
        </div>,
        <Tooltip key={`b${r.key}`} title={r.tip}>
          <div role="listitem" aria-label={`${r.label}: ${number(r.value)}`} tabIndex={0} style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, padding: '2px 0' }}>
            <div style={{ height: BAR, width: `calc((100% - 72px) * ${r.value / max})`, minWidth: r.value > 0 ? 2 : 0, background: SERIES[0], borderRadius: '0 4px 4px 0' }} />
            <Typography.Text type="secondary" style={{ fontVariantNumeric: 'tabular-nums' }}>
              {number(r.value)}
            </Typography.Text>
          </div>
        </Tooltip>,
      ])}
    </div>
  )
}

export interface Column {
  key: string
  /** the tick under the column; shown when `tick` is set */
  label: string
  value: number
  tip: string
  tick?: boolean
}

/**
 * Columns from one baseline. The tallest carries its value; the rest are in
 * the hover and in the table under the chart. `marker` draws a line at a
 * fraction of the width (a threshold on a scale from 0 to 1).
 */
export function Columns({ cols, label, marker, unit }: { cols: Column[]; label: string; marker?: { at: number; label: string }; unit: string }) {
  const max = Math.max(1, ...cols.map((c) => c.value))
  const top = cols.reduce((best, c) => (c.value > best.value ? c : best), cols[0] ?? { key: '', label: '', value: 0, tip: '' })
  const height = 132
  return (
    <div>
      <div role="img" aria-label={label} style={{ position: 'relative', paddingTop: 18 }}>
        <div style={{ display: 'flex', alignItems: 'flex-end', gap: 2, height, borderBottom: `1px solid ${AXIS}` }}>
          {cols.map((c) => (
            <Tooltip key={c.key} title={c.tip}>
              <div tabIndex={0} aria-label={c.tip} style={{ flex: 1, minWidth: 0, height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', alignItems: 'center' }}>
                {c.key === top.key && c.value > 0 && (
                  <Typography.Text type="secondary" style={{ fontSize: 12, whiteSpace: 'nowrap' }}>
                    {number(c.value)}
                  </Typography.Text>
                )}
                <div style={{ width: '100%', maxWidth: 24, height: `${(c.value / max) * (height - 22)}px`, minHeight: c.value > 0 ? 2 : 0, background: SERIES[0], borderRadius: '4px 4px 0 0' }} />
              </div>
            </Tooltip>
          ))}
        </div>
        {marker && (
          <div style={{ position: 'absolute', top: 0, bottom: 0, left: `${marker.at * 100}%`, borderLeft: '1px solid #52514e', pointerEvents: 'none' }}>
            <Typography.Text type="secondary" style={{ fontSize: 12, paddingInlineStart: 4, whiteSpace: 'nowrap' }}>
              {marker.label}
            </Typography.Text>
          </div>
        )}
        <div style={{ display: 'flex', gap: 2 }}>
          {cols.map((c) => (
            <div key={c.key} style={{ flex: 1, minWidth: 0, textAlign: 'center', fontSize: 12, overflow: 'visible', whiteSpace: 'nowrap' }}>
              {c.tick && <Typography.Text type="secondary">{c.label}</Typography.Text>}
            </div>
          ))}
        </div>
      </div>
      <details style={{ marginTop: 4 }}>
        <summary style={{ cursor: 'pointer', color: '#52514e' }}>{NUMBERS}</summary>
        <table style={{ fontVariantNumeric: 'tabular-nums' }}>
          <tbody>
            {cols.map((c) => (
              <tr key={c.key}>
                <td style={{ paddingInlineEnd: 16 }}>{c.label}</td>
                <td style={{ textAlign: 'right' }}>
                  {number(c.value)} {unit}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

export interface PairRow {
  key: string
  label: string
  a: number | null
  b: number | null
  tipA: string
  tipB: string
}

function Swatch({ color, children }: { color: string; children: ReactNode }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
      <span aria-hidden style={{ width: 12, height: 12, background: color, borderRadius: 2, display: 'inline-block' }} />
      <Typography.Text>{children}</Typography.Text>
    </span>
  )
}

/** Two bars per row, one for each of two things compared; the legend names them. */
export function PairedBars({ rows, a, b, label }: { rows: PairRow[]; a: string; b: string; label: string }) {
  const max = Math.max(1, ...rows.flatMap((r) => [r.a ?? 0, r.b ?? 0]))
  const bar = (value: number | null, color: string, tip: string, name: string, row: string) => (
    <Tooltip title={tip}>
      <div role="listitem" aria-label={`${row}, ${name}: ${value === null ? 'none' : number(value)}`} tabIndex={0} style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, height: BAR + 2 }}>
        <div style={{ height: BAR - 4, width: `calc((100% - 72px) * ${(value ?? 0) / max})`, minWidth: value ? 2 : 0, background: color, borderRadius: '0 4px 4px 0' }} />
        <Typography.Text type="secondary" style={{ fontVariantNumeric: 'tabular-nums', fontSize: 12 }}>
          {value === null ? '—' : number(value)}
        </Typography.Text>
      </div>
    </Tooltip>
  )
  return (
    <div>
      <div style={{ display: 'flex', gap: 16, marginBottom: 8 }} data-testid="legend">
        <Swatch color={SERIES[0]}>{a}</Swatch>
        <Swatch color={SERIES[1]}>{b}</Swatch>
      </div>
      <div role="list" aria-label={label} style={{ display: 'grid', gridTemplateColumns: 'minmax(96px, max-content) 1fr', columnGap: 12, rowGap: 8, alignItems: 'center' }}>
        {rows.map((r) => [
          <div key={`l${r.key}`} style={{ textAlign: 'right' }}>
            <Typography.Text>{r.label}</Typography.Text>
          </div>,
          <div key={`b${r.key}`} style={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
            {bar(r.a, SERIES[0], r.tipA, a, r.label)}
            {bar(r.b, SERIES[1], r.tipB, b, r.label)}
          </div>,
        ])}
      </div>
    </div>
  )
}
