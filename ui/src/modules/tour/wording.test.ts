import { describe, expect, it } from 'vitest'
import { MODULES } from '../../kit/modules'
import { HOW_TOPICS, howTopic } from './how'
import { TOUR_STOPS, stopsFor } from './stops'

/**
 * The tour's text is for the study team: nobody is addressed directly and the
 * spelling is American (as every page's wording test checks). And the tour's
 * data holds together: every stop explains itself further, every link leads
 * somewhere, and the stops follow the workflow's order.
 */

const sources = import.meta.glob<string>('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })
const SECOND_PERSON = /\b(you|your|yours|yourself)\b/i
const BRITISH = /\b(\w*colour\w*|\w*behaviour\w*|\w*favour\w*|\w*(?:organi|summari|recogni|normali|categori|standardi|finali|visuali|utili|characteri)s(?:e|ed|es|ing|ation)\w*|analysed?|labelled|modelled|cancelled|centre|defence|licence)\b/i
const pages = Object.entries(sources).filter(([path]) => !/\.test\.tsx?$/.test(path))

describe('the wording of the tour', () => {
  it('covers the stops and the explanations', () => {
    const names = pages.map(([path]) => path)
    expect(names).toEqual(expect.arrayContaining(['./stops.ts', './how.ts', './TourProvider.tsx', './HowPages.tsx']))
  })

  it.each(pages)('%s addresses nobody and is American', (_path, text) => {
    const problems: string[] = []
    text.split('\n').forEach((line, i) => {
      for (const [rule, what] of [
        [SECOND_PERSON, 'addresses the reader'],
        [BRITISH, 'British spelling'],
      ] as const) {
        const m = rule.exec(line)
        if (m) problems.push(`line ${i + 1}: ${what} (${m[0]})`)
      }
    })
    expect(problems).toEqual([])
  })
})

describe('the tour’s stops and explanations hold together', () => {
  it('names each stop once, and every stop but the last links to an explanation that exists', () => {
    const ids = TOUR_STOPS.map((s) => s.id)
    expect(new Set(ids).size).toBe(ids.length)
    for (const stop of TOUR_STOPS) {
      for (const slug of stop.topics) expect(howTopic(slug), `${stop.id} → ${slug}`).toBeDefined()
      if (stop.id !== 'end') expect(stop.topics.length, stop.id).toBeGreaterThan(0)
      expect(stop.text.length, stop.id).toBeGreaterThan(0)
    }
  })

  it('visits the study’s pages in the order of the workflow, and every page that is built', () => {
    const order = MODULES.filter((m) => m.slug).map((m) => m.slug)
    const visited = TOUR_STOPS.filter((s) => s.menu && s.menu !== 'overview' && s.menu !== 'people').map((s) => s.menu as string)
    const first = [...new Set(visited)]
    expect(first).toEqual(order)
  })

  it('explains every topic somewhere, and its related topics exist', () => {
    const slugs = HOW_TOPICS.map((t) => t.slug)
    expect(new Set(slugs).size).toBe(slugs.length)
    const linked = new Set(TOUR_STOPS.flatMap((s) => s.topics))
    for (const topic of HOW_TOPICS) {
      expect(linked.has(topic.slug), topic.slug).toBe(true)
      for (const other of topic.seeAlso ?? []) expect(howTopic(other), `${topic.slug} → ${other}`).toBeDefined()
      expect(topic.sections.length, topic.slug).toBeGreaterThan(1)
    }
  })

  it('leaves the study’s pages out when there is no study to walk through', () => {
    expect(stopsFor(null).map((s) => s.id)).toEqual(['welcome', 'who', 'steps', 'new-study', 'end'])
    expect(stopsFor('DTXSID1').length).toBe(TOUR_STOPS.length)
  })
})
