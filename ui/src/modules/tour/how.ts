/**
 * "How it works": the deeper explanations the tour links to. Each topic says,
 * in plain words, how the software accomplishes one step: what it reads, what
 * it checks, what it writes, what it refuses and why. Not code; how the code
 * does it. The text is for the study team: nobody is addressed directly and
 * the spelling is American (wording.test.ts).
 *
 * Kept as data, so the pages, the tour and the tests read one source.
 */

export interface HowSection {
  heading: string
  paragraphs?: string[]
  points?: string[]
}

export interface HowTopic {
  slug: string
  title: string
  /** one or two sentences: what the topic answers */
  summary: string
  sections: HowSection[]
  /** the group of the API page (/docs) that lists this step's actions */
  apiGroup?: string
  /** related topics, by slug */
  seeAlso?: string[]
}

export const HOW_TOPICS: readonly HowTopic[] = [
  {
    slug: 'where-a-study-stands',
    title: 'How the application knows where a study stands',
    summary:
      'No page stores a stage. The stage of a study, what may be done next, and whether its report may be published are worked out from the study’s files every time a page asks.',
    sections: [
      {
        heading: 'The stage is read, never set',
        paragraphs: [
          'A study is a folder of files. The stage is the first of these that is true: the study has no files; it has files that were never checked; the check found errors; the files are checked and not yet combined; they are combined and the animals are not yet accounted for; the data is ready.',
          'Because the stage is worked out from what exists, it cannot drift from the truth. Removing a file after the files were combined does not leave a study that claims to be combined: the dataset built from that file is cleared, and the stage follows.',
        ],
      },
      {
        heading: 'What is allowed follows from the stage',
        paragraphs: [
          'Each stage has a fixed list of acts that are allowed in it. Files can be combined only once they are checked without errors; the analysis can be run only once they are combined. A page shows an act as available or says why it is not.',
          'The refusing is done by one layer of the software, the safeguards, which every page goes through. A refusal always comes with its reason in words and the page where the reason is cleared.',
        ],
      },
      {
        heading: 'Running the steps through',
        paragraphs: [
          'Because what is allowed follows from the stage, the steps can be taken one after another without a page in between. The run asks, before each step, exactly what a page would ask, and takes the step only if it is allowed.',
          'It makes no choice a person would make: it chooses no method, says nothing about a file, approves nothing and answers no finding. Where one of those is needed it stops and names the page. Run again later, it goes on from where the study then stands.',
        ],
      },
      {
        heading: 'The same rule everywhere',
        points: [
          'Whether a written section is ready to be written is derived from what the report’s definition says it depends on.',
          'Whether a section is out of date is derived from whether the data behind it changed after it was written.',
          'Whether the citation check holds is derived from whether anything was written to the report after the check.',
          'Whether the check of the sections against each other holds is derived the same way.',
          'Whether the report may be published is derived from all of the above, each time it is asked.',
        ],
      },
    ],
    apiGroup: 'Review and approval',
    seeAlso: ['what-a-change-affects', 'review-and-publishing'],
  },
  {
    slug: 'people',
    title: 'How the application keeps track of who does what',
    summary: 'A person is a name on a list. Steps are assigned to people, every changing act is recorded under whoever did it, and nobody is stopped: this keeps track, it does not protect.',
    sections: [
      {
        heading: 'A person',
        paragraphs: [
          'A person is a name on the list of this installation, with an identifier that never changes. The first time the application is opened in a browser it asks for a name; one already on the list is taken as it is, whatever its capitals and spaces, and a new one is added. A person can be set aside on the People page, after which the name can no longer be picked or assigned. Nobody is ever deleted, because records name them.',
          'The browser remembers the name and sends it with every request. The server takes the request to be that person’s for as long as it lasts. Nothing checks the claim.',
        ],
      },
      {
        heading: 'Steps and assignments',
        paragraphs: [
          'Each study and each report has the same list of steps: the building steps and the approval steps of the workflow. A step is assigned to one person or to nobody, and the assignment is kept with the study. A report over several studies and each of its studies hold their own assignments.',
          'An assignment refuses nobody. The checks that decide whether an act may be done look at the state of the study, as before, and never at who is asking.',
        ],
      },
      {
        heading: 'The record of acts',
        paragraphs: [
          'Every request that changes a study or a report, and succeeds, is added to that study’s list of acts: when, who, what, and which step it belongs to. The step is read from the kind of act: a file brought in belongs to the files step, an approval to the approval step. A refused act is not recorded; an act with no name picked is recorded under nobody in particular.',
          'The records that already existed name the person too: the history of each section says who approved or reopened it, and a verdict on a reference says who gave it.',
        ],
      },
      {
        heading: 'What the page shows is worked out, not stored',
        paragraphs: [
          'Who acted on a step, how often, who acted last, and how many acts were by someone other than the assigned person are all counted from the list of acts and the assignments each time the page is read.',
          'None of this is part of the report. Assigning a step or recording an act does not change what the report prints and does not put a check of the report out of date.',
        ],
      },
      {
        heading: 'What it does not do',
        points: [
          'It does not sign anyone in: a name is picked, not proven.',
          'It does not restrict any act to the person assigned.',
          'It records nothing for work done in the notebook or on the command line.',
        ],
      },
    ],
    apiGroup: 'People, and who does what',
    seeAlso: ['where-a-study-stands', 'review-and-publishing'],
  },
  {
    slug: 'creating-a-study',
    title: 'How a study is created',
    summary: 'A study is filed under its test article. Its identity is looked up and confirmed by a person, and the kind of report is chosen once, at creation.',
    sections: [
      {
        heading: 'The chemical',
        paragraphs: [
          'A study is named by the identifier of its test article (a DTXSID). The name and the CAS number are looked up in PubChem and shown for a person to confirm; nothing is taken without that confirmation.',
          'When the service cannot be reached or gives no name, the study can still be created with its identity marked as still to be confirmed. The report then says so wherever the name would print, and publishing waits for it.',
        ],
      },
      {
        heading: 'One study, or a report over several',
        paragraphs: [
          'A report may cover one study, or several (for example a rat study and a mouse study of the same chemical). For a report over several studies, one study is created per species under the report’s identifier, and each takes its own files and is prepared on its own pages. The report has no data of its own: it is composed from its studies when it is presented.',
        ],
      },
      {
        heading: 'The report’s sections',
        paragraphs: [
          'Every report starts from the same basic layout: front matter, Background, Materials and Methods, Results, Summary, References. At creation a person ticks which further sections this report has. Nothing is copied from any published report.',
        ],
      },
    ],
    apiGroup: 'Studies',
    seeAlso: ['the-report-definition', 'study-facts'],
  },
  {
    slug: 'study-facts',
    title: 'How the study facts are established',
    summary: 'What a report asserts about the study itself is either recorded by the study’s own files or stated by a person. Nothing is assumed, and the files win.',
    sections: [
      {
        heading: 'Two sources, kept apart',
        paragraphs: [
          'A report states the species, the strain, the route of administration, the vehicle, the duration, the number of dosing days, the dosing schedule and the dose unit. For each, the page shows the value and where it comes from: the study’s own workbooks record it, a person stated it, or it is missing.',
          'Where a person’s statement says one thing and the files record another, the page says so and the files’ record stands. A statement never overrides the study’s record.',
        ],
      },
      {
        heading: 'Checked whole, written whole',
        paragraphs: [
          'A statement is checked as a whole before anything is saved: a value outside its list (a strain that is not on the official list of designations, for example), or a fact the files record otherwise, and nothing is saved; the answer says what and where.',
          'The same statement can arrive as a file: the study facts workbook, with one row per fact and the allowed values as a drop-down. A data team can supply it with the data package. The file check reads it and takes a readable workbook as the study’s statement.',
        ],
      },
      {
        heading: 'No fallback',
        paragraphs: [
          'When the analysis or the Materials and Methods need a fact that is neither recorded nor stated, the software does not fill in a likely value. The analysis is refused before it starts, naming the fact, or the text prints a visible placeholder that stops publishing until the fact is given.',
        ],
      },
    ],
    apiGroup: 'Study facts the report states',
    seeAlso: ['the-file-check'],
  },
  {
    slug: 'the-report-definition',
    title: 'How the report’s structure is defined',
    summary: 'A report’s sections, their order and their numbering come from one declared definition. Nothing structural is fixed in the software.',
    sections: [
      {
        heading: 'A definition, stated by a person',
        paragraphs: [
          'The definition is the basic layout plus the sections a person says this report has: the parts of the Results, the appendices, the optional front-matter pages. Order and headings are the layout’s.',
          'The statement can also arrive as a file, the report definition workbook (one row per section, answered yes or no), among a study’s files. A definition stated by a workbook is changed by changing the workbook.',
        ],
      },
      {
        heading: 'From definition to document',
        paragraphs: [
          'The definition becomes a tree of the report’s parts. Every presentation of the report (the Bookshelf view, the Word document, the PDF) walks this one tree. Table and figure numbers are assigned by position as the tree is walked, so they are never typed and never disagree between presentations.',
          'A section whose data never arrives is left out of the report whatever the definition says, and the numbering closes up.',
        ],
      },
      {
        heading: 'Following or fixed',
        paragraphs: [
          'A report still being worked on follows its definition as it is revised. A finished report is fixed on the definition as it was, so a later change of format cannot alter it.',
        ],
      },
    ],
    apiGroup: 'Report setup: structure, layout and views',
    seeAlso: ['presenting-the-report'],
  },
  {
    slug: 'bringing-files-in',
    title: 'How files are brought into a study',
    summary: 'Files arrive as one batch, are compared with what the study already holds before anything is written, and nothing is ever deleted.',
    sections: [
      {
        heading: 'One batch, one act',
        paragraphs: [
          'The files chosen or dropped are first compared with the study’s files: which are new, which are the same as one already there, which would replace a file of the same name, which cannot be taken. The plan is shown, and where a file would replace another a person answers before anything happens.',
          'The batch is then brought in as a whole, or not at all.',
        ],
      },
      {
        heading: 'Nothing is lost',
        paragraphs: [
          'A file that is replaced or removed is moved to the study’s removed files, with the time, and can be seen there. Starting the files over keeps them the same way.',
        ],
      },
      {
        heading: 'What a change of files undoes',
        paragraphs: [
          'Any change of the files clears the last file check, since it no longer describes them. If the files had been combined, the combined dataset is marked out of date, and so is everything computed from it. The study’s stage follows by itself.',
        ],
      },
    ],
    apiGroup: 'Study files',
    seeAlso: ['the-file-check', 'what-a-change-affects'],
  },
  {
    slug: 'the-file-check',
    title: 'How the file check works',
    summary: 'Each file is read for what it holds, the files are held against each other, and every finding is reported in words with what to do about it.',
    sections: [
      {
        heading: 'Reading each file',
        paragraphs: [
          'Every file is opened and described: the kind of file, the assay it is of, the sexes, the animals, the dose groups, the endpoints. A study workbook is recognized by its own key sheet, a BMDExpress project by what its experiments contain, never by the file’s name alone.',
          'The individual-animal workbooks drive the study. Each is converted into one table per assay and sex, with a companion record that keeps what a flat table cannot: which animals are core animals, the day of each observation, why an animal left the study.',
        ],
      },
      {
        heading: 'Files read for themselves',
        paragraphs: ['Some files are not assay data. Each of these is recognized by its contents and read for what it states:'],
        points: [
          'the study facts workbook and the report definition workbook (a person’s statements, as files);',
          'the list of values the package left out of the analysis, with the reason for each;',
          'the sample sheet that traces each genomic sample to its animal;',
          'the synthetic-null analyses the empirical false discovery rate is counted from;',
          'the study team’s own BMDExpress project of the non-genomic endpoints: each analysis in it is read with its study number and the kind of each endpoint, and the analyses of this study are told apart from those of other studies in the same file.',
        ],
      },
      {
        heading: 'Holding the files against each other',
        points: [
          'the same file under two names;',
          'a project that holds two test articles;',
          'a file whose contents belong to another assay than the one it is filed as;',
          'an animal given two sexes or two doses by different files;',
          'dose groups or animal counts that disagree between files of the same assay.',
        ],
        paragraphs: ['A contradiction is an error: the files cannot be combined until it is settled.'],
      },
      {
        heading: 'What a person says, and what a model guesses',
        paragraphs: [
          'A text export of the genomic BMDExpress project is not read: the project file holds the same analyses, so the export is kept as a document and asks nothing of anybody.',
          'Where the check cannot tell what a file is, a person says. That statement is kept and survives every later check; the check’s own reading is kept beside it. A language model may be asked for a reading; its answer is always labeled as a guess, and it becomes the study’s only when a person takes it.',
        ],
      },
    ],
    apiGroup: 'Study files',
    seeAlso: ['bringing-files-in', 'combining-the-files', 'study-facts'],
  },
  {
    slug: 'combining-the-files',
    title: 'How the files become one dataset',
    summary: 'The checked files are merged into a single dataset. Every table, figure and sentence of the report is built from that dataset and its companion records, and from nothing else.',
    sections: [
      {
        heading: 'The merge',
        paragraphs: [
          'The tables converted from the workbooks and the BMDExpress projects are merged by the same library BMDExpress itself uses, into one project. Each experiment in it is then described (assay, sex, organ, species): first from what the study workbooks state, then, only for what is left, from a language model’s reading, and last from what a person approved, which wins.',
          'The new dataset replaces the old one only after it has passed a check of its form. A merge that fails leaves the study exactly as it was.',
        ],
      },
      {
        heading: 'The study team’s benchmark dose analyses',
        paragraphs: [
          'When the study team’s own BMDExpress project of the non-genomic endpoints is among the files, its analyses of this study are combined too. Each benchmark dose is attached to the study’s own endpoint, matched by the animals the two share and by the endpoint’s name.',
          'The team’s analysis is run on a modeling dataset in which a missing value of an animal may be replaced with its dose group’s mean, so that a curve can be fitted. The software measures this: a value the project holds for an animal whose value the study’s data leaves missing is counted as filled in, per dose group, and a value both hold that differs is counted too. The tables then carry the footnote that names the affected dose groups. The means and the statistical tests are always of the measured values.',
        ],
      },
      {
        heading: 'Values left out',
        paragraphs: [
          'A value the study’s package names as left out of the analysis is dropped from the statistics and the benchmark dose inputs, marked in the companion record, and noted on the table. No outlier test in the software decides this; the package does.',
        ],
      },
      {
        heading: 'Knowing when the dataset is out of date',
        paragraphs: [
          'The merge records what it was built from: the files as checked, the choices made, the study number that decides which of the team’s analyses are this study’s. When any of that changes, the dataset reads as out of date and the files are combined again.',
        ],
      },
    ],
    apiGroup: 'Combined data: one dataset from all the files',
    seeAlso: ['the-file-check', 'the-data-review', 'the-analysis'],
  },
  {
    slug: 'the-analysis-method',
    title: 'How the analysis method is fixed',
    summary: 'Every statistic and every benchmark dose is computed under a named, unchangeable method that a person chooses for the study.',
    sections: [
      {
        heading: 'A method is a named record',
        paragraphs: [
          'A method states which statistical tests are used for which kind of data, the benchmark response, the models fitted, and the rules by which a benchmark dose is accepted or reported as having no viable model. Each method is a file that is never edited once named; a revision is a new method.',
        ],
      },
      {
        heading: 'A person chooses',
        paragraphs: [
          'The software proposes a method and says why, and lists the others. For each it shows in how many places it differs from the settings the study’s own BMDExpress project records. The analysis is refused until a person has chosen, because everything computed and the Materials and Methods text depend on the choice.',
          'Choosing computes nothing. A study already analyzed is analyzed again to be computed under another method.',
        ],
      },
      {
        heading: 'What cannot be followed is reported',
        paragraphs: [
          'Anything a method asks for that the software cannot do is reported as a deviation, never passed over. A difference between the project’s recorded analysis and the method is shown as a warning.',
        ],
      },
    ],
    apiGroup: 'Process: statistics, benchmark doses, tables and figures',
    seeAlso: ['the-analysis'],
  },
  {
    slug: 'the-data-review',
    title: 'How the data review accounts for every animal',
    summary: 'Before anything is computed, the study’s animals and samples are counted from the workbooks and traced through every assay.',
    sections: [
      {
        heading: 'What is counted',
        paragraphs: [
          'Every animal the study’s workbooks name is listed with its dose group, its set (core or biosampling) and the assays that hold data for it. For each assay, the animals with data in each group are shown beside the group’s size.',
          'Genomic samples are kept apart from animals: each sample is traced to its animal by the sample sheet, or said not to be.',
        ],
      },
      {
        heading: 'What it reports',
        points: [
          'an animal no assay has data for, or an assay with fewer animals than its group;',
          'an animal that different files give two sexes or two doses;',
          'the values the package left out, with the reason;',
          'what the earlier steps settled, each with the page that settles it.',
        ],
      },
      {
        heading: 'What it is for',
        paragraphs: ['The review informs: it is the place to see that the dataset is the study that was run, before statistics are computed from it.'],
      },
    ],
    apiGroup: 'Combined data: one dataset from all the files',
    seeAlso: ['combining-the-files'],
  },
  {
    slug: 'the-analysis',
    title: 'How Process computes the results',
    summary: 'From the combined dataset to the report’s results: the tests, the benchmark doses, the tables, the gene-level results and the draft text, each unit recomputed only when what it depends on changed.',
    sections: [
      {
        heading: 'Refused before it starts',
        paragraphs: ['Process takes no setting from the page. It runs under the method and the study facts already fixed for the study, and is refused before any work when no person has chosen the method or when a fact it needs is missing. The refusal names what is missing and the page that supplies it.'],
      },
      {
        heading: 'Statistics',
        paragraphs: [
          'For each endpoint, a trend test across the dose groups (Jonckheere) decides which pairwise test follows: for weights, Williams or Dunnett; for clinical pathology, Shirley or Dunn. Only core animals count, and values the package left out are not in the tests.',
        ],
      },
      {
        heading: 'Benchmark doses',
        paragraphs: [
          'Where the study team’s own analysis of an endpoint is in the dataset, its benchmark dose is printed as that analysis gave it. The software fits the same endpoint itself, with the engine BMDExpress uses and the settings the team’s analysis records, as a cross-check: a large disagreement stops the run. Endpoints the team did not model are filled by the software’s fit.',
          'Each benchmark dose is then held against the method’s acceptance rules: one that fails prints as having no viable model; one far below the lowest dose prints as not reportable. A benchmark dose far below the observed effect levels is flagged for a reviewer, whose decision is kept and printed.',
        ],
      },
      {
        heading: 'Tables and sentences',
        paragraphs: [
          'Every table is built from the dataset and its companion records. The sentences that describe a table are built from the same numbers by rule, so text and table cannot disagree. A language model words only the parts the report’s definition gives it, from facts the software picked, and the exact prompt is kept with the text it produced.',
        ],
      },
      {
        heading: 'Only what changed is recomputed',
        paragraphs: [
          'Process works in units (the statistics, the benchmark doses, the genomic results, the figures, each interpretation). Each unit keeps its result under a fingerprint of everything it depends on, the method included. A run with nothing changed reuses every unit; a changed fact recomputes only the units that depend on it. The page shows, as it runs, which units were computed and which reused.',
        ],
      },
      {
        heading: 'Writing the results into the report',
        paragraphs: [
          'Every section is written through one gate. Text a person approved is never overwritten by the software. Where new numbers change an approved results section, the approval is withdrawn and the section is marked for review.',
        ],
      },
    ],
    apiGroup: 'Process: statistics, benchmark doses, tables and figures',
    seeAlso: ['the-analysis-method', 'what-a-change-affects', 'how-text-is-written'],
  },
  {
    slug: 'a-statistic-written-out',
    title: 'How a statistic is written out, and how the tables are checked',
    summary:
      'For any row of a results table the calculation behind its marks can be read step by step, with the formulas and the values of the experiment; and every table can be checked against what the software computes now.',
    sections: [
      {
        heading: 'The calculation of one row',
        paragraphs: [
          'On the Combined data page, under “Follow a table back”, each row of a results table has “Show the calculation”. It gives the values of each dose group as they entered the tests, then the trend test, the choice of the pairwise test, and that test: each step as its formula, the formula with the experiment’s values, and the result.',
          'The numbers are recorded by the functions that compute the statistics, while they compute. There is no second copy of the calculation made for showing: what is read is what ran.',
        ],
      },
      {
        heading: 'Printed against computed',
        paragraphs: [
          'Beside the calculation, each cell of the row as the table prints it is held against what is computed now: the mark exactly, and the mean to the precision the cell prints. A cell that differs is marked.',
        ],
      },
      {
        heading: 'The check of every table',
        paragraphs: [
          '“Check the statistics against the tables” does the same for every row of every results table of the study, and lists each cell that differs. It is the check to run after the software is updated: it says whether a finished study’s tables would still come out the same.',
          'A difference has one of three causes: the data changed after the tables were written, the method changed, or the software computes differently than it did. The first two also show as out of date elsewhere; the third shows only here.',
        ],
      },
      {
        heading: 'What is not written out',
        points: [
          'the benchmark doses: they are computed by BMDExpress, and documented with it;',
          'the normalized rows of the internal concentration table, which are a division and carry no test; the concentration rows above them are written out, starting with the values below the limit, the outlier test and the groups below detection;',
          'a table that counts what the files record, such as the clinical observations: it has no test.',
        ],
      },
    ],
    apiGroup: 'Combined data: one dataset from all the files',
    seeAlso: ['the-analysis-method', 'the-analysis'],
  },
  {
    slug: 'what-a-change-affects',
    title: 'How the application tracks what a change affects',
    summary: 'Every piece of the report knows what it was built from. When that changes, the piece is marked out of date, and the software says in advance what a change would redo or undo.',
    sections: [
      {
        heading: 'Out of date',
        paragraphs: [
          'When the inputs behind a section change, the section is out of date. An out-of-date section cannot be published until it is brought up to date and, where a person had approved it, approved again.',
        ],
      },
      {
        heading: 'Two kinds of text, treated differently',
        points: [
          'Text built from the data by rule (tables, the sentences that describe them) simply refreshes with the new numbers.',
          'Text a language model worded is written again visibly, marked as written again with the reason, and is no longer approved.',
        ],
      },
      {
        heading: 'What a person owns is safe',
        paragraphs: ['Content a person approved, edited or protected is never overwritten by the software. A machine’s new text for it is held and recorded, not applied.'],
      },
      {
        heading: 'Before the change is made',
        paragraphs: [
          'For the study as it stands, the page lists each kind of change a person can make and what would follow: what is cleared, what must be run again, which approvals are lost, what is kept, whether it can be undone, and where the change is made.',
        ],
      },
    ],
    apiGroup: 'Process: statistics, benchmark doses, tables and figures',
    seeAlso: ['where-a-study-stands', 'review-and-publishing'],
  },
  {
    slug: 'how-text-is-written',
    title: 'How the written sections are produced',
    summary: 'Each part of the text is either built from the data by rule or worded by a language model from facts the software supplied. The page says which, and shows what the model was given.',
    sections: [
      {
        heading: 'Built from the data',
        paragraphs: ['The results sentences, the table captions and footnotes, and the parts of the Materials and Methods that state what was computed are assembled by rule from the dataset, the study facts and the record of the analysis that ran.'],
      },
      {
        heading: 'Worded by a model',
        paragraphs: [
          'The Background is written from documents an author would consult about the chemical (agency assessments and public chemical records), which are gathered first and listed as its numbered sources. A Background is refused without its sources.',
          'The Summary is worded from facts the software picks from the study’s results by rule, under a versioned prompt. Each wording is kept as a run, with the exact prompt sent and any number in the text that was not among the facts given. A run becomes the report’s Summary only when a person takes it, as a draft that is not approved.',
          'The gene-level interpretations are written with papers from the study’s knowledge base offered to the model as a labeled list; the model may cite only from that list.',
        ],
      },
      {
        heading: 'Unpublished data stays inside',
        paragraphs: ['A study’s data is sent only to the language model the model policy allows for unpublished data. When that model is not available, nothing is sent and the act is refused.'],
      },
    ],
    apiGroup: 'Written sections and their prompts',
    seeAlso: ['citations', 'the-analysis'],
  },
  {
    slug: 'citations',
    title: 'How citations and the reference list work',
    summary: 'A source is a record. Text points at the record by name, never by number; the numbers and the reference list are derived from what the report actually prints.',
    sections: [
      {
        heading: 'Sources are records',
        paragraphs: ['A source the report may cite comes from one of a few places, and each is kept as a record of its kind (paper, book, report, website, dataset, software):'],
        points: [
          'the report definitions’ source library: what a report of this kind cites whatever the study (the statistical procedures, the software);',
          'the sources gathered for the Background;',
          'the papers of the knowledge base offered to a gene-level interpretation;',
          'sources a person adds by hand.',
        ],
      },
      {
        heading: 'Text cites by name',
        paragraphs: [
          'In the stored text a citation is the source’s name in double brackets. The writers’ own forms (a number of the Background’s list, a label of the papers offered to a model) are turned into names when the text is read. The printed report shows numbers: each source is numbered at its first citation in reading order, and only cited sources are listed, each once.',
        ],
      },
      {
        heading: 'Placing a citation by hand',
        paragraphs: [
          'A person can cite a source at a sentence of a section. The software keeps that as a statement beside the text (this sentence cites this source) and applies it whenever the text is read; the stored text is not edited. The citation therefore stays when the software writes the text again, as long as the sentence stands, and reads as not printed if the sentence is gone. A change a person makes to an approved section leaves it approved.',
        ],
      },
      {
        heading: 'The check',
        paragraphs: [
          'The citation check reads the report the way a reader gets it. Every citation must name a recorded source; every cited source’s entry must have the parts its kind needs; its DOI must be registered, or its address must answer. The result is recorded with the state of the report it was made on, so anything written to the report afterward shows the check out of date. Publishing waits for a check that holds.',
          'The check establishes that a citation points at a source. It does not judge whether the source supports the sentence.',
        ],
      },
    ],
    apiGroup: 'Citations and the literature behind them',
    seeAlso: ['how-text-is-written', 'review-and-publishing'],
  },
  {
    slug: 'validating-a-reference',
    title: 'How to validate a reference, and how each one is used',
    summary: 'The citation check settles what a machine can settle. Whether the reference is the right work and whether it supports the sentence is a person’s verdict, given and recorded reference by reference on the “Validate the references” page.',
    sections: [
      {
        heading: 'What the check has already settled',
        paragraphs: ['Before a person looks, the citation check has read the report as a reader gets it and established, for every reference:'],
        points: [
          'the citation names a recorded source (a name with no record is an error);',
          'the entry has the parts its kind needs (a paper needs authors, year, title, journal; a website needs its address);',
          'its DOI is registered, or, without a DOI, its address answers;',
          'its number is the order of its first citation in the printed text, and it is listed once.',
        ],
      },
      {
        heading: 'What it leaves to a person',
        paragraphs: ['The page lists these under “What this check does not judge”:'],
        points: [
          'whether a source supports the sentence that cites it;',
          'whether a sentence that cites nothing should cite a source;',
          'whether a registered DOI belongs to the work its entry describes;',
          'a Word file edited outside the application.',
        ],
      },
      {
        heading: 'The steps, for one reference',
        paragraphs: ['On the report’s “Validate the references” page a row of the work list is opened. The reference has two parts, each with its verdicts.'],
        points: [
          'The reference. The link under the entry is opened and compared with the entry: authors, year, title, journal or publisher, volume and pages. “It is this work” records the verdict; “Reject” records what is wrong.',
          'The sentences that cite it. Every use of the reference, in the words the report prints, each with its own verdict: “The source supports it”, or “Reject” with the reason.',
          'What the knowledge base took from this paper. What the model was given from the paper. Each citing sentence is compared with these statements and, where it matters, with the paper itself.',
        ],
      },
      {
        heading: 'How a reference is used',
        paragraphs: [
          'A source is in the reference list for one reason only: a sentence the report prints cites it. The software finds those sentences by reading the report’s text for the source’s name, so the list of sentences on the entry is complete by construction, and a source that no sentence cites is not listed at all. It appears instead under “Recorded sources the report does not list”, with the reason.',
          'How a source reached the report differs by kind. A paper of a knowledge base was offered to a model for particular genes of the study, and the entry names them; the model may cite only the papers it was offered. A Background source was read when the Background was written. A library source is cited by the Methods of every report of the kind. A source added by a person is cited where a person placed it.',
        ],
      },
      {
        heading: 'The statements are a model’s reading',
        paragraphs: [
          'The statements shown for a paper were extracted from it by a model when the knowledge base was built. They explain why the writer said what it said. They do not establish what the paper says. A sentence the report depends on is compared with the paper.',
        ],
      },
      {
        heading: 'Citations a model made of something it was not given',
        paragraphs: [
          '“What the models cited, against the sources supplied to them” compares each citation in a model-written text with the sources that were supplied for that text. A citation with no supplied source behind it is listed with its sentence. Those sentences are read first.',
        ],
      },
      {
        heading: 'A source that does not name the test article',
        paragraphs: [
          'A source gathered for the Background, or added by a person, is searched for the names of the test article: its name, its CAS number, its DTXSID and the other names its sources were gathered by. The reference’s entry is searched, and the text the writer was given of the source where that is on record.',
          'A source that names the chemical nowhere may still be rightly cited, or may be about another chemical: an isomer, a compound of a similar name, a class. A program cannot tell which. So such a source carries a third verdict, whether it is rightly cited for this chemical, and either answer says why. Publishing waits for it as for the others.',
          'The question is not asked of a paper of the knowledge base, which is about a gene or a pathway, or of a source of the definitions’ library, which is about a method.',
        ],
      },
      {
        heading: 'A model’s reading of the sentences',
        paragraphs: [
          'For a source whose text is on record, a language model can be asked to read the sentences that cite it against that text, and to say of each whether what it states is about the test article according to the source, with the words of the source its answer rests on.',
          'What it says is shown beside the sentence as a model’s reading. It is a suggestion to the person who validates: it is no verdict, and it counts toward nothing.',
        ],
      },
      {
        heading: 'How the verdicts are kept',
        paragraphs: [
          'The software derives the work from the record of the citation check that holds: the references the report lists and the sentences that cite each. Without a check that holds there is no work to show, which is why the page leads to the check first.',
          'A verdict is kept as a statement in the report’s own folder, with the date and with what it was given on: the entry’s text for a reference, the sentence’s words for a sentence. It is not part of the report’s content, so giving a verdict does not put the citation check out of date.',
          'Whether a verdict still holds is worked out each time the page is read, never stored. A reference’s verdict holds while the entry reads the same. A sentence’s verdict holds while a sentence with the same words is still printed citing that source. Nothing is deleted when the report changes: a verdict that no longer applies is simply not counted, and counts again if the same words return.',
        ],
      },
      {
        heading: 'Publishing waits',
        paragraphs: [
          'The publish checks include the references: every listed reference and every citing sentence has a verdict that holds, and none is a rejection. The check is read after the citation check, from the same record, so it says nothing while the citation check itself does not hold. A published book kept in the application is exempt.',
        ],
      },
      {
        heading: 'Correcting what was rejected',
        paragraphs: [
          'A citation a person placed can be taken back on the section’s page. A source can be added by hand and cited at a sentence. A citation a model wrote is part of the text, which is not edited in the application: the section is written again. After any change the citation check is out of date and is run again; the validation page then asks only for the verdicts on what changed.',
        ],
      },
    ],
    apiGroup: 'Citations and the literature behind them',
    seeAlso: ['citations', 'how-text-is-written', 'review-and-publishing'],
  },
  {
    slug: 'review-and-publishing',
    title: 'How review, approval and the publish checks work',
    summary: 'A person approves sections one by one; every change to a section is kept in its history; and a fixed list of checks decides whether the report may be published.',
    sections: [
      {
        heading: 'Approving and reopening',
        paragraphs: [
          'Approving a section locks it as it stands; its text is never changed by approving. Reopening an approved section needs a reason, and the reason is kept. Bringing back an earlier version returns that text as a new version that is not approved.',
          'Every event (written, approved, reopened, written again, restored) is one line of the section’s history: what, when, by whom, and why.',
        ],
      },
      {
        heading: 'The publish checks',
        paragraphs: ['Whether the report may be published is worked out each time from a named list of checks, in the order they are cleared:'],
        points: [
          'the studies a report covers exist and were analyzed;',
          'a person chose each study’s method and the analysis ran under it;',
          'the report’s definition can be read;',
          'nothing printed is pending: the authors, the test article’s identity, a section with no text, a placeholder in any text;',
          'every section approved one by one is approved, and none is out of date;',
          'the citation check has passed and still holds;',
          'the check of the sections against each other has been run on the report as it stands, and every finding has an answer.',
        ],
      },
      {
        heading: 'Sections held against each other',
        paragraphs: [
          'The text of every section is taken as the report prints it and given to a language model with one question: which statements contradict each other? Each finding names two statements, quotes them, and says in which section each stands.',
          'The model only finds. A person answers each finding, either by changing the text (which makes the check out of date, so it is run again) or by recording why both statements stand. An answer is kept with the finding for as long as the two statements are unchanged.',
          'A report over several studies is checked once, as a whole; its member studies are not checked separately.',
        ],
      },
      {
        heading: 'A draft says it is a draft',
        paragraphs: ['Until every check passes, each presentation of the report is labeled a draft and lists what stops publishing, each with the page where it is cleared.'],
      },
    ],
    apiGroup: 'Review and approval',
    seeAlso: ['where-a-study-stands', 'citations', 'presenting-the-report'],
  },
  {
    slug: 'asking-about-a-study',
    title: 'How a question about a study is answered',
    summary: 'A language model looks things up in the study’s own data and report and says what it found. Its answer is a reading for the person who asked; it changes nothing.',
    sections: [
      {
        heading: 'What the model can look at',
        points: [
          'the study’s data as tables: the animals, the endpoints, the benchmark doses, the gene sets and genes;',
          'the sections of the report, as written;',
          'the knowledge base the report’s definition names: genes, pathways and the papers behind them.',
        ],
      },
      {
        heading: 'What it is told about the study',
        paragraphs: [
          'The data keep every gene set of the analysis. The report prints only those the study’s method admits (a least number of genes, a least number with a benchmark dose, a least share of the set), ranked by the statistic the method names.',
          'The model is told those cutoffs, that statistic and the study’s dose unit. A question about gene sets is answered both ways: as the report prints it, and among all gene sets in the data, with the reason the report leaves the other out.',
        ],
      },
      {
        heading: 'What an answer is',
        paragraphs: [
          'An answer lists what it cites. A part that cites something no lookup returned is marked as having no source behind it.',
          'The question is sent only to a model the study’s data may be sent to; a study whose data may not leave is refused for any other. Each conversation records who asked. Nothing an answer says enters the report.',
        ],
      },
    ],
    seeAlso: ['the-analysis', 'how-text-is-written'],
  },
  {
    slug: 'presenting-the-report',
    title: 'How the report is presented and handed out',
    summary: 'The Bookshelf view, the Word document and the PDF are drawn from the same content and the same structure each time, so they cannot disagree.',
    sections: [
      {
        heading: 'One content, several presentations',
        paragraphs: [
          'The report’s content is first assembled once, in a form that is independent of any output: its parts in order, each table with its rows and footnotes, each citation by name. Each presentation is then written from that: a page in the form of the NCBI Bookshelf, a Word document, a PDF by way of LaTeX.',
          'A report over several studies is composed at this point from its studies’ content.',
        ],
      },
      {
        heading: 'Handing out and reading back',
        paragraphs: [
          'A hand-out (a Word document, or the LaTeX project Overleaf takes) is recorded: when, which kind, and a fingerprint of the report it was made from, so the page can say whether the report has changed since.',
          'A report body that comes back from Overleaf is compared with the one handed out, part by part, and the differences are shown. Nothing is written to the report by the comparison, and no approval is touched.',
        ],
      },
      {
        heading: 'The Bookshelf view',
        paragraphs: ['The Bookshelf page shows the report as a reader of the NCBI Bookshelf would see it, says whether it is a draft, and lists what stops publishing. A published book’s own content is kept beside the generated report for comparison.'],
      },
    ],
    apiGroup: 'The report: Bookshelf, Word and PDF',
    seeAlso: ['the-report-definition', 'review-and-publishing'],
  },
]

const BY_SLUG = new Map(HOW_TOPICS.map((t) => [t.slug, t]))

export function howTopic(slug: string | undefined): HowTopic | undefined {
  return slug ? BY_SLUG.get(slug) : undefined
}
