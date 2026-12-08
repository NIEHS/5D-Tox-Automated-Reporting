import type { ComponentType } from 'react'
import { ReviewPage } from '../modules/d1'
import { SetupPage } from '../modules/d5'
import { WritingPage } from '../modules/d2'
import { FilesPage } from '../modules/m2'
import { CombinedData } from '../modules/m3'
import { FactsPage } from '../modules/m4'
import { DefinitionPage, MethodPage } from '../modules/m5'
import { DataReviewPage } from '../modules/m6'
import { ImpactPage } from '../modules/p2'
import { PreviewPage } from '../modules/d3'
import { HandoffPage } from '../modules/d4'
import { BookshelfPage } from '../modules/d6'
import { ProcessPage } from '../modules/p1'
import { ReferencesPage } from '../modules/d7'

/**
 * The modules that are built, by their route segment (kit/modules.ts); any
 * other segment shows the placeholder. The built pages stay under the one
 * `:module` route, so the study's frame still reads which page is open from
 * the route: its header and its menu depend on it.
 */
export const MODULE_PAGES: Record<string, ComponentType> = {
  files: FilesPage, // M2 Study files: bring in, check, say what each one is
  dataset: CombinedData, // M3 Combined data (the demo path's S1)
  facts: FactsPage, // M4 Study facts: filled in; where each comes from
  definition: DefinitionPage, // M7 Report definition: which one, and whether the report follows it as it is revised
  pins: MethodPage, // M5 Analysis method: a person's choice of the method
  'data-review': DataReviewPage, // M6 Data review: the animals, the samples, each assay's coverage; informs, stops nothing
  process: ProcessPage, // P1 Process (the demo path's S2)
  writing: WritingPage, // D2 Written sections and its Citations tab (S3, S4)
  references: ReferencesPage, // D7 Validate the references: a person's verdict on each reference and each sentence citing it (ADR-0043)
  review: ReviewPage, // D1 Review the report: the Bookshelf view, approvals, the Word document (S5)
  setup: SetupPage, // D5 Report setup, first version: who wrote the report and how it is published
  impact: ImpactPage, // P2
  preview: PreviewPage, // D3
  handoff: HandoffPage, // D4
  bookshelf: BookshelfPage, // D6
}

/** Whether the module of this route segment has a page (not the placeholder). */
export function isBuilt(slug: string): boolean {
  return slug in MODULE_PAGES
}
