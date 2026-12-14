import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button, Input, Modal, Select, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import type { ApiError } from '../../api/errors'
import { addPerson, type Person } from '../../api/people'
import { askLater, whoIAm } from '../../api/whoIAm'
import { Refusal } from '../../kit/Refusal'
import { PEOPLE_KEY, usePeople } from './queries'
import { ASK_ADD, ASK_FIRST, ASK_LEDE, ASK_NAME, ASK_NEW, ASK_NOT_NOW, ASK_PICK, ASK_PICK_HINT, ASK_TITLE, ASK_USE, NOBODY, PEOPLE_LINK, WORKING_AS } from './words'

/**
 * The header's "Working as": the person this browser acts as. Picking a name re-reads everything,
 * since every answer may say who is acting.
 *
 * While no name is picked in this browser the person is asked who they are:
 * their name is chosen from the list, or typed and added to it. "Not now"
 * holds for the rest of the day, in every tab, so the question does not come
 * back with every page.
 */

function same(a: string, b: string): boolean {
  return a.trim().replace(/\s+/g, ' ').toLowerCase() === b.trim().replace(/\s+/g, ' ').toLowerCase()
}

function Ask({ people, onPicked, onLater }: { people: Person[]; onPicked: (id: string) => void; onLater: () => void }) {
  const client = useQueryClient()
  // a name picked from the list, or a name typed because it is not there
  const [chosen, setChosen] = useState<string | null>(null)
  const [name, setName] = useState('')
  const typed = name.trim()
  // a typed name that is on the list after all is that person, never a second entry
  const known = typed ? people.find((p) => same(p.name, name)) : undefined
  const add = useMutation<{ person: Person }, ApiError, string>({
    mutationFn: (n) => addPerson(n),
    onSuccess: async (made) => {
      await client.invalidateQueries({ queryKey: PEOPLE_KEY })
      onPicked(made.person.id)
    },
  })
  const who = known?.id ?? (typed ? null : chosen)
  const go = () => {
    if (who) onPicked(who)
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
          <Button type="primary" disabled={!who && !typed} loading={add.isPending} onClick={go} data-testid="ask-go">
            {who || !typed ? ASK_USE : ASK_ADD}
          </Button>
        </Space>
      }
    >
      <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid="ask-who">
        <Typography.Paragraph style={{ margin: 0 }}>{ASK_LEDE}</Typography.Paragraph>
        {people.length > 0 && (
          <>
            <Typography.Text strong>{ASK_PICK}</Typography.Text>
            <Select<string>
              aria-label={ASK_PICK}
              placeholder={ASK_PICK_HINT}
              style={{ width: '100%' }}
              showSearch={{ optionFilterProp: 'label' }}
              allowClear
              value={known?.id ?? chosen}
              onChange={(id) => {
                setChosen(id ?? null)
                setName('')
              }}
              options={people.map((p) => ({ value: p.id, label: p.name }))}
              data-testid="ask-pick"
            />
          </>
        )}
        <Typography.Text strong>{people.length > 0 ? ASK_NEW : ASK_FIRST}</Typography.Text>
        <Input
          aria-label={ASK_NAME}
          placeholder={ASK_NAME}
          value={name}
          onChange={(e) => setName(e.target.value)}
          onPressEnter={go}
          data-testid="ask-name"
        />
        {typed && (
          <Typography.Text type="secondary" data-testid="ask-says">
            {known
              ? `${known.name} is already on the list: the name is used as it is, and nothing is added.`
              : `“${typed}” is not on the list yet: it is added, and can then be picked by this name from any browser.`}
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
  const [later, setLaterState] = useState(() => askLater.holds())
  const setLater = (on: boolean) => {
    askLater.set(on)
    setLaterState(on)
  }
  if (!people.data) return null
  const active = people.data.people.filter((p) => p.active !== false)
  // a name that is no longer on the list is nobody
  const value = active.some((p) => p.id === picked) ? picked : null
  const pick = (id: string | null) => {
    whoIAm.set(id)
    if (id) askLater.set(false)
    setPicked(id)
    void client.invalidateQueries()
  }
  return (
    <Space size="small" data-testid="who-am-i">
      <Typography.Text type="secondary">{WORKING_AS}</Typography.Text>
      <Select<string>
        id="working-as"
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
