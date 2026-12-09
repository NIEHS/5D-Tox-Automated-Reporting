import { Space, Steps, Typography } from 'antd'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { CreationCheck, StudyRow } from '../../api/types'
import { StepConfirm } from './StepConfirm'
import { type CreatedState, CreatedView } from './StepCreated'
import { StepId } from './StepId'

/**
 * S2 New study (M1 spec §3; reordered 2026-12-02): 1 the chemical's DTXSID,
 * the first study fact → 2 the study facts, whose species say what the report
 * covers → 3 the report definition and the confirmation → 4 created. Nothing
 * is written before step 4; reloading
 * returns to step 1 (the steps live only in this page). Whether the id may be
 * used, which chemical it is and which format it brings are the backend's
 * answers; the page only refuses to go on until they are in and confirmed.
 */

export function NewStudy() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const created = params.get('created')
  const [value, setValue] = useState(() => (params.get('dtxsid') ?? '').trim().toUpperCase())
  const [step, setStep] = useState<{ at: 0 } | { at: 1; dtxsid: string; page: 'facts' | 'definition' }>({ at: 0 })

  const onCreated = async (row: StudyRow, format: CreationCheck['format']) => {
    // The form's place in the history becomes the list, and the success view gets its own
    // address: Back from it goes to the studies, and the filled-in form can't be reached again.
    await navigate('/studies', { replace: true })
    // the study's own format once it has one: a definition created with it is not the one its id would bring
    const state: CreatedState = { created: { row, formatTitle: row.format?.title ?? format.title } }
    await navigate(`/studies/new?created=${encodeURIComponent(row.id)}`, { state })
  }

  return (
    <Space orientation="vertical" size="large" style={{ width: '100%' }}>
      <Space orientation="vertical" size={0}>
        <Link to="/studies">← Studies</Link>
        <Typography.Title level={2} style={{ margin: 0 }}>
          New study
        </Typography.Title>
      </Space>
      <Steps
        current={created ? 3 : step.at === 0 ? 0 : step.page === 'facts' ? 1 : 2}
        items={[{ title: "The chemical's DTXSID" }, { title: 'Study facts' }, { title: 'Report definition' }, { title: 'Created' }]}
        style={{ maxWidth: 880 }}
      />
      {created ? (
        <CreatedView id={created} />
      ) : (
        <>
          {step.at === 0 && <StepId value={value} onChange={setValue} onNext={(dtxsid) => setStep({ at: 1, dtxsid, page: 'facts' })} />}
          {step.at === 1 && (
            <StepConfirm
              key={step.dtxsid}
              dtxsid={step.dtxsid}
              page={step.page}
              onPage={(page) => setStep({ at: 1, dtxsid: step.dtxsid, page })}
              onBack={() => setStep({ at: 0 })}
              onCreated={(row, format) => void onCreated(row, format)}
            />
          )}
        </>
      )}
    </Space>
  )
}
