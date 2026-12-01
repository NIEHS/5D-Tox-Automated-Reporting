import { screen, within } from '@testing-library/react'
import { HttpResponse, http } from 'msw'
import { describe, expect, it } from 'vitest'
import { server } from '../../api/mocks/node'
import { renderApp } from '../../test/render'
import { API_V2 } from '../../api/client'
import type { FilesView } from '../../api/files'
import { FILES_BY_ID } from '../../api/mocks/m2'

/**
 * The Study files page (M2). Everything it shows is the backend's answer: the
 * tests assert against the fixture, which is a real answer from a real study,
 * rather than against prose written twice.
 */

const CHECKED = 'DTXSID6020430_rat'
const REPORT = 'DTXSID6020430'
const EMPTY = 'DTXSID9000001'

/** The fixture a study answers with; a missing one is the test's own mistake. */
function served(id: string) {
  const view = FILES_BY_ID[id]
  if (!view) throw new Error(`no fixture for ${id}`)
  return view
}

async function open(id: string) {
  renderApp(`/studies/${id}/files`)
  return screen.findByRole('heading', { level: 3, name: 'Study files' })
}

describe('the study’s files', () => {
  it('shows one row per file a person brought in', async () => {
    await open(CHECKED)
    const view = served(CHECKED)
    const table = within(await screen.findByTestId('files'))

    expect(await screen.findByText(`The study’s files (${view.files.length})`)).toBeInTheDocument()
    for (const row of view.files) {
      expect(table.getByText(row.name)).toBeInTheDocument()
    }
  })

  it('says what each file is taken to be, and on whose word', async () => {
    await open(CHECKED)
    const view = served(CHECKED)
    const row = view.files[0]!
    await screen.findByTestId('files')

    expect(screen.getAllByText(row.classification.say).length).toBeGreaterThan(0)
    // Nothing passes as confirmed by default.
    expect(await screen.findByTestId(`mark-${row.name}`)).toHaveTextContent(
      'Recognized, not confirmed',
    )
  })

  it('tells an empty study to bring its files in', async () => {
    await open(EMPTY)
    expect(await screen.findByText('No files yet.')).toBeInTheDocument()
    expect(await screen.findByTestId('next')).toHaveTextContent("Bring in the study's files")
  })
})

describe('the file check', () => {
  it('sums up what it found, and groups the findings', async () => {
    await open(CHECKED)
    const view = served(CHECKED)
    const counts = view.check!.counts

    expect(await screen.findByTestId('check-summary')).toHaveTextContent('Nothing blocks')
    const findings = within(await screen.findByTestId('findings'))
    expect(findings.getByText(`Worth a look (${counts.look})`)).toBeInTheDocument()
    expect(
      findings.getByText(`Expected for this kind of package (${counts.expected})`),
    ).toBeInTheDocument()
  })

  it('says each finding in plain words, naming no file id', async () => {
    await open(CHECKED)
    const view = served(CHECKED)
    const worth = view.issues.find((one) => one.group === 'look')!

    const found = await screen.findByTestId(`finding-${worth.id}`)
    expect(found).toHaveTextContent(worth.say)
    expect(found.textContent ?? '').not.toContain('scan-')
  })

  it('says when a problem must be fixed before anything is combined', async () => {
    const view = served(CHECKED)
    server.use(
      http.get(`${API_V2}/studies/:id/files`, () =>
        HttpResponse.json({
          ...view,
          check: { ...view.check, counts: { fix: 2, look: 0, expected: 0 } },
        }),
      ),
    )
    await open(CHECKED)
    expect(await screen.findByTestId('check-summary')).toHaveTextContent(
      '2 problems must be fixed before the files can be combined.',
    )
  })

  it('warns when the files changed after the check ran', async () => {
    const view = served(CHECKED)
    server.use(
      http.get(`${API_V2}/studies/:id/files`, () =>
        HttpResponse.json({
          ...view,
          check: {
            ...view.check,
            current: false,
            why_not_current: 'organ_weights.xlsx came into the study after the check ran.',
          },
        }),
      ),
    )
    await open(CHECKED)
    expect(await screen.findByTestId('check-stale')).toHaveTextContent(
      'organ_weights.xlsx came into the study after the check ran.',
    )
  })

  it('says a check has not run yet rather than showing an empty result', async () => {
    const view = served(CHECKED)
    server.use(
      http.get(`${API_V2}/studies/:id/files`, () =>
        HttpResponse.json({ ...view, check: null, issues: [] }),
      ),
    )
    await open(CHECKED)
    expect(await screen.findByTestId('check-not-run')).toHaveTextContent('Not checked yet.')
  })
})

describe('what the report would be built from', () => {
  it('lists each assay with the files behind it', async () => {
    await open(CHECKED)
    const view = served(CHECKED)
    const coverage = within(await screen.findByTestId('coverage'))

    for (const row of view.coverage) {
      expect(coverage.getAllByText(row.assay).length).toBeGreaterThan(0)
    }
  })
})

describe('a study whose data is not its own', () => {
  it('says so, and offers nothing', async () => {
    await open(REPORT)
    const view = served(REPORT)

    expect(await screen.findByTestId('takes-no-files')).toHaveTextContent(
      view.takes_files.say as string,
    )
    expect(screen.queryByTestId('files')).not.toBeInTheDocument()
    expect(screen.queryByTestId('check')).not.toBeInTheDocument()
  })
})

describe('files that cannot be read', () => {
  it('shows the backend’s refusal in its own words, not a blank page', async () => {
    server.use(
      http.get(`${API_V2}/studies/:id/files`, () =>
        HttpResponse.json(
          {
            error: {
              code: 'damaged_session_file',
              status: 422,
              message: 'validation_report.json is not valid JSON',
              say: 'A file this study keeps is damaged and cannot be read.',
              fix: 'M2',
              details: {},
            },
          },
          { status: 422 },
        ),
      ),
    )
    renderApp(`/studies/${CHECKED}/files`)
    const refusal = await screen.findByText(
      'A file this study keeps is damaged and cannot be read.',
    )
    expect(refusal).toBeInTheDocument()
    expect(screen.queryByTestId('files')).not.toBeInTheDocument()
  })
})

describe('what the step does not settle', () => {
  it('says what the application will not judge, rather than pretending to', async () => {
    await open(CHECKED)
    const said = await screen.findByTestId('acts-not-built')
    expect(said).toHaveTextContent('What this step does not settle')
    expect(said).toHaveTextContent('the application does not choose between them')
  })
})

describe('a PDF among the study’s files', () => {
  /** The checked study, with an inhaled dose document the application read. */
  function withPdf() {
    const view = structuredClone(served(CHECKED))
    const like = view.files[0]!
    view.files.push({
      ...like,
      name: 'Theoretical_Inhaled_Dose.pdf',
      kind: 'pdf',
      kind_say: 'PDF',
      type: 'pdf',
      bm2: null,
      tables: [{ ...(like.tables[0] ?? ({} as never)), sexes: [], doses: [0, 1, 10], dose_unit: 'ppm', animals: 0, measurements: 0, measurement_sample: [] }],
      read: {
        say: 'Doses computed from the study-day-0 body weights; they agree with the document in every group.',
        molecular_weight: {
          value: 147.01,
          say: 'Molecular weight 147.01, solved from the document’s doses; no file states it.',
        },
      },
      classification: {
        ...like.classification,
        status: 'read_for_itself',
        say: 'the theoretical inhaled dose of each exposure group',
        guess: null,
      },
      acts: {
        ...like.acts,
        classify: {
          allowed: false,
          code: 'read_for_itself',
          say: 'Nobody states what this file is: the application reads it.',
        },
      },
    })
    server.use(http.get(`${API_V2}/studies/${CHECKED}/files`, () => HttpResponse.json(view)))
    return view
  }

  it('says what was read of it and the molecular weight that was solved', async () => {
    withPdf()
    await open(CHECKED)
    const name = 'Theoretical_Inhaled_Dose.pdf'

    expect(await screen.findByTestId(`mark-${name}`)).toHaveTextContent('Read by the application')
    expect(screen.getByTestId(`read-${name}`)).toHaveTextContent(
      'Doses computed from the study-day-0 body weights',
    )
    expect(screen.getByTestId(`molecular-weight-${name}`)).toHaveTextContent(
      'Molecular weight 147.01, solved from the document’s doses; no file states it.',
    )
    expect(screen.getByText('3 dose groups (ppm)')).toBeInTheDocument()
  })

  it('does not offer to say what it is, and still offers to remove it', async () => {
    const view = withPdf()
    await open(CHECKED)
    await screen.findByTestId('mark-Theoretical_Inhaled_Dose.pdf')

    // One "Say what it is" for each file a person can speak for, none for the PDF.
    const sayable = view.files.filter((row) => row.acts.classify.code !== 'read_for_itself')
    expect(screen.queryAllByRole('button', { name: 'Say what it is' })).toHaveLength(sayable.length)
    expect(sayable.length).toBe(view.files.length - 1)
  })

  /** The laboratory's concentration summary, with how the computed table compared with it. */
  function withSummary(comparison: NonNullable<FilesView['files'][number]['comparison']>) {
    const view = withPdf()
    const row = view.files[view.files.length - 1]!
    row.name = 'PA48_Summary.pdf'
    row.read = { say: 'Blood; study day(s) 4', molecular_weight: null }
    row.comparison = comparison
    server.use(http.get(`${API_V2}/studies/${CHECKED}/files`, () => HttpResponse.json(view)))
  }

  it('says on the summary’s row that the computed table agrees with it', async () => {
    withSummary({
      state: 'agrees',
      say: 'The computed concentration table agrees with PA48_Summary.pdf in all 126 cells.',
      differences: 0,
      printed_otherwise: 0,
      cells: 126,
      blocks_publishing: false,
      fix: 'P1',
    })
    await open(CHECKED)
    const said = await screen.findByTestId('comparison-PA48_Summary.pdf')
    expect(said).toHaveTextContent('Computed table agrees')
    expect(said).toHaveTextContent('in all 126 cells')
    expect(said).not.toHaveTextContent('Holds publishing')
    expect(within(said).queryByRole('link')).not.toBeInTheDocument()
  })

  it('says a difference holds publishing, and sends the reader to where each one is listed', async () => {
    withSummary({
      state: 'differs',
      say: 'The computed concentration table differs from PA48_Summary.pdf in 2 of 126 cells. This holds publishing.',
      differences: 2,
      printed_otherwise: 0,
      cells: 126,
      blocks_publishing: true,
      fix: 'P1',
    })
    await open(CHECKED)
    const said = await screen.findByTestId('comparison-PA48_Summary.pdf')
    expect(said).toHaveTextContent('Computed table differs')
    expect(said).toHaveTextContent('Holds publishing')
    expect(said).toHaveTextContent('in 2 of 126 cells')
    expect(within(said).getByRole('link', { name: 'See each difference on the Process page' })).toHaveAttribute(
      'href',
      `/studies/${CHECKED}/process`,
    )
  })
})
