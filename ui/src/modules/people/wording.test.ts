import { describe, expect, it } from 'vitest'




/** The pages are for the study team: nobody is addressed directly and the spelling is American. */

const sources = import.meta.glob<string>('./*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })
const SECOND_PERSON = /\b(you|your|yours|yourself)\b/i
const BRITISH = /\b(\w*colour\w*|\w*behaviour\w*|\w*favour\w*|\w*(?:organi|summari|recogni|normali|categori|standardi|finali|visuali|utili|characteri)s(?:e|ed|es|ing|ation)\w*|analysed?|labelled|modelled|cancelled|centre|defence|licence)\b/i
const pages = Object.entries(sources).filter(([path]) => !/\.test\.tsx?$/.test(path))

describe('the wording of the people pages', () => {
  it('covers the page and its words', () => {
    const names = pages.map(([path]) => path)
    expect(names).toEqual(expect.arrayContaining(['./PeoplePage.tsx', './WhoDoesWhat.tsx', './WhoAmI.tsx', './words.ts']))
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

