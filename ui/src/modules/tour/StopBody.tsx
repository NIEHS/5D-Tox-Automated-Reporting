import { Alert, Button, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { howTopic } from './how'
import { type TourStop } from './stops'
import type { Side } from './digression'
import { HowWindow } from './HowPages'

export function StopBody({
  stop,
  missing,
  report,
  side,
  onSkip,
}: {
  stop: TourStop
  missing: boolean
  report?: string | null
  side?: Side | null
  onSkip?: (to: number) => void
}) {
  // the explanation opened from this stop, in a window over it
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid={`tour-stop-${stop.id}`}>
      {side && (
        <Space wrap size="small" data-testid="tour-digression">
          <Tag color="purple" style={{ margin: 0 }}>
            A digression: {side.name}, {side.n} of {side.of}
          </Tag>
          {side.after !== null && onSkip && (
            <Button type="link" size="small" style={{ padding: 0 }} onClick={() => onSkip(side.after as number)} data-testid="tour-skip-digression">
              Skip the digression
            </Button>
          )}
        </Space>
      )}
      {stop.text.map((p) => (
        <Typography.Paragraph key={p} style={{ margin: 0 }}>
          {p}
        </Typography.Paragraph>
      ))}
      {report && (
        <Typography.Text type="secondary" data-testid="tour-of-report">
          This page is the report’s, {report}: a report over several studies is reviewed, checked and presented as one.
        </Typography.Text>
      )}
      {missing && (
        <Alert
          type="info"
          showIcon
          data-testid="tour-control-absent"
          title="The control this stop describes is not on the page for this study as it stands."
          description={stop.whenMissing}
        />
      )}
      {stop.topics.length > 0 && (
        <div>
          <Typography.Text strong>How the software does this</Typography.Text>
          <ul style={{ margin: '4px 0 0', paddingInlineStart: 18 }}>
            {stop.topics.map((slug) => {
              const topic = howTopic(slug)
              return topic ? (
                <li key={slug}>
                  <Button
                    type="link"
                    size="small"
                    style={{ padding: 0, height: 'auto', whiteSpace: 'normal', textAlign: 'start' }}
                    onClick={() => setOpen(slug)}
                  >
                    {topic.title}
                  </Button>
                </li>
              ) : null
            })}
          </ul>
          <HowWindow slug={open} onGo={setOpen} onClose={() => setOpen(null)} />
        </div>
      )}
    </Space>
  )
}
