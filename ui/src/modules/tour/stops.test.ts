import { describe, expect, it } from 'vitest'
import { HOW_TOPICS } from './how'
import { TOUR_STOPS, stopsFor } from './stops'

/** The stops as a list: where each goes, and which explanation each points at. */

describe("the tour's stops", () => {
  it("sends the report's pages to the report of a study that is part of one", () => {
    const ofReport = TOUR_STOPS.filter((s) => s.ofReport)
    expect(ofReport.map((s) => s.id)).toEqual(['citation-check', 'setup', 'review', 'publishing', 'preview', 'handoff', 'bookshelf'])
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

  it('leaves out the stops that need a study when none is chosen', () => {
    expect(stopsFor(null).every((s) => !s.needsStudy)).toBe(true)
    expect(stopsFor('X')).toHaveLength(TOUR_STOPS.length)
  })
})
