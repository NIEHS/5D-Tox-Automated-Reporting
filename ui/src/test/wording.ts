import { describe, expect, it } from 'vitest'

/**
 * The wording rules for text the study team reads (spec §5), checked on a
 * module's own source so that a string no test happens to render is covered
 * too:
 *
 *   - nobody is addressed directly;
 *   - the spelling is American;
 *   - the interface is never called by the word the lint rule also refuses.
 *
 * A module's `wording.test.ts` passes its sources (a literal
 * `import.meta.glob`, which the bundler needs to see in the test file) and
 * the files that must be among them, so that a renamed or moved file cannot
 * quietly leave the check.
 */

const SECOND_PERSON = /\b(you|your|yours|yourself)\b/i
// As tests/unit/test_api_guide.py checks the API page's guide.
const BRITISH =
  /\b(\w*colour\w*|\w*behaviour\w*|\w*favour\w*|\w*(?:organi|summari|recogni|normali|categori|standardi|materiali|optimi|minimi|customi|finali|initiali|visuali|prioriti|harmoni|utili|characteri|speciali|generali|synchroni|authori|digiti|randomi)s(?:e[ds]?|ing|ation\w*)|analysed?|emphasise[ds]?|modell(?:ed|ing)|labell(?:ed|ing)|cent(?:re|red)|programme|licence|catalogue[ds]?|grey)\b/i
// The word is put together here so that this file does not itself contain it.
const THE_WORD = ['wiz', 'ard'].join('')
const NAMED = new RegExp(THE_WORD, 'i')

const RULES = [
  [SECOND_PERSON, 'addresses the reader'],
  [BRITISH, 'British spelling'],
  [NAMED, `says "${THE_WORD}"`],
] as const

/** The first rule a text breaks, in words, or null. */
export function wordingProblem(text: string): string | null {
  for (const [rule, what] of RULES) {
    const found = rule.exec(text)
    if (found) return `${what} (${found[0]})`
  }
  return null
}

/** Whether a text breaks a rule: for served and hand-made texts, checked one by one. */
export const breaksWording = (text: string): boolean => wordingProblem(text) !== null

/** Every line of a source that breaks a rule, as "line n: what (the word)". */
export function wordingProblems(source: string): string[] {
  const problems: string[] = []
  source.split('\n').forEach((line, i) => {
    const problem = wordingProblem(line)
    if (problem) problems.push(`line ${i + 1}: ${problem}`)
  })
  return problems
}

/** A source without its comments and its import lines: what a person can come to see. */
export function visibleText(source: string): string {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, ' ')
    .replace(/(^|[^:'"`])\/\/.*$/gm, '$1')
    .replace(/^import .*$/gm, ' ')
}

const isTest = (path: string) => /\.test\.tsx?$/.test(path) || path.endsWith('/testing.ts')

interface WordingOptions {
  /**
   * Leave comments and import lines out of the check. For a module whose
   * comments must quote what they describe (a served text, a file's name).
   */
  visibleOnly?: boolean
}

/**
 * The wording test of one module. `sources`: path to raw text, as
 * `import.meta.glob(…, { query: '?raw', import: 'default', eager: true })`
 * gives them; test files among them are left out. `covers`: files that must
 * be among the sources.
 */
export function describeWording(
  name: string,
  sources: Record<string, unknown>,
  covers: readonly string[],
  { visibleOnly = false }: WordingOptions = {},
): void {
  const pages = Object.entries(sources as Record<string, string>)
    .filter(([path]) => !isTest(path))
    .map(([path, text]) => [path, visibleOnly ? visibleText(text) : text] as const)

  describe(`the wording of ${name}`, () => {
    it('covers the source it is meant to', () => {
      expect(pages.map(([path]) => path)).toEqual(expect.arrayContaining([...covers]))
    })

    it.each(pages)('%s addresses nobody and is American', (_path, text) => {
      expect(wordingProblems(text)).toEqual([])
    })
  })
}
