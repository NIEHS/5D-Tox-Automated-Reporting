import { Alert, Button, Card, Collapse, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { checkCitations } from '../../api/demoWriting'
import { studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { Wait, type WaitOutcome } from '../../kit/Wait'
import { AddSource } from './AddSource'
import { useReferences } from './queries'
import {
  NOT_LISTED_SAY,
  NOT_LISTED_TITLE,
  NO_LIST_YET,
  NO_REFERENCES,
  REFERENCES_STUDY_NOTE,
  WAIT_CITATIONS_NOTE,
  WAIT_CITATIONS_TITLE,
  checkOutcome,
} from './words'
import { plural } from '../../kit/format'
import { Printed } from './PrintedCheck'
import { ReferenceList } from './ReferenceList'
import { CheckResult, KnowledgeBases } from './WritersCheck'

/**
 * How citations work. The check of the report as it is presented (an act
 * with a record: where it stands, what it found, what it does not judge);
 * the reference list that check derived from what the report prints, with
 * the sentences that cite each entry and, for a paper, what the knowledge
 * base holds of it; the recorded sources the report does not list, each with
 * the reason; and what the models cited against the sources supplied to
 * them. All of it is the backend's answer; nothing is matched or numbered
 * here.
 */

export function Citations({ studyId }: { studyId: string }) {
  const { data, error, isPending, refetch, isFetching } = useReferences(studyId)
  const [checking, setChecking] = useState(false)
  const [last, setLast] = useState<WaitOutcome | null>(null)
  if (isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (!data) {
    return (
      <Refusal
        error={error}
        studyId={studyId}
        title="The citations could not be read"
        action={
          <Button onClick={() => void refetch()} loading={isFetching}>
            Try again
          </Button>
        }
      />
    )
  }
  const printed = data.printed
  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%' }} data-testid="citations">
      <Typography.Paragraph style={{ margin: 0 }}>
        Every source a report may cite is recorded: a public source gathered for the Background, a paper of the knowledge base offered to
        a gene-level interpretation, a source of the report definitions' library (the statistical procedures, the software), or a source
        a person added. Text cites a source by its record. The numbers and the reference list are derived from what the report prints:
        a source is numbered at its first citation, and only the sources the printed text cites are listed, each once.
      </Typography.Paragraph>
      {data.report?.id && (
        <Alert
          type="info"
          showIcon
          data-testid="references-pointer"
          title={
            <span>
              {REFERENCES_STUDY_NOTE} <Link to={`${studyRoute(data.report.id)}/writing?tab=citations`}>open the report's list ({data.report.id})</Link>
            </span>
          }
        />
      )}
      {last?.ok && (
        <Alert
          type={Number(last.summary.errors) > 0 ? 'error' : 'success'}
          showIcon
          closable
          onClose={() => setLast(null)}
          data-testid="check-outcome"
          title={checkOutcome(last.summary)}
        />
      )}
      {printed && (
        <Printed
          printed={printed}
          onCheck={() => {
            setLast(null)
            setChecking(true)
          }}
        />
      )}
      {printed && (
        <Card
          size="small"
          title={`The reference list as the report prints it (${data.entries.length})`}
          extra={data.entries.length > 0 ? <Typography.Text type="secondary">Choose an entry to see what cites it</Typography.Text> : null}
          data-tour="reference-list"
        >
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{data.numbering_say}</Typography.Text>
            {printed.state === 'not_checked' ? (
              <Typography.Text data-testid="no-list-yet">{NO_LIST_YET}</Typography.Text>
            ) : data.entries.length === 0 ? (
              <Typography.Text>{NO_REFERENCES}</Typography.Text>
            ) : (
              <ReferenceList entries={data.entries} label="The reference list" testid="reference-list" />
            )}
          </Space>
        </Card>
      )}
      {data.not_listed.length > 0 && (
        <Card size="small" title={`${NOT_LISTED_TITLE} (${data.not_listed.length})`} data-testid="not-listed">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{NOT_LISTED_SAY}</Typography.Text>
            <ReferenceList entries={data.not_listed} label={NOT_LISTED_TITLE} testid="not-listed-list" />
          </Space>
        </Card>
      )}
      {data.recorded && data.recorded.groups.length > 0 && (
        <Card size="small" title={`The sources recorded with the written parts (${data.recorded.count})`} data-testid="recorded-sources">
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Text type="secondary">{data.recorded.say}</Typography.Text>
            <Collapse
              size="small"
              items={data.recorded.groups.map((g) => ({
                key: g.key,
                label: (
                  <span data-testid={`recorded-${g.key}`}>
                    {g.written === false
                      ? `${g.title}: not written yet`
                      : g.entries.length === 0
                      ? `${g.title}: no source is cited in this section`
                      : `${g.title}: ${plural(g.entries.length, 'source', 'sources')}, ${g.cited} cited. Show them`}
                  </span>
                ),
                children: (
                  <Space orientation="vertical" size="small" style={{ width: '100%' }}>
                    <Typography.Text type="secondary">
                      Choose a source to see the statements taken from it and where it is cited.
                    </Typography.Text>
                    <ReferenceList entries={g.entries} label={g.title} testid={`recorded-list-${g.key}`} recorded />
                  </Space>
                ),
              }))}
            />
            <AddSource studyId={studyId} />
          </Space>
        </Card>
      )}
      <CheckResult refs={data} />
      <KnowledgeBases kbs={data.knowledge_bases} />
      {checking && (
        <Wait
          studyId={studyId}
          title={WAIT_CITATIONS_TITLE}
          note={WAIT_CITATIONS_NOTE}
          start={() => checkCitations(studyId)}
          onFinish={(outcome) => setLast(outcome)}
          onClose={() => setChecking(false)}
        />
      )}
    </Space>
  )
}
