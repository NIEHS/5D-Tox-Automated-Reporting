import { Modal, Radio, Select, Space, Tour, Typography } from 'antd'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router'
import type { StudyRow } from '../../api/types'
import { useStudies } from '../m1/queries'
import { TOURS, stopsFor } from './stops'
import { TourContext, WAIT_FOR_CONTROL, studyOfPath } from './tourContext'
import { StopBody } from './StopBody'
import { sideOf } from './digression'
import { find } from './findControl'

/**
 * The tour: in workflow order, one control at a time is highlighted and
 * explained. It goes to each stop's page, waits for the control to be there,
 * and points at it; a control the study does not show as it stands is said to
 * be absent, and the page's menu entry is pointed at instead. The tour only
 * looks: it presses nothing.
 */

/** The studies a tour can walk through: not a published book's content. */
function candidates(rows: StudyRow[]): StudyRow[] {
  return rows.filter((r) => r.kind !== 'companion')
}

/** A hands-on stop: the explanation at the right edge (or the lower left), scrolling in itself, so the page under it can be used. */
const DOCKED = `
.tour-docked.ant-tour { position: fixed !important; inset: 72px 16px auto auto !important; transform: none !important; width: 430px !important; max-width: 430px !important; }
.tour-docked.tour-docked-left.ant-tour { inset: auto auto 16px 16px !important; }
.tour-docked .ant-tour-arrow { display: none !important; }
.tour-docked.ant-tour-mask { pointer-events: none !important; }
[data-tour-marked] { outline: 3px solid #722ed1; outline-offset: 4px; }
`

/**
 * Scrolling during the tour. A long explanation scrolls in itself, whatever
 * the stop, so it never runs off the window. And the page stays scrollable:
 * the tour component locks the page's scrolling while a stop is shown, which
 * leaves a long list on the page (a section's sources) out of reach. At a
 * stop that dims the page the highlighted control is still kept in view by
 * the component; a hands-on stop leaves the page entirely free.
 */
const SCROLLS = `
html body { overflow-y: auto !important; width: auto !important; }
.ant-tour .ant-tour-description { max-height: calc(100vh - 240px); overflow-y: auto; overscroll-behavior: contain; }
`

export function TourProvider({ children }: { children: ReactNode }) {
  const location = useLocation()
  const navigate = useNavigate()
  const [asking, setAsking] = useState(false)
  const [running, setRunning] = useState(false)
  // the person's choice of study; undefined until one is made (the proposal then stands)
  const [picked, setPicked] = useState<string | null | undefined>(undefined)
  const [openStudy, setOpenStudy] = useState<string | null>(null)
  const [index, setIndex] = useState(0)
  // which tour: the whole workflow, or a short path
  const [tourId, setTourId] = useState('workflow')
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
  const stops = useMemo(() => stopsFor(studyId, tourId), [studyId, tourId])
  const stop = stops[index]

  // a hands-on stop marks its control itself, since nothing is dimmed around it
  const marked = stop?.handsOn && found?.index === index && !found.missing ? found.el : null
  useEffect(() => {
    if (!marked) return
    marked.setAttribute('data-tour-marked', '')
    marked.scrollIntoView?.({ block: 'center' })
    return () => marked.removeAttribute('data-tour-marked')
  }, [marked])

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
        okButtonProps={{ disabled: studies.isPending || stops.length === 0 }}
        onOk={start}
        onCancel={() => setAsking(false)}
        destroyOnHidden
      >
        <Space orientation="vertical" size="small" style={{ width: '100%' }}>
          <Typography.Paragraph style={{ margin: 0 }}>
            The tour goes through the pages of one study in workflow order and explains one control at each stop. It only looks: nothing in the
            study is changed.
          </Typography.Paragraph>
          <Typography.Text strong>Which tour</Typography.Text>
          <Radio.Group
            aria-label="Which tour"
            value={tourId}
            onChange={(e) => setTourId(String(e.target.value))}
            style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
            options={TOURS.map((c) => ({
              value: c.id,
              label: (
                <span data-testid={`tour-choice-${c.id}`}>
                  {c.title}{' '}
                  <Typography.Text type="secondary">
                    ({stopsFor(studyId ?? 'a study', c.id).length} stops) {c.about}
                  </Typography.Text>
                </span>
              ),
            }))}
          />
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
              : tourId === 'workflow'
                ? 'Without a study the tour covers the first pages only: the steps, and creating a study.'
                : 'This tour is of a study’s pages: a study is chosen first.'}
          </Typography.Text>
        </Space>
      </Modal>
      {running && <style>{SCROLLS}</style>}
      {stop?.handsOn && <style>{DOCKED}</style>}
      <Tour
        rootClassName={stop?.handsOn ? (stop.dock === 'left' ? 'tour-docked tour-docked-left' : 'tour-docked') : undefined}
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
            <StopBody
              stop={s}
              missing={i === index && Boolean(found?.missing) && s.targets.length > 0}
              report={s.ofReport ? reportId : null}
              side={sideOf(stops, i)}
              onSkip={(to) => {
                setFound(null)
                setIndex(to)
              }}
            />
          ),
          target: i === index && found?.index === index ? found.el : null,
          // a hands-on stop leaves the page free: the explanation is docked at the side and the control is outlined
          ...(s.handsOn ? { mask: false, target: null } : {}),
          nextButtonProps: { children: 'Next' },
          prevButtonProps: { children: 'Back' },
        }))}
      />
    </TourContext.Provider>
  )
}
