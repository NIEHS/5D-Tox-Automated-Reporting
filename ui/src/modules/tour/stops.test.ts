import { describe, expect, it } from 'vitest'
import { HOW_TOPICS } from './how'
import { TOUR_STOPS, stopsFor } from './stops'

/** The stops as a list: where each goes, and which explanation each points at. */

describe("the tour's stops", () => {
  it("sends the report's pages to the report of a study that is part of one", () => {
    const ofReport = TOUR_STOPS.filter((s) => s.ofReport)
    expect(ofReport.filter((s) => !s.digression).map((s) => s.id)).toEqual(['citation-check', 'setup', 'review', 'publishing', 'preview', 'handoff', 'bookshelf'])
    for (const stop of ofReport) {
      expect(stop.route?.('X_rat', 'X')).toMatch(/^\/studies\/X\//)
      // a study that is its own report keeps its own pages
      expect(stop.route?.('X', null)).toMatch(/^\/studies\/X\//)
    }
    // the study's own pages stay the study's
    const facts = TOUR_STOPS.find((s) => s.id === 'facts')
    expect(facts?.route?.('X_rat', 'X')).toBe('/studies/X_rat/facts')
  })

  it('points every stop at an explanation there is, and uses every explanation', () => {
    const slugs = new Set(HOW_TOPICS.map((topic) => topic.slug))
    const used = new Set<string>()
    for (const stop of TOUR_STOPS) {
      // the last stop points at the list of explanations itself
      if (stop.id !== 'end') expect(stop.topics.length, stop.id).toBeGreaterThan(0)
      for (const slug of stop.topics) {
        expect(slugs.has(slug), `${stop.id} -> ${slug}`).toBe(true)
        used.add(slug)
      }
    }
    expect([...slugs].filter((slug) => !used.has(slug))).toEqual([])
  })

  it('makes its digression on validating a reference right after the citation check, in one run', () => {
    const ids = TOUR_STOPS.map((s) => s.id)
    const side = TOUR_STOPS.filter((s) => s.digression)
    expect(side.map((s) => s.id)).toEqual(['ref-start', 'ref-list', 'ref-identity', 'ref-use', 'ref-support', 'ref-verdicts', 'ref-models', 'ref-repair'])
    expect(new Set(side.map((s) => s.digression)).size).toBe(1)
    expect(ids.indexOf('ref-start')).toBe(ids.indexOf('citation-check') + 1)
    expect(ids.indexOf('setup')).toBe(ids.indexOf('ref-repair') + 1)
    for (const stop of side) expect(stop.topics[0]).toBe('validating-a-reference')
  })

  it('leaves out the stops that need a study when none is chosen', () => {
    expect(stopsFor(null).every((s) => !s.needsStudy)).toBe(true)
    expect(stopsFor('X')).toHaveLength(TOUR_STOPS.length)
  })
})
