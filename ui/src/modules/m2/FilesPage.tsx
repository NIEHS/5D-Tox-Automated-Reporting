import { Alert, Button, Card, Collapse, Descriptions, Empty, Skeleton, Space, Steps, Table, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { Companion, CoverageRow, FileRow, Finding, FilesView } from '../../api/files'
import { getRemovalPreview, getResetPreview, removeFile, resetFiles, runCheck } from '../../api/files'
import { ConfirmAct } from '../../kit/ConfirmAct'
import { Refusal } from '../../kit/Refusal'
import { ItemList } from '../../kit/ItemList'
import { Pending } from '../../kit/Pending'
import { Wait } from '../../kit/Wait'
import { BringIn } from './BringIn'
import { ConfirmAllRead, GuessMark, SayWhatItIs } from './SayWhatItIs'
import { useFiles } from './queries'
import { Bm2AnalysesPanel } from './Bm2Analyses'
import {
  CHECK_AGAIN,
  CHECK_BUTTON,
  CHECK_NOTE,
  CHECK_RUNNING,
  READING_PREFIX,
  REMOVE_CONFIRM,
  REMOVE_LABEL,
  START_OVER,
  START_OVER_CONFIRM,
  startOverTitle,
  checkRanWords,
  COVERAGE_EXPLAIN,
  COVERAGE_TITLE,
  EMPTY_FILES,
  EMPTY_FILES_EXPLAIN,
  GROUPS,
  COMPARISON_MARK,
  GUESS_LABEL,
  LEDE,
  NOT_CHECKED,
  NOT_RECORDED,
  NOT_SETTLED_EXPLAIN,
  NOT_SETTLED_HERE,
  SETTLED_OUTSIDE,
  TITLE,
  checkSummary,
  contentsWords,
  coverageTone,
  markOf,
  sizeWords,
  stepStatus,
  stepTitle,
} from './words'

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

function Files({ view }: { view: FilesView }) {
  if (!view.files.length) {
    return (
      <Card size="small" title="The study’s files" data-testid="files">
        <Empty description={EMPTY_FILES}>
          <Typography.Text type="secondary">{EMPTY_FILES_EXPLAIN}</Typography.Text>
        </Empty>
      </Card>
    )
  }
  return (
    <Card size="small" title={`The study’s files (${view.files.length})`} data-testid="files">
      <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
        <ConfirmAllRead view={view} />
        <StartOver view={view} />
      </Space>
      <Table<FileRow>
        aria-label="The study’s files"
        size="small"
        rowKey="name"
        dataSource={view.files}
        pagination={false}
        scroll={{ x: true }}
        expandable={{ expandedRowRender: (row) => <FileDetail row={row} view={view} /> }}
        columns={[
          {
            title: 'File',
            dataIndex: 'name',
            render: (name: string, row) => (
              <Space orientation="vertical" size={0}>
                <Typography.Text code>{name}</Typography.Text>
                <Typography.Text type="secondary">
                  {row.kind_say} · {sizeWords(row.size)}
                </Typography.Text>
              </Space>
            ),
          },
          {
            title: 'What it is',
            dataIndex: ['classification', 'say'],
            render: (say: string, row) => {
              const mark = markOf(row.classification)
              return (
                <Space orientation="vertical" size={2}>
                  <Typography.Text>{say}</Typography.Text>
                  <Tooltip title={mark.explain}>
                    <Tag color={mark.tone} data-testid={`mark-${row.name}`}>
                      {mark.label}
                    </Tag>
                  </Tooltip>
                  {row.read && (
                    <Space orientation="vertical" size={0} data-testid={`read-${row.name}`}>
                      <Typography.Text type="secondary">{row.read.say}</Typography.Text>
                      {row.read.molecular_weight && (
                        <Typography.Text data-testid={`molecular-weight-${row.name}`}>
                          {row.read.molecular_weight.say}
                        </Typography.Text>
                      )}
                    </Space>
                  )}
                  {row.comparison && (
                    <Space orientation="vertical" size={0} data-testid={`comparison-${row.name}`}>
                      <Space size={4} wrap>
                        <Tag color={COMPARISON_MARK[row.comparison.state].tone}>{COMPARISON_MARK[row.comparison.state].label}</Tag>
                        {row.comparison.blocks_publishing && <Tag color="red">Holds publishing</Tag>}
                      </Space>
                      <Typography.Text type={row.comparison.blocks_publishing ? 'danger' : 'secondary'}>{row.comparison.say}</Typography.Text>
                      {row.comparison.state !== 'agrees' && (
                        <Link to={`/studies/${encodeURIComponent(view.id)}/process`}>
                          {row.comparison.state === 'differs' ? 'See each difference on the Process page' : 'Go to Process'}
                        </Link>
                      )}
                    </Space>
                  )}
                  {row.classification.guess && (
                    <Space size={4} wrap data-testid={`guess-${row.name}`}>
                      <Typography.Text type="secondary">
                        {GUESS_LABEL}: {row.classification.guess.say}
                      </Typography.Text>
                      <GuessMark guess={row.classification.guess} name={row.name} />
                    </Space>
                  )}
                </Space>
              )
            },
          },
          {
            title: 'Contents',
            key: 'contents',
            render: (_: unknown, row) => <Typography.Text>{contentsWords(row)}</Typography.Text>,
          },
          {
            title: 'Units',
            key: 'units',
            render: (_: unknown, row) =>
              row.units.state === 'missing' ? (
                <Pending label="units" cause={row.units.say ?? ''} fix="M2" studyId={view.id} />
              ) : (
                <Typography.Text type="secondary">
                  {row.units.state === 'not_needed' ? '—' : (row.units.say ?? NOT_RECORDED)}
                </Typography.Text>
              ),
          },
          {
            title: 'Findings',
            key: 'issues',
            render: (_: unknown, row) =>
              row.issues.length ? (
                <Tag data-testid={`findings-${row.name}`}>{row.issues.length}</Tag>
              ) : (
                <Typography.Text type="secondary">None</Typography.Text>
              ),
          },
          {
            title: '',
            key: 'acts',
            render: (_: unknown, row) => (
              <Space>
                <SayWhatItIs row={row} view={view} />
                <Remove row={row} view={view} />
              </Space>
            ),
          },
        ]}
      />
    </Card>
  )
}

/**
 * Taking one file out: the way out of a check that blocks. The dialog lists
 * the backend's dry run — what goes with it, what it costs, and that nothing
 * is deleted — never this page's own idea of it.
 */
function Remove({ row, view }: { row: FileRow; view: FilesView }) {
  const act = row.acts.remove
  return (
    <ConfirmAct
      studyId={view.id}
      act="remove_file"
      label={REMOVE_LABEL}
      dialogTitle={`Take ${row.name} out of the study`}
      confirmLabel={REMOVE_CONFIRM}
      disabled={!act.allowed}
      disabledReason={act.say ?? undefined}
      buttonProps={{ size: 'small', danger: true, 'data-testid': `remove-${row.name}` }}
      loadDryRun={async (signal) => {
        const said = await getRemovalPreview(view.id, row.name, signal)
        return {
          act: 'remove_file',
          strength: 'costly',
          // The dialog shows each line's `say`, so each one names its file:
          // what goes must be readable as a list of files, not of roles.
          deletes: [
            { what: said.file, say: `${said.file} — the data file` },
            ...said.companions.map((one) => ({
              what: one.name,
              say: `${one.name} — ${one.say}`,
            })),
          ],
          keeps: [{ what: 'The files themselves', say: said.kept_say }],
          approvals_lost: [],
          cost: said.invalidates_say ? { say: said.invalidates_say } : null,
          reason_required: false,
        }
      }}
      perform={() => removeFile(view.id, row.name, view.files_token)}
    />
  )
}

/**
 * Starting the files over: the one act of this page that destroys data
 * outright. The dialog lists the backend's dry run and the person types the
 * study's id, because unlike removing one file this keeps nothing back.
 */
function StartOver({ view }: { view: FilesView }) {
  const act = view.acts.reset
  if (!view.files.length) return null
  return (
    <ConfirmAct
      studyId={view.id}
      act="reset_files"
      label={START_OVER}
      dialogTitle={startOverTitle(view.id)}
      confirmLabel={START_OVER_CONFIRM}
      disabled={!act.allowed}
      disabledReason={act.say ?? undefined}
      buttonProps={{ danger: true, 'data-testid': 'start-over' }}
      loadDryRun={async (signal) => {
        const said = await getResetPreview(view.id, signal)
        return {
          act: 'reset_files',
          // Nothing is kept back, so the person types the study's id.
          strength: 'irreversible',
          deletes: [
            ...said.data_files.map((name) => ({ what: name, say: `${name} — deleted` })),
            ...(said.sections_say
              ? [{ what: 'sections', say: said.sections_say }]
              : []),
            ...(said.derived.length
              ? [
                  {
                    what: 'derived',
                    say: `${said.derived.length} things made from the files — the dataset, the file check, the caches`,
                  },
                ]
              : []),
          ],
          keeps: [{ what: 'stated', say: said.kept_say }],
          approvals_lost: [],
          cost: { say: said.deleted_say },
          reason_required: false,
          type_to_confirm: said.type_to_confirm,
        }
      }}
      perform={(input) => resetFiles(view.id, input.typedId ?? '', view.files_token)}
    />
  )
}

function FileDetail({ row, view }: { row: FileRow; view: FilesView }) {
  const items = [
    {
      key: 'detected',
      label: 'What the check read',
      children: (
        <Space orientation="vertical" size={0}>
          <Typography.Text>{row.classification.detected.say_full}</Typography.Text>
          <Typography.Text type="secondary">{row.classification.detected.say}</Typography.Text>
        </Space>
      ),
    },
  ]
  if (row.classification.stated) {
    items.push({
      key: 'stated',
      label: 'What a person said',
      children: (
        <Typography.Text>
          {row.classification.say} — stated {row.classification.stated.at}
        </Typography.Text>
      ),
    })
  }
  if (row.companions.length) {
    items.push({
      key: 'companions',
      label: 'What rides on it',
      children: (
        <ItemList
          items={row.companions}
          rowKey={(companion: Companion) => companion.name}
          render={(companion: Companion) => (
            <Typography.Text>
              <Typography.Text code>{companion.name}</Typography.Text> — {companion.say}
            </Typography.Text>
          )}
        />
      ),
    })
  }
  if (row.bm2_analyses) {
    // The study team's own benchmark dose analyses: what the project holds,
    // analysis by analysis, and which of it is this study's.
    items.push({
      key: 'analyses',
      label: 'What it holds',
      children: <Bm2AnalysesPanel name={row.name} held={row.bm2_analyses} view={view} />,
    })
  } else if (row.bm2) {
    items.push({
      key: 'experiments',
      label: 'Its experiments',
      children: <Typography.Text>{row.bm2.experiments.join(', ') || NOT_RECORDED}</Typography.Text>,
    })
    // A project of more than one test article carries another study's data.
    // The reading is shown with where it came from, so a language model's
    // reading never passes for something the file stated.
    items.push({
      key: 'test_article',
      label: 'What it is of',
      children: (
        <Space orientation="vertical" size={2}>
          <Typography.Text>{row.bm2.test_article_say}</Typography.Text>
          <Typography.Text type="secondary" data-testid={`of-${row.name}`}>
            {row.bm2.test_article_is_a_reading ? READING_PREFIX : ''}
            {row.bm2.test_article_from}.
          </Typography.Text>
        </Space>
      ),
    })
  }
  const table = row.tables[0]
  if (table && table.measurements) {
    items.push({
      key: 'measurements',
      label: 'Its measurements',
      children: (
        <Typography.Text>
          {table.measurement_sample.join(', ')}
          {table.measurements > table.measurement_sample.length
            ? `, and ${table.measurements - table.measurement_sample.length} more`
            : ''}
        </Typography.Text>
      ),
    })
  }
  const found = view.issues.filter((one) => row.issues.includes(one.id))
  if (found.length) {
    items.push({
      key: 'found',
      label: 'What the check found',
      children: (
        <ItemList
          items={found}
          rowKey={(one: Finding) => one.id}
          render={(one: Finding) => <Typography.Text>{one.say}</Typography.Text>}
          dense
        />
      ),
    })
  }
  return <Descriptions size="small" column={1} bordered items={items} />
}

// ---------------------------------------------------------------------------
// The file check
// ---------------------------------------------------------------------------

function Check({
  view,
  lastCheck,
  onCheck,
}: {
  view: FilesView
  lastCheck: Record<string, unknown> | null
  onCheck: () => void
}) {
  const summary = checkSummary(view.check?.counts)
  const act = view.acts.check
  return (
    <Card
      size="small"
      title="The file check"
      data-testid="check"
      extra={
        act.allowed ? (
          <Button type="primary" onClick={onCheck} data-testid="check-run">
            {view.check === null ? CHECK_BUTTON : CHECK_AGAIN}
          </Button>
        ) : (
          <Tooltip title={act.say}>
            <Button disabled data-testid="check-run">
              {CHECK_BUTTON}
            </Button>
          </Tooltip>
        )
      }
    >
      {lastCheck && (
        <Alert
          type="success"
          showIcon
          style={{ marginBottom: 12 }}
          message={checkRanWords(lastCheck)}
          data-testid="check-ran"
        />
      )}
      {view.check === null ? (
        <Typography.Paragraph type="secondary" data-testid="check-not-run">
          {NOT_CHECKED} {CHECK_NOTE}
        </Typography.Paragraph>
      ) : (
        <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
          <Typography.Text type="secondary">Checked {view.check.run_at}</Typography.Text>
          {!view.check.current && (
            <Alert
              type="warning"
              showIcon
              message={view.check.why_not_current}
              data-testid="check-stale"
            />
          )}
          <Alert type={summary.tone} showIcon message={summary.say} data-testid="check-summary" />
          {view.check.not_shown && (
            <Typography.Text type="secondary">{view.check.not_shown.say}</Typography.Text>
          )}
          <Findings issues={view.issues} />
        </Space>
      )}
    </Card>
  )
}

function Findings({ issues }: { issues: Finding[] }) {
  const groups = GROUPS.map((group) => ({
    ...group,
    found: issues.filter((one) => one.group === group.key),
  })).filter((group) => group.found.length)
  if (!groups.length) return null

  return (
    <Collapse
      size="small"
      defaultActiveKey={groups.filter((g) => g.key !== 'expected').map((g) => g.key)}
      data-testid="findings"
      items={groups.map((group) => ({
        key: group.key,
        label: `${group.title} (${group.found.length})`,
        children: (
          <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
            <Typography.Text type="secondary">{group.explain}</Typography.Text>
            <ItemList
              items={group.found}
              rowKey={(one: Finding) => one.id}
              rowProps={(one: Finding) => ({ 'data-testid': `finding-${one.id}` })}
              render={(one: Finding) => <Found one={one} />}
            />
          </Space>
        ),
      }))}
    />
  )
}

function Found({ one }: { one: Finding }) {
  return (
    <Space orientation="vertical" size={2}>
      <Typography.Text>{one.say}</Typography.Text>
      {one.what_to_do && <Typography.Text strong>{one.what_to_do}</Typography.Text>}
      {one.settle === 'outside' && (
        <Typography.Text type="secondary">{SETTLED_OUTSIDE}</Typography.Text>
      )}
      {one.feeds === 'M6' && (
        <Typography.Text type="secondary">
          The data review accounts for these animals.
        </Typography.Text>
      )}
      {!one.known && (
        <Typography.Text type="secondary">
          This is a kind of finding the page has no words for; the check’s own message is shown.
        </Typography.Text>
      )}
    </Space>
  )
}

// ---------------------------------------------------------------------------
// What the report would be built from
// ---------------------------------------------------------------------------

function Coverage({ rows }: { rows: CoverageRow[] }) {
  if (!rows.length) return null
  return (
    <Card size="small" title={COVERAGE_TITLE} data-testid="coverage">
      <Typography.Paragraph type="secondary">{COVERAGE_EXPLAIN}</Typography.Paragraph>
      <Table<CoverageRow>
        aria-label={COVERAGE_TITLE}
        size="small"
        rowKey="key"
        dataSource={rows}
        pagination={false}
        scroll={{ x: true }}
        columns={[
          { title: 'Assay', dataIndex: 'assay' },
          { title: 'Kind of data', dataIndex: 'data_type_say' },
          {
            title: 'Workbook',
            dataIndex: 'workbook',
            render: (name: string | null) =>
              name ? <Typography.Text code>{name}</Typography.Text> : <Typography.Text type="secondary">None</Typography.Text>,
          },
          {
            title: 'Tables',
            dataIndex: 'tables',
            render: (names: string[]) =>
              names.length ? (
                <Space orientation="vertical" size={0}>
                  {names.map((name) => (
                    <Typography.Text code key={name}>
                      {name}
                    </Typography.Text>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="secondary">None</Typography.Text>
              ),
          },
          {
            title: 'BMDExpress project',
            dataIndex: 'bm2',
            render: (name: string | null) =>
              name ? <Typography.Text code>{name}</Typography.Text> : <Typography.Text type="secondary">None</Typography.Text>,
          },
          {
            title: 'Status',
            key: 'level',
            render: (_: unknown, row) => (
              <Tooltip title={row.say}>
                <Tag color={coverageTone(row.level)}>{row.level === 'ok' ? 'Would be combined' : 'Nothing would be combined'}</Tag>
              </Tooltip>
            ),
          },
        ]}
      />
    </Card>
  )
}

// ---------------------------------------------------------------------------
// What this step does not settle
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
