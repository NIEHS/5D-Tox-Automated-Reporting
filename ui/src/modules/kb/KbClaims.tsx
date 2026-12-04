import { Alert, Button, Input, Select, Space, Table, Typography } from 'antd'
import { useSearchParams } from 'react-router'
import type { ClaimRow, KbOverview } from '../../api/kbBrowse'
import { Refusal } from '../../kit/Refusal'
import { ALL_CLAIMS, ANY_CRAWL, CLAIM, CLAIMS_OF, CLAIM_SEARCH, CRAWL, PAPER_TITLE, UNTITLED } from './browseWords'
import { here } from './helpers'
import { Labeled } from './KbPapers'
import { useKbClaims } from './queries'

/**
 * The claims read out of the papers, as a list of their own: searched by
 * their words, each with the paper it was read out of. What is asked for is
 * the page's address.
 */

const PAGE = 25

export function KbClaims({ view, active }: { view: KbOverview; active: boolean }) {
  const name = view.name
  const [params, setParams] = useSearchParams()
  const search = params.get('search') ?? undefined
  const source = params.get('source') ?? undefined
  const field = params.get('field') ?? undefined
  const value = params.get('value') ?? undefined
  const of = field && value ? { field, value } : {}
  const raw = params.get('page')
  const page = raw && /^\d+$/.test(raw) ? Math.max(1, Number(raw)) : 1
  const read = useKbClaims(name, { search, source, ...of, offset: (page - 1) * PAGE, limit: PAGE }, active)

  function ask(patch: Record<string, string | number | undefined>) {
    const next = new URLSearchParams(params)
    next.set('tab', 'claims')
    if (!('page' in patch) && !('paper' in patch)) next.delete('page')
    for (const [key, v] of Object.entries(patch)) {
      if (v === undefined || v === '') next.delete(key)
      else next.set(key, String(v))
    }
    setParams(next)
  }

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }} data-testid="kb-claims">
      {field && value && (
        <Alert
          type="info"
          showIcon
          data-testid="claims-of"
          title={CLAIMS_OF(field, value)}
          action={
            <Button size="small" onClick={() => ask({ field: undefined, value: undefined })}>
              {ALL_CLAIMS}
            </Button>
          }
        />
      )}
      <Space wrap align="end">
        <Labeled label={CLAIM_SEARCH}>
          <Input.Search key={search ?? ''} aria-label={CLAIM_SEARCH} allowClear style={{ width: 320 }} defaultValue={search} onSearch={(v) => ask({ search: v.trim() })} />
        </Labeled>
        <Labeled label={CRAWL}>
          <Select
            aria-label={CRAWL}
            style={{ minWidth: 170 }}
            value={source ?? ''}
            onChange={(v) => ask({ source: v })}
            options={[{ value: '', label: ANY_CRAWL }, ...view.by_source.map((s) => ({ value: s.source, label: s.source }))]}
          />
        </Labeled>
      </Space>
      {read.error ? (
        <Refusal error={here(read.error)} title="The claims could not be listed" />
      ) : (
        <>
          <div>
            <Typography.Text strong role="status" data-testid="claims-say">
              {read.data?.say ?? ' '}
            </Typography.Text>
            {search && read.data && (
              <div>
                <Typography.Text type="secondary">{read.data.search_say}</Typography.Text>
              </div>
            )}
          </div>
          <Table<ClaimRow>
            size="small"
            rowKey={(r) => `${r.paper_id}|${r.claim}`}
            loading={read.isFetching}
            dataSource={read.data?.rows ?? []}
            pagination={{ current: page, pageSize: PAGE, total: read.data?.total ?? 0, showSizeChanger: false }}
            onChange={(pagination) => ask({ page: pagination.current === 1 ? undefined : pagination.current })}
            columns={[
              { title: CLAIM, dataIndex: 'claim' },
              {
                title: PAPER_TITLE,
                key: 'paper',
                width: '38%',
                render: (_, r) => (
                  <Button type="link" style={{ padding: 0, height: 'auto', whiteSpace: 'normal', textAlign: 'left' }} onClick={() => ask({ paper: r.paper_id })}>
                    {r.title ?? UNTITLED}
                  </Button>
                ),
              },
              { title: 'Year', dataIndex: 'year', width: 80 },
              { title: CRAWL, dataIndex: 'source', width: 130 },
            ]}
          />
        </>
      )}
    </Space>
  )
}
