import { Alert, Skeleton, Space, Typography } from 'antd'
import { useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../../api/errors'
import { chooseMethod, pinDefinition, stateSections } from '../../api/pins'
import { sectionsChosen } from '../../kit/sectionsChosen'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { usePins } from './queries'
import { DEFINITION_LEDE, DEFINITION_PAGE_TITLE, LEDE, TITLE } from './words'
import { Definition, Sections } from './DefinitionChoice'
import { Method } from './MethodChoice'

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
