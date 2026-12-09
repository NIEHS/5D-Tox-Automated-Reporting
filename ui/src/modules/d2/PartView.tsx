import { Alert, Button, Card, Col, Row, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { sourcesBySlug } from './sourcesBySlug'
import { WrittenByTags } from './marks'
import { useWritingPart } from './queries'
import { NOT_WRITTEN_YET } from './words'
import { HowItWasWritten } from './HowItWasWritten'
import { TextBlocks } from './TextBlocks'

/**
 * One written part: its text beside how it was written. Everything shown is
 * what the backend recorded or says was not recorded; a text is never built
 * here.
 */

export function PartView({
  studyId,
  part,
  checkSays,
  canTake,
  onBack,
}: {
  /** the session that holds the part */
  studyId: string
  part: string
  checkSays: string
  /** whether a Summary run may be taken into the report from this page */
  canTake: boolean
  onBack: () => void
}) {
  const { data, error, isPending, refetch, isFetching } = useWritingPart(studyId, part)
  const [highlighting, setHighlighting] = useState(false)
  const back = (
    <Button type="link" style={{ padding: 0 }} onClick={onBack}>
      ← All written parts
    </Button>
  )
  if (isPending) {
    return (
      <Space orientation="vertical" style={{ width: '100%' }}>
        {back}
        <Skeleton active paragraph={{ rows: 8 }} />
      </Space>
    )
  }
  if (!data) {
    return (
      <Space orientation="vertical" style={{ width: '100%' }}>
        {back}
        <Refusal
          error={error}
          studyId={studyId}
          title="This part could not be read"
          action={
            <Button onClick={() => void refetch()} loading={isFetching}>
              Try again
            </Button>
          }
        />
      </Space>
    )
  }
  const datasetRoute = moduleRoute('M3', data.study)
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="part-view" data-part={data.key}>
      {back}
      <Space wrap align="baseline" size="middle">
        <Typography.Title level={4} style={{ margin: 0 }}>
          {data.title}
        </Typography.Title>
        <Typography.Text code>{data.study}</Typography.Text>
        <WrittenByTags writtenBy={data.written_by} />
      </Space>
      <Row gutter={[24, 24]}>
        <Col xs={24} xl={13}>
          <Card size="small" title="The text" data-testid="part-text">
            <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
              {!data.exists && <Alert type="info" showIcon title={NOT_WRITTEN_YET} description={data.say ?? undefined} />}
              {data.text_say && <Typography.Text type="secondary">{data.text_say}</Typography.Text>}
              <Space wrap align="center">
                <Button
                  data-testid="highlight-sources"
                  type={highlighting ? 'primary' : 'default'}
                  aria-pressed={highlighting}
                  onClick={() => setHighlighting((on) => !on)}
                >
                  {highlighting ? 'Stop highlighting sources' : 'Highlight sources in text'}
                </Button>
                {highlighting && (
                  <Typography.Text type="secondary" data-testid="highlight-say">
                    {data.sources?.cited
                      ? 'Each citation is marked. Rest the pointer on one to see the source it names.'
                      : 'This text cites no source, so nothing is marked.'}
                  </Typography.Text>
                )}
              </Space>
              <TextBlocks
                blocks={data.text}
                studyId={studyId}
                tables={data.key === 'results'}
                highlight={highlighting ? sourcesBySlug(data.sources?.entries) : undefined}
              />
              {data.key === 'results' && datasetRoute && (
                <Link to={datasetRoute}>Follow a table back to the files it was built from (Combined data)</Link>
              )}
              {data.references && data.references.length > 0 && (
                <section aria-label="References">
                  <Typography.Title level={5} style={{ marginTop: 0 }}>
                    References
                  </Typography.Title>
                  {data.references.map((r) => (
                    <Typography.Paragraph key={r} style={{ marginBottom: 4 }}>
                      {r}
                    </Typography.Paragraph>
                  ))}
                </section>
              )}
            </Space>
          </Card>
        </Col>
        <Col xs={24} xl={11}>
          <Card size="small" title="How it was written">
            <HowItWasWritten part={data} checkSays={checkSays} canTake={canTake} />
          </Card>
        </Col>
      </Row>
    </Space>
  )
}
