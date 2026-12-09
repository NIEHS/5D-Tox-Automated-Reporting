import { Modal, Tag, Typography } from 'antd'
import { useState } from 'react'
import type { RecordKind, WrittenBy } from '../../api/demoWriting'
import { recordWords, writtenByTags } from './words'
import { NewTab } from '../../kit/NewTab'

/** Who wrote a part: one tag, or both for a part written by both. */
export function WrittenByTags({ writtenBy }: { writtenBy: WrittenBy | (string & {}) }) {
  return (
    <span data-testid="written-by" style={{ display: 'inline-flex', flexWrap: 'wrap', gap: 4 }}>
      {writtenByTags(writtenBy).map((t) => (
        <Tag key={t.label} color={t.color} style={{ marginInlineEnd: 0 }}>
          {t.label}
        </Tag>
      ))}
    </span>
  )
}

/** How a text relates to the record: as sent, recorded, rebuilt, or not recorded. */
export function RecordTag({ record }: { record: RecordKind | (string & {}) }) {
  const w = recordWords(record)
  return (
    <Tag color={w.color} data-testid="record" data-record={record} style={{ marginInlineEnd: 0 }}>
      {w.label}
    </Tag>
  )
}

/**
 * A long recorded text: monospace, wrapped, in a box that scrolls. Clicking the
 * text (or Enter on it) opens it in a window made for reading: wide, in a
 * larger reading face, the whole of it on one scroll. Selecting text in the
 * box does not open the window.
 */
export function RecordedText({ text, label }: { text: string; label: string }) {
  const [reading, setReading] = useState(false)
  const open = () => {
    if (window.getSelection()?.toString()) return
    setReading(true)
  }
  return (
    <>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        Click the text to read it in a larger window.
      </Typography.Text>
      <pre
        aria-label={label}
        tabIndex={0}
        role="button"
        title="Click to read in a larger window"
        data-testid="recorded-text"
        onClick={open}
        onKeyDown={(e) => {
          if (e.key === 'Enter') setReading(true)
        }}
        style={{
          fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
          fontSize: 12,
          lineHeight: 1.5,
          whiteSpace: 'pre-wrap',
          overflowWrap: 'anywhere',
          maxHeight: 420,
          overflow: 'auto',
          margin: '4px 0 0',
          padding: 12,
          background: 'rgba(0, 0, 0, 0.03)',
          border: '1px solid rgba(5, 5, 5, 0.08)',
          borderRadius: 6,
          cursor: 'zoom-in',
        }}
      >
        {text}
      </pre>
      <Modal
        open={reading}
        title={label}
        width="min(960px, 92vw)"
        footer={null}
        onCancel={() => setReading(false)}
        destroyOnHidden
        styles={{ body: { maxHeight: '76vh', overflow: 'auto' } }}
      >
        <div
          data-testid="recorded-text-reading"
          style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', fontSize: 15, lineHeight: 1.7, maxWidth: '80ch' }}
        >
          {text}
        </div>
      </Modal>
    </>
  )
}

/** A link that leaves the application: a new tab. */
export function Outside({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <NewTab href={href}>
      {children}
    </NewTab>
  )
}
