import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Result, Space, Typography } from 'antd'
import { useEffect, useRef } from 'react'
import type { ApiError } from '../../api/errors'
import { askForARole, type PeopleState } from '../../api/people'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY } from './queries'
import { ASK_AGAIN, ASK_AGAIN_SAY, ASKING, CHECK_AGAIN, NO_NAME_SAY, NO_NAME_TITLE, NO_ROLE_TITLE } from './words'

/**
 * What a person sees in place of every page once the roles are in force and the name picked holds
 * none (or no name is picked): nothing of the reports. For a name with no role, a request for a
 * role is made once, by itself, and what became of it is said: sent to the administrators, or
 * recorded and not sent. The server refuses the reading as well; this is the explanation.
 */
export function NoRole({ reading }: { reading: NonNullable<PeopleState['reading']> }) {
  const client = useQueryClient()
  const again = () => client.invalidateQueries({ queryKey: PEOPLE_KEY })
  const ask = useMutation<{ say: string }, ApiError, void>({ mutationFn: () => askForARole(), onSettled: again })
  const noRole = reading.code === 'no_role_yet'
  // asked once when the screen comes up with no request made yet, never on every draw
  const asked = useRef(false)
  const { mutate } = ask
  useEffect(() => {
    if (noRole && !reading.request && !asked.current) {
      asked.current = true
      mutate()
    }
  }, [noRole, reading.request, mutate])

  if (!noRole) return <Result status="info" title={NO_NAME_TITLE} subTitle={NO_NAME_SAY} data-testid="no-name" />
  return (
    <Result
      status="info"
      title={NO_ROLE_TITLE}
      subTitle={reading.say}
      data-testid="no-role"
      extra={
        <Space orientation="vertical" size="middle" style={{ maxWidth: 640, textAlign: 'left' }}>
          {reading.request ? (
            <Alert type={reading.request.mailed ? 'success' : 'warning'} showIcon title={reading.request.say} data-testid="no-role-request" />
          ) : (
            !ask.error && <Typography.Text type="secondary">{ASKING}</Typography.Text>
          )}
          {ask.error && <Refusal error={ask.error} />}
          <Space wrap>
            <Button type="primary" onClick={() => void again()} data-testid="no-role-look">
              {CHECK_AGAIN}
            </Button>
            <Button onClick={() => ask.mutate()} loading={ask.isPending} title={ASK_AGAIN_SAY} data-testid="no-role-again">
              {ASK_AGAIN}
            </Button>
          </Space>
        </Space>
      }
    />
  )
}
