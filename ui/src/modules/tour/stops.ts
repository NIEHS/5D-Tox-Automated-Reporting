/**
 * The tour's stops, in workflow order. Each stop names the page it is on, the
 * control it points at (the first of `targets` that is on the page), what to
 * say about it, and the "How it works" topics that explain it further.
 *
 * A control is shown or not by the study's own state, so a stop whose control
 * is not on the page falls back to the page's entry in the study's menu and
 * says why the control may be absent (`whenMissing`).
 *
 * The text is for the study team: nobody is addressed directly and the
 * spelling is American (wording.test.ts).
 */

export interface TourStop {
  id: string
  title: string
  /** the explanation, a paragraph each */
  text: string[]
  /** the page, inside the app; undefined: stay where the tour is */
  route?: (studyId: string | null, reportId?: string | null) => string | undefined
  /** true: the stop is of a study's page, and is left out when the tour has no study */
  needsStudy?: boolean
  /** CSS selectors of the control, in order of preference */
  targets: string[]
  /** the route segment of the page, for the menu entry the stop falls back to */
  menu?: string
  /** true: the page is the report's; for a study of a report over several studies the tour goes to its report */
  ofReport?: boolean
  /** the name of the digression the stop is part of: a side path that can be skipped as a whole */
  digression?: string
  /** true: the page stays usable while the stop is shown: nothing is dimmed, the explanation is docked at the side and the control is outlined */
  handsOn?: boolean
  /** why the control may not be on the page */
  whenMissing?: string
  /** "How it works" topics, by slug */
  topics: string[]
}

const path = (id: string, slug: string, query: string) => `/studies/${encodeURIComponent(id)}${slug ? `/${slug}` : ''}${query}`
/** a page of the study */
const study = (slug: string, query = '') => (id: string | null) => (id ? path(id, slug, query) : undefined)
/** a page of the study's report (the study itself when it is its own report) */
const report = (slug: string, query = '') => (id: string | null, reportId?: string | null) => (reportId ?? id ? path((reportId ?? id) as string, slug, query) : undefined)
const t = (id: string) => `[data-testid="${id}"]`
const tour = (id: string) => `[data-tour="${id}"]`

export const TOUR_STOPS: readonly TourStop[] = [
  {
    id: 'welcome',
    title: 'A tour of the workflow, in order',
    text: [
      'This tour goes through the steps of making a report in the order they are done: from a study’s files to the finished document. At each stop one control is highlighted and explained.',
      'Each stop links to a longer explanation of how the software accomplishes that step: what it reads, what it checks, what it writes, and what it refuses. The links open in a new tab, so the tour stays where it is.',
      'The tour only looks. It presses nothing and changes nothing in the study.',
    ],
    route: () => '/',
    targets: [tour('tour-button')],
    topics: ['where-a-study-stands'],
  },
  {
    id: 'steps',
    title: 'The steps of a report',
    text: [
      'Every step is a page of a study, and the pages are listed here in the order they are worked through: the study, the data, the computing, the report.',
      'The software checks a step before it runs. A step that cannot run yet says why, and names the page that clears the reason.',
    ],
    route: () => '/',
    targets: [t('home-steps')],
    topics: ['where-a-study-stands'],
  },
  {
    id: 'new-study',
    title: 'Creating a study',
    text: [
      'A study starts with its test article. The identifier is entered here, the chemical’s name and CAS number are looked up, and a person confirms them.',
      'On the same page: whether the report covers one study or several (a rat and a mouse study, for example), and which sections the report has beyond the basic layout.',
    ],
    route: () => '/studies/new',
    targets: [tour('new-study-id'), t('chemical-card')],
    topics: ['creating-a-study'],
  },
  {
    id: 'overview',
    title: 'Where the study stands',
    text: [
      'A study’s overview says where it stands and what comes next. The stage is not a setting anyone saves: it is worked out from the study’s files every time the page is opened.',
      'The menu on the left lists the study’s pages in workflow order. The tour now follows that menu.',
    ],
    route: study(''),
    needsStudy: true,
    targets: [t('where-it-stands'), t('stands')],
    menu: 'overview',
    topics: ['where-a-study-stands'],
  },
  {
    id: 'facts',
    title: 'Study facts',
    text: [
      'What the report says about the study itself: species, strain, route, vehicle, duration, dosing. Each fact shows its value and where it comes from: recorded by the study’s own files, stated by a person, or missing.',
      'A fact the files do not record is filled in here. Where a statement and the files disagree, the files’ record stands and the page says so.',
    ],
    route: study('facts'),
    needsStudy: true,
    targets: [t('facts-summary'), t('facts')],
    menu: 'facts',
    whenMissing: 'A report over several studies states no facts of its own: each of its studies states its own.',
    topics: ['study-facts'],
  },
  {
    id: 'facts-workbook',
    title: 'The study facts workbook',
    text: [
      'The same facts can travel as a file. This downloads a workbook with one row per fact, the allowed values as drop-downs, and what is stated now already filled in.',
      'A data team can supply the workbook with its data package. Brought in with the study’s other files, it is read by the file check and taken as the study’s statement.',
    ],
    route: study('facts'),
    needsStudy: true,
    targets: [t('facts-download'), t('facts-workbook')],
    menu: 'facts',
    topics: ['study-facts', 'the-file-check'],
  },
  {
    id: 'definition',
    title: 'Report definition',
    text: [
      'Which sections this report has. Every report has the basic layout; the parts of the Results, the appendices and the optional front-matter pages are ticked here.',
      'The order of sections, their headings and every table and figure number follow from this definition. Nothing structural is typed anywhere else.',
    ],
    route: study('definition'),
    needsStudy: true,
    targets: [t('sections-results'), t('sections-choice'), t('definition-sections'), t('definition')],
    menu: 'definition',
    whenMissing: 'For a study of a report over several studies, the sections are stated for the report, on the report’s own page.',
    topics: ['the-report-definition'],
  },
  {
    id: 'bring-in',
    title: 'Bringing the files in',
    text: [
      'The study’s files are dropped or chosen here: the individual-animal workbooks, the BMDExpress projects, the genomic exports, and any workbook of study facts or of the report’s sections.',
      'The batch is compared with what the study already holds before anything is written, and it is brought in whole or not at all. A file that is replaced is kept among the removed files.',
    ],
    route: study('files'),
    needsStudy: true,
    targets: [t('dropzone'), t('bring-in')],
    menu: 'files',
    whenMissing: 'Files are not taken by a report over several studies or by a published book’s content.',
    topics: ['bringing-files-in'],
  },
  {
    id: 'check',
    title: 'Checking the files',
    text: [
      'The check opens every file and describes what it holds, converts each workbook into one table per assay, and holds the files against each other: the same file twice, an animal with two doses, contents that belong to another assay.',
      'Each finding is reported in words, grouped by whether it must be fixed, should be looked at, or is as expected. The files can be combined only once nothing must be fixed.',
    ],
    route: study('files'),
    needsStudy: true,
    targets: [t('check-run'), t('check'), t('check-summary')],
    menu: 'files',
    topics: ['the-file-check'],
  },
  {
    id: 'files-table',
    title: 'What each file is',
    text: [
      'One row per file: what the check recognized it as, what it contains, and its findings. Opening a row shows what was read from the file.',
      'Where the check cannot tell what a file is, a person says, and that statement survives every later check. The study team’s own BMDExpress project of the non-genomic endpoints opens to a list of its analyses, with which are this study’s.',
    ],
    route: study('files'),
    needsStudy: true,
    targets: [`${t('files')} .ant-table-thead`, t('files')],
    menu: 'files',
    whenMissing: 'The table is shown once the study has files.',
    topics: ['the-file-check'],
  },
  {
    id: 'combine',
    title: 'Combining the files into one dataset',
    text: [
      'This merges the checked files into the study’s one dataset. Every table, figure and sentence of the report is built from that dataset and from nothing else.',
      'The dataset remembers what it was built from. If the files change afterward, it reads as out of date and is combined again.',
    ],
    route: study('dataset'),
    needsStudy: true,
    targets: [t('combine-act'), t('combine-why-not'), t('not-combined')],
    menu: 'dataset',
    whenMissing: 'The act is offered while the files are checked and not yet combined; once they are combined the page shows the dataset.',
    topics: ['combining-the-files'],
  },
  {
    id: 'chains',
    title: 'From workbook to dataset, assay by assay',
    text: [
      'For each assay: the workbook it came from, the table converted from it, the BMDExpress project that covers it, and the file the dataset took its data from.',
      'When the study team’s own benchmark dose analyses are among the files, the block below lists each benchmark dose with the endpoint it is on, how it will print, and how many of the values the analysis ran on were filled in for missing ones.',
    ],
    route: study('dataset'),
    needsStudy: true,
    targets: [t('team-analyses'), t('assay-chains')],
    menu: 'dataset',
    topics: ['combining-the-files'],
  },
  {
    id: 'method',
    title: 'The analysis method',
    text: [
      'Every statistic and every benchmark dose is computed under one named method: which tests, which benchmark response, which rules of acceptance. A person chooses it here.',
      'The page proposes a method and shows, for each on offer, where it differs from the settings the study’s own BMDExpress project records. The analysis is refused until the choice is made.',
    ],
    route: study('pins'),
    needsStudy: true,
    targets: ['[data-testid^="method-ntp"]', t('method-say'), t('pins-summary')],
    menu: 'pins',
    whenMissing: 'A report over several studies has no method of its own: each study has.',
    topics: ['the-analysis-method'],
  },
  {
    id: 'data-review',
    title: 'Reviewing the data',
    text: [
      'Before anything is computed: every animal the workbooks name, with its group and the assays that hold data for it; every genomic sample traced to its animal; each assay’s animals beside the group’s size.',
      'This is the place to see that the dataset is the study that was run. Anything that does not add up is listed with the page that settles it.',
    ],
    route: study('data-review'),
    needsStudy: true,
    targets: [t('review-summary'), t('checklist'), t('animals')],
    menu: 'data-review',
    topics: ['the-data-review'],
  },
  {
    id: 'process',
    title: 'Process',
    text: [
      'This runs the whole analysis: the trend and pairwise tests, the benchmark doses, every table, the genomic results, and the draft text. It takes no setting from the page; it runs under the method and the facts already fixed.',
      'As it runs, the page lists each unit of work as computed or reused. Only what depends on something that changed is computed again, so a second run is fast.',
    ],
    route: study('process'),
    needsStudy: true,
    targets: [t('run-act'), t('run-why-not'), t('already-processed')],
    menu: 'process',
    whenMissing: 'When Process cannot run, the page says why and names the page that clears the reason.',
    topics: ['the-analysis', 'the-analysis-method'],
  },
  {
    id: 'impact',
    title: 'What a change affects',
    text: [
      'Before a change is made: what it would clear, what must be run again, which approvals would be lost, what is kept, and whether it can be undone. One entry per kind of change, for the study as it stands now.',
    ],
    route: study('impact'),
    needsStudy: true,
    targets: [t('impact-summary'), t('standing')],
    menu: 'impact',
    topics: ['what-a-change-affects'],
  },
  {
    id: 'writing',
    title: 'Written sections',
    text: [
      'Every part of the report’s text, each marked by who writes it: the software from the data, a language model, or both. Opening a part shows its text beside how it was written.',
      'For a part a model worded, the page shows exactly what the model was given. The Background and the Summary are written from here.',
    ],
    route: study('writing'),
    needsStudy: true,
    targets: [t('acts'), t('parts-own')],
    menu: 'writing',
    topics: ['how-text-is-written'],
  },
  {
    id: 'highlight',
    title: 'Seeing the sources in a text',
    text: [
      'On a part’s page, this marks every citation in the text. Resting the pointer on a mark names the source it cites; a citation that names no recorded source is marked in another color.',
    ],
    route: study('writing', '?part=methods'),
    needsStudy: true,
    targets: [t('highlight-sources')],
    menu: 'writing',
    whenMissing: 'The control is on the page of one written part, once the study has been processed.',
    topics: ['citations'],
  },
  {
    id: 'sources',
    title: 'A section’s sources',
    text: [
      'Every section lists its sources: first the ones its text cites, each with the sentences that cite it, then the ones it could cite.',
      'From here a source can be added by hand, and a source can be cited at a sentence of the section. The citation is kept as a statement beside the text, so it stays when the software writes the text again.',
    ],
    route: study('writing', '?part=methods'),
    needsStudy: true,
    targets: [t('part-sources')],
    menu: 'writing',
    whenMissing: 'The sources are on the page of one written part, once the study has been processed.',
    topics: ['citations'],
  },
  {
    id: 'citation-check',
    title: 'Checking the citations',
    text: [
      'The check reads the report as a reader gets it: every citation must name a recorded source, every entry must be complete, and its DOI or address must answer. The reference list and its numbers are derived from what the report prints.',
      'The result is recorded with the state of the report it was made on. Anything written to the report afterward shows the check out of date, and publishing waits for a check that holds.',
      'The check does not validate a reference’s meaning. The tour makes a digression here on how a person validates one reference and sees how it is used; it can be skipped at its first stop.',
    ],
    route: report('writing', '?tab=citations'),
    ofReport: true,
    needsStudy: true,
    targets: [t('check-citations'), t('check'), t('printed-state')],
    menu: 'writing',
    whenMissing: 'The check is offered once the report can be presented.',
    topics: ['citations'],
  },
  ...(
    [
      {
        id: 'ref-start',
        title: 'Validating one reference',
        text: [
          'The citation check establishes that every citation points at a recorded source, that the entry is complete, and that its DOI is registered or its address answers. It does not judge four things, and the page lists them under “What this check does not judge”: whether the source supports the sentence, whether a sentence that cites nothing should cite a source, whether a registered DOI belongs to the work the entry describes, and a Word file edited outside the application.',
          'Those are a person’s to settle, one reference at a time. The next stops go through it in order: choose an entry of this list, confirm it is the work it claims to be, see where it came from, read every sentence that uses it, and compare each sentence with what the source says.',
          'Before the citations have been checked there is no printed list yet. The same reading is then made from “The sources recorded with the written parts”: a section is opened and a source chosen. Its entry is headed “The source as recorded” and its sentences are given “as the writer wrote it”, without numbers, because numbers exist only once the check has derived them.',
          'The page stays usable during this digression: a source can be chosen now, and the next stops then point at its entry. Nothing is recorded by looking: the application keeps no mark that a reference was read. What a person concludes is recorded by approving the section that cites it.',
        ],
        targets: [t('reference-list'), t('recorded-sources'), tour('reference-list')],
        whenMissing: 'The lists are shown once the report has written parts.',
      },
      {
        id: 'ref-identity',
        title: '1. Is it the work it claims to be?',
        text: [
          '“The entry as the report prints it” (before the check: “The source as recorded”) is the full reference, as the reader gets it. Under it is the link: the DOI, or the address for a source that has none.',
          'To validate: open the link and compare the page it lands on with the entry, part by part: authors, year, title, journal or publisher, volume and pages. The check already confirmed that the DOI is registered; it did not confirm that the DOI is this work’s, so a mismatch here is exactly what the check cannot see.',
          'For a source without a DOI the check confirmed only that the address answers. Whether the page is still the document the entry names is read by eye.',
        ],
        targets: ['[data-testid^="entry-"] section[aria-label="The source"]', t('reference-list'), t('recorded-sources')],
        whenMissing: 'The entry is shown once a row of a list of sources is chosen.',
      },
      {
        id: 'ref-origin',
        title: '2. Where the source came from',
        text: [
          'The “From” column says how the source reached the report, and that decides what stands behind it:',
          'a knowledge base: a paper found by the literature search and offered to a model for a gene-level interpretation. “Open this paper in the knowledge base” shows its record there (year, venue, how it was found) and the entry names the genes it was offered for;',
          'gathered for the Background: a public source read when the Background was written;',
          'the report definitions’ source library: what a report of this kind cites whatever the study, such as the statistical procedures and the software;',
          'added by a person: typed in on this page;',
          '“No source recorded”: the text cites a name that has no record. The check reports it as an error, and “Add this source” gives it one.',
        ],
        targets: ['[data-testid^="entry-"] section[aria-label="The source"]', t('reference-list'), t('recorded-sources')],
        whenMissing: 'The entry is shown once a row of a list of sources is chosen.',
      },
      {
        id: 'ref-use',
        title: '3. How the reference is used',
        text: [
          '“Sentences of the printed report that cite it” (before the check: “Where it is cited, as the writer wrote it”) lists every sentence in which this reference appears, grouped by section, in the words the report prints. The “Cited in” column of the list gives the same sections at a glance. This is the whole of the reference’s use: a source is listed only because one of these sentences cites it.',
          '“Open this part” goes to the section’s own page. There, “Highlight sources in text” marks every citation in place, and resting the pointer on a mark names the source, so the sentence can be read in its paragraph.',
          'To validate: read each sentence and state to oneself what it claims on the strength of this source. A sentence that claims more than one thing while citing one source is a point to look at closely.',
        ],
        targets: ['[data-testid^="entry-"] section[aria-label="Sentences that cite it"]', t('reference-list'), t('recorded-sources')],
        whenMissing: 'The sentences are shown once a row of a list of sources is chosen.',
      },
      {
        id: 'ref-support',
        title: '4. Does the source support the sentence?',
        text: [
          'For a paper of a knowledge base, “Statements the knowledge base extracted from this paper” lists what was taken from the paper when the knowledge base was built. These statements are what the model was given, so they are the first comparison: each citing sentence should follow from one of them.',
          'The statements were themselves extracted by a model. They show what the writer was working from; they are not proof of what the paper says. For a sentence that matters, the paper is opened through its link and the sentence is compared with the paper itself.',
          'A source that is not a paper of a knowledge base (a Background source, a library source, one added by a person) has no extracted statements, and the page says so. It is validated against the source only.',
          'This judgment is the one the application leaves entirely to a person. It is expressed by approving the section, or by not approving it.',
        ],
        targets: ['[data-testid^="entry-"] section[aria-label^="Statements"]', t('reference-list'), t('recorded-sources')],
        whenMissing: 'The statements are shown once a row of a list of sources is chosen.',
      },
      {
        id: 'ref-models',
        title: '5. What the models cited, and what is not listed',
        text: [
          'Two lists catch what an entry-by-entry reading would miss.',
          '“What the models cited, against the sources supplied to them” compares every citation a model wrote with the sources that were given to it. A citation of something that was not supplied is shown with its sentence: the model named a source it was never handed, and that sentence needs a person’s reading before anything else.',
          '“Recorded sources the report does not list” holds the sources that were recorded and that no printed sentence cites, each with the reason. A source expected in the reference list and found here was gathered and never used; it enters the list only when a sentence cites it.',
        ],
        targets: [t('check'), t('not-listed'), t('recorded-sources')],
        whenMissing: 'Both lists are shown once the report has written parts.',
      },
      {
        id: 'ref-repair',
        title: '6. When a reference is wrong',
        text: [
          'What can be done depends on who made the citation.',
          'A citation placed by a person is taken back on the section’s page, under the citations placed there. A missing source is added with “Add a source by hand”, or with “Add this source” on a citation that has no record, and is then cited at a sentence of a section by choosing the source and the sentence.',
          'A citation a model wrote is part of the section’s text, and text is not edited in the application. The Background and the Summary are written again with their act on the Written sections page; a gene-level interpretation is written again when the study is processed. Until then the section is left unapproved, which holds publishing.',
          'After any of these the citation check reads as out of date. It is run again, and the reference list and its numbers are derived again from what the report then prints.',
        ],
        targets: [t('add-source'), t('recorded-sources'), tour('reference-list')],
        whenMissing: 'Sources are added from the list of recorded sources, once the report has written parts.',
      },
    ] satisfies Omit<TourStop, 'route' | 'ofReport' | 'needsStudy' | 'menu' | 'topics' | 'digression'>[]
  ).map((stop) => ({
    ...stop,
    route: report('writing', '?tab=citations'),
    ofReport: true,
    needsStudy: true,
    menu: 'writing',
    digression: 'validating a reference',
    handsOn: true,
    topics: ['validating-a-reference', 'citations'],
  })),
  {
    id: 'setup',
    title: 'Report setup',
    text: ['Who wrote the report and how it is published: authors, contributors, publication details. These print in the front matter, and publishing waits while any is pending.'],
    route: report('setup'),
    ofReport: true,
    needsStudy: true,
    targets: [t('setup-summary'), t('publication'), t('whose')],
    menu: 'setup',
    whenMissing: 'The page is shown once the report exists.',
    topics: ['review-and-publishing'],
  },
  {
    id: 'review',
    title: 'Reviewing and approving',
    text: [
      'The report as it will be read, with its sections beside it. Each section is approved here, one by one. Approving locks a section as it stands; reopening it needs a reason, which is kept in its history.',
      'The same page says what still stops publishing, each item with the page where it is cleared.',
    ],
    route: report('review'),
    ofReport: true,
    needsStudy: true,
    targets: [t('group-title'), t('book-pane')],
    menu: 'review',
    topics: ['review-and-publishing'],
  },
  {
    id: 'publishing',
    title: 'What stops publishing',
    text: [
      'Whether the report may be published is worked out each time from a fixed list of checks: the studies were analyzed under a method a person chose, nothing printed is pending, every section approved one by one is approved and up to date, and the citation check holds.',
      'Each item that still stops publishing is listed here with the page where it is cleared.',
    ],
    route: report('review'),
    ofReport: true,
    needsStudy: true,
    targets: [t('publish-checked'), t('publishing')],
    menu: 'review',
    topics: ['review-and-publishing', 'where-a-study-stands'],
  },
  {
    id: 'preview',
    title: 'Preview and downloads',
    text: ['The report as it will be delivered, as a Word document and as a PDF. Both are drawn from the same content as the Bookshelf view, and both are labeled a draft until every publish check passes.'],
    route: report('preview'),
    ofReport: true,
    needsStudy: true,
    targets: [t('rendering'), t('why-draft'), t('label'), t('whose'), t('waits')],
    menu: 'preview',
    topics: ['presenting-the-report'],
  },
  {
    id: 'handoff',
    title: 'Word and Overleaf',
    text: [
      'The report is handed out here as a Word document or as the LaTeX project Overleaf takes. Each hand-out is recorded, so the page can say whether the report has changed since.',
      'A report body that comes back from Overleaf is compared with the one handed out, part by part. The comparison shows the differences and writes nothing.',
    ],
    route: report('handoff'),
    ofReport: true,
    needsStudy: true,
    targets: [t('hand-out'), t('handoff-summary'), t('hands-nothing-out')],
    menu: 'handoff',
    topics: ['presenting-the-report'],
  },
  {
    id: 'bookshelf',
    title: 'The Bookshelf view',
    text: ['The report as a reader of the NCBI Bookshelf would see it, with whether it is a draft and what stops publishing. This is the last page of the workflow.'],
    route: report('bookshelf'),
    ofReport: true,
    needsStudy: true,
    targets: [t('view'), t('status-tag'), t('notice'), t('no-book'), t('related')],
    menu: 'bookshelf',
    topics: ['presenting-the-report', 'review-and-publishing'],
  },
  {
    id: 'end',
    title: 'The end of the tour',
    text: [
      'That is the workflow, from a study’s files to its report. The tour can be taken again at any time from this button, on any study.',
      'Every explanation the tour linked to is listed under “How it works”, beside the button.',
    ],
    targets: [tour('tour-button')],
    topics: [],
  },
]

/** The stops of a tour: all of them with a study, the app's own without. */
export function stopsFor(studyId: string | null): TourStop[] {
  return TOUR_STOPS.filter((s) => studyId || !s.needsStudy)
}
