import { Alert, Button, Card, Input, Select, Skeleton, Space, Tag, Typography } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { NAME, getQuery, saveQueryText, type CrawlPageView } from '../../api/crawl'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { KnowledgeBaseCard } from './common'
import { here, queryRoute } from './helpers'
import { crawlKey, useCrawlPage } from './queries'
import {
  CANT_RUN,
  COPY,
  COPY_FROM,
  COPY_NAME,
  COPY_TITLE,
  COPY_WHY,
  KBS_TITLE,
  LEDE,
  MADE_FROM_IT,
  NOT_BUILT_TITLE,
  NO_CRAWL_YET,
  NO_KBS,
  NO_QUERIES,
  QUERIES_TITLE,
  TITLE,
  nameProblem,
} from './words'

/**
 * The crawl queries and the knowledge bases made from them (ADR-0034).
 *
 * Lists every named query (whether a crawl can read it, which knowledge bases
 * came of it) and every knowledge base (finished, running, or unfinished and
 * why; which is the default). A new query starts as a copy of an existing
 * one. A query is edited, and a crawl of it started, on the query's own page.
 * While a crawl runs the page asks again every few seconds.
 */
export function CrawlPage() {
  const read = useCrawlPage()
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={here(read.error)} title="The crawl queries could not be read" />
  const view = read.data
  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>
      <Alert type="info" showIcon title={view.sent_say} data-testid="sent" />

      <Card title={QUERIES_TITLE} data-testid="queries">
        <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
          {view.queries.length === 0 && <Typography.Text type="secondary">{NO_QUERIES}</Typography.Text>}
          {view.queries.map((q) => (
            <div key={q.name} data-testid={`query-${q.name}`}>
              <Space wrap>
                <Link to={queryRoute(q.name)}>
                  <Typography.Text strong>{q.name}</Typography.Text>
                </Link>
                {!q.usable && <Tag color="red">{CANT_RUN}</Tag>}
              </Space>
              {q.description && <div>{q.description}</div>}
              {!q.usable && q.problem && <Typography.Text type="danger">{q.problem}</Typography.Text>}
              <div>
                <Typography.Text type="secondary">
                  {q.knowledge_bases.length > 0 ? `${MADE_FROM_IT} ${q.knowledge_bases.join(', ')}.` : NO_CRAWL_YET}
                </Typography.Text>
              </div>
            </div>
          ))}
          {view.queries.length > 0 && <CopyQuery view={view} />}
        </Space>
      </Card>

      <Card title={KBS_TITLE} data-testid="knowledge-bases">
        <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
          <Alert type={view.default ? 'info' : 'warning'} showIcon title={view.default_say} data-testid="default-say" />
          {view.knowledge_bases.length === 0 && <Typography.Text type="secondary">{NO_KBS}</Typography.Text>}
          {view.knowledge_bases.map((kb) => (
            <KnowledgeBaseCard key={kb.name} kb={kb} />
          ))}
        </Space>
      </Card>

      <Alert type="info" showIcon title={NOT_BUILT_TITLE} description={view.not_built} data-testid="crawl-not-built" />
    </Space>
  )
}

/** A new query, started as a copy of an existing one under a name that is free. */
function CopyQuery({ view }: { view: CrawlPageView }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [from, setFrom] = useState(view.queries.find((q) => q.usable)?.name ?? view.queries[0]!.name)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const typed = name.trim()
  const problem =
    typed === ''
      ? null
      : !NAME.test(typed)
        ? nameProblem(typed, view.name_rule)
        : view.queries.some((q) => q.name === typed)
          ? `A crawl query named ${typed} exists already.`
          : null

  async function copy() {
    setBusy(true)
    setError(null)
    try {
      const source = await getQuery(from)
      await saveQueryText(typed, source.text, { new: true })
      await queryClient.invalidateQueries({ queryKey: crawlKey })
      await navigate(queryRoute(typed))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card size="small" type="inner" title={COPY_TITLE} data-testid="copy-query">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text type="secondary">{COPY_WHY}</Typography.Text>
        <Space wrap align="start">
          <label>
            <Typography.Text strong>{COPY_FROM}</Typography.Text>
            <div>
              <Select
                aria-label={COPY_FROM}
                style={{ minWidth: 200 }}
                value={from}
                disabled={busy}
                onChange={setFrom}
                options={view.queries.map((q) => ({ value: q.name, label: q.name }))}
              />
            </div>
          </label>
          <label>
            <Typography.Text strong>{COPY_NAME}</Typography.Text>
            <div>
              <Input
                aria-label={COPY_NAME}
                style={{ width: 260 }}
                value={name}
                disabled={busy}
                status={problem ? 'error' : undefined}
                onChange={(e) => {
                  setName(e.target.value)
                  setError(null)
                }}
              />
            </div>
          </label>
        </Space>
        {problem && (
          <Typography.Text type="danger" data-testid="copy-problem">
            {problem}
          </Typography.Text>
        )}
        <div>
          <Button type="primary" loading={busy} disabled={typed === '' || problem !== null} onClick={() => void copy()}>
            {COPY}
          </Button>
        </div>
        {error && <Refusal error={here(error)} title="No query was made" />}
      </Space>
    </Card>
  )
}
