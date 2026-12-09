import { Alert, Card, Descriptions, Space, Tag, Tooltip, Typography } from 'antd'
import { Link } from 'react-router'
import { type Comparison, type KnowledgeBaseUse } from '../../api/demoData'
import type { ExistingStudyState } from '../../api/types'
import { ItemList } from '../../kit/ItemList'
import { knowledgeBaseRoute, moduleById, moduleRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { knowledgeBaseSourceWords, pinModeWords, pinnedByWords } from './words'

export function PinsCard({ state }: { state: ExistingStudyState }) {
  const method = state.pins.method
  const definition = state.pins.definition
  const pinsPath = moduleRoute('M5', state.id)
  // Served only while no person has chosen the method: Process refuses until then.
  const unchosen = method?.suggestion !== undefined
  return (
    <Card size="small" title="Analysis method and report definition" data-testid="pins">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        {unchosen && (
          <Alert
            type="error"
            showIcon
            data-testid="method-unchosen"
            title="No person has chosen the analysis method. The analysis is refused until one is chosen."
            description={
              <Space orientation="vertical" size={2}>
                {method?.suggestion && (
                  <Typography.Text>
                    Proposed: {method.suggestion.name} ({method.suggestion.why}).
                  </Typography.Text>
                )}
                {pinsPath && <Link to={pinsPath}>Go to {moduleById('M5')?.title}</Link>}
              </Space>
            }
          />
        )}
        <Descriptions size="small" column={1} bordered>
          <Descriptions.Item label="Analysis method">
            {method?.name ? (
              <Space wrap size="small">
                <Typography.Text strong>{method.name}</Typography.Text>
                <Typography.Text type="secondary">
                  {[pinModeWords(method.mode), method.pinned ? pinnedByWords(method.pinned_by) : 'not fixed for this study'].filter(Boolean).join('; ')}
                </Typography.Text>
              </Space>
            ) : (
              <Typography.Text type="danger">None</Typography.Text>
            )}
            {(method?.deviations ?? []).map((d) => (
              <div key={d}>
                <Typography.Text type="warning">{d}</Typography.Text>
              </div>
            ))}
            {(method?.mismatches ?? []).map((m) => (
              <div key={m.message}>
                <Typography.Text type="warning">{m.message}</Typography.Text>
              </div>
            ))}
            {method?.error && <Refusal error={method.error} studyId={state.id} title="The analysis method cannot be used" />}
          </Descriptions.Item>
          <Descriptions.Item label="Report definition">
            {definition?.name ? (
              <Space wrap size="small">
                <Typography.Text strong>{definition.name}</Typography.Text>
                <Typography.Text type="secondary">
                  {[pinModeWords(definition.mode), definition.pinned ? pinnedByWords(definition.pinned_by) : 'not fixed for this study'].filter(Boolean).join('; ')}
                </Typography.Text>
              </Space>
            ) : (
              <Typography.Text type="danger">None</Typography.Text>
            )}
            {definition?.drift && (
              <div>
                <Tooltip title={definition.drift}>
                  <Typography.Text type="secondary" tabIndex={0}>
                    The definition&apos;s own files have changed since it was fixed for this study; the study keeps the version it was fixed to.
                  </Typography.Text>
                </Tooltip>
              </div>
            )}
            {definition?.error && <Refusal error={definition.error} studyId={state.id} title="The report definition cannot be used" />}
          </Descriptions.Item>
        </Descriptions>
      </Space>
    </Card>
  )
}

export function KnowledgeBaseCard({ kb }: { kb: KnowledgeBaseUse }) {
  return (
    <Descriptions size="small" column={1} bordered>
      <Descriptions.Item label="Knowledge base">
        <Space wrap size="small">
          <Typography.Text strong>{kb.name ?? 'None'}</Typography.Text>
          {kb.name && kb.usable && (
            <Link to={knowledgeBaseRoute(kb.name)} data-testid="look-at-kb">
              Look at what it holds
            </Link>
          )}
          <Typography.Text type="secondary">{knowledgeBaseSourceWords(kb.source)}</Typography.Text>
          {kb.usable ? <Tag color="green">Usable</Tag> : <Tag color="red">Not usable</Tag>}
        </Space>
        {kb.problem && (
          <div>
            <Typography.Text type="danger">{kb.problem}</Typography.Text>
          </div>
        )}
        <div>
          <Typography.Text type="secondary">
            The gene-level interpretation is written from the papers of this knowledge base.
          </Typography.Text>
        </div>
      </Descriptions.Item>
    </Descriptions>
  )
}

const COMPARISON_TAG: Record<Comparison['state'], { label: string; color: string }> = {
  agrees: { label: 'Agrees', color: 'green' },
  differs: { label: 'Differs', color: 'red' },
  not_made: { label: 'Not compared yet', color: 'default' },
}

/**
 * What the analysis computed, held against the laboratory's own summary of
 * it among the study's files: whether they agree, each difference in the
 * backend's sentence, and the cells printed with other figures. A difference
 * holds publishing and is settled by a file, never here.
 */
export function ComparisonsCard({ comparisons, studyId }: { comparisons: Comparison[]; studyId: string }) {
  if (comparisons.length === 0) return null
  return (
    <Card size="small" title="Computed tables against the laboratory's summaries" data-testid="comparisons">
      <Space orientation="vertical" size="middle" style={{ width: '100%' }}>
        {comparisons.map((c) => (
          <Space key={c.what} orientation="vertical" size="small" style={{ width: '100%' }} data-testid={`comparison-${c.what}`}>
            <Space wrap size="small">
              <Typography.Text strong>{c.title}</Typography.Text>
              <Tag color={COMPARISON_TAG[c.state].color}>{COMPARISON_TAG[c.state].label}</Tag>
              {c.against && <Typography.Text type="secondary">against {c.against}</Typography.Text>}
            </Space>
            {c.state === 'differs' ? (
              <Alert
                type="error"
                showIcon
                data-testid={`comparison-differs-${c.what}`}
                title={c.say}
                description={
                  <Space orientation="vertical" size="small" style={{ width: '100%' }}>
                    <ItemList
                      dense
                      aria-label="The cells that differ"
                      items={c.differences}
                      rowKey={(_, i) => `d-${i}`}
                      render={(say) => <Typography.Text>{say}</Typography.Text>}
                    />
                    <Typography.Text>
                      The report cannot be published while the two differ. One of them is wrong: the data files the table is computed from, or the
                      summary. The file that is wrong is replaced on <Link to={moduleRoute('M2', studyId) ?? '#'}>Study files</Link>, and the analysis is
                      run again.
                    </Typography.Text>
                  </Space>
                }
              />
            ) : (
              <Typography.Text type={c.state === 'agrees' ? undefined : 'secondary'}>{c.say}</Typography.Text>
            )}
            {c.printed_otherwise.length > 0 && (
              <Space orientation="vertical" size={2} style={{ width: '100%' }} data-testid={`comparison-otherwise-${c.what}`}>
                <Typography.Text type="secondary">
                  Printed with other figures (the same numbers; not a difference, and it does not hold publishing):
                </Typography.Text>
                <ItemList
                  dense
                  aria-label="The cells printed with other figures"
                  items={c.printed_otherwise}
                  rowKey={(_, i) => `o-${i}`}
                  render={(say) => <Typography.Text type="secondary">{say}</Typography.Text>}
                />
              </Space>
            )}
          </Space>
        ))}
      </Space>
    </Card>
  )
}
