import { useQuery } from '@tanstack/react-query'
import { Button, Modal, Space, Spin, Typography } from 'antd'
import { useState } from 'react'
import { getTableAsPrinted, type ReferenceEntry, type TableAsPrinted, type TextBlock } from '../../api/demoWriting'
import type { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { Highlighted } from './Highlighted'
import { WrittenByTags } from './marks'

/** A results table as the report prints it, in a window: the Bookshelf's own form, read from the backend when opened. */
function TableAsPrintedWindow({ studyId, block, onClose }: { studyId: string; block: Pick<TextBlock, 'key' | 'heading'>; onClose: () => void }) {
  const key = block.key ?? ''
  const table = useQuery<TableAsPrinted, ApiError>({
    queryKey: ['table-as-printed', studyId, key],
    queryFn: ({ signal }) => getTableAsPrinted(studyId, key, signal),
    retry: false,
  })
  return (
    <Modal open title={block.heading ?? 'The table as printed'} width="min(1280px, 96vw)" footer={null} onCancel={onClose} destroyOnHidden>
      {table.isPending ? (
        <Spin description="Rendering the table as the report prints it. The first table of a study takes a few seconds.">
          <div style={{ minHeight: 160 }} />
        </Spin>
      ) : table.error ? (
        <Refusal error={table.error} studyId={studyId} title="The table could not be shown" />
      ) : (
        <iframe
          title={`${block.heading ?? 'Table'}, as the report prints it`}
          data-testid="table-as-printed"
          srcDoc={table.data.html}
          sandbox=""
          style={{ width: '100%', height: '74vh', border: '1px solid rgba(5, 5, 5, 0.08)', borderRadius: 6, background: '#fff' }}
        />
      )}
    </Modal>
  )
}

export function TextBlocks({
  blocks,
  studyId,
  tables,
  highlight,
}: {
  blocks: TextBlock[]
  studyId?: string
  tables?: boolean
  /** the part's sources by name, when the citations are to be marked in the text */
  highlight?: Map<string, ReferenceEntry>
}) {
  const [shown, setShown] = useState<Pick<TextBlock, 'key' | 'heading'> | null>(null)
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
      {blocks.map((b, i) => (
        <section key={b.key ?? `${b.heading ?? ''}-${i}`} data-testid="text-block" data-block={b.key ?? ''}>
          {(b.heading || b.written_by) && (
            <Space wrap align="baseline" style={{ marginBottom: 4 }}>
              {b.heading && (
                <Typography.Title level={5} style={{ margin: 0 }}>
                  {b.heading}
                </Typography.Title>
              )}
              {b.written_by && <WrittenByTags writtenBy={b.written_by} />}
            </Space>
          )}
          {b.caption && (
            <Typography.Paragraph type="secondary" style={{ marginBottom: 4 }}>
              Table: {b.caption}
            </Typography.Paragraph>
          )}
          {tables && studyId && b.key && b.caption && (
            <Button size="small" style={{ marginBottom: 8 }} onClick={() => setShown(b)} data-testid={`view-table-${b.key}`}>
              View the table as the report prints it
            </Button>
          )}
          {b.paragraphs.length === 0 ? (
            // a table of the results has its sentences where the report prints them, or none: never "no text"
            tables ? null : <Typography.Text type="secondary">No text under this heading.</Typography.Text>
          ) : (
            b.paragraphs.map((p, j) => (
              <Typography.Paragraph key={j} style={{ marginBottom: 8 }}>
                {highlight ? <Highlighted text={p} sources={highlight} /> : p}
              </Typography.Paragraph>
            ))
          )}
          {(b.tables ?? []).map((t) => (
            <div key={t.key} data-testid={`table-of-${t.key}`} style={{ margin: '8px 0 0', paddingInlineStart: 12, borderInlineStart: '3px solid rgba(5, 5, 5, 0.08)' }}>
              <Typography.Text strong>{t.heading}</Typography.Text>
              {t.caption && (
                <Typography.Paragraph type="secondary" style={{ margin: '2px 0 4px' }}>
                  Table: {t.caption}
                </Typography.Paragraph>
              )}
              {studyId && t.caption && (
                <Button size="small" onClick={() => setShown(t)} data-testid={`view-table-${t.key}`}>
                  View the table as the report prints it
                </Button>
              )}
            </div>
          ))}
          {(b.also ?? []).map((a) => (
            <div key={a.key} data-testid={`also-${a.key}`} style={{ margin: '8px 0 0', paddingInlineStart: 12, borderInlineStart: '3px solid rgba(5, 5, 5, 0.08)' }}>
              <Typography.Text strong>{a.heading}</Typography.Text>
              <Typography.Paragraph type="secondary" style={{ margin: '2px 0 0' }}>
                {a.say}
              </Typography.Paragraph>
            </div>
          ))}
        </section>
      ))}
      {shown && studyId && <TableAsPrintedWindow studyId={studyId} block={shown} onClose={() => setShown(null)} />}
    </Space>
  )
}
