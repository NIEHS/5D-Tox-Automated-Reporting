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
  /** where a hands-on stop's explanation is docked when the control is at the right of the page (default: the right edge) */
  dock?: 'left'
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
      'Each stop links to a longer explanation of how the software accomplishes that step: what it reads, what it checks, what it writes, and what it refuses. Each explanation opens in a window over the page, so the tour stays where it is.',
      'There are shorter tours too, on the statistics and on the references: they are chosen where the tour is started.',
      'The tour only looks. It presses nothing and changes nothing in the study.',
    ],
    route: () => '/',
    targets: [tour('tour-button')],
    topics: ['where-a-study-stands'],
  },
  {
    id: 'who',
    title: 'Who is working',
    text: [
      'The application keeps track of who does what. The first time it is opened in a browser it asks for a name: one already on the list is offered while typing, and a new one is added. The name is remembered in that browser and shown here, where it can be changed.',
      'From then on every act that changes a study or a report is recorded under that name: bringing in files, running the analysis, approving a section, validating a reference.',
      'This keeps track; it does not protect. Nothing checks that a person is who they say, and nobody is stopped from doing a step.',
    ],
    route: () => '/',
    targets: [t('who-am-i')],
    topics: ['people'],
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
    id: 'run-through',
    title: 'Running the steps through',
    text: [
      'For a study whose files and study facts are complete, the steps can be taken in turn with one button: the file check, combining, the analysis, the Background, the citation check, the check of the sections against each other, and the Word file as a draft. For a report over several studies the run goes through each study and then the report.',
      'The run decides nothing and speaks for nobody. The list says of each step whether it is done, will be run, or waits for a person; the run stops at the first step that is refused or needs a person, and says which page that is. Approving, validating the references and answering a finding stay a person’s.',
    ],
    route: study(''),
    needsStudy: true,
    targets: [t('run-through')],
    menu: 'overview',
    whenMissing: 'The run is offered on the overview of a study or report that takes it; a published book’s content does not.',
    topics: ['where-a-study-stands'],
  },
  {
    id: 'who-does-what',
    title: 'Who does what',
    text: [
      'Each step of building and approving the report can be assigned to a person here: eight building steps, from stating the study facts to filling in the report’s details, and four approval steps: checking the citations, validating the references, approving the sections, handing the report out.',
      'An assignment says who is expected to do the step. It stops nobody: whoever does a step is recorded with it, and the page marks where someone other than the assigned person acted.',
      'Under the steps is the list of everything that was done, the latest first: when, who, which step, what.',
    ],
    route: study('people'),
    needsStudy: true,
    targets: [t('steps-build'), t('who-say')],
    menu: 'people',
    topics: ['people'],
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
      'A text export of the genomic BMDExpress project is kept as a document: the project file itself is what is read, so nobody is asked to say what the export is.',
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
    id: 'follow-table',
    title: 'Following a table back',
    text: [
      'Once the analysis has run, each results table of the report can be chosen here and followed back, row by row: the endpoint in the dataset, the experiment, the file the data was taken from, and the workbook that file was converted from.',
      'A table is chosen with the buttons; the page stays usable while this stop is shown.',
    ],
    route: study('dataset'),
    needsStudy: true,
    targets: [tour('follow-table')],
    handsOn: true,
    menu: 'dataset',
    whenMissing: 'The tables are followed back once the files are combined and the analysis has run.',
    topics: ['a-statistic-written-out', 'combining-the-files'],
  },
  {
    id: 'calculation',
    title: 'The calculation behind a row',
    text: [
      'Each row of a chosen table has “Show the calculation”. It opens the statistic of that row written out: the values of each dose group, the trend test, which pairwise test it selects, and that test, step by step. Each step gives its formula, the formula with this experiment’s values, and the result.',
      'The numbers are recorded by the functions that compute the statistics, as they compute. The top of the window holds each printed cell against what is computed now.',
      'This is the place for a statistician to read exactly what was done to an endpoint.',
    ],
    route: study('dataset'),
    needsStudy: true,
    targets: ['[data-testid^="calc-open-"]', tour('follow-table')],
    handsOn: true,
    menu: 'dataset',
    whenMissing: 'The button is on each row once a table is chosen under “Follow a table back”.',
    topics: ['a-statistic-written-out', 'the-analysis-method'],
  },
  {
    id: 'statistics-check',
    title: 'Checking the statistics against the tables',
    text: [
      'This computes the statistic of every row of every results table again, with the software as it is now, and holds each cell against the table as printed: the mark exactly, the mean to the printed precision.',
      'It is the check to run after the software is updated. It says how many cells were checked and lists each one that differs. It changes nothing.',
    ],
    route: study('dataset'),
    needsStudy: true,
    targets: [t('statistics-check')],
    handsOn: true,
    menu: 'dataset',
    whenMissing: 'The check is offered once the analysis has written the results tables.',
    topics: ['a-statistic-written-out'],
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
    // the list of sources is long once opened: the page is left free to scroll and to use
    handsOn: true,
    dock: 'left',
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
      'The check does not validate a reference’s meaning: that is a step of its own, on the “Validate the references” page. The tour makes a digression through it here; it can be skipped at any of its stops.',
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
        title: 'Validating the references',
        page: 'references',
        text: [
          'The citation check establishes that every citation points at a recorded source, that the entry is complete, and that its DOI is registered or its address answers. It says itself what it does not judge. Two of those things are a person’s to say, and this page is where they are said and recorded: that each reference is the work its entry describes, and that it supports each sentence that cites it.',
          'The list is the citation check’s: every reference the report prints, with every sentence that cites it. So there is a list only once the citations have been checked on the report as it stands; until then the page says so and leads to the check.',
          'The bar counts the verdicts given out of all there are to give: one for each reference and one for each citing sentence. Publishing waits until every one is given and none is a rejection.',
          'The page stays usable during this digression: a reference can be opened now, and the next stops then point at its parts.',
        ],
        targets: [t('progress'), t('validation-waits'), t('validation-of-report'), t('validation-not-asked')],
        whenMissing: 'The page is shown for a report, or for a study that is its own report.',
      },
      {
        id: 'ref-list',
        title: 'The work list',
        page: 'references',
        text: [
          'Each row is one reference, numbered as the report prints it, with how far it is: “2 of 4” means two of its four verdicts are given; “Validated” means all of them; “Rejected” means at least one is a rejection.',
          '“Still to do” shows only the references that are not complete, so the list shortens as the work is done. “Rejected” shows what needs correcting. “All” shows every reference, including the ones already validated, where a verdict can be taken back.',
          'Choosing a row opens the reference. One is open at a time.',
        ],
        targets: [t('references'), t('progress')],
        whenMissing: 'The list is shown once a citation check of the report holds.',
      },
      {
        id: 'ref-identity',
        title: '1. Is it the work it claims to be?',
        page: 'references',
        text: [
          'The entry is shown as the report prints it, with its link: the DOI, or the address for a source that has none. Under it the page says where the source came from: a paper of a knowledge base (with the genes it was offered to the model for), a source gathered for the Background, a source of the report definitions’ library, or one a person added.',
          'To validate: open the link in a new tab and compare the page it lands on with the entry, part by part: authors, year, title, journal or publisher, volume and pages. The check confirmed that the DOI is registered; it did not confirm that the DOI is this work’s. For a source without a DOI it confirmed only that the address answers.',
          '“It is this work” records the verdict. “Reject” asks what is wrong first (a wrong year, another paper’s DOI, a dead page) and records that with it.',
        ],
        targets: ['[data-testid^="reference-"] section[aria-label="1. The reference"]', t('references'), t('progress')],
        whenMissing: 'The reference is shown once a row of the list is opened.',
      },
      {
        id: 'ref-use',
        title: '2. How the reference is used',
        page: 'references',
        text: [
          'Every sentence of the printed report that cites this reference is listed, in the words the report prints. This is the whole of the reference’s use: a source is listed only because one of these sentences cites it.',
          'Each sentence has its own verdict. To validate one: read the sentence, state to oneself what it claims on the strength of this source, and compare that with the source. “The source supports it” records the verdict; “Reject” records what is wrong: the paper says something else, says less, or is about another species or tissue.',
          'To read a sentence in its paragraph, the section is opened from the Written sections page, where “Highlight sources in text” marks every citation in place.',
        ],
        targets: ['[data-testid^="reference-"] section[aria-label="2. The sentences that cite it"]', t('references'), t('progress')],
        whenMissing: 'The sentences are shown once a row of the list is opened.',
      },
      {
        id: 'ref-support',
        title: 'What the writer was given',
        page: 'references',
        text: [
          'For a paper of a knowledge base, this box lists what was extracted from the paper when the knowledge base was built. These statements are what the model that wrote the sentence was given, so they are the first comparison: each citing sentence should follow from one of them.',
          'The statements were themselves extracted by a model. They show what the writer was working from; they are not proof of what the paper says. For a sentence the report depends on, the paper is opened through its link and the sentence is compared with the paper itself.',
          'A source that is not a paper of a knowledge base has no extracted statements, and the box says so: its sentences are compared with the source only.',
        ],
        targets: ['[data-testid^="statements-"]', t('references'), t('progress')],
        whenMissing: 'The statements are shown once a row of the list is opened.',
      },
      {
        id: 'ref-verdicts',
        title: 'What a verdict is, and how long it holds',
        page: 'references',
        text: [
          'A verdict is a person’s statement, kept with the date and with what it was given on. It changes no text and no approval.',
          'It holds while what it was given on stands. A reference’s verdict holds while its entry reads the same; if the entry is corrected the verdict reads “To give again”. A sentence’s verdict holds while that sentence is still printed citing that source; a sentence written again in other words is a new sentence with no verdict, and one written the same keeps its verdict.',
          'So the work survives a new citation check: only what changed is asked again. “Take back” withdraws a verdict.',
          'A rejection holds publishing until what it is about is corrected, which is the subject of the last stop.',
          'A source that does not name the test article anywhere carries one more verdict, on whether it is rightly cited for this chemical; either answer to it says why.',
        ],
        targets: ['[data-testid^="verdict-"]', t('progress')],
        whenMissing: 'The verdicts are shown once a row of the list is opened.',
      },
      {
        id: 'ref-models',
        title: 'What the models cited, and what is not listed',
        page: 'citations',
        text: [
          'Two lists of the Citations tab catch what a reference-by-reference reading would miss.',
          '“What the models cited, against the sources supplied to them” compares every citation a model wrote with the sources that were given to it. A citation of something that was not supplied is shown with its sentence: the model named a source it was never handed. Such a citation is not printed, and the sentence stands without it, so that sentence is read before anything else.',
          '“Recorded sources the report does not list” holds the sources that were recorded and that no printed sentence cites, each with the reason. A source expected in the reference list and found here was gathered and never used; it enters the list only when a sentence cites it.',
        ],
        targets: [t('check'), t('not-listed'), t('recorded-sources')],
        whenMissing: 'Both lists are shown once the report has written parts.',
      },
      {
        id: 'ref-repair',
        title: 'When a reference is wrong',
        page: 'citations',
        text: [
          'What can be done depends on who made the citation.',
          'A citation placed by a person is taken back on the section’s page, under the citations placed there. A missing source is added with “Add a source by hand”, or with “Add this source” on a citation that has no record, and is then cited at a sentence of a section by choosing the source and the sentence.',
          'A citation a model wrote is part of the section’s text, and text is not edited in the application: the section is written again.',
          'After any of these the citation check reads as out of date. It is run again, the reference list and its numbers are derived again from what the report then prints, and the validation page asks only for the verdicts on what changed.',
        ],
        targets: [t('add-source'), t('recorded-sources'), tour('reference-list')],
        whenMissing: 'Sources are added from the list of recorded sources, once the report has written parts.',
      },
    ] satisfies (Omit<TourStop, 'route' | 'ofReport' | 'needsStudy' | 'menu' | 'topics' | 'digression' | 'handsOn'> & { page: 'references' | 'citations' })[]
  ).map(({ page, ...stop }) => ({
    ...stop,
    route: page === 'references' ? report('references') : report('writing', '?tab=citations'),
    ofReport: true,
    needsStudy: true,
    menu: page === 'references' ? 'references' : 'writing',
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
    id: 'coherence',
    title: 'Do the sections agree with each other?',
    text: [
      'A language model reads the sections of the report against each other and lists pairs of statements that contradict each other: a dose in the Summary that the Results do not print, an effect called increased in one place and unchanged in another. Each finding quotes both statements and says where each is.',
      'A finding is a question, not a verdict. A person answers it: by changing the text and checking again, or by recording why the two statements stand as written. The answer is kept with the person’s name.',
      'The check is recorded with the state of the report it read. Anything written afterward shows it out of date, and publishing waits for a check that holds with every finding answered.',
    ],
    route: report('review'),
    ofReport: true,
    needsStudy: true,
    targets: [t('coherence')],
    menu: 'review',
    whenMissing: 'The check is offered once the report can be shown.',
    topics: ['review-and-publishing'],
  },
  {
    id: 'publishing',
    title: 'What stops publishing',
    text: [
      'Whether the report may be published is worked out each time from a fixed list of checks: the studies were analyzed under a method a person chose, nothing printed is pending, every section approved one by one is approved and up to date, the citation check holds, and the check of the sections against each other holds with every finding answered.',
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
    id: 'ask',
    title: 'Asking about the study',
    text: [
      '“Ask” opens a conversation about the open study. A language model answers from this study alone: it looks things up in the study’s tables, the report’s sections and the knowledge base, and lists what it found. The question goes only to a model the study’s data may be sent to, and the conversation records who asked.',
      'An answer is a reading, not a result: nothing it says enters the report. The data keep every gene set, while the report prints those the method admits; a question about gene sets is therefore answered both ways, as the report prints it and among all gene sets, with why the report leaves the other out.',
    ],
    needsStudy: true,
    targets: [t('ask-button')],
    topics: ['asking-about-a-study'],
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

/**
 * The tours on offer. The first is the whole workflow; the others are short
 * paths through what worries a study team most, for a person who will not
 * take every stop: `stops` names theirs, in order.
 */
export interface TourChoice {
  id: string
  title: string
  about: string
  /** the ids of its stops; undefined: every stop */
  stops?: string[]
}

export const TOURS: readonly TourChoice[] = [
  {
    id: 'workflow',
    title: 'The whole workflow, in order',
    about: 'Every step from a study’s files to its report.',
  },
  {
    id: 'statistics',
    title: 'The statistics: how a number is computed, and how that is checked',
    about: 'The method a person chooses, the calculation behind a row of a table written out, and the check of every table against what the software computes now.',
    stops: ['method', 'follow-table', 'calculation', 'statistics-check'],
  },
  {
    id: 'references',
    title: 'The references: where they come from, and how they are validated',
    about: 'The sources of a section, the citation check, and validating each reference and each sentence that cites it.',
    stops: ['highlight', 'sources', 'citation-check', 'ref-start', 'ref-list', 'ref-identity', 'ref-use', 'ref-support', 'ref-verdicts', 'ref-models', 'ref-repair'],
  },
]

/**
 * The stops of a tour: all of them with a study, the app's own without. A
 * short tour has its own stops only, each on its main path (what is a
 * digression of the whole workflow is the subject of a short tour).
 */
export function stopsFor(studyId: string | null, tourId = 'workflow'): TourStop[] {
  const all = TOUR_STOPS.filter((s) => studyId || !s.needsStudy)
  const ids = TOURS.find((c) => c.id === tourId)?.stops
  if (!ids) return all
  return ids.flatMap((id) => {
    const stop = all.find((s) => s.id === id)
    return stop ? [{ ...stop, digression: undefined }] : []
  })
}
