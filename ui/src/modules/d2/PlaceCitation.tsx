import { Alert, Button, List, Select, Space, Tag, Typography } from 'antd'
import { useState } from 'react'
import { placeCitation, removePlacedCitation, type Placing } from '../../api/demoWriting'
import { noopOf } from '../../api/client'
import type { Noop } from '../../api/types'
import { Refusal } from '../../kit/Refusal'
import { useStudyMutation } from '../../kit/useStudyState'

/**
 * Cite a source at a sentence of a written part. The sources, the sentences
 * and whether it can be done are the backend's; this page chooses among them
 * and shows the placements made. The text is not edited here.
 */
export function PlaceCitation({ studyId, part, placing }: { studyId: string; part: string; placing: Placing }) {
  const [slug, setSlug] = useState<string>()
  const [sentence, setSentence] = useState<string>()
  const [said, setSaid] = useState<string | null>(null)
  const [noop, setNoop] = useState<Noop | null>(null)
  const place = useStudyMutation(studyId, () => placeCitation(studyId, part, sentence as string, slug as string), {
    onMutate: () => {
      setSaid(null)
      setNoop(null)
    },
    onSuccess: (res) => {
      const nothing = noopOf(res)
      if (nothing) setNoop(nothing)
      else setSaid(res.say)
      setSentence(undefined)
    },
  })
  const takeBack = useStudyMutation(studyId, (id: string) => removePlacedCitation(studyId, id), {
    onMutate: () => {
      setSaid(null)
      setNoop(null)
    },
    onSuccess: (res) => setSaid(res.say),
  })
  const error = place.error ?? takeBack.error
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="place-citation">
      <Typography.Text strong>Cite a source at a sentence of this section</Typography.Text>
      <Typography.Text type="secondary">{placing.say}</Typography.Text>
      {placing.approved_say && <Alert type="info" showIcon title={placing.approved_say} data-testid="place-approved" />}
      {!placing.allowed && placing.why_not && <Alert type="info" showIcon title={placing.why_not} data-testid="place-not-allowed" />}
      {error && <Refusal error={error} studyId={studyId} title="The citation was not changed" />}
      {noop && <Refusal noop={noop} />}
      {said && <Alert type="success" showIcon closable onClose={() => setSaid(null)} title={said} data-testid="place-said" />}
      {placing.allowed && (
        <>
          <Select
            aria-label="The source to cite"
            placeholder={placing.sources.length ? 'Choose the source' : 'No source can be placed yet: add one by hand'}
            disabled={placing.sources.length === 0}
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            value={slug}
            onChange={setSlug}
            options={placing.sources.map((s) => ({ value: s.slug, label: s.label }))}
          />
          <Select
            aria-label="The sentence that cites it"
            placeholder="Choose the sentence"
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            value={sentence}
            onChange={setSentence}
            options={placing.sentences.map((s) => ({ value: s, label: s }))}
          />
          <Button type="primary" data-testid="place-citation-go" disabled={!slug || !sentence} loading={place.isPending} onClick={() => place.mutate()}>
            Cite it there
          </Button>
        </>
      )}
      {placing.placed.length > 0 && (
        <List
          size="small"
          header={<Typography.Text strong>Citations placed by hand in this section ({placing.placed.length})</Typography.Text>}
          data-testid="placed-citations"
          dataSource={placing.placed}
          renderItem={(p) => (
            <List.Item
              actions={
                placing.allowed
                  ? [
                      <Button key="back" size="small" data-testid={`take-back-${p.id}`} loading={takeBack.isPending && takeBack.variables === p.id} onClick={() => takeBack.mutate(p.id)}>
                        Take it back
                      </Button>,
                    ]
                  : []
              }
            >
              <Space orientation="vertical" size={0}>
                <Typography.Text>{p.source}</Typography.Text>
                <Typography.Text type="secondary">at: {p.sentence}</Typography.Text>
                {!p.applied && <Tag color="orange">Not printed: this sentence is no longer in the text</Tag>}
              </Space>
            </List.Item>
          )}
        />
      )}
    </Space>
  )
}
