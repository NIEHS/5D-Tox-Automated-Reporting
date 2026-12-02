import type { DefinitionChoices } from '../api/types'

/** Every section on offer, in the layout's order. */
function offered(choices: DefinitionChoices) {
  return choices.groups.flatMap((g) => g.sections)
}

/** The sections the backend marks chosen: a report's statement, or the basic layout's own. */
export function sectionsChosen(choices: DefinitionChoices): string[] {
  return offered(choices)
    .filter((s) => s.chosen)
    .map((s) => s.id)
}

/**
 * The sections after one is ticked or unticked, in the layout's order. A part
 * goes with the section it is within: unticking the section unticks its parts,
 * ticking a part ticks its section.
 */
export function sectionsAfter(choices: DefinitionChoices, value: string[], id: string, ticked: boolean): string[] {
  const all = offered(choices)
  const next = new Set(value)
  if (ticked) {
    next.add(id)
    const parent = all.find((s) => s.id === id)?.parent
    if (parent) next.add(parent)
  } else {
    next.delete(id)
    for (const s of all) if (s.parent === id) next.delete(s.id)
  }
  return all.map((s) => s.id).filter((one) => next.has(one))
}
