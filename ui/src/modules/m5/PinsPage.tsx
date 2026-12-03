import { DownloadOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Descriptions, Popconfirm, Skeleton, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ApiError } from '../../api/errors'
import { chooseMethod, pinDefinition, pinsPaths, stateSections, type MethodChoice, type PinsView } from '../../api/pins'
import { SectionsChoice } from '../../kit/SectionsChoice'
import { sectionsChosen } from '../../kit/sectionsChosen'
import { ItemList } from '../../kit/ItemList'
import { moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { usePins } from './queries'
import {
  CHOOSE,
  CHOSEN,
  CHOSEN_BUTTON,
  CONFIRM_CANCEL,
  CONFIRM_FOLLOW,
  CONFIRM_OK,
  CONFIRM_PLAIN,
  DEFINITION_CURRENT,
  DEFINITION_FROM,
  DEFINITION_NAME,
  DEFINITION_SET,
  DEFINITION_LEDE,
  DEFINITION_PAGE_TITLE,
  DEFINITION_TITLE,
  DEFINITION_WHY,
  SECTIONS_CREATE,
  SECTIONS_DOWNLOAD,
  SECTIONS_OPEN_REPORT,
  SECTIONS_SAVE,
  SECTIONS_TITLE,
  SECTIONS_UNDO,
  DRIFT_TITLE,
  FOLLOW,
  FOLLOWING,
  FOLLOW_TITLE,
  LEDE,
  METHOD_TITLE,
  METHOD_WHY,
  MISMATCH_TITLE,
  MISMATCH_WHY,
  NEWEST,
  PROPOSED,
  REFERENCE,
  TITLE,
  confirmTitle,
  proposal,
} from './words'

/**
 * M5 "Method and report definition": the two choices a study is computed and
 * written under.
 *
 * The application proposes an analysis method and never applies it; this page
 * is where a person makes the choice Process waits for. Everything shown —
 * the proposal and its reason, each method and how it compares with the
 * analysis settings the study's own files record, what a change means for a study
 * already processed — is the backend's (GET /api/v2/studies/{id}/pins).
 */
/** M5 "Analysis method": the method's choice alone. */
export function MethodPage() {
  return <PinsPage part="method" />
}

/** M7 "Report definition": the definition alone (which one, and whether the report follows it). */
export function DefinitionPage() {
  return <PinsPage part="definition" />
}

export function PinsPage({ part }: { part: 'method' | 'definition' }) {
  const { id = '' } = useParams()
  const pins = usePins(id)
  const invalidate = useInvalidateStudy()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  if (pins.isPending) return <Skeleton active paragraph={{ rows: 8 }} />
  if (pins.error) {
    return (
      <Refusal
        error={pins.error}
        studyId={id}
        title={part === 'method' ? 'The analysis method could not be read' : 'The report definition could not be read'}
      />
    )
  }
  const view = pins.data

  /** One act at a time; the study is read again whether it was done or refused. */
  async function act(key: string, perform: () => Promise<unknown>) {
    setBusy(key)
    setError(null)
    try {
      await perform()
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(null)
      void invalidate(id)
    }
  }

  return (
    <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
      <div>
        <Typography.Title level={3}>{part === 'method' ? TITLE : DEFINITION_PAGE_TITLE}</Typography.Title>
        <Typography.Paragraph type="secondary">{part === 'method' ? LEDE : DEFINITION_LEDE}</Typography.Paragraph>
      </div>

      {part === 'method' && !view.method && (
        <Alert type="info" showIcon message={view.method_applies.say ?? view.say} data-testid="method-does-not-apply" />
      )}
      {part === 'method' && view.method && (
      <Alert
        type={view.complete ? 'success' : view.method ? 'warning' : 'info'}
        showIcon
        message={view.say}
        description={
          view.method ? (
            <Typography.Text>
              <Typography.Text strong>Next: </Typography.Text>
              <Typography.Text data-testid="pins-next">{view.next.say}</Typography.Text>
            </Typography.Text>
          ) : undefined
        }
        data-testid="pins-summary"
      />
      )}

      {error && <Refusal error={error} studyId={id} title="Nothing was changed" />}

      {part === 'method' && view.method && (
        <Method
          view={view}
          busy={busy}
          onChoose={(name) => void act(`method-${name}`, () => chooseMethod(id, name))}
        />
      )}
      {part === 'definition' && (
        <Definition
          view={view}
          busy={busy}
          onSet={(mode) => void act(`definition-${mode}`, () => pinDefinition(id, mode))}
        />
      )}
      {part === 'definition' && view.definition.sections && (
        <Sections
          key={sectionsChosen(view.definition.sections).join(' ')}
          view={view}
          busy={busy === 'sections'}
          onSave={(sections) => void act('sections', () => stateSections(id, sections))}
        />
      )}
    </Space>
  )
}

function Method({
  view,
  busy,
  onChoose,
}: {
  view: PinsView
  busy: string | null
  onChoose: (name: string) => void
}) {
  const method = view.method
  if (!method) return null
  const allowed = view.acts.choose_method.allowed
  // What the person agrees to: for a processed study, that Process runs again.
  const consequence = view.consequence ?? CONFIRM_PLAIN

  return (
    <Card size="small" title={METHOD_TITLE} data-testid="method">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text type="secondary">{METHOD_WHY}</Typography.Text>
        <Typography.Text strong data-testid="method-say">
          {method.say}
        </Typography.Text>

        {method.error && (
          <Alert type="error" showIcon message={method.error.say ?? method.error.message} data-testid="method-error" />
        )}
        {method.suggestion && (
          <Alert
            type="info"
            showIcon
            message={proposal(method.suggestion.name, method.suggestion.why)}
            data-testid="method-proposal"
          />
        )}
        {view.consequence && (
          <Alert type="warning" showIcon message={view.consequence} data-testid="method-consequence" />
        )}
        {method.mismatches.length > 0 && (
          <Alert
            type="warning"
            showIcon
            message={MISMATCH_TITLE}
            description={
              <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
                <Typography.Text type="secondary">{MISMATCH_WHY}</Typography.Text>
                <ItemList
                  dense
                  items={method.mismatches}
                  rowKey={(one) => one}
                  render={(one) => <Typography.Text>{one}</Typography.Text>}
                />
              </Space>
            }
            data-testid="method-mismatches"
          />
        )}

        {method.choices.map((choice) => (
          <Choice
            key={choice.name}
            choice={choice}
            allowed={allowed}
            busy={busy === `method-${choice.name}`}
            consequence={consequence}
            onChoose={() => onChoose(choice.name)}
          />
        ))}

        <Card size="small" type="inner" title={FOLLOW_TITLE} data-testid="method-follow">
          <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
            <Typography.Text>{method.follow.say}</Typography.Text>
            <Popconfirm
              title={CONFIRM_FOLLOW}
              description={consequence}
              okText={CONFIRM_OK}
              cancelText={CONFIRM_CANCEL}
              disabled={!allowed || method.follow.current}
              onConfirm={() => onChoose(method.follow.name)}
            >
              <Button
                disabled={!allowed || method.follow.current}
                loading={busy === `method-${method.follow.name}`}
                data-testid="follow-newest"
              >
                {method.follow.current ? FOLLOWING : FOLLOW}
              </Button>
            </Popconfirm>
          </Space>
        </Card>
      </Space>
    </Card>
  )
}

function Choice({
  choice,
  allowed,
  busy,
  consequence,
  onChoose,
}: {
  choice: MethodChoice
  allowed: boolean
  busy: boolean
  consequence: string
  onChoose: () => void
}) {
  return (
    <Card
      size="small"
      type="inner"
      title={
        <Space wrap>
          <Typography.Text code>{choice.name}</Typography.Text>
          {choice.current && <Tag color="success">{CHOSEN}</Tag>}
          {choice.suggested && <Tag color="processing">{PROPOSED}</Tag>}
          {choice.newest && <Tag>{NEWEST}</Tag>}
        </Space>
      }
      data-testid={`method-${choice.name}`}
    >
      <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
        <Typography.Text>{choice.describes}</Typography.Text>
        {choice.reference && <Typography.Text type="secondary">{REFERENCE(choice.reference)}</Typography.Text>}
        {choice.differences_say && (
          <Typography.Text type={choice.differences ? 'warning' : 'success'}>{choice.differences_say}</Typography.Text>
        )}
        <Popconfirm
          title={confirmTitle(choice.name)}
          description={consequence}
          okText={CONFIRM_OK}
          cancelText={CONFIRM_CANCEL}
          disabled={!allowed || choice.current}
          onConfirm={onChoose}
        >
          <Button
            type={choice.suggested ? 'primary' : 'default'}
            disabled={!allowed || choice.current}
            loading={busy}
            data-testid={`choose-${choice.name}`}
          >
            {choice.current ? CHOSEN_BUTTON : CHOOSE}
          </Button>
        </Popconfirm>
      </Space>
    </Card>
  )
}

/** Which sections the report has: a person's statement, over the basic layout. */
function Sections({
  view,
  busy,
  onSave,
}: {
  view: PinsView
  busy: boolean
  onSave: (sections: string[]) => void
}) {
  const sections = view.definition.sections!
  const saved = sectionsChosen(sections)
  const [ticked, setTicked] = useState(saved)
  const changed = ticked.join(' ') !== saved.join(' ')
  const allowed = sections.act.allowed
  return (
    <Card size="small" title={SECTIONS_TITLE} data-testid="definition-sections">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text strong data-testid="sections-say">
          {sections.say}
        </Typography.Text>
        {!allowed && sections.act.say && (
          <Alert
            type="info"
            showIcon
            message={sections.act.say}
            action={
              sections.act.fix_study ? (
                <Link to={moduleRoute('M7', sections.act.fix_study) ?? '/studies'}>
                  <Button size="small">{SECTIONS_OPEN_REPORT}</Button>
                </Link>
              ) : undefined
            }
            data-testid="sections-not-allowed"
          />
        )}
        <SectionsChoice choices={sections} value={ticked} onChange={setTicked} disabled={!allowed || busy} />
        {sections.download && (
          <Space wrap>
            <Button icon={<DownloadOutlined aria-hidden />} href={pinsPaths.workbook(view.id)} download data-testid="definition-download">
              {SECTIONS_DOWNLOAD}
            </Button>
            <Typography.Text type="secondary">{sections.download.say}</Typography.Text>
          </Space>
        )}
        {allowed && (
          <Space wrap>
            <Button
              type="primary"
              disabled={!changed && sections.stated}
              loading={busy}
              onClick={() => onSave(ticked)}
              data-testid="save-sections"
            >
              {sections.stated ? SECTIONS_SAVE : SECTIONS_CREATE}
            </Button>
            {changed && (
              <Button disabled={busy} onClick={() => setTicked(saved)}>
                {SECTIONS_UNDO}
              </Button>
            )}
          </Space>
        )}
      </Space>
    </Card>
  )
}

function Definition({
  view,
  busy,
  onSet,
}: {
  view: PinsView
  busy: string | null
  onSet: (mode: string) => void
}) {
  const definition = view.definition
  const act = view.acts.pin_definition
  return (
    <Card size="small" title={DEFINITION_TITLE} data-testid="definition">
      <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
        <Typography.Text type="secondary">{DEFINITION_WHY}</Typography.Text>
        <Descriptions
          size="small"
          column={1}
          items={[
            {
              key: 'name',
              label: DEFINITION_NAME,
              children: (
                <Space wrap>
                  <Typography.Text strong>{definition.title ?? definition.name}</Typography.Text>
                  {definition.title !== definition.name && (
                    <Typography.Text type="secondary" code>
                      {definition.name}
                    </Typography.Text>
                  )}
                </Space>
              ),
            },
            { key: 'from', label: DEFINITION_FROM, children: definition.source_say },
          ]}
        />
        <Typography.Text strong data-testid="definition-say">
          {definition.say}
        </Typography.Text>
        {definition.error && (
          <Alert
            type="error"
            showIcon
            message={definition.error.say ?? definition.error.message}
            data-testid="definition-error"
          />
        )}
        {definition.drift && (
          <Alert type="warning" showIcon message={DRIFT_TITLE} description={definition.drift} data-testid="definition-drift" />
        )}
        {!act.allowed && act.say && <Alert type="info" showIcon message={act.say} data-testid="definition-not-allowed" />}
        {definition.modes.map((one) => (
          <Card size="small" type="inner" key={one.mode} data-testid={`definition-${one.mode}`}>
            <Space orientation="vertical" size="small" style={{ display: 'flex' }}>
              <Space wrap>
                <Typography.Text strong>{one.label}</Typography.Text>
                {one.current && <Tag color="success">{DEFINITION_CURRENT}</Tag>}
              </Space>
              <Typography.Text type="secondary">{one.say}</Typography.Text>
              <Button
                disabled={!act.allowed || one.current}
                loading={busy === `definition-${one.mode}`}
                onClick={() => onSet(one.mode)}
                data-testid={`set-definition-${one.mode}`}
              >
                {DEFINITION_SET}
              </Button>
            </Space>
          </Card>
        ))}
      </Space>
    </Card>
  )
}
