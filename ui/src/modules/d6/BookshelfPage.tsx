import { Alert, Button, Card, Skeleton, Space, Spin, Tag, Typography } from 'antd'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type {
  BookshelfBlock,
  BookshelfDownload,
  BookshelfNotice,
  BookshelfPageView,
  BookshelfRelated,
  BookshelfStep,
  BookStatus,
} from '../../api/bookshelfPage'
import { requestBook } from '../../api/demoReview'
import type { ApiError } from '../../api/errors'
import { formatElapsed, useElapsed } from '../../kit/elapsed'
import { ItemList } from '../../kit/ItemList'
import { moduleById, moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useStudyState } from '../../kit/useStudyState'
import { useBookshelfPage } from './queries'
import {
  AGAIN,
  APPROVAL_TITLE,
  BLOCKS_TITLE,
  CHECKED_TITLE,
  DOWNLOADS_TITLE,
  DOWNLOADS_WHY,
  FRAME_TITLE,
  LEDE,
  NOT_BUILT_TITLE,
  NO_BOOK_TITLE,
  OPEN_NEW_TAB,
  PREPARING,
  READ_FAILED,
  RELATED_TITLE,
  STATUS_TAG,
  TITLE,
  VIEW_NOT_SHOWN,
  VIEW_TITLE,
  WHOLE_SHELF,
} from './words'

/**
 * D6 "Bookshelf": a study's own page for its Bookshelf view.
 *
 * The Bookshelf is kept code and is shown as it is, in a frame. Around it is
 * what the view itself does not say: whether it is a draft and why, how many
 * sections are approved, the published book beside it, and the downloads
 * labeled as the view is. All of that is the backend's
 * (GET /api/v2/studies/{id}/bookshelf-page), which renders nothing; the view
 * is asked of the Bookshelf afterwards, so the page is there while the view
 * is being prepared.
 *
 * The page has no act: it changes nothing.
 */

function StatusTag({ status }: { status: BookStatus }) {
  const tag = STATUS_TAG[status]
  return (
    <Tag color={tag.color} data-testid="status-tag">
      {tag.text}
    </Tag>
  )
}

/** A step elsewhere in the app, as a link when the app has the page. */
function StepLink({ step, prefix }: { step: BookshelfStep; prefix?: string }) {
  const m = moduleById(step.fix)
  const to = m ? moduleRoute(m.id, step.study ?? undefined) : undefined
  return (
    <Typography.Text>
      {prefix}
      {to ? <Link to={to}>{step.say}</Link> : step.say}
    </Typography.Text>
  )
}

function Block({ block }: { block: BookshelfBlock }) {
  const m = moduleById(block.fix)
  const to = m ? moduleRoute(m.id, block.study) : undefined
  const about = [block.what, block.where].filter(Boolean).join(', ')
  return (
    <Space orientation="vertical" size={0}>
      <Typography.Text>
        {about && <Typography.Text strong>{about}: </Typography.Text>}
        {block.say}
      </Typography.Text>
      {m && to && <Link to={to}>Go to {m.title}</Link>}
    </Space>
  )
}

function Notice({ notice }: { notice: BookshelfNotice }) {
  const approval = notice.approval
  return (
    <Alert
      type={notice.status === 'draft' ? 'warning' : 'success'}
      showIcon
      data-testid="notice"
      data-status={notice.status}
      title={notice.title}
      description={
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Text>{notice.say}</Typography.Text>

          {notice.blocks.length > 0 && (
            <div data-testid="blocks">
              <Typography.Text strong>{BLOCKS_TITLE}</Typography.Text>
              <ItemList
                dense
                aria-label={BLOCKS_TITLE}
                items={notice.blocks}
                rowKey={(b, i) => `${b.id}-${b.study}-${b.what ?? i}`}
                render={(b) => <Block block={b} />}
              />
            </div>
          )}

          {!notice.complete && (
            <div data-testid="partial-check">
              <Typography.Text strong>{CHECKED_TITLE}</Typography.Text>
              <ul style={{ margin: 0, paddingInlineStart: 20 }}>
                {notice.checks.map((c) => (
                  <li key={c.id}>{c.say}</li>
                ))}
              </ul>
              {notice.not_checked_say && <Typography.Text>{notice.not_checked_say}</Typography.Text>}
            </div>
          )}

          <div data-testid="approval">
            <Typography.Text strong>{APPROVAL_TITLE}: </Typography.Text>
            <Typography.Text>{approval ? approval.say : notice.approval_unread_say}</Typography.Text>
            {approval && approval.parts.length > 0 && (
              <Space wrap size="small" style={{ marginInlineStart: 8 }}>
                {approval.parts.map((p) => (
                  <Tag key={p.owner}>
                    {p.title}: {p.approved} of {p.of}
                  </Tag>
                ))}
              </Space>
            )}
          </div>

          <StepLink step={notice.review} prefix="The sections are read and approved in " />
        </Space>
      }
    />
  )
}

/**
 * The frame's own page offers a comparison page this interface does not
 * have; its link is taken out of what the frame shows.
 */
function leaveOutOtherPages(doc: Document | null | undefined) {
  if (!doc) return
  for (const a of Array.from(doc.querySelectorAll('a[href^="/Compare"]'))) (a.closest('li') ?? a).remove()
}

/**
 * The Bookshelf's page, in a frame. It is asked for first, so that the wait
 * (the first showing of a report takes up to a minute) and a refusal are
 * this page's own; the Bookshelf keeps what it prepared, so the frame then
 * opens at once.
 */
function View({ url, prepareSay }: { url: string; prepareSay: string | null }) {
  const check = useQuery<true, ApiError>({
    // Not under the study's key: only a change to the report changes the view.
    queryKey: ['bookshelf-view', url],
    queryFn: async ({ signal }): Promise<true> => {
      await requestBook(url, signal)
      return true
    },
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
  })
  const [startMs, setStartMs] = useState(() => Date.now())
  const elapsed = useElapsed(check.isFetching && !check.data ? startMs : null)

  if (check.error && !check.data) {
    return (
      <div data-testid="view-refused">
        <Refusal
          error={check.error}
          title={VIEW_NOT_SHOWN}
          action={
            <Button
              onClick={() => {
                setStartMs(Date.now())
                void check.refetch()
              }}
              loading={check.isFetching}
            >
              {AGAIN}
            </Button>
          }
        />
      </div>
    )
  }
  if (!check.data) {
    return (
      <div data-testid="view-wait" role="status" style={{ padding: 32, textAlign: 'center' }}>
        <Space orientation="vertical" align="center" size="small" style={{ maxWidth: 560 }}>
          <Spin size="large" />
          <Typography.Text strong>{PREPARING}</Typography.Text>
          <Typography.Text aria-live="off">{elapsed === null ? 'Waiting' : `Waiting for ${formatElapsed(elapsed)}`}</Typography.Text>
          {prepareSay && <Typography.Text type="secondary">{prepareSay}</Typography.Text>}
        </Space>
      </div>
    )
  }
  return (
    <iframe
      title={FRAME_TITLE}
      src={url}
      data-testid="view-frame"
      onLoad={(e) => {
        try {
          leaveOutOtherPages(e.currentTarget.contentDocument)
        } catch {
          // a page of another origin cannot be reached, and holds no such link
        }
      }}
      style={{ display: 'block', width: '100%', height: 'calc(100vh - 140px)', minHeight: 640, border: '1px solid rgba(5, 5, 5, 0.12)', borderRadius: 6, background: '#fff' }}
    />
  )
}

function Downloads({ downloads }: { downloads: BookshelfDownload[] }) {
  return (
    <Card size="small" title={DOWNLOADS_TITLE} data-testid="downloads">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <ItemList
          dense
          aria-label={DOWNLOADS_TITLE}
          items={downloads}
          rowKey={(d) => d.format}
          rowProps={(d) => ({ 'data-testid': `download-${d.format}` })}
          render={(d) => (
            <Space orientation="vertical" size={0}>
              <Space size="small">
                <a href={d.url} target="_blank" rel="noreferrer">
                  {d.title} ({d.label})
                </a>
                <StatusTag status={d.status} />
              </Space>
              <Typography.Text type="secondary">{d.say}</Typography.Text>
            </Space>
          )}
        />
        <Typography.Text type="secondary">{DOWNLOADS_WHY}</Typography.Text>
      </Space>
    </Card>
  )
}

function Related({ related }: { related: BookshelfRelated[] }) {
  return (
    <Card size="small" title={RELATED_TITLE} data-testid="related">
      <ItemList
        dense
        aria-label={RELATED_TITLE}
        items={related}
        rowKey={(r) => r.role}
        rowProps={(r) => ({ 'data-testid': `related-${r.role}` })}
        render={(r) => {
          const page = r.id && r.page_say ? moduleRoute('D6', r.id) : undefined
          return (
            <Space orientation="vertical" size={0}>
              <Typography.Text>{r.say}</Typography.Text>
              <Space size="middle" wrap>
                {r.url && (
                  <a href={r.url} target="_blank" rel="noreferrer">
                    {r.open_say}
                  </a>
                )}
                {page && <Link to={page}>{r.page_say}</Link>}
              </Space>
            </Space>
          )
        }}
      />
    </Card>
  )
}

function NotBuilt({ items }: { items: string[] }) {
  if (items.length === 0) return null
  return (
    <Alert
      type="info"
      data-testid="bookshelf-not-built"
      title={NOT_BUILT_TITLE}
      description={
        <ul style={{ margin: 0, paddingInlineStart: 20 }}>
          {items.map((say) => (
            <li key={say}>{say}</li>
          ))}
        </ul>
      }
    />
  )
}

/** A session with no view of its own: why, and where to go. */
function NoBook({ view }: { view: BookshelfPageView }) {
  const report = view.report
  const reportPage = report ? moduleRoute('D6', report.id) : undefined
  return (
    <Alert
      type="info"
      showIcon
      data-testid="no-book"
      data-role={view.role}
      title={view.role === 'part' ? view.say : NO_BOOK_TITLE}
      description={
        <Space orientation="vertical" size={2}>
          {view.role !== 'part' && <Typography.Text>{view.say}</Typography.Text>}
          {report && (
            <>
              <Typography.Text>{report.say}</Typography.Text>
              <Space size="middle" wrap>
                {reportPage && <Link to={reportPage}>{report.page_say}</Link>}
                {report.url && (
                  <a href={report.url} target="_blank" rel="noreferrer">
                    {report.open_say}
                  </a>
                )}
              </Space>
            </>
          )}
          {view.next.map((step) => (
            <StepLink key={`${step.fix}-${step.study}-${step.say}`} step={step} prefix="Next: " />
          ))}
        </Space>
      }
    />
  )
}

export function BookshelfPage() {
  const { id = '' } = useParams()
  const { data: state } = useStudyState(id)
  const read = useBookshelfPage(state?.exists ? id : undefined)

  if (!state?.exists) return null
  if (read.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (read.error) return <Refusal error={read.error} studyId={id} title={READ_FAILED} />
  const view = read.data
  const url = view.book.shown ? view.book.url : null

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
      </div>

      {!url ? (
        <NoBook view={view} />
      ) : (
        <>
          {view.notice ? (
            <Notice notice={view.notice} />
          ) : (
            <Alert type="info" showIcon data-testid="published-say" title={view.say} />
          )}

          {view.related.length > 0 && <Related related={view.related} />}

          <Card
            size="small"
            data-testid="view"
            title={
              <Space size="small">
                {VIEW_TITLE}
                {view.status && <StatusTag status={view.status} />}
              </Space>
            }
            extra={
              <Space size="middle">
                <a href={url} target="_blank" rel="noreferrer">
                  {OPEN_NEW_TAB}
                </a>
                <a href={view.shelf_url} target="_blank" rel="noreferrer">
                  {WHOLE_SHELF}
                </a>
              </Space>
            }
          >
            <Space orientation="vertical" size="small" style={{ width: '100%' }}>
              {view.notice && <Typography.Text type="secondary">{view.say}</Typography.Text>}
              {/* keyed by the address: another report's view starts its own wait */}
              <View key={url} url={url} prepareSay={view.book.prepare_say} />
            </Space>
          </Card>

          {view.downloads.length > 0 && <Downloads downloads={view.downloads} />}
        </>
      )}

      {!url && view.related.length > 0 && <Related related={view.related} />}
      <NotBuilt items={view.not_built} />
    </Space>
  )
}
