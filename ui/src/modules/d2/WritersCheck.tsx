import { Alert, Card, Space, Tag, Typography } from 'antd'
import { Link } from 'react-router'
import { type CheckPart, type KnowledgeBaseUsed, type References } from '../../api/demoWriting'
import { ItemList } from '../../kit/ItemList'
import { knowledgeBaseRoute } from '../../kit/modules'
import { WRITERS_TITLE, studyLabel } from './words'
import { plural } from '../../kit/format'

function whereOf(part: CheckPart): string {
  if (part.where === 'background') return 'The Background'
  return part.study ? `Gene-level interpretations, ${part.study} study` : 'Gene-level interpretations'
}

export function CheckResult({ refs }: { refs: References }) {
  const check = refs.check
  return (
    <Card size="small" title={WRITERS_TITLE} data-testid="check">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Alert type={check.untraced > 0 ? 'warning' : 'success'} showIcon title={check.say} data-testid="check-result" />
        <Alert type="info" showIcon title={refs.check_says} data-testid="check-says" />
        <ItemList
          dense
          aria-label="The check, part by part"
          items={check.parts}
          rowKey={(p) => `${p.where}-${p.study_id}`}
          render={(p) => (
            <Space orientation="vertical" size={2} style={{ width: '100%' }}>
              <Space wrap>
                <Typography.Text strong>{whereOf(p)}</Typography.Text>
                <Typography.Text>{p.say}</Typography.Text>
              </Space>
              {p.items.map((it, i) => (
                <Space key={i} orientation="vertical" size={0} style={{ paddingInlineStart: 12 }}>
                  <Space wrap>
                    <Tag color="gold">{it.token}</Tag>
                    <Typography.Text type="secondary">{it.what}</Typography.Text>
                  </Space>
                  <Typography.Text>{it.sentence}</Typography.Text>
                </Space>
              ))}
              {p.edited_text_warnings > 0 && (
                <Typography.Text type="warning">
                  {plural(p.edited_text_warnings, 'citation', 'citations')} in text a person edited could not be matched to the list.
                </Typography.Text>
              )}
            </Space>
          )}
        />
      </Space>
    </Card>
  )
}

export function KnowledgeBases({ kbs }: { kbs: KnowledgeBaseUsed[] }) {
  if (kbs.length === 0) return null
  return (
    <Card size="small" title="Where the papers come from" data-testid="knowledge-bases">
      <Space orientation="vertical" size="small" style={{ width: '100%' }}>
        <Typography.Text>
          Each gene-level interpretation is offered papers from the study's knowledge base: a fixed collection of papers and the
          statements extracted from them. The model may cite only the papers offered.
        </Typography.Text>
        {kbs.map((kb) => (
          <Space key={kb.study_id} wrap>
            <Typography.Text strong>{studyLabel(kb.study)}:</Typography.Text>
            {kb.usable ? (
              <Typography.Text>
                knowledge base {kb.name ? <Link to={knowledgeBaseRoute(kb.name)}>{kb.name}</Link> : null}
              </Typography.Text>
            ) : (
              <Typography.Text type="warning">no knowledge base could be read</Typography.Text>
            )}
            {kb.usable && !kb.same && (
              <Tag color="gold" style={{ whiteSpace: 'normal' }}>
                Not the one recorded with the results{kb.recorded_name ? ` (${kb.recorded_name})` : ''}: the statements shown are
                from the one read now
              </Tag>
            )}
          </Space>
        ))}
      </Space>
    </Card>
  )
}
