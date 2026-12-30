import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Checkbox, Input, Modal, Popconfirm, Select, Skeleton, Space, Table, Tag, Tooltip, Typography } from 'antd'
import { useState } from 'react'
import type { ApiError } from '../../api/errors'
import { addPerson, addRole, changeRole, giveRoles, removePerson, removeRole, renamePerson, setPersonActive, setRequestAddresses, type ManagedPerson, type Role } from '../../api/people'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY, useManagedPeople } from './queries'
import {
  ACTIVE, ACTS_RECORDED, ADD, ADD_NAME, ADDED, ADMIN_TITLE, ASIDE, ASKED, ASSIGNED_STEPS, REQUEST_TO, REQUEST_TO_HINT, BRING_BACK, CANCEL, LAST_ACT, NO_PEOPLE, NO_ROLE, NOT_MANAGER, REMOVE, REMOVE_ASK, REMOVE_NOT,
  REMOVE_SAY, RENAME, RENAME_SAVE, RENAME_SAY, RENAME_TITLE, ROLE_ADD, ROLE_ADMIN, ROLE_HELD_BY, ROLE_NAME, ROLE_REMOVE_ASK, ROLE_REMOVE_SAY, ROLE_STEPS, ROLES, ROLES_TITLE,
  SET_ASIDE, SHOW_ASIDE, STATE, whenWords,
} from './words'

const tidy = (name: string) => name.trim().replace(/\s+/g, ' ')

/**
 * The page that manages the people of this installation: everyone on the list with what the studies
 * record of each, a name added, corrected, set aside, brought back, or (when no record names it)
 * removed; the roles written, and given to people. Everybody sees the page; once somebody is an
 * administrator only they change it (the server refuses the rest).
 */
export function AdminPage() {
  const read = useManagedPeople()
  const client = useQueryClient()
  const [name, setName] = useState('')
  const [renaming, setRenaming] = useState<{ id: string; was: string; name: string } | null>(null)
  const [aside, setAside] = useState(true)
  const [said, setSaid] = useState<string | null>(null)
  const [role, setRole] = useState<{ name: string; steps: string[]; admin: boolean }>({ name: '', steps: [], admin: false })
  // the list of names every page picks from is under the same key, so it is read again too
  const again = () => client.invalidateQueries({ queryKey: PEOPLE_KEY })
  const act = useMutation<{ say: string }, ApiError, () => Promise<{ say: string }>>({
    mutationFn: (run) => run(),
    onMutate: () => setSaid(null),
    onSuccess: (done) => {
      setSaid(done.say)
      setName('')
      setRenaming(null)
      setRole({ name: '', steps: [], admin: false })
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
  const roles = read.data?.roles ?? []
  const steps = (read.data?.steps ?? []).map((s) => ({ value: s.key, label: s.title }))
  // shown to everybody; changed only by whoever may manage (the server refuses the rest as well)
  const locked = read.data ? !read.data.may_manage : false
  const roleName = tidy(role.name)
  const roleTaken = roleName ? roles.find((r) => r.name.toLowerCase() === roleName.toLowerCase()) : undefined

  return (
    <Space orientation="vertical" size="middle" style={{ width: '100%', maxWidth: 1480 }} data-testid="admin-page">
      <Typography.Title level={3} style={{ margin: 0 }}>
        {ADMIN_TITLE}
      </Typography.Title>
      {read.isPending && <Skeleton active />}
      {read.error && <Refusal error={read.error} title="The people could not be read" />}
      {read.data && (
        <>
          <Alert type="info" showIcon title={read.data.say} />
          <Alert type={read.data.in_force ? 'success' : 'warning'} showIcon title={read.data.force_say} data-testid="admin-force" />
          {locked && <Alert type="warning" showIcon title={NOT_MANAGER} data-testid="admin-locked" />}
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
              {
                title: STATE,
                key: 'state',
                width: 150,
                render: (_, p) => (
                  <Space size={4} wrap>
                    <Tag color={p.active === false ? 'default' : 'green'} style={{ margin: 0 }}>{p.active === false ? ASIDE : ACTIVE}</Tag>
                    {p.asked && (
                      <Tooltip title={`${whenWords(p.asked.at)}${p.asked.mailed ? '' : `. No message was sent: ${p.asked.why_not}`}`}>
                        <Tag color="gold" style={{ margin: 0 }} data-testid={`admin-asked-${p.id}`}>{ASKED}</Tag>
                      </Tooltip>
                    )}
                  </Space>
                ),
              },
              {
                title: ROLES,
                key: 'roles',
                width: 300,
                render: (_, p) => (
                  <Select<string[]>
                    mode="multiple"
                    size="small"
                    aria-label={`${ROLES}: ${p.name}`}
                    placeholder={NO_ROLE}
                    style={{ width: '100%' }}
                    disabled={locked}
                    value={p.roles}
                    options={roles.map((r) => ({ value: r.id, label: r.name }))}
                    onChange={(ids) => act.mutate(() => giveRoles(p.id, ids))}
                    data-testid={`admin-roles-${p.id}`}
                  />
                ),
              },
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
                    <Button size="small" disabled={locked} onClick={() => { act.reset(); setRenaming({ id: p.id, was: p.name, name: p.name }) }} data-testid={`admin-rename-${p.id}`}>
                      {RENAME}
                    </Button>
                    <Button size="small" disabled={locked} onClick={() => act.mutate(() => setPersonActive(p.id, p.active === false))} data-testid={`admin-toggle-${p.id}`}>
                      {p.active === false ? BRING_BACK : SET_ASIDE}
                    </Button>
                    {p.removable && !locked ? (
                      <Popconfirm title={REMOVE_ASK} description={REMOVE_SAY} okText={REMOVE} cancelText={CANCEL} onConfirm={() => act.mutate(() => removePerson(p.id))}>
                        <Button size="small" danger data-testid={`admin-remove-${p.id}`}>
                          {REMOVE}
                        </Button>
                      </Popconfirm>
                    ) : (
                      <Tooltip title={locked ? NOT_MANAGER : REMOVE_NOT}>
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
          <Card size="small" data-testid="admin-request-to">
            <Space orientation="vertical" size={4} style={{ width: '100%' }}>
              <Typography.Text strong>{REQUEST_TO}</Typography.Text>
              <Select<string[]>
                mode="tags"
                aria-label={REQUEST_TO}
                placeholder={REQUEST_TO_HINT}
                style={{ width: '100%', maxWidth: 640 }}
                disabled={locked}
                open={false}
                suffixIcon={null}
                tokenSeparators={[',', ';', ' ']}
                value={read.data.request_to}
                onChange={(addresses) => act.mutate(() => setRequestAddresses(addresses))}
                data-testid="admin-request-addresses"
              />
              <Typography.Text type={read.data.mail_set_up ? 'secondary' : 'warning'}>{read.data.mail_say}</Typography.Text>
            </Space>
          </Card>
          <Typography.Title level={4} style={{ margin: '12px 0 0' }}>
            {ROLES_TITLE}
          </Typography.Title>
          <Typography.Paragraph style={{ margin: 0 }}>{read.data.roles_say}</Typography.Paragraph>
          <Table<Role>
            size="small"
            rowKey="id"
            pagination={false}
            dataSource={roles}
            data-testid="admin-role-list"
            columns={[
              {
                title: ROLE_NAME,
                key: 'name',
                width: 220,
                render: (_, r) => (
                  <Typography.Text strong editable={locked ? false : { onChange: (v) => tidy(v) && tidy(v) !== r.name && act.mutate(() => changeRole(r.id, { name: v })), tooltip: 'Change the name' }}>
                    {r.name}
                  </Typography.Text>
                ),
              },
              {
                title: ROLE_STEPS,
                key: 'steps',
                render: (_, r) => (
                  <Select<string[]>
                    mode="multiple"
                    size="small"
                    aria-label={`${ROLE_STEPS}: ${r.name}`}
                    style={{ width: '100%' }}
                    disabled={locked}
                    value={r.steps}
                    options={steps}
                    onChange={(keys) => act.mutate(() => changeRole(r.id, { steps: keys }))}
                    data-testid={`admin-role-steps-${r.id}`}
                  />
                ),
              },
              {
                title: ROLE_ADMIN,
                key: 'admin',
                width: 150,
                align: 'center',
                render: (_, r) => (
                  <Checkbox aria-label={`${ROLE_ADMIN}: ${r.name}`} checked={r.admin} disabled={locked} onChange={(e) => act.mutate(() => changeRole(r.id, { admin: e.target.checked }))} data-testid={`admin-role-admin-${r.id}`} />
                ),
              },
              { title: ROLE_HELD_BY, key: 'held', width: 90, align: 'right', render: (_, r) => r.held_by ?? 0 },
              {
                title: '',
                key: 'act',
                width: 100,
                render: (_, r) => (
                  <Popconfirm title={ROLE_REMOVE_ASK} description={ROLE_REMOVE_SAY} okText={REMOVE} cancelText={CANCEL} disabled={locked} onConfirm={() => act.mutate(() => removeRole(r.id))}>
                    <Button size="small" danger disabled={locked} data-testid={`admin-role-remove-${r.id}`}>
                      {REMOVE}
                    </Button>
                  </Popconfirm>
                ),
              },
            ]}
          />
          <Card size="small">
            <Space wrap align="start">
              <Input aria-label={ROLE_NAME} placeholder={ROLE_NAME} style={{ width: 220 }} disabled={locked} value={role.name} onChange={(e) => setRole({ ...role, name: e.target.value })} data-testid="admin-role-name" />
              <Select<string[]>
                mode="multiple"
                aria-label={ROLE_STEPS}
                placeholder={ROLE_STEPS}
                style={{ minWidth: 360, maxWidth: 620 }}
                disabled={locked}
                value={role.steps}
                options={steps}
                onChange={(keys) => setRole({ ...role, steps: keys })}
                data-testid="admin-role-steps"
              />
              <Checkbox checked={role.admin} disabled={locked} onChange={(e) => setRole({ ...role, admin: e.target.checked })}>
                {ROLE_ADMIN}
              </Checkbox>
              <Button type="primary" disabled={locked || !roleName || Boolean(roleTaken)} loading={act.isPending} onClick={() => act.mutate(() => addRole({ ...role, name: roleName }))} data-testid="admin-role-add">
                {ROLE_ADD}
              </Button>
            </Space>
            {roleTaken && (
              <div>
                <Typography.Text type="secondary">There is already a role {roleTaken.name}.</Typography.Text>
              </div>
            )}
          </Card>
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
