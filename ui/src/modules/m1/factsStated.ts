import type { CreationFacts, FactsAtCreation as Stated } from '../../api/types'

/** Nothing stated yet. */
export const NO_FACTS: Stated = { species: [], strains: {}, fields: {} }

/** What the species stated make: the words, and the studies created with a report. */
export function coveredBy(dtxsid: string, asked: CreationFacts, stated: Stated): { say: string; members: string[] } {
  const chosen = asked.species.filter((s) => stated.species.includes(s.key))
  if (chosen.length <= 1) {
    const one = chosen[0]
    return {
      say: one ? `One study, the ${one.label.toLowerCase()} study. The study is the report.` : 'No species is stated yet.',
      members: [],
    }
  }
  const members = chosen.map((s) => `${dtxsid}_${s.key}`)
  const names = chosen.map((s) => `a ${s.label.toLowerCase()} study`)
  return {
    say:
      `A report over ${names.slice(0, -1).join(', ')} and ${names[names.length - 1] ?? ''}. Each study is created with ` +
      `the report (${members.join(' and ')}), takes its own files and is prepared on its own pages.`,
    members,
  }
}
