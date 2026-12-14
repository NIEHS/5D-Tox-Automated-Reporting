import { Alert, Button, Card, Modal, Space, Typography } from 'antd'
import { Link, useParams } from 'react-router'
import { HOW_TOPICS, howTopic, type HowTopic } from './how'
import { TOUR_STOPS } from './stops'
import { NewTab } from '../../kit/NewTab'

/**
 * "How it works": the explanations of how the software accomplishes each step,
 * in plain words. The index lists them in workflow order; a topic's page (or
 * its window over a tour stop) shows it whole, with the tour stops it explains and the group of the API page that
 * lists the step's actions.
 */

export function HowIndex() {
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 900 }} data-testid="how-index">
      <Typography.Title level={3} style={{ margin: 0 }}>
        How it works
      </Typography.Title>
      <Typography.Paragraph style={{ margin: 0 }}>
        How the software accomplishes each step of a report: what it reads, what it checks, what it writes, and what it refuses and why. In
        workflow order. The tour links to these pages from each of its stops.
      </Typography.Paragraph>
      {HOW_TOPICS.map((topic, i) => (
        <Card key={topic.slug} size="small" title={<Link to={`/how/${topic.slug}`}>{`${i + 1}. ${topic.title}`}</Link>}>
          <Typography.Text>{topic.summary}</Typography.Text>
        </Card>
      ))}
    </Space>
  )
}

/** One explanation whole. `go` is how a related explanation is reached: a link on a page, a press in a window. */
export function HowTopicBody({ topic, go }: { topic: HowTopic; go?: (slug: string) => void }) {
  const stops = TOUR_STOPS.filter((s) => s.topics.includes(topic.slug))
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
      <Typography.Paragraph style={{ margin: 0, fontSize: 16 }}>{topic.summary}</Typography.Paragraph>
      {topic.sections.map((section) => (
        <section key={section.heading}>
          <Typography.Title level={5} style={{ marginTop: 0 }}>
            {section.heading}
          </Typography.Title>
          {(section.paragraphs ?? []).map((p) => (
            <Typography.Paragraph key={p}>{p}</Typography.Paragraph>
          ))}
          {section.points && (
            <ul style={{ marginTop: 0, paddingInlineStart: 20 }}>
              {section.points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
        </section>
      ))}
      {stops.length > 0 && (
        <Card size="small" title="Where the tour shows this">
          {stops.map((s) => s.title).join(' · ')}
        </Card>
      )}
      {topic.apiGroup && (
        <Typography.Text type="secondary" data-testid="how-api">
          Every action of this step, with what it reads and writes and where its code is, is listed on{' '}
          <NewTab href="/docs">the API page</NewTab>, in the group “{topic.apiGroup}”.
        </Typography.Text>
      )}
      {(topic.seeAlso ?? []).length > 0 && (
        <div>
          <Typography.Text strong>Related</Typography.Text>
          <ul style={{ margin: '4px 0 0', paddingInlineStart: 20 }}>
            {(topic.seeAlso ?? []).map((other) => {
              const found = howTopic(other)
              return found ? (
                <li key={other}>
                  {go ? (
                    <Button type="link" size="small" style={{ padding: 0, height: 'auto', whiteSpace: 'normal', textAlign: 'start' }} onClick={() => go(other)}>
                      {found.title}
                    </Button>
                  ) : (
                    <Link to={`/how/${other}`}>{found.title}</Link>
                  )}
                </li>
              ) : null
            })}
          </ul>
        </div>
      )}
    </Space>
  )
}

/**
 * An explanation in a window over the page a person is on (a tour stop), so
 * that the page and the tour stay where they are. A related explanation
 * replaces it in the same window.
 */
export function HowWindow({ slug, onGo, onClose }: { slug: string | null; onGo: (slug: string) => void; onClose: () => void }) {
  const topic = howTopic(slug ?? undefined)
  return (
    <Modal
      open={Boolean(topic)}
      title={topic?.title}
      onCancel={onClose}
      footer={<Button onClick={onClose}>Back to the tour</Button>}
      width={820}
      // above the tour's own layer
      zIndex={2100}
      styles={{ body: { maxHeight: 'calc(100vh - 260px)', overflowY: 'auto' } }}
      destroyOnHidden
    >
      {topic && (
        <div data-testid="how-window">
          <HowTopicBody topic={topic} go={onGo} />
        </div>
      )}
    </Modal>
  )
}

export function HowPage() {
  const { topic: slug } = useParams()
  const topic = howTopic(slug)
  if (!topic) {
    return <Alert type="info" showIcon title="There is no such explanation." action={<Link to="/how">All the explanations</Link>} />
  }
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 820 }} data-testid="how-page">
      <Link to="/how">How it works</Link>
      <Typography.Title level={3} style={{ margin: 0 }}>
        {topic.title}
      </Typography.Title>
      <HowTopicBody topic={topic} />
    </Space>
  )
}
