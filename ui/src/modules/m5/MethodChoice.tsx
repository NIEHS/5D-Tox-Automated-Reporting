import { Alert, Button, Card, Popconfirm, Space, Tag, Typography } from 'antd'
import { type MethodChoice, type PinsView } from '../../api/pins'
import { ItemList } from '../../kit/ItemList'
import {
  CHOOSE,
  CHOSEN,
  CHOSEN_BUTTON,
  CONFIRM_CANCEL,
  CONFIRM_FOLLOW,
  CONFIRM_OK,
  CONFIRM_PLAIN,
  FOLLOW,
  FOLLOWING,
  FOLLOW_TITLE,
  METHOD_TITLE,
  METHOD_WHY,
  MISMATCH_TITLE,
  MISMATCH_WHY,
  NEWEST,
  PROPOSED,
  REFERENCE,
  confirmTitle,
  proposal,
} from './words'

export function Method({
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
