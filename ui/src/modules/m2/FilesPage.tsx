import { Alert, Card, Skeleton, Space, Steps, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import type { FilesView } from '../../api/files'
import { runCheck } from '../../api/files'
import { Refusal } from '../../kit/Refusal'
import { Wait } from '../../kit/Wait'
import { BringIn } from './BringIn'
import { useFiles } from './queries'
import { CHECK_NOTE, CHECK_RUNNING, LEDE, NOT_SETTLED_EXPLAIN, NOT_SETTLED_HERE, TITLE, stepStatus, stepTitle } from './words'
import { Coverage } from './Coverage'
import { Check } from './FileCheck'
import { Files } from './FilesTable'

/**
 * M2 "Study files": bring in the data files, check them, and say what each one
 * is (docs/ui-redesign/modules/m2/spec.md).
 *
 * Everything shown is the backend's (GET /api/v2/studies/{id}/files). Nothing
 * is worked out here: not the phase, not whether an act is allowed, not what a
 * file is, not which group a finding belongs in.
 *
 * Every act of the step is built: bring the files in, check them, say what
 * each one is (and take that back), take one file out, and start the files
 * over. What is left is what the application will not decide for a person —
 * which of two disagreeing files is the study's — and the page says that
 * rather than pretending to settle it.
 *
 * Where a reading rests on a language model, the row says so in those words:
 * a reading is never shown as though the file had stated it.
 */
export function FilesPage() {
  const { id = '' } = useParams()
  const files = useFiles(id)
  const [checking, setChecking] = useState(false)
  const [lastCheck, setLastCheck] = useState<Record<string, unknown> | null>(null)

  if (files.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (files.error) {
    return (
      <Refusal
        error={files.error}
        studyId={id}
        title="The study’s files could not be read"
      />
    )
  }

  const view = files.data
  if (!view.takes_files.allowed) {
    return (
      <>
        <Typography.Title level={3}>{TITLE}</Typography.Title>
        <Alert
          type="info"
          showIcon
          message={view.takes_files.say}
          data-testid="takes-no-files"
        />
      </>
    )
  }

  return (
    <>
      {/* Beside the page, never among its parts: a part that appears while the
          act runs would move the wait, and a moved wait starts the act again. */}
      {checking && (
        <Wait
          studyId={id}
          title={CHECK_RUNNING}
          note={CHECK_NOTE}
          start={() => runCheck(id)}
          onFinish={(outcome) => {
            if (outcome.ok) setLastCheck(outcome.summary)
          }}
          onClose={() => setChecking(false)}
        />
      )}
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <div>
          <Typography.Title level={3}>{TITLE}</Typography.Title>
          <Typography.Paragraph type="secondary">{LEDE}</Typography.Paragraph>
        </div>

        <Progress view={view} />
        {view.integration && (
          <Alert
            type={view.integration.state === 'current' ? 'info' : 'warning'}
            showIcon
            message={view.integration.say}
            data-testid="integration"
          />
        )}

        <BringIn id={id} act={view.acts.add} filesToken={view.files_token} />
        <Files view={view} />
        <Check
          view={view}
          lastCheck={lastCheck}
          onCheck={() => {
            setLastCheck(null)
            setChecking(true)
          }}
        />
        <Coverage rows={view.coverage} />
        <NotSettledHere view={view} />
      </Space>
    </>
  )
}

// ---------------------------------------------------------------------------
// Where the study stands
// ---------------------------------------------------------------------------

function Progress({ view }: { view: FilesView }) {
  return (
    <Card size="small" data-testid="progress">
      <Steps
        size="small"
        items={view.progress.map((step) => ({
          title: stepTitle(step),
          description: step.say,
          status: stepStatus(step),
        }))}
      />
      <Typography.Paragraph style={{ marginTop: 12, marginBottom: 0 }}>
        <Typography.Text strong>Next: </Typography.Text>
        <Typography.Text data-testid="next">{view.next.say}</Typography.Text>
      </Typography.Paragraph>
    </Card>
  )
}

// ---------------------------------------------------------------------------
// The study's files
// ---------------------------------------------------------------------------

/**
 * Every act of this step is built. What is left is not a missing control but
 * a judgment the application will not make for a person, and saying so is
 * part of the step rather than an apology for it.
 */
function NotSettledHere({ view }: { view: FilesView }) {
  return (
    <Alert
      type="info"
      showIcon
      data-testid="acts-not-built"
      message={NOT_SETTLED_HERE}
      description={
        <Space orientation="vertical" size={2}>
          <Typography.Text>{NOT_SETTLED_EXPLAIN}</Typography.Text>
          <Typography.Text type="secondary">
            The next step for this study is: {view.next.say}.
          </Typography.Text>
        </Space>
      }
    />
  )
}
