import { Alert, Button, Select, Space, Table, Tag, Typography } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../api/errors'
import { stateAnalysesStudy, type Bm2Analyses as Held, type Bm2Analysis, type FilesView } from '../../api/files'
import { Refusal } from '../../kit/Refusal'
import { useInvalidateStudy } from '../../kit/useStudyState'
import { filesKey } from './queries'

/**
 * What a study team's non-genomic BMDExpress project holds (2026-12-03): its
 * benchmark dose analyses, each with the study number its experiment's name
 * begins with, its endpoints and the kind of each as the project's own
 * category analysis names it. The analyses under the study's own number are
 * this study's; the rest are set aside. When the study's own files do not
 * decide, a person chooses here. Everything shown, and what may be chosen, is
 * the backend's (`bm2_analyses` of the file's row); nothing is matched here.
 */

const WHOSE = {
  mine: { label: "This study's", color: 'green' },
  aside: { label: 'Set aside', color: 'default' },
  open: { label: 'Not settled', color: 'gold' },
} as const

function whose(a: Bm2Analysis) {
  return a.belongs === true ? WHOSE.mine : a.belongs === false ? WHOSE.aside : WHOSE.open
}

export function Bm2AnalysesPanel({ name, held, view }: { name: string; held: Held; view: FilesView }) {
  const client = useQueryClient()
  const invalidate = useInvalidateStudy()
  const [picked, setPicked] = useState<string | undefined>(undefined)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  async function state(number: string | null) {
    setBusy(true)
    setError(null)
    try {
      await stateAnalysesStudy(view.id, name, number, view.files_token)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setError(err)
    } finally {
      setBusy(false)
      void client.invalidateQueries({ queryKey: filesKey(view.id) })
      void invalidate(view.id)
    }
  }

  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid={`analyses-${name}`}>
      <Typography.Text strong data-testid="analyses-say">
        {held.say}
      </Typography.Text>
      {held.basis_say && <Typography.Text type="secondary">{held.basis_say}</Typography.Text>}
      <Typography.Text type="secondary">{held.kept_say}</Typography.Text>
      {held.check_again_say && (
        <Alert type="warning" showIcon data-testid="analyses-check-again" title={held.check_again_say} />
      )}

      {held.needs_choice && (
        <Alert
          type="warning"
          showIcon
          data-testid="analyses-choose"
          message="Which study's analyses are this study's?"
          description={
            <Space wrap>
              <Select
                aria-label="The study number of this study's analyses"
                style={{ minWidth: 260 }}
                placeholder="Choose a study number"
                disabled={!held.act.allowed || busy}
                value={picked}
                onChange={setPicked}
                options={held.choices.map((c) => ({
                  value: c.study_number,
                  label: `${c.study_number} (${c.analyses} ${c.analyses === 1 ? 'analysis' : 'analyses'})`,
                }))}
              />
              <Button
                type="primary"
                disabled={!held.act.allowed || !picked}
                loading={busy}
                onClick={() => picked && void state(picked)}
                data-testid="analyses-state"
              >
                These are this study's
              </Button>
              {!held.act.allowed && held.act.say && <Typography.Text type="secondary">{held.act.say}</Typography.Text>}
            </Space>
          }
        />
      )}
      {held.basis === 'stated' && (
        <Button size="small" disabled={!held.act.allowed} loading={busy} onClick={() => void state(null)} data-testid="analyses-take-back">
          Take the choice back
        </Button>
      )}
      {error && <Refusal error={error} studyId={view.id} title="The choice was not recorded" />}

      <Table<Bm2Analysis>
        size="small"
        aria-label={`The analyses in ${name}`}
        rowKey={(a) => a.name ?? a.experiment ?? ''}
        pagination={false}
        dataSource={held.analyses}
        columns={[
          { title: 'Study number', key: 'study', width: 130, render: (_, a) => a.study_number ?? 'None in its name' },
          {
            title: 'Whose',
            key: 'whose',
            width: 120,
            render: (_, a) => <Tag color={whose(a).color}>{whose(a).label}</Tag>,
          },
          {
            title: 'Kinds of data',
            key: 'kinds',
            width: 220,
            render: (_, a) =>
              a.kinds.length ? (
                <Space wrap size={4}>
                  {a.kinds.map((k) => (
                    <Tag key={k}>{k}</Tag>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="secondary">None named</Typography.Text>
              ),
          },
          {
            title: 'Endpoints',
            key: 'endpoints',
            render: (_, a) => (
              <Typography.Text>
                {a.endpoints.map((e) => (e.kind ? `${e.name} (${e.kind})` : `${e.name} (kind not named)`)).join('; ')}
              </Typography.Text>
            ),
          },
        ]}
      />
    </Space>
  )
}
