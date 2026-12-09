import { Button, Descriptions, Drawer, Skeleton, Space, Tag, Typography } from 'antd'
import { Refusal } from '../../kit/Refusal'
import {
  ABSTRACT,
  CITED_BY,
  CITES,
  CRAWL,
  NO_ABSTRACT,
  NO_DOI,
  OPEN_DOI,
  OPEN_VALUE,
  PAPER_CLAIMS,
  PAPER_TITLE,
  PAPER_VALUES,
  REVIEW,
  SEED,
  UNTITLED,
} from './browseWords'
import { here } from './helpers'
import { useKbPaper } from './queries'
import { NewTab } from '../../kit/NewTab'

/**
 * One paper, beside whatever list it was opened from: what is on record of
 * it, its claims, the values read out of it (each leads to that value's
 * page), and the papers of the same knowledge base it cites and is cited by.
 */
export function PaperDrawer({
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
            <NewTab href={p.doi_url}>
              {OPEN_DOI} ({p.doi})
            </NewTab>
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
                    <Tag
                      key={v}
                      style={{ cursor: 'pointer' }}
                      role="button"
                      tabIndex={0}
                      title={OPEN_VALUE}
                      onClick={() => onValue(f.field, v)}
                      onKeyDown={(e) => e.key === 'Enter' && onValue(f.field, v)}
                    >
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
