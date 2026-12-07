import { Alert, Modal, Select, Space, Tour, Typography } from 'antd'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useHref, useLocation, useNavigate } from 'react-router'
import type { StudyRow } from '../../api/types'
import { useStudies } from '../m1/queries'
import { howTopic } from './how'
import { stopsFor, type TourStop } from './stops'
import { TourContext, WAIT_FOR_CONTROL, studyOfPath } from './tourContext'

/**
 * The tour: in workflow order, one control at a time is highlighted and
 * explained. It goes to each stop's page, waits for the control to be there,
 * and points at it; a control the study does not show as it stands is said to
 * be absent, and the page's menu entry is pointed at instead. The tour only
 * looks: it presses nothing.
 */

function visible(el: Element | null): el is HTMLElement {
  if (!(el instanceof HTMLElement)) return false
  // jsdom lays nothing out: every element is taken as visible there
  return el.offsetParent !== null || navigator.userAgent.includes('jsdom')
}

function find(selectors: string[]): HTMLElement | null {
  for (const selector of selectors) {
    const el = document.querySelector(selector)
    if (visible(el)) return el
  }
  return null
}

/** The studies a tour can walk through: not a published book's content. */
function candidates(rows: StudyRow[]): StudyRow[] {
  return rows.filter((r) => r.kind !== 'companion')
}

function StopBody({ stop, missing, report }: { stop: TourStop; missing: boolean; report?: string | null }) {
  const base = useHref('/how')
  return (
    <Space orientation="vertical" size="small" style={{ width: '100%' }} data-testid={`tour-stop-${stop.id}`}>
      {stop.text.map((p) => (
        <Typography.Paragraph key={p} style={{ margin: 0 }}>
          {p}
        </Typography.Paragraph>
      ))}
      {report && (
        <Typography.Text type="secondary" data-testid="tour-of-report">
          This page is the report’s, {report}: a report over several studies is reviewed, checked and presented as one.
        </Typography.Text>
      )}
      {missing && (
        <Alert
          type="info"
          showIcon
          data-testid="tour-control-absent"
          title="The control this stop describes is not on the page for this study as it stands."
          description={stop.whenMissing}
        />
      )}
      {stop.topics.length > 0 && (
        <div>
          <Typography.Text strong>How the software does this</Typography.Text>
          <ul style={{ margin: '4px 0 0', paddingInlineStart: 18 }}>
            {stop.topics.map((slug) => {
              const topic = howTopic(slug)
              return topic ? (
                <li key={slug}>
                  <a href={`${base}/${slug}`} target="_blank" rel="noopener noreferrer">
                    {topic.title}
                  </a>
                </li>
              ) : null
            })}
          </ul>
        </div>
      )}
    </Space>
  )
}

export function TourProvider({ children }: { children: ReactNode }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [running, setRunning] = useState(false)
  // the person's choice of study; undefined until one is made (the proposal then stands)
  const [picked, setPicked] = useState<string | null | undefined>(undefined)
  const [openStudy, setOpenStudy] = useState<string | null>(null)
  const [index, setIndex] = useState(0)
  // the control found for the stop at `index`: null while the page is still being read
  const [found, setFound] = useState<{ index: number; el: HTMLElement | null; missing: boolean } | null>(null)
  // the studies are asked for only once the tour is opened
  const studies = useStudies(asking || running)
  const rows = useMemo(() => {
    const list = studies.data
    if (!list) return []
    return candidates([...list.chemicals.flatMap((c) => c.sessions), ...list.unassigned])
  }, [studies.data])
  // proposed: the open study, else one that has been analyzed, else the first there is
  const proposed = openStudy ?? rows.find((r) => r.processed && r.kind !== 'report')?.id ?? rows[0]?.id ?? null
  const studyId = picked === undefined ? proposed : picked
  // the report the study belongs to: the pages of the report are the report's
  const reportId = rows.find((r) => r.id === studyId)?.relations?.parent ?? null
  const stops = useMemo(() => stopsFor(studyId), [studyId])
  const stop = stops[index]

  const begin = () => {
    setOpenStudy(studyOfPath(location.pathname))
    setPicked(undefined)
    setAsking(true)
  }
  const start = () => {
    setAsking(false)
    setPicked(studyId) // the study stays the one chosen, wherever the tour goes
    setIndex(0)
    setFound(null)
    setRunning(true)
  }
  const end = () => {
    setRunning(false)
    setFound(null)
  }

  // Go to the stop's page, then wait for its control.
  useEffect(() => {
    if (!running || !stop) return
    const want = stop.route?.(studyId, reportId)
    if (want && location.pathname + location.search !== want) {
      void navigate(want)
      return
    }
    let timer: ReturnType<typeof setTimeout> | undefined
    const since = Date.now()
    const look = () => {
      const el = find(stop.targets)
      if (el || Date.now() - since >= WAIT_FOR_CONTROL) {
        const fallback = el ?? (stop.menu ? find([`[data-tour="menu-${stop.menu}"]`]) : null)
        setFound({ index, el: fallback, missing: !el })
      } else {
        timer = setTimeout(look, 150)
      }
    }
    look()
    return () => clearTimeout(timer)
  }, [running, stop, index, studyId, reportId, location.pathname, location.search, navigate])

  const ready = running && found?.index === index
  return (
    <TourContext.Provider value={{ begin, running }}>
      {children}
      <Modal
        open={asking}
        title="A tour of the workflow"
        okText="Start the tour"
        okButtonProps={{ disabled: studies.isPending }}
        onOk={start}
        onCancel={() => setAsking(false)}
        destroyOnHidden
      >
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Paragraph style={{ margin: 0 }}>
            The tour goes through the pages of one study in workflow order and explains one control at each stop. It only looks: nothing in the
            study is changed.
          </Typography.Paragraph>
          <Typography.Text strong>The study to walk through</Typography.Text>
          <Select
            aria-label="The study to walk through"
            style={{ width: '100%' }}
            loading={studies.isPending}
            placeholder={rows.length ? 'Choose a study' : 'There is no study yet'}
            value={studyId ?? undefined}
            onChange={(value) => setPicked(value ?? null)}
            allowClear
            options={rows.map((r) => ({
              value: r.id,
              label: `${r.id}${r.identity?.name ? ` (${r.identity.name})` : ''}${r.processed ? '' : ', not analyzed yet'}`,
            }))}
          />
          <Typography.Text type="secondary">
            {studyId
              ? 'A study that has been analyzed shows the most: controls of later steps are absent until the earlier steps are done, and the tour says so where that is the case.'
              : 'Without a study the tour covers the first pages only: the steps, and creating a study.'}
          </Typography.Text>
        </Space>
      </Modal>
      <Tour
        open={ready}
        current={index}
        onChange={(next) => {
          setFound(null)
          setIndex(next)
        }}
        onClose={end}
        onFinish={end}
        indicatorsRender={(current, total) => <span data-testid="tour-count">{`Stop ${current + 1} of ${total}`}</span>}
        steps={stops.map((s, i) => ({
          title: s.title,
          description: (
            <StopBody stop={s} missing={i === index && Boolean(found?.missing) && s.targets.length > 0} report={s.ofReport ? reportId : null} />
          ),
          target: i === index && found?.index === index ? found.el : null,
          nextButtonProps: { children: 'Next' },
          prevButtonProps: { children: 'Back' },
        }))}
      />
    </TourContext.Provider>
  )
}
