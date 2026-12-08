import { useMutation, useQueryClient } from '@tanstack/react-query'
import { AutoComplete, Button, Modal, Select, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import type { ApiError } from '../../api/errors'
import { addPerson, type Person } from '../../api/people'
import { whoIAm } from '../../api/whoIAm'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY, usePeople } from './queries'
import { ASK_ADD, ASK_LEDE, ASK_NAME, ASK_NOT_NOW, ASK_ON_LIST, ASK_TITLE, ASK_USE, NOBODY, PEOPLE_LINK, WORKING_AS } from './words'

/**
 * The header's "Working as": the person this browser acts as. Shown only
 * where the server keeps track of people. Picking a name re-reads everything,
 * since every answer may say who is acting.
 *
 * On first use (no name picked in this browser) the person is asked who they
 * are: their name is chosen from the list, or typed and added to it.
 */

function same(a: string, b: string): boolean {
  return a.trim().replace(/\s+/g, ' ').toLowerCase() === b.trim().replace(/\s+/g, ' ').toLowerCase()
}

function Ask({ people, onPicked, onLater }: { people: Person[]; onPicked: (id: string) => void; onLater: () => void }) {
  const client = useQueryClient()
  const [name, setName] = useState('')
  const known = people.find((p) => same(p.name, name))
  const add = useMutation<{ person: Person }, ApiError, string>({
    mutationFn: (n) => addPerson(n),
    onSuccess: async (made) => {
      await client.invalidateQueries({ queryKey: PEOPLE_KEY })
      onPicked(made.person.id)
    },
  })
  const typed = name.trim()
  const go = () => {
    if (known) onPicked(known.id)
    else if (typed) add.mutate(typed)
  }
  return (
    <Modal
      open
      title={ASK_TITLE}
      onCancel={onLater}
      maskClosable={false}
      footer={
        <Space>
          <Button onClick={onLater} data-testid="ask-later">
            {ASK_NOT_NOW}
          </Button>
          <Button type="primary" disabled={!typed} loading={add.isPending} onClick={go} data-testid="ask-go">
            {known || !typed ? ASK_USE : ASK_ADD}
          </Button>
        </Space>
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="ask-who">
        <Typography.Paragraph style={{ margin: 0 }}>{ASK_LEDE}</Typography.Paragraph>
        <AutoComplete
          aria-label={ASK_NAME}
          placeholder={ASK_NAME}
          style={{ width: '100%' }}
          value={name}
          onChange={setName}
          // the names already on the list are offered as the person types, so that a name is not added twice
          options={people.map((p) => ({ value: p.name }))}
          showSearch={{ filterOption: (typedSoFar, option) => String(option?.value ?? '').toLowerCase().includes(typedSoFar.trim().toLowerCase()) }}
          data-testid="ask-name"
        />
        {typed && (
          <Typography.Text type="secondary" data-testid="ask-says">
            {known ? ASK_ON_LIST : `“${typed}” is not on the list yet: it is added, and can then be picked by this name from any browser.`}
          </Typography.Text>
        )}
        {add.error && <Refusal error={add.error} />}
      </Space>
    </Modal>
  )
}

export function WhoAmI() {
  const people = usePeople()
  const client = useQueryClient()
  const [picked, setPicked] = useState<string | null>(() => whoIAm.get())
  const [later, setLater] = useState(false)
  if (!people.data?.enabled) return null
  const active = people.data.people.filter((p) => p.active !== false)
  // a name that is no longer on the list is nobody
  const value = active.some((p) => p.id === picked) ? picked : null
  const pick = (id: string | null) => {
    whoIAm.set(id)
    setPicked(id)
    void client.invalidateQueries()
  }
  return (
    <Space size="small" data-testid="who-am-i">
      <Typography.Text type="secondary">{WORKING_AS}</Typography.Text>
      <Select<string>
        aria-label={WORKING_AS}
        size="small"
        allowClear
        placeholder={NOBODY}
        style={{ minWidth: 170 }}
        value={value}
        options={active.map((p) => ({ value: p.id, label: p.name }))}
        onChange={(id) => {
          // clearing the name is a choice: the question is not asked again at once
          if (!id) setLater(true)
          pick(id ?? null)
        }}
      />
      <Link to="/people">{PEOPLE_LINK}</Link>
      {!value && !later && <Ask people={active} onPicked={pick} onLater={() => setLater(true)} />}
    </Space>
  )
}
