import { Alert, AutoComplete, Button, Checkbox, Descriptions, Drawer, Input, InputNumber, Select, Skeleton, Space, Table, Tag, Typography } from 'antd'
import type { TableProps } from 'antd'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import type { KbOverview, PaperFilters, PaperRow, PaperSort } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import {
  ABSTRACT,
  ANY_CRAWL,
  CITED_BY,
  CITES,
  CLAIMS,
  CLAIMS_ANY,
  CLAIMS_WITH,
  CLAIMS_WITHOUT,
  CLEAR,
  CRAWL,
  FIELD,
  FIELD_PICK,
  NO_ABSTRACT,
  NO_DOI,
  OPEN_DOI,
  PAPER_CLAIMS,
  PAPER_TITLE,
  PAPER_VALUES,
  REVIEW,
  SEARCH,
  SEED,
  SEEDS_ONLY,
  SHOW_ALL,
  UNTITLED,
  VALUE,
  YEAR_FROM,
  YEAR_TO,
  notIn,
} from './browseWords'
import { here } from './helpers'
import { useKbPaper, useKbPapers } from './queries'

/**
 * The papers of a knowledge base: filtered, sorted and paged by the backend,
 * with one paper opened beside the list.
 *
 * What is asked for is the page's address, never state of its own: a filter
 * set here, a link from the overview or from a comparison, and the browser's
 * Back all arrive the same way.
 */

const PAGE = 25
const SORTS: PaperSort[] = ['relevance', 'year', 'citations', 'title', 'claims']

const int = (v: string | null) => (v !== null && /^\d+$/.test(v) ? Number(v) : undefined)
const flag = (v: string | null) => (v === 'true' ? true : v === 'false' ? false : undefined)

/** The filters the address carries. */
function filtersOf(params: URLSearchParams): PaperFilters & { page: number } {
  const sort = params.get('sort') as PaperSort | null
  const field = params.get('field') ?? undefined
  const value = params.get('value') ?? undefined
  return {
    search: params.get('search') ?? undefined,
    source: params.get('source') ?? undefined,
    year_from: int(params.get('year_from')),
    year_to: int(params.get('year_to')),
    field: field && value ? field : undefined,
    value: field && value ? value : undefined,
    with_claims: flag(params.get('with_claims')),
    seeds: flag(params.get('seeds')),
    not_in: params.get('not_in') ?? undefined,
    sort: sort && SORTS.includes(sort) ? sort : 'relevance',
    descending: flag(params.get('descending')) ?? true,
    page: Math.max(1, int(params.get('page')) ?? 1),
  }
}

export function KbPapers({ view, active }: { view: KbOverview; active: boolean }) {
  const name = view.name
  const [params, setParams] = useSearchParams()
  const { page, ...filters } = filtersOf(params)
  const read = useKbPapers(name, { ...filters, offset: (page - 1) * PAGE, limit: PAGE }, active)
  const open = params.get('paper')

  /** Change what is asked for; a change of filter or sort goes back to the first page. */
  function ask(patch: Record<string, string | number | boolean | undefined>) {
    const next = new URLSearchParams(params)
    next.set('tab', 'papers')
    if (!('page' in patch) && !('paper' in patch)) next.delete('page')
    for (const [key, value] of Object.entries(patch)) {
      if (value === undefined || value === '') next.delete(key)
      else next.set(key, String(value))
    }
    setParams(next)
  }

  const filtered = ['search', 'source', 'year_from', 'year_to', 'field', 'with_claims', 'seeds', 'not_in'].some((k) => params.has(k))
  const order = (key: PaperSort) => (filters.sort === key ? (filters.descending ? 'descend' : 'ascend') : null)

  const columns: TableProps<PaperRow>['columns'] = [
    {
      title: 'Paper',
      key: 'title',
      sorter: true,
      sortOrder: order('title'),
      render: (_, p) => (
        <div>
          <Button type="link" style={{ padding: 0, height: 'auto', whiteSpace: 'normal', textAlign: 'left' }} onClick={() => ask({ paper: p.paper_id })}>
            {p.title ?? UNTITLED}
          </Button>
          <div>
            <Typography.Text type="secondary">{p.venue}</Typography.Text> {p.is_seed && <Tag>{SEED}</Tag>}
            {p.is_review && <Tag>{REVIEW}</Tag>}
          </div>
        </div>
      ),
    },
    { title: 'Year', key: 'year', dataIndex: 'year', width: 90, sorter: true, sortOrder: order('year') },
    { title: CRAWL, key: 'source', dataIndex: 'source', width: 140 },
    {
      title: 'Relevance',
      key: 'relevance',
      width: 120,
      align: 'right',
      sorter: true,
      sortOrder: order('relevance'),
      render: (_, p) => (p.relevance_score === null ? '' : p.relevance_score.toFixed(2)),
    },
    { title: 'Citations', key: 'citations', dataIndex: 'citation_count', width: 110, align: 'right', sorter: true, sortOrder: order('citations') },
    { title: CLAIMS, key: 'claims', dataIndex: 'claims', width: 100, align: 'right', sorter: true, sortOrder: order('claims') },
  ]

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-papers">
      {filters.not_in && (
        <Alert
          type="info"
          showIcon
          data-testid="not-in"
          title={notIn(filters.not_in)}
          action={
            <Button size="small" onClick={() => ask({ not_in: undefined })}>
              {SHOW_ALL}
            </Button>
          }
        />
      )}

      <Space wrap align="end" data-testid="paper-filters">
        <Labeled label={SEARCH}>
          <Input.Search key={filters.search ?? ''} aria-label={SEARCH} allowClear style={{ width: 300 }} defaultValue={filters.search} onSearch={(v) => ask({ search: v.trim() })} />
        </Labeled>
        <Labeled label={CRAWL}>
          <Select
            aria-label={CRAWL}
            style={{ minWidth: 170 }}
            value={filters.source ?? ''}
            onChange={(v) => ask({ source: v })}
            options={[{ value: '', label: ANY_CRAWL }, ...view.by_source.map((s) => ({ value: s.source, label: `${s.source} (${s.papers.toLocaleString('en-US')})` }))]}
          />
        </Labeled>
        {view.fields.length > 0 && (
          <ValueFilter key={`${filters.field ?? ''}=${filters.value ?? ''}`} view={view} field={filters.field} value={filters.value} onAsk={(field, value) => ask({ field, value })} />
        )}
        <Labeled label={YEAR_FROM}>
          <YearInput key={`f${filters.year_from ?? ''}`} label={YEAR_FROM} value={filters.year_from} onAsk={(v) => ask({ year_from: v })} />
        </Labeled>
        <Labeled label={YEAR_TO}>
          <YearInput key={`t${filters.year_to ?? ''}`} label={YEAR_TO} value={filters.year_to} onAsk={(v) => ask({ year_to: v })} />
        </Labeled>
        <Labeled label={CLAIMS}>
          <Select
            aria-label={CLAIMS}
            style={{ minWidth: 200 }}
            value={filters.with_claims === undefined ? '' : String(filters.with_claims)}
            onChange={(v) => ask({ with_claims: v })}
            options={[
              { value: '', label: CLAIMS_ANY },
              { value: 'true', label: CLAIMS_WITH },
              { value: 'false', label: CLAIMS_WITHOUT },
            ]}
          />
        </Labeled>
        <Checkbox checked={filters.seeds === true} onChange={(e) => ask({ seeds: e.target.checked ? true : undefined })}>
          {SEEDS_ONLY}
        </Checkbox>
        <Button disabled={!filtered} onClick={() => setParams({ tab: 'papers' })}>
          {CLEAR}
        </Button>
      </Space>

      {read.error ? (
        <Refusal error={here(read.error)} title="The papers could not be listed" />
      ) : (
        <>
          <Typography.Text strong role="status" data-testid="papers-say">
            {read.data?.say ?? ' '}
          </Typography.Text>
          <Table<PaperRow>
            size="small"
            rowKey="paper_id"
            loading={read.isFetching}
            columns={columns}
            dataSource={read.data?.rows ?? []}
            sortDirections={['descend', 'ascend']}
            pagination={{ current: page, pageSize: PAGE, total: read.data?.total ?? 0, showSizeChanger: false }}
            onChange={(pagination, _f, sorter, extra) => {
              if (extra.action === 'paginate') return ask({ page: pagination.current === 1 ? undefined : pagination.current })
              const s = Array.isArray(sorter) ? sorter[0] : sorter
              const key = s?.order ? (s.columnKey as PaperSort) : 'relevance'
              ask({ sort: key === 'relevance' ? undefined : key, descending: s?.order === 'ascend' ? false : undefined })
            }}
          />
        </>
      )}

      <PaperDrawer kb={name} id={open} onClose={() => ask({ paper: undefined })} onOpen={(id) => ask({ paper: id })} onValue={(field, value) => ask({ paper: undefined, field, value })} />
    </Space>
  )
}

function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <div>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {label}
        </Typography.Text>
      </div>
      {children}
    </div>
  )
}

/** A year typed and asked for when the field is left or Enter is pressed. */
function YearInput({ label, value, onAsk }: { label: string; value: number | undefined; onAsk: (v: number | undefined) => void }) {
  const [typed, setTyped] = useState<number | null>(value ?? null)
  const send = () => {
    if ((typed ?? undefined) !== value) onAsk(typed ?? undefined)
  }
  return <InputNumber aria-label={label} style={{ width: 100 }} min={1800} max={2200} controls={false} value={typed} onChange={setTyped} onBlur={send} onPressEnter={send} />
}

/** A value read out of the papers: its field, then the value, suggested from the most frequent and free to type. */
function ValueFilter({ view, field, value, onAsk }: { view: KbOverview; field: string | undefined; value: string | undefined; onAsk: (field: string | undefined, value: string | undefined) => void }) {
  const [f, setF] = useState(field ?? view.fields[0]!.field)
  const [v, setV] = useState(value ?? '')
  const top = view.fields.find((x) => x.field === f)?.top ?? []
  const send = (next: string) => {
    const typed = next.trim()
    if (typed === '') {
      if (value !== undefined) onAsk(undefined, undefined)
    } else if (typed !== value || f !== field) onAsk(f, typed)
  }
  return (
    <Labeled label={FIELD}>
      <Space.Compact>
        <Select aria-label={FIELD_PICK} style={{ minWidth: 110 }} value={f} onChange={setF} options={view.fields.map((x) => ({ value: x.field, label: x.field }))} />
        <AutoComplete
          aria-label={VALUE}
          style={{ width: 200 }}
          allowClear
          value={v}
          options={top.filter((t) => t.value.toLowerCase().includes(v.toLowerCase())).map((t) => ({ value: t.value, label: `${t.value} (${t.papers.toLocaleString('en-US')})` }))}
          onChange={(next) => {
            setV(next ?? '')
            if (!next) send('')
          }}
          onSelect={(next) => send(String(next))}
          onBlur={() => send(v)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') send(v)
          }}
        />
      </Space.Compact>
    </Labeled>
  )
}

/** One paper, beside the list: what is on record of it, its claims, the values read out of it, its citations within the knowledge base. */
function PaperDrawer({
  kb,
  id,
  onClose,
  onOpen,
  onValue,
}: {
  kb: string
  id: string | null
  onClose: () => void
  onOpen: (id: string) => void
  onValue: (field: string, value: string) => void
}) {
  const read = useKbPaper(kb, id)
  const p = read.data
  return (
    <Drawer open={id !== null} size="large" title={PAPER_TITLE} onClose={onClose} destroyOnHidden>
      {id !== null && read.isPending && <Skeleton active paragraph={{ rows: 8 }} />}
      {read.error && <Refusal error={here(read.error)} title="The paper could not be read" />}
      {p && (
        <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="paper">
          <Typography.Title level={4} style={{ margin: 0 }}>
            {p.title ?? UNTITLED}
          </Typography.Title>
          <Descriptions
            size="small"
            column={2}
            items={[
              { key: 'year', label: 'Year', children: p.year ?? 'not on record' },
              { key: 'venue', label: 'Venue', children: p.venue ?? 'not on record' },
              { key: 'crawl', label: CRAWL, children: p.source },
              { key: 'rel', label: 'Relevance', children: p.relevance_score === null ? 'not on record' : p.relevance_score.toFixed(2) },
              { key: 'cit', label: 'Citations', children: p.citation_count ?? 'not on record' },
              { key: 'kind', label: 'Kind', children: [p.is_seed ? SEED : null, p.is_review ? REVIEW : null].filter(Boolean).join(', ') || 'Found by the crawl' },
            ]}
          />
          {p.doi_url ? (
            <a href={p.doi_url} target="_blank" rel="noreferrer">
              {OPEN_DOI} ({p.doi})
            </a>
          ) : (
            <Typography.Text type="secondary">{NO_DOI}</Typography.Text>
          )}

          <div>
            <Typography.Text strong>{PAPER_CLAIMS}</Typography.Text>
            <div>
              <Typography.Text type="secondary">{p.claims_say}</Typography.Text>
            </div>
            {p.claims.length > 0 && (
              <ul style={{ margin: '4px 0 0', paddingInlineStart: 20 }} data-testid="paper-claims">
                {p.claims.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            )}
          </div>

          {p.values.length > 0 && (
            <div data-testid="paper-values">
              <Typography.Text strong>{PAPER_VALUES}</Typography.Text>
              {p.values.map((f) => (
                <div key={f.field} style={{ marginTop: 4 }}>
                  <Typography.Text type="secondary">{f.field}: </Typography.Text>
                  {f.values.map((v) => (
                    <Tag key={v} style={{ cursor: 'pointer' }} role="button" tabIndex={0} onClick={() => onValue(f.field, v)} onKeyDown={(e) => e.key === 'Enter' && onValue(f.field, v)}>
                      {v}
                    </Tag>
                  ))}
                </div>
              ))}
            </div>
          )}

          <div>
            <Typography.Text strong>{ABSTRACT}</Typography.Text>
            <Typography.Paragraph style={{ margin: '4px 0 0' }} type={p.abstract ? undefined : 'secondary'}>
              {p.abstract || NO_ABSTRACT}
            </Typography.Paragraph>
          </div>

          <div data-testid="paper-links">
            <Typography.Text type="secondary">{p.links_say}</Typography.Text>
            {(
              [
                [CITES, p.cites],
                [CITED_BY, p.cited_by],
              ] as const
            ).map(
              ([label, list]) =>
                list.length > 0 && (
                  <div key={label} style={{ marginTop: 8 }}>
                    <Typography.Text strong>{label}</Typography.Text>
                    <ul style={{ margin: '4px 0 0', paddingInlineStart: 20 }}>
                      {list.map((l) => (
                        <li key={l.paper_id}>
                          <Button type="link" style={{ padding: 0, height: 'auto', whiteSpace: 'normal', textAlign: 'left' }} onClick={() => onOpen(l.paper_id)}>
                            {l.title ?? UNTITLED}
                          </Button>
                          {l.year ? ` (${l.year})` : ''}
                        </li>
                      ))}
                    </ul>
                  </div>
                ),
            )}
          </div>
        </Space>
      )}
    </Drawer>
  )
}
