import { useQueryClient } from '@tanstack/react-query'
import { Select, Space, Typography } from 'antd'
import { useState } from 'react'
import { Link } from 'react-router'
import { whoIAm } from '../../api/whoIAm'
import { usePeople } from './queries'
import { NOBODY, PEOPLE_LINK, WORKING_AS } from './words'

/**
 * The header's "Working as": the person this browser acts as. Shown only
 * where the server keeps track of people. Picking a name re-reads everything,
 * since every answer may say who is acting.
 */
export function WhoAmI() {
  const people = usePeople()
  const client = useQueryClient()
  const [picked, setPicked] = useState<string | null>(() => whoIAm.get())
  if (!people.data?.enabled) return null
  const active = people.data.people.filter((p) => p.active !== false)
  // a name that is no longer on the list is nobody
  const value = active.some((p) => p.id === picked) ? picked : null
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
          whoIAm.set(id ?? null)
          setPicked(id ?? null)
          void client.invalidateQueries()
        }}
      />
      <Link to="/people">{PEOPLE_LINK}</Link>
    </Space>
  )
}
