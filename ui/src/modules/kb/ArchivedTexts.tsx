import { Button, Card, Modal, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { getArchivedText, type ArchivedText, type QueryView } from '../../api/crawl'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { DiffView } from './common'
import { here, when } from './helpers'
import { ARCHIVED_DIFF, ARCHIVED_TITLE, NO_ARCHIVED, SHOW, TAKE_ARCHIVED } from './words'

/** The texts a save replaced: each can be read, compared with the saved text, and put back in the editor. */
export function Archived({ view, onTake }: { view: QueryView; onTake: (text: string) => void }) {
  const [open, setOpen] = useState<{ entry: string; old: ArchivedText | null } | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  async function show(entry: string) {
    setError(null)
    setOpen({ entry, old: null })
    try {
      const old = await getArchivedText(view.name, entry)
      setOpen((o) => (o?.entry === entry ? { entry, old } : o))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setOpen(null)
      setError(err)
    }
  }

  const old = open?.old
  return (
    <Card title={ARCHIVED_TITLE} data-testid="archived">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {view.archived.length === 0 && <Typography.Text type="secondary">{NO_ARCHIVED}</Typography.Text>}
        {view.archived.map((a) => (
          <Space key={a.entry} wrap>
            <Typography.Text>The text saved until {when(a.replaced_at)}</Typography.Text>
            <Button size="small" onClick={() => void show(a.entry)}>
              {SHOW}
            </Button>
          </Space>
        ))}
        {error && <Refusal error={here(error)} title="The earlier text could not be read" />}
      </Space>
      <Modal
        open={open !== null}
        width={760}
        title={ARCHIVED_TITLE}
        okText={TAKE_ARCHIVED}
        okButtonProps={{ disabled: !old }}
        cancelText="Close"
        onCancel={() => setOpen(null)}
        onOk={() => {
          if (old) onTake(old.text)
          setOpen(null)
        }}
      >
        {!old && <Skeleton active paragraph={{ rows: 6 }} />}
        {old && (
          <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="archived-text">
            <Typography.Text strong>{ARCHIVED_DIFF}</Typography.Text>
            <DiffView diff={old.diff} label={ARCHIVED_DIFF} />
            <Typography.Text strong>The earlier text</Typography.Text>
            <pre style={{ margin: 0, fontSize: 12, maxHeight: 280, overflow: 'auto', border: '1px solid #f0f0f0', padding: 8 }}>{old.text}</pre>
          </Space>
        )}
      </Modal>
    </Card>
  )
}
