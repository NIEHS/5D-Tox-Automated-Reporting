import { Alert, AutoComplete, Button, Checkbox, Input, InputNumber, Select, Space, Table, Tag, Typography } from 'antd'
import type { TableProps } from 'antd'
import { useState } from 'react'
import type { KbFacets, KbOverview, PaperFilters, PaperRow, PaperSort } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import { only, useAddress } from './address'
import {
  ANY_CRAWL,
  CLAIMS,
  CLAIMS_ANY,
  CLAIMS_WITH,
  CLAIMS_WITHOUT,
  CLEAR,
  CRAWL,
  DROP_ALSO,
  FIELD,
  FIELD_PICK,
  REVIEW,
  SEARCH,
  SEED,
  SEEDS_ONLY,
  SHOW_ALL,
  UNTITLED,
  VALUE,
  YEAR_FROM,
  YEAR_TO,
  alsoHas,
  notIn,
} from './browseWords'
import { here } from './helpers'
import { useKbFacets, useKbPapers } from './queries'

/**
 * The papers of a knowledge base: filtered, sorted and paged by the backend.
 *
 * What is asked for is the page's address, never state of its own: a filter
 * set here, a link from the overview, a value's page or a comparison, and
 * the browser's Back all arrive the same way.
 *
 * Beside each choice of a filter is the number of papers it would leave,
 * under the other filters in force, so a choice that leaves none is seen
 * before it is made.
 */

const PAGE = 25
const SORTS: PaperSort[] = ['relevance', 'year', 'citations', 'title', 'claims']

const int = (v: string | null) => (v !== null && /^\d+$/.test(v) ? Number(v) : undefined)
const flag = (v: string | null) => (v === 'true' ? true : v === 'false' ? false : undefined)
const count = (n: number | undefined) => (n === undefined ? '' : ` (${n.toLocaleString('en-US')})`)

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
    also_field: params.get('also_field') && params.get('also_value') ? (params.get('also_field') as string) : undefined,
    also_value: params.get('also_field') && params.get('also_value') ? (params.get('also_value') as string) : undefined,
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
  const [params, change] = useAddress()
  const { page, sort, descending, ...filters } = filtersOf(params)
  const read = useKbPapers(name, { ...filters, sort, descending, offset: (page - 1) * PAGE, limit: PAGE }, active)
  const facets = useKbFacets(name, filters, active).data

  /** Change what is asked for; a change of filter or sort goes back to the first page. */
  function ask(patch: Record<string, string | number | boolean | undefined>) {
    change((next) => {
      next.set('tab', 'papers')
      if (!('page' in patch) && !('paper' in patch)) next.delete('page')
      for (const [key, value] of Object.entries(patch)) {
        if (value === undefined || value === '') next.delete(key)
        else next.set(key, String(value))
      }
    })
  }

  const filtered = ['search', 'source', 'year_from', 'year_to', 'field', 'also_field', 'with_claims', 'seeds', 'not_in'].some((k) => params.has(k))
  const order = (key: PaperSort) => (sort === key ? (descending ? 'descend' : 'ascend') : null)
  const left = new Map((facets?.sources ?? []).map((s) => [s.source, s.papers]))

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

      {filters.also_field && filters.also_value && (
        <Alert
          type="info"
          showIcon
          data-testid="also-has"
          title={alsoHas(filters.also_field, filters.also_value)}
          action={
            <Button size="small" onClick={() => ask({ also_field: undefined, also_value: undefined })}>
              {DROP_ALSO}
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
            style={{ minWidth: 190 }}
            value={filters.source ?? ''}
            onChange={(v) => ask({ source: v })}
            options={[
              { value: '', label: ANY_CRAWL },
              // every crawl stays listed; one the other filters leave no paper of says 0
              ...view.by_source.map((s) => ({ value: s.source, label: `${s.source}${count(facets ? (left.get(s.source) ?? 0) : undefined)}` })),
            ]}
          />
        </Labeled>
        {view.fields.length > 0 && (
          <ValueFilter key={`${filters.field ?? ''}=${filters.value ?? ''}`} view={view} facets={facets} field={filters.field} value={filters.value} onAsk={(field, value) => ask({ field, value })} />
        )}
        <Labeled label={YEAR_FROM}>
          <YearInput key={`f${filters.year_from ?? ''}`} label={YEAR_FROM} value={filters.year_from} hint={facets?.years.from} onAsk={(v) => ask({ year_from: v })} />
        </Labeled>
        <Labeled label={YEAR_TO}>
          <YearInput key={`t${filters.year_to ?? ''}`} label={YEAR_TO} value={filters.year_to} hint={facets?.years.to} onAsk={(v) => ask({ year_to: v })} />
        </Labeled>
        <Labeled label={CLAIMS}>
          <Select
            aria-label={CLAIMS}
            style={{ minWidth: 230 }}
            value={filters.with_claims === undefined ? '' : String(filters.with_claims)}
            onChange={(v) => ask({ with_claims: v })}
            options={[
              { value: '', label: CLAIMS_ANY },
              { value: 'true', label: `${CLAIMS_WITH}${count(facets?.claims.with)}` },
              { value: 'false', label: `${CLAIMS_WITHOUT}${count(facets?.claims.without)}` },
            ]}
          />
        </Labeled>
        <Checkbox checked={filters.seeds === true} onChange={(e) => ask({ seeds: e.target.checked ? true : undefined })}>
          {SEEDS_ONLY}
          {count(facets?.seeds)}
        </Checkbox>
        <Button disabled={!filtered} onClick={() => change(only('papers'))}>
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
    </Space>
  )
}

export function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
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

/** A year typed and asked for when the field is left or Enter is pressed; the hint is the first or last year the other filters leave. */
function YearInput({ label, value, hint, onAsk }: { label: string; value: number | undefined; hint: number | null | undefined; onAsk: (v: number | undefined) => void }) {
  const [typed, setTyped] = useState<number | null>(value ?? null)
  const send = () => {
    if ((typed ?? undefined) !== value) onAsk(typed ?? undefined)
  }
  return (
    <InputNumber
      aria-label={label}
      style={{ width: 100 }}
      min={1800}
      max={2200}
      controls={false}
      placeholder={hint ? String(hint) : undefined}
      value={typed}
      onChange={setTyped}
      onBlur={send}
      onPressEnter={send}
    />
  )
}

/**
 * A value read out of the papers: its field, then the value. The suggestions
 * are the most frequent values among the papers the other filters keep, each
 * with how many of them it would leave; any value can be typed.
 */
function ValueFilter({
  view,
  facets,
  field,
  value,
  onAsk,
}: {
  view: KbOverview
  facets: KbFacets | undefined
  field: string | undefined
  value: string | undefined
  onAsk: (field: string | undefined, value: string | undefined) => void
}) {
  const [f, setF] = useState(field ?? view.fields[0]!.field)
  const [v, setV] = useState(value ?? '')
  const top = facets?.fields.find((x) => x.field === f)?.values ?? view.fields.find((x) => x.field === f)?.top ?? []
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
          style={{ width: 220 }}
          allowClear
          value={v}
          options={top.filter((t) => t.value.toLowerCase().includes(v.toLowerCase())).map((t) => ({ value: t.value, label: `${t.value}${count(t.papers)}` }))}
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
