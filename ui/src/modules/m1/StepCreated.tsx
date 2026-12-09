import { ArrowRightOutlined } from '@ant-design/icons'
import { Button, Result, Space, Spin } from 'antd'
import { Link, useLocation } from 'react-router'
import type { StudyDetail, StudyRow } from '../../api/types'
import { moduleById, moduleRoute, studyRoute } from '../../kit/modules'
import { Refusal } from '../../kit/Refusal'
import { useStudyDetail } from './queries'
import { kindLabel } from './words'

function StepCreated({ row, formatTitle }: { row: StudyRow; formatTitle: string | null }) {
  const next = row.stands.next
  const m = moduleById(next?.fix)
  const to = m ? (m.id === 'M1' ? studyRoute(row.id) : moduleRoute(m.id, row.id)) : undefined
  return (
    <Result
      status="success"
      title={
        row.identity.name
          ? `Study ${row.id} created: ${row.identity.name}${row.identity.casrn ? ` (${row.identity.casrn})` : ''}`
          : `Study ${row.id} created, with its chemical pending`
      }
      subTitle={
        <Space orientation="vertical" size={2}>
          {!row.identity.name && (
            <span data-testid="created-pending">
              Its name and CAS number show as "[name pending]" and "[CASRN pending]" until the chemical is looked up from
              the study's page.
            </span>
          )}
          {row.identity.name && !row.identity.casrn && (
            <span data-testid="created-casrn-pending">Its CAS number shows as "[CASRN pending]" until it is added.</span>
          )}
          {formatTitle && <span>It will be written in {formatTitle.replace(/^The /, 'the ')}.</span>}
          {row.relations.members.length > 0 && (
            <span data-testid="created-members">
              It is a report over {row.relations.members.length} studies, created with it:{' '}
              {row.relations.members.map((one, i) => (
                <span key={one.id}>
                  {i > 0 && ', '}
                  <Link to={studyRoute(one.id)}>{one.id}</Link>
                </span>
              ))}
              . Each takes its own files and is prepared on its own pages.
            </span>
          )}
          <span>
            Where it stands: {row.stands.say} ({kindLabel(row)}).
          </span>
        </Space>
      }
      extra={[
        next && to ? (
          <Link key="next" to={to}>
            <Button type="primary" icon={<ArrowRightOutlined />} iconPlacement="end">
              {next.say}
            </Button>
          </Link>
        ) : (
          <Link key="open" to={studyRoute(row.id)}>
            <Button type="primary">Open the study</Button>
          </Link>
        ),
        <Link key="list" to="/studies">
          <Button>Back to studies</Button>
        </Link>,
      ]}
    />
  )
}

/** What the create hands the success view, so it shows at once (the address alone is enough: it re-reads). */
export interface CreatedState {
  created?: { row: StudyRow; formatTitle: string }
}

/**
 * Step 3, at its own address (`/studies/new?created=<id>`): the study as the
 * backend now serves it. Reached only by a create, which replaced the form's
 * place in the history with the list: Back goes to the studies, and neither
 * Back, Forward nor a reload brings the filled-in form back.
 */
export function CreatedView({ id }: { id: string }) {
  const handed = (useLocation().state as CreatedState | null)?.created
  const detail = useStudyDetail(id)
  const d: StudyDetail | undefined = detail.data
  if (d) return <StepCreated row={d} formatTitle={d.detail.format?.title ?? d.format?.title ?? null} />
  if (handed && handed.row.id === id) return <StepCreated row={handed.row} formatTitle={handed.formatTitle} />
  if (detail.error) {
    return (
      <Refusal
        error={detail.error}
        title="The new study could not be read"
        action={
          <Link to="/studies">
            <Button>Back to studies</Button>
          </Link>
        }
      />
    )
  }
  return <Spin description="Reading the new study" />
}
