/** The Data review page's own words; everything about a study is the backend's. */

export const TITLE = 'Data review'
export const LEDE =
  'Is the data right, before anything is computed from it: every animal of the study, the gene expression samples, and which assays hold data for which animals.'

export const CHECKLIST_TITLE = 'What the steps before this one settled'
export const GROUPS_TITLE = 'The animals, by group'
export const GROUPS_WHY = "The study's animals as its workbooks name them, by exposure group and sex."
export const GROUPS_WHY_NO_WORKBOOK =
  "No workbook of the study names its animals, so an animal here is one that has data in any assay but gene expression."
export const ASSAYS_TITLE = 'Which animals have data, by assay'
export const ASSAYS_WHY =
  'For each assay, the animals with data in each group beside the size of the group. An assay run on one set of animals alone reads as that in its last column.'
export const ANIMALS_TITLE = 'Every animal'
export const ANIMALS_WHY = 'One row per animal: its group, its set, and whether each assay holds data for it.'
export const PROBLEMS_TITLE = 'Animals the files disagree about'
export const LEFT_OUT_TITLE = "Values left out of the analysis by the study's own package"
export const LEFT_OUT_WHY =
  'Each is named by a file of the study, with its reason. Nothing is left out by the application, and no test decides which value is an outlier.'
export const SAMPLES_TITLE = 'Gene expression samples not traced to an animal'
export const NOT_ACCOUNTED = 'Combine the files first: the animals are accounted for when the files are combined.'

export const STATE_WORDS: Record<'ok' | 'attention' | 'not_yet', { label: string; color: string }> = {
  ok: { label: 'Settled', color: 'green' },
  attention: { label: 'Look', color: 'gold' },
  not_yet: { label: 'Not done yet', color: 'default' },
}

export function doseWords(doseKey: string, unit: string | null): string {
  return unit ? `${doseKey} ${unit}` : doseKey
}
