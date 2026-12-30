import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Checkbox, Input, Modal, Popconfirm, Skeleton, Space, Table, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import type { ApiError } from '../../api/errors'
import { addPerson, removePerson, renamePerson, setPersonActive, type ManagedPerson } from '../../api/people'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY, useManagedPeople } from './queries'
import {
  ACTIVE, ACTS_RECORDED, ADD, ADD_NAME, ADDED, ADMIN_TITLE, ASIDE, ASSIGNED_STEPS, BRING_BACK, CANCEL, LAST_ACT, NO_PEOPLE, REMOVE, REMOVE_ASK, REMOVE_NOT,
  REMOVE_SAY, RENAME, RENAME_SAVE, RENAME_SAY, RENAME_TITLE, SET_ASIDE, SHOW_ASIDE, STATE, whenWords,
} from './words'

const tidy = (name: string) => name.trim().replace(/\s+/g, ' ')

/**
 * The page that manages the people of this installation: everyone on the list with what the studies
 * record of each, a name added, corrected, set aside, brought back, or (when no record names it)
 * removed. Rudimentary: nothing checks who opens the page.
 */
export function AdminPage() {
  const read = useManagedPeople()
  const client = useQueryClient()
  const [name, setName] = useState('')
  const [renaming, setRenaming] = useState<{ id: string; was: string; name: string } | null>(null)
  const [aside, setAside] = useState(true)
  const [said, setSaid] = useState<string | null>(null)
  // the list of names every page picks from is under the same key, so it is read again too
  const again = () => client.invalidateQueries({ queryKey: PEOPLE_KEY })
  const act = useMutation<{ say: string }, ApiError, () => Promise<{ say: string }>>({
    mutationFn: (run) => run(),
    onMutate: () => setSaid(null),
    onSuccess: (done) => {
      setSaid(done.say)
      setName('')
      setRenaming(null)
    },
    onSettled: again,
  })
  const everyone = read.data?.people ?? []
  const typed = tidy(name)
  const already = typed ? everyone.find((p) => p.name.toLowerCase() === typed.toLowerCase()) : undefined
  const newName = renaming ? tidy(renaming.name) : ''
  const taken = renaming && newName ? everyone.find((p) => p.id !== renaming.id && p.name.toLowerCase() === newName.toLowerCase()) : undefined
  const shown = aside ? everyone : everyone.filter((p) => p.active !== false)
  const hidden = everyone.length - everyone.filter((p) => p.active !== false).length

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 1240 }} data-testid="admin-page">
      <Typography.Title level={3} style={{ margin: 0 }}>
        {ADMIN_TITLE}
      </Typography.Title>
      {read.isPending && <Skeleton active />}
      {read.error && <Refusal error={read.error} title="The people could not be read" />}
      {read.data && (
        <>
          <Alert type="info" showIcon title={read.data.say} />
          <Card size="small">
            <Space.Compact style={{ width: '100%', maxWidth: 480 }}>
              <Input
                aria-label={ADD_NAME}
                placeholder={ADD_NAME}
                value={name}
                onChange={(e) => setName(e.target.value)}
                onPressEnter={() => typed && !already && act.mutate(() => addPerson(name))}
                data-testid="admin-name"
              />
              <Button type="primary" disabled={!typed || Boolean(already)} loading={act.isPending} onClick={() => act.mutate(() => addPerson(name))} data-testid="admin-add">
                {ADD}
              </Button>
            </Space.Compact>
            {already && (
              <div>
                <Typography.Text type="secondary" data-testid="admin-already">
                  {already.name} is already on the list below{already.active === false ? ', set aside: “Bring back” makes the name available again' : ''}. Nothing is added.
                </Typography.Text>
              </div>
            )}
          </Card>
          {said && <Alert type="success" showIcon title={said} closable={{ onClose: () => setSaid(null) }} data-testid="admin-said" />}
          {act.error && !renaming && <Refusal error={act.error} />}
          {hidden > 0 && (
            <Checkbox checked={aside} onChange={(e) => setAside(e.target.checked)} data-testid="admin-show-aside">
              {SHOW_ASIDE} ({hidden})
            </Checkbox>
          )}
          <Table<ManagedPerson>
            size="small"
            rowKey="id"
            pagination={false}
            locale={{ emptyText: NO_PEOPLE }}
            dataSource={shown}
            data-testid="admin-list"
            columns={[
              { title: ADD_NAME, dataIndex: 'name', key: 'name', onCell: () => ({ style: { whiteSpace: 'nowrap' } }), sorter: (a, b) => a.name.localeCompare(b.name) },
              { title: STATE, key: 'state', width: 110, render: (_, p) => <Tag color={p.active === false ? 'default' : 'green'}>{p.active === false ? ASIDE : ACTIVE}</Tag> },
              { title: ADDED, key: 'added', width: 170, render: (_, p) => whenWords(p.added_at) },
              {
                title: ASSIGNED_STEPS,
                key: 'assigned',
                width: 130,
                align: 'right',
                sorter: (a, b) => a.assigned - b.assigned,
                render: (_, p) => (p.assigned ? <Tooltip title={`In ${p.assigned_in.join(', ')}`}>{p.assigned}</Tooltip> : 0),
              },
              { title: ACTS_RECORDED, dataIndex: 'acts', key: 'acts', width: 130, align: 'right', sorter: (a, b) => a.acts - b.acts },
              { title: LAST_ACT, key: 'last', width: 170, render: (_, p) => whenWords(p.last_at) },
              {
                title: '',
                key: 'act',
                width: 360,
                render: (_, p) => (
                  <Space size="small">
                    <Button size="small" onClick={() => { act.reset(); setRenaming({ id: p.id, was: p.name, name: p.name }) }} data-testid={`admin-rename-${p.id}`}>
                      {RENAME}
                    </Button>
                    <Button size="small" onClick={() => act.mutate(() => setPersonActive(p.id, p.active === false))} data-testid={`admin-toggle-${p.id}`}>
                      {p.active === false ? BRING_BACK : SET_ASIDE}
                    </Button>
                    {p.removable ? (
                      <Popconfirm title={REMOVE_ASK} description={REMOVE_SAY} okText={REMOVE} cancelText={CANCEL} onConfirm={() => act.mutate(() => removePerson(p.id))}>
                        <Button size="small" danger data-testid={`admin-remove-${p.id}`}>
                          {REMOVE}
                        </Button>
                      </Popconfirm>
                    ) : (
                      <Tooltip title={REMOVE_NOT}>
                        <Button size="small" danger disabled data-testid={`admin-remove-${p.id}`}>
                          {REMOVE}
                        </Button>
                      </Tooltip>
                    )}
                  </Space>
                ),
              },
            ]}
          />
        </>
      )}
      {renaming && (
        <Modal
          open
          title={RENAME_TITLE}
          onCancel={() => setRenaming(null)}
          footer={
            <Space>
              <Button onClick={() => setRenaming(null)}>{CANCEL}</Button>
              <Button
                type="primary"
                disabled={!newName || Boolean(taken) || newName === renaming.was}
                loading={act.isPending}
                onClick={() => act.mutate(() => renamePerson(renaming.id, renaming.name))}
                data-testid="admin-rename-save"
              >
                {RENAME_SAVE}
              </Button>
            </Space>
          }
        >
          <Space orientation="vertical" size="small" style={{ width: '100%' }}>
            <Typography.Paragraph style={{ margin: 0 }}>{RENAME_SAY}</Typography.Paragraph>
            <Input aria-label={ADD_NAME} value={renaming.name} onChange={(e) => setRenaming({ ...renaming, name: e.target.value })} data-testid="admin-rename-name" />
            {taken && <Typography.Text type="secondary">{taken.name} is already on the list: two people cannot have one name.</Typography.Text>}
            {act.error && <Refusal error={act.error} />}
          </Space>
        </Modal>
      )}
    </Space>
  )
}
