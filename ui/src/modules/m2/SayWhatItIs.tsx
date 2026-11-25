import { Button, Modal, Select, Space, Typography } from 'antd'
import { useState } from 'react'
import type { Choice, FileRow, FilesView } from '../../api/files'
import { clearClassification, confirmClassifications, stateClassification } from '../../api/files'
import { ApiError } from '../../api/errors'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { useQueryClient } from '@tanstack/react-query'
import { filesKey } from './queries'
import {
  CONFIRM_ALL,
  CONFIRM_ALL_EXPLAIN,
  NO_ASSAY,
  SAY_ASSAY,
  SAY_CANCEL,
  SAY_KIND,
  SAY_LABEL,
  SAY_SAVE,
  SAY_TAKE_BACK,
  sayTitle,
  waitingWords,
} from './words'

/**
 * Saying what a file is (M2, act 3). A file is recognized from its name, and
 * a name can be wrong; this is how a person corrects it, and how they confirm
 * that the check read a file right.
 *
 * Every value offered comes from the backend's `classification_choices` for
 * this kind of file — there is no free text and no list written here, so the
 * page cannot offer something the backend would refuse. The one exception it
 * does know is the backend's own rule, served with the choice: gene
 * expression has no assay of its own.
 */

function useRefresh(id: string) {
  const client = useQueryClient()
  const invalidate = useInvalidateStudy()
  return () => {
    void client.invalidateQueries({ queryKey: filesKey(id) })
    void invalidate(id)
  }
}

export function SayWhatItIs({ row, view }: { row: FileRow; view: FilesView }) {
  const act = row.acts.classify
  const choices: Choice[] = view.classification_choices[row.kind] ?? []
  const [open, setOpen] = useState(false)
  const [dataType, setDataType] = useState<string | undefined>(
    row.classification.data_type ?? undefined,
  )
  const [platform, setPlatform] = useState<string | null>(row.classification.platform)
  const [error, setError] = useState<ApiError | null>(null)
  const [saving, setSaving] = useState(false)
  const refresh = useRefresh(view.id)

  const chosen = choices.find((one) => one.data_type === dataType)
  // The backend says which assays a kind of data may carry; an empty list is
  // its way of saying this kind has no assay of its own.
  const assays = chosen?.platforms ?? []

  async function save(act: () => Promise<unknown>) {
    setSaving(true)
    setError(null)
    try {
      await act()
      refresh()
      setOpen(false)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <Button
        size="small"
        disabled={!act.allowed}
        title={act.allowed ? undefined : (act.say ?? undefined)}
        onClick={() => {
          setDataType(row.classification.data_type ?? undefined)
          setPlatform(row.classification.platform)
          setError(null)
          setOpen(true)
        }}
        data-testid={`say-${row.name}`}
      >
        {SAY_LABEL}
      </Button>
      <Modal
        open={open}
        title={sayTitle(row.name)}
        onCancel={() => setOpen(false)}
        okText={SAY_SAVE}
        cancelText={SAY_CANCEL}
        confirmLoading={saving}
        okButtonProps={{ disabled: !dataType, 'data-testid': 'say-save' }}
        onOk={() =>
          void save(() =>
            stateClassification(
              view.id,
              row.name,
              { platform: assays.length ? platform : null, data_type: dataType ?? '' },
              view.files_token,
            ),
          )
        }
      >
        <Space orientation="vertical" size="middle" style={{ display: 'flex' }}>
          <Typography.Text type="secondary">{row.classification.detected.say_full}</Typography.Text>

          <label>
            <Typography.Text strong>{SAY_KIND}</Typography.Text>
            <Select
              value={dataType}
              onChange={(next) => {
                setDataType(next)
                const now = choices.find((one) => one.data_type === next)
                if (!now?.platforms.length) setPlatform(null)
              }}
              options={choices.map((one) => ({ value: one.data_type, label: one.label }))}
              style={{ width: '100%', marginTop: 4 }}
              data-testid="say-kind"
            />
          </label>

          <label>
            <Typography.Text strong>{SAY_ASSAY}</Typography.Text>
            {assays.length ? (
              <Select
                value={platform ?? undefined}
                onChange={(next) => setPlatform(next)}
                options={assays.map((one) => ({ value: one, label: one }))}
                style={{ width: '100%', marginTop: 4 }}
                data-testid="say-assay"
              />
            ) : (
              <Typography.Paragraph type="secondary" style={{ marginTop: 4 }}>
                {NO_ASSAY}
              </Typography.Paragraph>
            )}
          </label>

          {row.classification.stated && (
            <Button
              danger
              type="link"
              style={{ padding: 0 }}
              loading={saving}
              onClick={() => void save(() => clearClassification(view.id, row.name))}
              data-testid="say-take-back"
            >
              {SAY_TAKE_BACK}
            </Button>
          )}

          {error && <Refusal error={error} studyId={view.id} title="Nothing was recorded" />}
        </Space>
      </Modal>
    </>
  )
}

/**
 * Confirming what the check read, for every file still waiting. Nothing
 * changes but whose word it is, which is why it is one button and not a
 * dialog.
 */
export function ConfirmAllRead({ view }: { view: FilesView }) {
  const [error, setError] = useState<ApiError | null>(null)
  const [saving, setSaving] = useState(false)
  const refresh = useRefresh(view.id)
  const waiting = view.files.filter((row) => row.classification.status === 'unconfirmed')
  const act = view.acts.classify

  if (!waiting.length) return null

  return (
    <Space orientation="vertical" size={4} style={{ display: 'flex' }} data-testid="confirm-all">
      <Space wrap>
        <Button
          type="primary"
          disabled={!act.allowed}
          title={act.allowed ? undefined : (act.say ?? undefined)}
          loading={saving}
          onClick={() => {
            setSaving(true)
            setError(null)
            confirmClassifications(view.id, undefined, view.files_token)
              .then(refresh)
              .catch((err: unknown) => {
                if (!(err instanceof ApiError)) throw err
                setError(err)
              })
              .finally(() => setSaving(false))
          }}
          data-testid="confirm-all-button"
        >
          {CONFIRM_ALL(waiting.length)}
        </Button>
        <Typography.Text type="secondary">{waitingWords(waiting.length)}</Typography.Text>
      </Space>
      <Typography.Text type="secondary">{CONFIRM_ALL_EXPLAIN}</Typography.Text>
      {error && <Refusal error={error} studyId={view.id} title="Nothing was confirmed" />}
    </Space>
  )
}
