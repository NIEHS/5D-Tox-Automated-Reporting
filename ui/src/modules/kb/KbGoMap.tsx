import { Alert, Button, Card, Col, Input, Row, Select, Skeleton, Space, Tag, Typography } from 'antd'
import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { GoPoint, KbGoMap, KbOverview } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import { useAddress } from './address'
import {
  GO_ANY_CLUSTER,
  GO_CLUSTER,
  GO_CLUSTERS,
  GO_CLUSTERS_WHY,
  GO_FIND,
  GO_HOVER_NONE,
  GO_MARKED,
  GO_MARKED_LIST,
  GO_MARKED_NONE,
  GO_NO_GENES,
  GO_PICK,
  GO_SCALE,
  GO_TERM_GENES,
  GO_TERM_NEARBY,
  GO_UNMARK,
  GO_WHY_CLUSTER,
  GO_WHY_GENE,
  GO_WHY_WORDS,
  MORE,
  TAB_GO,
} from './browseWords'
import { here, kbRoute } from './helpers'
import { Labeled } from './KbPapers'
import { useKbGoMap, useKbGoTerm, useKbValue } from './queries'

/**
 * The GO terms of a knowledge base as a map: one dot per term, placed where
 * the annotation put it, shaded by how many of the term's genes the papers
 * name.
 *
 * Shade is the only thing color says (one hue, light to dark, on a
 * square-root scale; a term none of whose genes the papers name is gray).
 * Marking is said by fading the rest, not by another color: the terms of a
 * cluster, the terms with a word in their name, or the terms a gene is
 * annotated to. The dot nearest the pointer is read, so a small dot need not
 * be hit; every marked term is also in a list, and a chosen term's genes are
 * beside the map, so nothing is only in the picture.
 */

const W = 900
const H = 600
const PAD = 24
const R = 4
const RAMP = ['#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281', '#0d366b']
const NONE = '#d4d3cf'
const LISTED = 40

function shade(n: number, max: number): string {
  if (n <= 0 || max <= 0) return NONE
  return RAMP[Math.min(RAMP.length - 1, Math.floor(Math.sqrt(n / max) * RAMP.length))]!
}

const number = (n: number) => n.toLocaleString('en-US')

export function KbGoMapTab({ view, active }: { view: KbOverview; active: boolean }) {
  const read = useKbGoMap(view.name, active)
  if (read.isPending) return <Skeleton active paragraph={{ rows: 12 }} />
  if (read.error) return <Refusal error={here(read.error)} title="The GO terms cannot be shown as a map" />
  return <GoMap name={view.name} map={read.data} />
}

function GoMap({ name, map }: { name: string; map: KbGoMap }) {
  const [params, change] = useAddress()
  const gene = params.get('gene')
  const words = params.get('find')
  const rawCluster = params.get('cluster')
  const cluster = rawCluster !== null && /^\d+$/.test(rawCluster) ? Number(rawCluster) : null
  const chosen = params.get('term')
  const ofGene = useKbValue(name, gene ? 'genes' : null, gene)
  const [near, setNear] = useState<GoPoint | null>(null)
  const svg = useRef<SVGSVGElement>(null)

  const ask = (patch: Record<string, string | number | null>) =>
    change((next) => {
      next.set('tab', 'go')
      for (const [key, value] of Object.entries(patch)) {
        if (value === null || value === '') next.delete(key)
        else next.set(key, String(value))
      }
    })

  const { x: ex, y: ey } = map.extent
  const sx = (x: number) => PAD + ((x - ex[0]) / (ex[1] - ex[0] || 1)) * (W - 2 * PAD)
  const sy = (y: number) => H - PAD - ((y - ey[0]) / (ey[1] - ey[0] || 1)) * (H - 2 * PAD)

  // What is marked, and why: a gene's terms, a cluster's, the ones with the words. All that are asked for must hold.
  const marking = useMemo(() => {
    const why: string[] = []
    const sets: Set<string>[] = []
    if (gene) {
      why.push(GO_WHY_GENE(gene))
      sets.push(new Set((ofGene.data?.go_terms ?? []).map((t) => t.go_id)))
    }
    if (cluster !== null) {
      why.push(GO_WHY_CLUSTER(cluster))
      sets.push(new Set(map.terms.filter((t) => t.cluster === cluster).map((t) => t.go_id)))
    }
    if (words) {
      why.push(GO_WHY_WORDS(words))
      const w = words.toLowerCase()
      sets.push(new Set(map.terms.filter((t) => (t.term ?? '').toLowerCase().includes(w)).map((t) => t.go_id)))
    }
    const ids = sets.length === 0 ? null : sets.reduce((kept, set) => new Set([...kept].filter((id) => set.has(id))))
    return { ids, why: why.join(', and ') }
  }, [gene, cluster, words, map.terms, ofGene.data])

  const marked = marking.ids
  const markedTerms = marked ? map.terms.filter((t) => marked.has(t.go_id)).sort((a, b) => b.named - a.named || (a.term ?? '').localeCompare(b.term ?? '')) : []
  // Drawn in this order: the unmarked, the marked, the chosen one on top.
  const drawn = useMemo(
    () => [...map.terms].sort((a, b) => Number(marked?.has(a.go_id) ?? false) - Number(marked?.has(b.go_id) ?? false) || a.named - b.named),
    [map.terms, marked],
  )
  const chosenPoint = chosen ? map.terms.find((t) => t.go_id === chosen) : undefined
  const scale = [0, 1, Math.round(map.max_named / 4), map.max_named].filter((n, i, all) => all.indexOf(n) === i)

  /** The dot nearest the pointer, within reach; among marked dots only, when some are. */
  function nearest(e: React.MouseEvent<SVGSVGElement>): GoPoint | null {
    const box = svg.current?.getBoundingClientRect()
    if (!box || box.width === 0) return null
    const px = ((e.clientX - box.left) / box.width) * W
    const py = ((e.clientY - box.top) / box.height) * H
    let best: GoPoint | null = null
    let reach = 18 * 18
    for (const t of map.terms) {
      if (marked && !marked.has(t.go_id)) continue
      const d = (sx(t.x) - px) ** 2 + (sy(t.y) - py) ** 2
      if (d < reach) {
        reach = d
        best = t
      }
    }
    return best
  }

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-go">
      <div>
        <Typography.Paragraph style={{ margin: 0 }}>{map.say}</Typography.Paragraph>
        <Typography.Text type="secondary">
          {map.read_say} {map.shade_say}
        </Typography.Text>
      </div>

      <Space wrap align="end">
        <Labeled label={GO_FIND}>
          <Input.Search key={words ?? ''} aria-label={GO_FIND} allowClear style={{ width: 280 }} defaultValue={words ?? ''} onSearch={(v) => ask({ find: v.trim() })} />
        </Labeled>
        <Labeled label={GO_CLUSTER}>
          <Select
            aria-label={GO_CLUSTER}
            style={{ minWidth: 340, maxWidth: 520 }}
            value={cluster ?? -1}
            onChange={(v) => ask({ cluster: v === -1 ? null : v })}
            options={[{ value: -1, label: GO_ANY_CLUSTER }, ...map.clusters.map((c) => ({ value: c.cluster, label: `${c.cluster}: ${c.label}` }))]}
          />
        </Labeled>
        <Button disabled={!marked} onClick={() => ask({ gene: null, cluster: null, find: null })}>
          {GO_UNMARK}
        </Button>
      </Space>

      {marked && (
        <Alert
          type={marked.size > 0 ? 'info' : 'warning'}
          showIcon
          role="status"
          data-testid="go-marked"
          title={gene && ofGene.isPending ? `Reading ${gene}…` : marked.size > 0 ? GO_MARKED(marked.size, marking.why) : GO_MARKED_NONE(marking.why)}
        />
      )}
      {gene && ofGene.error && <Refusal error={here(ofGene.error)} title={`The terms of ${gene} could not be read`} />}

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={16}>
          <Card size="small" title={TAB_GO}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 8 }} data-testid="go-scale">
              <Typography.Text type="secondary">{GO_SCALE}:</Typography.Text>
              {scale.map((n) => (
                <span key={n} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <svg width={12} height={12} aria-hidden>
                    <circle cx={6} cy={6} r={5} fill={shade(n, map.max_named)} />
                  </svg>
                  <Typography.Text>{number(n)}</Typography.Text>
                </span>
              ))}
            </div>
            <svg
              ref={svg}
              viewBox={`0 0 ${W} ${H}`}
              role="img"
              aria-label={`${TAB_GO}: ${map.say}`}
              style={{ width: '100%', height: 'auto', display: 'block', background: '#fcfcfb', cursor: near ? 'pointer' : 'default' }}
              onMouseMove={(e) => setNear(nearest(e))}
              onMouseLeave={() => setNear(null)}
              onClick={(e) => {
                const t = nearest(e)
                if (t) ask({ term: t.go_id })
              }}
            >
              {drawn.map((t) => (
                <circle
                  key={t.go_id}
                  data-go={t.go_id}
                  data-marked={marked ? marked.has(t.go_id) : undefined}
                  cx={sx(t.x)}
                  cy={sy(t.y)}
                  r={R}
                  fill={shade(t.named, map.max_named)}
                  stroke="#fcfcfb"
                  strokeWidth={1}
                  opacity={marked && !marked.has(t.go_id) ? 0.12 : 1}
                />
              ))}
              {map.clusters.map((c) => (
                <text
                  key={c.cluster}
                  x={sx(c.x)}
                  y={sy(c.y)}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize={13}
                  fontWeight={600}
                  fill="#0b0b0b"
                  stroke="#fcfcfb"
                  strokeWidth={3}
                  paintOrder="stroke"
                  pointerEvents="none"
                  opacity={cluster === null || cluster === c.cluster ? 1 : 0.25}
                >
                  {c.cluster}
                </text>
              ))}
              {near && near.go_id !== chosen && <circle cx={sx(near.x)} cy={sy(near.y)} r={R + 3} fill="none" stroke="#0b0b0b" strokeWidth={1.5} pointerEvents="none" />}
              {chosenPoint && <circle cx={sx(chosenPoint.x)} cy={sy(chosenPoint.y)} r={R + 4} fill="none" stroke="#0b0b0b" strokeWidth={2.5} pointerEvents="none" data-testid="go-chosen-ring" />}
            </svg>
            <div style={{ minHeight: 44, marginTop: 8 }} role="status" data-testid="go-near">
              {near ? (
                <>
                  <Typography.Text strong>{near.term ?? near.go_id}</Typography.Text>{' '}
                  <Typography.Text type="secondary">
                    {near.go_id}
                    {near.cluster === null ? '' : `, cluster ${near.cluster}`}
                  </Typography.Text>
                  <div>
                    <Typography.Text>
                      {number(near.named)} of its {number(near.genes)} {near.genes === 1 ? 'gene' : 'genes'} named by the papers.
                    </Typography.Text>
                  </div>
                </>
              ) : (
                <Typography.Text type="secondary">{GO_HOVER_NONE}</Typography.Text>
              )}
            </div>
          </Card>
        </Col>

        <Col xs={24} xl={8}>
          <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
            <ChosenTerm name={name} goId={chosen} onTerm={(id) => ask({ term: id })} onCluster={(c) => ask({ cluster: c })} />
            {marked && markedTerms.length > 0 && (
              <Card size="small" title={GO_MARKED_LIST} data-testid="go-marked-list">
                <TermList terms={markedTerms.slice(0, LISTED)} chosen={chosen} onTerm={(id) => ask({ term: id })} />
                {markedTerms.length > LISTED && <Typography.Text type="secondary">{MORE(markedTerms.length - LISTED)}</Typography.Text>}
              </Card>
            )}
          </Space>
        </Col>
      </Row>

      <Card size="small" title={GO_CLUSTERS} data-testid="go-clusters">
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text type="secondary">{GO_CLUSTERS_WHY}</Typography.Text>
          <ul style={{ margin: 0, paddingInlineStart: 0, listStyle: 'none', columns: map.clusters.length > 10 ? 2 : 1 }}>
            {map.clusters.map((c) => (
              <li key={c.cluster} style={{ breakInside: 'avoid', marginBottom: 2 }}>
                <Button
                  type={cluster === c.cluster ? 'primary' : 'link'}
                  size="small"
                  aria-pressed={cluster === c.cluster}
                  style={{ height: 'auto', whiteSpace: 'normal', textAlign: 'left', padding: '0 6px' }}
                  onClick={() => ask({ cluster: cluster === c.cluster ? null : c.cluster })}
                >
                  {c.cluster}: {c.label}
                </Button>{' '}
                <Typography.Text type="secondary">({number(c.terms)})</Typography.Text>
              </li>
            ))}
          </ul>
        </Space>
      </Card>
    </Space>
  )
}

function TermList({ terms, chosen, onTerm }: { terms: { go_id: string; term: string | null; named: number }[]; chosen: string | null; onTerm: (id: string) => void }) {
  return (
    <ul style={{ margin: 0, paddingInlineStart: 0, listStyle: 'none' }}>
      {terms.map((t) => (
        <li key={t.go_id}>
          <Button
            type="link"
            size="small"
            aria-pressed={chosen === t.go_id}
            style={{ height: 'auto', whiteSpace: 'normal', textAlign: 'left', padding: 0, fontWeight: chosen === t.go_id ? 700 : 400 }}
            onClick={() => onTerm(t.go_id)}
          >
            {t.term ?? t.go_id}
          </Button>{' '}
          <Typography.Text type="secondary">({number(t.named)})</Typography.Text>
        </li>
      ))}
    </ul>
  )
}

/** The chosen term: the genes of it the papers name, each leading to its page, and the other terms of its cluster. */
function ChosenTerm({ name, goId, onTerm, onCluster }: { name: string; goId: string | null; onTerm: (id: string) => void; onCluster: (c: number) => void }) {
  const read = useKbGoTerm(name, goId)
  if (!goId) {
    return (
      <Card size="small" data-testid="go-term">
        <Typography.Text type="secondary">{GO_PICK}</Typography.Text>
      </Card>
    )
  }
  if (read.isPending) return <Skeleton active paragraph={{ rows: 5 }} />
  if (read.error) return <Refusal error={here(read.error)} title="The term could not be read" />
  const t = read.data
  return (
    <Card size="small" title={t.term ?? t.go_id} data-testid="go-term">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">
          {t.go_id}. {t.cluster_say}{' '}
          {t.cluster !== null && (
            <Button type="link" size="small" style={{ padding: 0 }} onClick={() => onCluster(t.cluster as number)}>
              Mark the cluster
            </Button>
          )}
        </Typography.Text>
        <Typography.Text>{t.say}</Typography.Text>
        <div>
          <Typography.Text strong>{GO_TERM_GENES}</Typography.Text>
          {t.genes.length === 0 ? (
            <div>
              <Typography.Text type="secondary">{GO_NO_GENES}</Typography.Text>
            </div>
          ) : (
            <ul style={{ margin: '4px 0 0', paddingInlineStart: 0, listStyle: 'none', maxHeight: 320, overflow: 'auto' }}>
              {t.genes.map((g) => (
                <li key={g.gene}>
                  <Link to={kbRoute(name, { tab: 'value', field: 'genes', value: g.gene })}>{g.gene}</Link>{' '}
                  <Typography.Text type="secondary">
                    {number(g.papers)} {g.papers === 1 ? 'paper' : 'papers'}
                  </Typography.Text>{' '}
                  {g.label && <Tag>{g.label}</Tag>}
                </li>
              ))}
            </ul>
          )}
        </div>
        {t.nearby.length > 0 && (
          <div>
            <Typography.Text strong>{GO_TERM_NEARBY}</Typography.Text>
            <TermList terms={t.nearby} chosen={goId} onTerm={onTerm} />
          </div>
        )}
      </Space>
    </Card>
  )
}
