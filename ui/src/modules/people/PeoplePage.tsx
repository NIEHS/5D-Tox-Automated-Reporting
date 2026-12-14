import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Input, Skeleton, Space, Table, Tag, Typography } from 'antd'
import { useState } from 'react'
import type { ApiError } from '../../api/errors'
import { addPerson, setPersonActive, type Person } from '../../api/people'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY, usePeople } from './queries'
import { ACTIVE, ADD, ADD_NAME, ASIDE, BRING_BACK, NO_PEOPLE, PEOPLE_LEDE, PEOPLE_TITLE, SET_ASIDE } from './words'

/** The people of this installation: add a name, set a person aside, bring them back (ADR-0044). */
export function PeoplePage() {
  const read = usePeople()
  const client = useQueryClient()
  const [name, setName] = useState('')
  const again = () => client.invalidateQueries({ queryKey: PEOPLE_KEY })
  const add = useMutation<unknown, ApiError, string>({
    mutationFn: (n) => addPerson(n),
    onSuccess: () => setName(''),
    onSettled: again,
  })
  const active = useMutation<unknown, ApiError, { id: string; active: boolean }>({
    mutationFn: (v) => setPersonActive(v.id, v.active),
    onSettled: again,
  })
  const state = read.data
  const typed = name.trim().replace(/\s+/g, ' ')
  const already = typed ? state?.people.find((p) => p.name.toLowerCase() === typed.toLowerCase()) : undefined
  const error = add.error ?? active.error

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 820 }} data-testid="people-page">
      <Typography.Title level={3} style={{ margin: 0 }}>
        {PEOPLE_TITLE}
      </Typography.Title>
      {read.isPending && <Skeleton active />}
      {read.error && <Refusal error={read.error} title="The people could not be read" />}
      {state && (
        <>
          <Typography.Paragraph style={{ margin: 0 }}>{PEOPLE_LEDE}</Typography.Paragraph>
          <Alert type="info" showIcon title={state.say} />
          <Card size="small">
            <Space.Compact style={{ width: '100%', maxWidth: 480 }}>
              <Input
                aria-label={ADD_NAME}
                placeholder={ADD_NAME}
                value={name}
                onChange={(e) => setName(e.target.value)}
                onPressEnter={() => typed && !already && add.mutate(name)}
                data-testid="person-name"
              />
              <Button type="primary" disabled={!typed || Boolean(already)} loading={add.isPending} onClick={() => add.mutate(name)} data-testid="person-add">
                {ADD}
              </Button>
            </Space.Compact>
            {already && (
              <div>
                <Typography.Text type="secondary" data-testid="person-already">
                  {already.name} is already on the list below{already.active === false ? ', set aside: “Bring back” makes the name available again' : ''}. Nothing is added.
                </Typography.Text>
              </div>
            )}
          </Card>
          {error && <Refusal error={error} />}
          <Table<Person>
            size="small"
            rowKey="id"
            pagination={false}
            locale={{ emptyText: NO_PEOPLE }}
            dataSource={state.people}
            data-testid="people-list"
            columns={[
              { title: ADD_NAME, dataIndex: 'name', key: 'name' },
              {
                title: '',
                key: 'state',
                width: 120,
                render: (_, p) => <Tag color={p.active === false ? 'default' : 'green'}>{p.active === false ? ASIDE : ACTIVE}</Tag>,
              },
              {
                title: '',
                key: 'act',
                width: 140,
                render: (_, p) => (
                  <Button size="small" onClick={() => active.mutate({ id: p.id, active: p.active === false })} data-testid={`person-toggle-${p.id}`}>
                    {p.active === false ? BRING_BACK : SET_ASIDE}
                  </Button>
                ),
              },
            ]}
          />
        </>
      )}
    </Space>
  )
}
