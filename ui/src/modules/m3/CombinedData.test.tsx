import { screen, waitFor, within } from '@testing-library/react'
import { HttpResponse, delay, http } from 'msw'
import { describe, expect, it, onTestFinished } from 'vitest'
import { setDemoStage, setStatisticsCheck } from '../../api/mocks/demoData'
import { REFUSAL_RUN_IN_FLIGHT, STATE_UPLOADED } from '../../api/mocks/fixtures'
import {
  DATASET_FINISHED,
  DATASET_LIVE_VALIDATED,
  DEMO_FINISHED_RAT,
  DEMO_LIVE_RAT,
  DEMO_LIVE_REPORT,
  SOURCES_FINISHED,
  STATE_LIVE_VALIDATED,
  STATISTICS_CHECK_FINISHED,
} from '../../api/mocks/fixtures/demoData'
import { server } from '../../api/mocks/node'
import { renderApp } from '../../test/render'
import { COMBINE_LABEL } from './CombineAct'

/**
 * Combined data (the demo path, S1), against the backend's own answers for
 * the NIEHS-12 pair: the live rat study, which the act moves on, and the
 * finished one, which only reads.
 */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/dataset`)
  await screen.findByRole('heading', { level: 3, name: 'Combined data' })
  return r
}

const combine = () => screen.getByRole('button', { name: COMBINE_LABEL })

/** The acts the page sends from now on, as "POST /path"; read when the test ends. */
function countActs(): () => string[] {
  const seen: string[] = []
  const listen = ({ request }: { request: Request }) => {
    if (request.method === 'POST') seen.push(`POST ${new URL(request.url).pathname}`)
  }
  server.events.on('request:start', listen)
  onTestFinished(() => server.events.removeListener('request:start', listen))
  return () => seen
}

/** The refusal explainer that carries `title` (a page has other alerts: its notices). */
async function refusal(title: string): Promise<HTMLElement> {
  return (await screen.findByText(title)).closest('[role="alert"]') as HTMLElement
}

/** Choose a results table under "Follow a table back". */
async function follow(user: ReturnType<typeof renderApp>['user'], name: string) {
  const radio = await screen.findByRole('radio', { name })
  await user.click(radio.closest('label') as HTMLElement)
}

describe('the page in the study frame', () => {
  it("keeps the study's header above it", async () => {
    await open(DEMO_LIVE_RAT)
    expect(screen.getByLabelText('Study id')).toHaveTextContent(DEMO_LIVE_RAT)
    expect(screen.getByRole('link', { name: 'This step on the API page' })).toHaveAttribute('href', '/docs')
    expect(screen.getByRole('link', { name: 'This step on the API page' })).toHaveAttribute('target', '_blank')
    expect(screen.getByText(/the group “Combined data”/)).toBeInTheDocument()
  })
})

describe('before the files are combined', () => {
  it('shows the files as the file check recognized them, and each assay from workbook to converted table', async () => {
    await open(DEMO_LIVE_RAT)
    expect(await screen.findByTestId('not-combined')).toHaveTextContent('The files are not combined yet.')
    const files = within(screen.getByTestId('files'))
    for (const f of DATASET_LIVE_VALIDATED.files) expect(files.getByText(f.filename)).toBeInTheDocument()
    expect(files.getAllByText('Workbook').length).toBeGreaterThan(0)
    expect(files.getAllByText('Converted table').length).toBeGreaterThan(0)
    expect(files.getByText('BMDExpress project')).toBeInTheDocument()

    const chains = screen.getByTestId('assay-chains')
    const bodyWeight = within(chains).getByText('Body Weight').closest('tr') as HTMLElement
    expect(bodyWeight).toHaveTextContent('108020006_Individual_Animal_Body_Weight_Data_Rats.xlsx')
    expect(bodyWeight).toHaveTextContent('body_weight_truth_female.txt')
    expect(bodyWeight).toHaveTextContent("converted from 108020006_Individual_Animal_Body_Weight_Data_Rats.xlsx (recorded in the table's own notes)")
    // nothing is combined: no experiment, no "taken into the dataset" column
    expect(screen.queryByTestId('experiments')).not.toBeInTheDocument()
    expect(within(chains).queryByText('Taken into the dataset from')).not.toBeInTheDocument()
  })

  it('offers the one act when the backend says combining is legal', async () => {
    await open(DEMO_LIVE_RAT)
    await screen.findByTestId('files')
    expect(STATE_LIVE_VALIDATED.legal_actions).toContain('INTEGRATE')
    expect(combine()).toBeEnabled()
    expect(screen.queryByTestId('combine-why-not')).not.toBeInTheDocument()
  })

  it('disables the act when the backend does not allow it, and says why from the state', async () => {
    // The live study as it would stand with files not yet checked: the stage,
    // the legal actions and the next step are the backend's own for that stage.
    server.use(
      http.get('/api/v2/studies/:id/state', () =>
        HttpResponse.json({
          ...STATE_LIVE_VALIDATED,
          phase: STATE_UPLOADED.phase,
          legal_actions: STATE_UPLOADED.legal_actions,
          stands: STATE_UPLOADED.stands,
        }),
      ),
    )
    await open(DEMO_LIVE_RAT)
    await screen.findByTestId('files')
    expect(STATE_UPLOADED.legal_actions).not.toContain('INTEGRATE')
    expect(combine()).toBeDisabled()
    const why = screen.getByTestId('combine-why-not')
    expect(why).toHaveTextContent(`Not available now: ${STATE_UPLOADED.stands.say}.`)
    expect(within(why).getByRole('link', { name: STATE_UPLOADED.stands.next?.say })).toHaveAttribute('href', `/studies/${DEMO_LIVE_RAT}/files`)
  })

  it('combines the files in a foreground wait, once, then shows the dataset and what the run did', async () => {
    const acts = countActs()
    const { user } = await open(DEMO_LIVE_RAT)
    await screen.findByTestId('files')
    // As against the real backend: the dataset is re-read before the state is,
    // so the page changes while the wait is still open.
    server.use(
      http.get('/api/v2/studies/:id/state', async () => {
        await delay(150)
        return undefined
      }),
    )
    await user.click(combine())
    const outcome = await screen.findByTestId('combine-outcome')
    expect(outcome).toHaveTextContent('The files were combined into one dataset.')
    expect(outcome).toHaveTextContent("9 experiments; 5 result sets of the study's own benchmark dose analysis")
    // the next step is the backend's, re-read after the run
    expect(within(outcome).getByRole('link', { name: 'Process the data' })).toHaveAttribute('href', `/studies/${DEMO_LIVE_RAT}/process`)
    expect(await screen.findByTestId('experiments')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 6000 })
    // combined: the act is not offered again
    expect(screen.queryByRole('button', { name: COMBINE_LABEL })).not.toBeInTheDocument()
    // The page changes while the act runs (the dataset appears); the wait must
    // not start the act a second time (it did, once: found in a live run).
    expect(acts()).toEqual([`POST /api/v2/studies/${DEMO_LIVE_RAT}/integrate`])
  })

  it('shows a refusal of the act through the refusal explainer, and changes nothing', async () => {
    server.use(http.post('/api/v2/studies/:id/integrate', () => HttpResponse.json(REFUSAL_RUN_IN_FLIGHT, { status: 409 })))
    const { user } = await open(DEMO_LIVE_RAT)
    await screen.findByTestId('files')
    await user.click(combine())
    const alert = await refusal('The run did not finish')
    expect(alert).toHaveTextContent(REFUSAL_RUN_IN_FLIGHT.error.say)
    await user.click(screen.getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument(), { timeout: 6000 })
    expect(screen.getByTestId('not-combined')).toBeInTheDocument()
    expect(combine()).toBeEnabled()
  })

  it('explains a dataset that cannot be read, and offers to try again', async () => {
    server.use(
      http.get('/api/v2/studies/:id/dataset', () =>
        HttpResponse.json(
          { error: { code: 'dataset_invalid', status: 422, message: 'BMDProject schema validation failed', say: "The study's combined dataset doesn't have the form the report needs.", fix: 'M3', details: {} } },
          { status: 422 },
        ),
      ),
    )
    await open(DEMO_LIVE_RAT)
    const alert = await refusal('The combined data could not be read')
    expect(alert).toHaveTextContent("The study's combined dataset doesn't have the form the report needs.")
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: COMBINE_LABEL })).not.toBeInTheDocument()
  })
})

describe('after the files are combined', () => {
  it('lists the experiments with the file each came from and whether the study’s own benchmark doses are in the dataset', async () => {
    await open(DEMO_FINISHED_RAT)
    const table = within(await screen.findByTestId('experiments'))
    const experiments = DATASET_FINISHED.experiments ?? []
    expect(experiments).toHaveLength(9)
    for (const e of experiments) {
      const row = table.getByText(e.name as string).closest('tr') as HTMLElement
      expect(row).toHaveTextContent(e.taken_from?.filename as string)
      expect(row).toHaveTextContent(e.own_benchmark_doses ? 'In the dataset' : 'Not among the files')
    }
    const organ = table.getByText('organ_weights_truth_female').closest('tr') as HTMLElement
    expect(organ).toHaveTextContent('Organ Weight')
    expect(organ).toHaveTextContent('Female')
    expect(organ).toHaveTextContent('organ_weights_truth_female.txt')
  })

  it('shows each assay from workbook to converted table to the file the dataset took', async () => {
    await open(DEMO_FINISHED_RAT)
    const chains = await screen.findByTestId('assay-chains')
    expect(within(chains).getAllByText('Taken into the dataset from').length).toBeGreaterThan(0)
    const organ = within(chains).getByText('Organ Weight').closest('tr') as HTMLElement
    expect(organ).toHaveTextContent('108020006_Individual_Animal_Organ_Weight_Data_Rats.xlsx')
    expect(organ).toHaveTextContent('the converted table')
    const genes = within(chains).getByText('Gene expression').closest('tr') as HTMLElement
    expect(genes).toHaveTextContent('the BMDExpress project')
  })

  it('lists the values the package says were left out of the analysis, with the reason and the file', async () => {
    await open(DEMO_FINISHED_RAT)
    const leftOut = within(await screen.findByTestId('left-out'))
    const row = leftOut.getByText('Bile salts/acids').closest('tr') as HTMLElement
    expect(row).toHaveTextContent('202')
    expect(row).toHaveTextContent('Clinical Chemistry')
    expect(row).toHaveTextContent('SD5')
    expect(row).toHaveTextContent('The published report left it out')
    expect(row).toHaveTextContent('NIEHS-12_Excluded_Values_Rats.csv')
    expect(screen.getByText('Values left out of the analysis (1)')).toBeInTheDocument()
  })

  it('shows no such list for a study whose package leaves nothing out', async () => {
    server.use(http.get(`/api/v2/studies/${DEMO_FINISHED_RAT}/dataset`, () => HttpResponse.json({ ...DATASET_FINISHED, left_out: [] })))
    await open(DEMO_FINISHED_RAT)
    await screen.findByTestId('assay-chains')
    expect(screen.queryByTestId('left-out')).not.toBeInTheDocument()
  })

  it("lists the study team's benchmark doses as they were combined, with the values filled in", async () => {
    const team = {
      file: 'x_NonGenomic.bm2',
      study_number: '108020006',
      basis: 'workbooks',
      analyses: 1,
      results: [
        { assay: 'Clinical Chemistry', sex: 'Female', endpoint: 'Cholesterol', team_endpoint: 'Cholesterol', analysis: 'a', bmd: 259.4375, bmdl: 126.152, bmdu: null, imputed: 1, imputed_doses: ['10.0'], differing: 0, prints: 'viable', prints_say: 'As a benchmark dose' },
        { assay: 'Organ Weight', sex: 'Female', endpoint: 'Liver', team_endpoint: 'Liver Weight Absolute', analysis: 'a', bmd: null, bmdl: null, bmdu: null, imputed: 0, imputed_doses: [], differing: 2, prints: 'failure', prints_say: 'NVM (no viable model: the analysis gave no result)' },
        { assay: 'Clinical Chemistry', sex: 'Female', endpoint: 'A/G Ratio', team_endpoint: 'A/G ratio', analysis: 'a', bmd: 6, bmdl: 3, bmdu: null, imputed: 0, imputed_doses: [], differing: 0, compared: false, not_compared_say: 'Not compared: the application calculates this endpoint.', prints: 'viable', prints_say: 'As a benchmark dose' },
      ],
      imputed: 1,
      differing: 2,
      unmatched: [{ endpoint: 'Glucose', analysis: 'a', why: "the study's data has no endpoint of this name" }],
      say: "2 benchmark doses of the study team's analysis are in the dataset.",
    }
    server.use(http.get(`/api/v2/studies/${DEMO_FINISHED_RAT}/dataset`, () => HttpResponse.json({ ...DATASET_FINISHED, team_analyses: [team] })))
    await open(DEMO_FINISHED_RAT)
    const table = within(await screen.findByTestId('team-analyses'))
    const cholesterol = table.getByText('259.4').closest('tr') as HTMLElement
    expect(cholesterol).toHaveTextContent('259.4')
    expect(cholesterol).toHaveTextContent('1 (dose 10.0)')
    const liver = table.getByText('Liver Weight Absolute').closest('tr') as HTMLElement
    expect(liver).toHaveTextContent('NVM (no viable model: the analysis gave no result)')
    expect(cholesterol).toHaveTextContent('As a benchmark dose')
    expect(liver).toHaveTextContent('2')
    expect(screen.getByTestId('team-analyses-say')).toHaveTextContent('2 benchmark doses')
    expect(screen.getByTestId('team-analyses-unmatched')).toHaveTextContent('Glucose')
    const ratio = table.getByText('A/G ratio').closest('tr') as HTMLElement
    expect(within(ratio).getAllByText('Not compared')).toHaveLength(2)
    expect(screen.getByTestId('team-analyses-not-compared')).toHaveTextContent('A/G Ratio: the application calculates this endpoint')
  })

  it("shows the animal accounting's summary", async () => {
    await open(DEMO_FINISHED_RAT)
    const accounting = await screen.findByTestId('accounting')
    expect(accounting).toHaveTextContent('The accounting found no inconsistency between the files.')
    expect(within(accounting).getByRole('table', { name: 'Animals by dose group' })).toHaveTextContent('500')
    expect(within(accounting).getByRole('table', { name: 'Animals found per assay, by kind of file' })).toHaveTextContent('Organ Weight')
  })

  it('says so when the report has no results tables yet, and links to Process', async () => {
    setDemoStage('combined')
    await open(DEMO_LIVE_RAT)
    const none = await screen.findByTestId('no-tables')
    expect(none).toHaveTextContent('The report has no results tables yet.')
    expect(within(none).getByRole('link', { name: 'Go to Process' })).toHaveAttribute('href', `/studies/${DEMO_LIVE_RAT}/process`)
  })
})

describe('follow a table back', () => {
  it('writes out the statistic of a row, with the formulas and the values of the experiment', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Chemistry')
    const female = within(await screen.findByTestId('sources-Female'))
    const row = female.getAllByText('Alanine aminotransferase')[0]!.closest('tr') as HTMLElement
    await user.click(within(row).getByRole('button', { name: 'Show the calculation' }))
    const body = within(await screen.findByTestId('calc-body'))
    // what is computed now agrees with the table as printed
    expect(screen.getByTestId('calc-agrees')).toHaveTextContent('agrees with the table as printed')
    const cells = within(screen.getByTestId('calc-cells'))
    expect(cells.getByText('55.2 ± 1.6*')).toBeInTheDocument()
    expect(cells.getAllByText("Dunn's test").length).toBeGreaterThan(0)
    // the steps, each with its formula, the experiment's values and the result
    expect(body.getByText("2. The trend: Jonckheere's test")).toBeInTheDocument()
    expect(body.getByText('E[J] = (N² − Σ nᵢ²) / 4')).toBeInTheDocument()
    expect(body.getByText('= (40² − (10² + 5² + 5² + 5² + 5² + 5² + 5²)) / 4')).toBeInTheDocument()
    expect(body.getByText('= 337.5')).toBeInTheDocument()
    expect(body.getByText("4. Each dose against the control: Dunn's test")).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Back to the table' }))
    await waitFor(() => expect(screen.queryByTestId('calc-body')).not.toBeInTheDocument())
    // a heading and a count row offer no calculation
    const n = female.getAllByText('n')[0]!.closest('tr') as HTMLElement
    expect(within(n).queryByRole('button', { name: 'Show the calculation' })).toBeNull()
  }, 20000)

  it('says why a row is not written out', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Chemistry')
    const female = within(await screen.findByTestId('sources-Female'))
    const row = female.getAllByText('Cholesterol')[0]!.closest('tr') as HTMLElement
    await user.click(within(row).getByRole('button', { name: 'Show the calculation' }))
    expect(await screen.findByTestId('calc-not-followed')).toHaveTextContent('The calculation of this row is not written out.')
  }, 20000)

  it('checks the statistics of every table against what is computed now, and lists a cell that differs', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    const check = within(await screen.findByTestId('statistics-check'))
    expect(screen.queryByTestId('statistics-check-say')).toBeNull() // nothing is computed until it is asked for
    await user.click(check.getByRole('button', { name: 'Check the statistics against the tables' }))
    expect(await screen.findByTestId('statistics-check-say')).toHaveTextContent(
      'The statistics computed now are the ones the tables print: 315 cells of 45 rows',
    )
    expect(screen.getByTestId('statistics-check-not-followed')).toHaveTextContent('Clinical Observations')

    setStatisticsCheck({
      ...STATISTICS_CHECK_FINISHED,
      agrees: false,
      say: '1 cell of the tables as printed differs from what the software computes now.',
      differing: [
        { key: 'bm2_organ-weight', title: 'Organ Weight', sex: 'Female', label: 'Liver Absolute (g)', dose: 800, printed: '11.50 ± 0.40', printed_mark: '', computed_mark: '**', computed_mean: 11.5, differs: ['mark'] },
      ],
    })
    await user.click(check.getByRole('button', { name: 'Check again' }))
    const differing = within(await screen.findByTestId('statistics-check-differing'))
    expect(differing.getByText('Liver Absolute (g)')).toBeInTheDocument()
    expect(differing.getByText('no: the mark')).toBeInTheDocument()
    expect(screen.getByTestId('statistics-check-say')).toHaveTextContent('1 cell of the tables as printed differs')
  }, 20000)

  it('follows each row of a table to its experiment, its file and its workbook, and says where the benchmark doses come from', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Organ Weight')
    const sources = await screen.findByTestId('table-sources')
    const expected = SOURCES_FINISHED['bm2_organ-weight']!.sexes[0]!
    expect(sources).toHaveTextContent('Summary of Select Organ Weights of Female Rats')
    const female = within(screen.getByTestId('sources-Female'))
    // the chain, as recorded
    expect(expected.stops).toBeNull()
    expect(screen.queryByTestId('chain-stops')).not.toBeInTheDocument()
    expect(female.getAllByText('organ_weights_truth_female').length).toBeGreaterThan(0)
    expect(female.getByText(/Its endpoints: Heart, Kidney-Left/)).toBeInTheDocument()
    expect(female.getByText("(recorded in the table's own notes)")).toBeInTheDocument()
    // the benchmark doses: fit here, at one standard deviation
    expect(expected.benchmark_dose?.source).toBe('inferred')
    expect(female.getAllByText('Fit by this application').length).toBeGreaterThan(0)
    expect(female.getByText(/Benchmark response: 1 standard deviation from the mean\./)).toBeInTheDocument()
    // row by row
    const liver = female.getByText('Liver Absolute (g)').closest('tr') as HTMLElement
    const row = expected.rows.find((r) => r.label === 'Liver Absolute (g)')!
    expect(liver).toHaveTextContent('organ_weights_truth_female.txt')
    expect(liver).toHaveTextContent('108020006_Individual_Animal_Organ_Weight_Data_Rats.xlsx')
    expect(liver).toHaveTextContent(row.bmd as string)
    expect(liver).toHaveTextContent(row.bmdl as string)
    expect(liver).toHaveTextContent('Fit by this application')
    // a row with no benchmark dose printed claims no origin for one
    const heart = female.getByText('Heart Absolute (g)').closest('tr') as HTMLElement
    expect(heart).toHaveTextContent('none printed for this row')
    expect(heart).not.toHaveTextContent('Fit by this application')
    // every row is followed to the endpoints it is built from
    for (const r of expected.rows.filter((r) => !r.heading && !r.count_row)) expect(r.built_from, r.label ?? '').not.toBeNull()
    const relative = female.getByText('Heart Relative (mg/g)').closest('tr') as HTMLElement
    expect(relative).toHaveTextContent('Heart, Terminal Body Weight')
    expect(relative).toHaveTextContent("the organ's weight divided by the terminal body weight, per animal")
    expect(sources).not.toHaveTextContent('not known for this row')
  })

  it('names the endpoints a computed row is built from, and how', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Chemistry')
    const female = within(await screen.findByTestId('sources-Female'))
    const ratio = female.getByText('A/G Ratio').closest('tr') as HTMLElement
    expect(ratio).toHaveTextContent('Albumin, Globulin')
    expect(ratio).toHaveTextContent('albumin divided by globulin, per animal')
  })

  it('says so where no rule names an endpoint for a row, and guesses nothing', async () => {
    const answer = structuredClone(SOURCES_FINISHED['bm2_clinical-chemistry']!)
    const row = answer.sexes[0]!.rows.find((r) => r.label === 'A/G Ratio')!
    row.built_from = null
    row.endpoint_in_dataset = false
    server.use(http.get('/api/v2/studies/:id/tables/:key/sources', () => HttpResponse.json(answer)))
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Chemistry')
    const female = within(await screen.findByTestId('sources-Female'))
    expect(female.getByText('A/G Ratio').closest('tr') as HTMLElement).toHaveTextContent('not known for this row')
  })

  it("says which benchmark doses are the study team's analysis of filled-in values", async () => {
    const answer = structuredClone(SOURCES_FINISHED['bm2_organ-weight']!)
    const sex = answer.sexes[0]!
    sex.benchmark_dose = { ...sex.benchmark_dose!, source: 'recorded' }
    sex.team_analysis = { file: 'x_NonGenomic.bm2', study_number: '108020006', benchmark_doses: 4, values_filled_in: 2, values_differing: 0 }
    const liver = sex.rows.find((r) => r.label === 'Liver Absolute (g)')!
    liver.values_filled_in = 2
    liver.filled_in_doses = [10, 50]
    server.use(http.get('/api/v2/studies/:id/tables/:key/sources', () => HttpResponse.json(answer)))
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Organ Weight')
    const female = within(await screen.findByTestId('sources-Female'))
    const note = female.getByTestId('team-analysis-note')
    expect(note).toHaveTextContent("The study's analysis is in x_NonGenomic.bm2.")
    expect(note).toHaveTextContent('2 missing individual values were replaced with the dose-group mean')
    expect(note).toHaveTextContent('of the measured values only')
    expect(female.getByText('Liver Absolute (g)').closest('tr') as HTMLElement).toHaveTextContent(
      "The study's own analysis, run on 2 filled-in values (dose 10, 50)",
    )
  })

  it('follows a table that is counted from a file to that file and its workbook', async () => {
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Observations')
    const female = within(await screen.findByTestId('sources-Female'))
    const expected = SOURCES_FINISHED['bm2_clinical-observations']!.sexes[0]!
    expect(expected.counted_from_files).toBe(true)
    expect(expected.stops).toBeNull()
    expect(screen.queryByTestId('chain-stops')).not.toBeInTheDocument()
    expect(female.getByTestId('counted-from-files')).toHaveTextContent('The dataset holds no experiment for it.')
    expect(female.getByText('This table prints no benchmark dose.')).toBeInTheDocument()
    const row = female.getByText('Lethargic').closest('tr') as HTMLElement
    expect(row).toHaveTextContent('an observation counted in the file')
    expect(row).toHaveTextContent('clinical_obs_truth_female.csv')
    expect(row).toHaveTextContent('108020006_Individual_Animal_Clinical_Observations_Data_Rats.xlsx')
  })

  it('says where the chain stops when a link is not recorded, and guesses nothing', async () => {
    const answer = structuredClone(SOURCES_FINISHED['bm2_clinical-observations']!)
    Object.assign(answer.sexes[0]!, { files: [], counted_from_files: false, stops: 'experiment' })
    server.use(http.get('/api/v2/studies/:id/tables/:key/sources', () => HttpResponse.json(answer)))
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Clinical Observations')
    const stops = await screen.findByTestId('chain-stops')
    expect(stops).toHaveTextContent('The record stops here')
    expect(stops).toHaveTextContent('The dataset has no experiment under the assay name "Clinical Observations"')
    const female = within(screen.getByTestId('sources-Female'))
    const row = female.getByText('Lethargic').closest('tr') as HTMLElement
    expect(within(row).getAllByText('not recorded').length).toBeGreaterThanOrEqual(3)
  })

  it('explains a table that cannot be followed', async () => {
    server.use(
      http.get('/api/v2/studies/:id/tables/:key/sources', () =>
        HttpResponse.json(
          { error: { code: 'table_not_found', status: 404, message: 'no results table', say: "This study's report has no results table bm2_organ-weight.", fix: 'P1', details: {} } },
          { status: 404 },
        ),
      ),
    )
    const { user } = await open(DEMO_FINISHED_RAT)
    await follow(user, 'Organ Weight')
    const alert = await refusal('The table could not be followed back')
    expect(within(alert).getByRole('link', { name: /Go to Process/ })).toHaveAttribute('href', `/studies/${DEMO_FINISHED_RAT}/process`)
  })
})

describe('the finished side of the pair, and a report', () => {
  it('offers no act on the finished report, and links to the same page of the live copy', async () => {
    await open(DEMO_FINISHED_RAT)
    await screen.findByTestId('experiments')
    expect(screen.queryByRole('button', { name: COMBINE_LABEL })).not.toBeInTheDocument()
    const notice = screen.getByTestId('finished-notice')
    expect(notice).toHaveTextContent('This is the finished report, kept as it is for comparison.')
    expect(notice).toHaveTextContent('Combining the files is done on its live copy')
    expect(within(notice).getByRole('link', { name: /Open this page of the live copy/ })).toHaveAttribute('href', `/studies/${DEMO_LIVE_RAT}/dataset`)
  })

  it('offers no act on the finished side even before its files are combined', async () => {
    server.use(http.get('/api/v2/studies/:id/dataset', () => HttpResponse.json({ ...DATASET_LIVE_VALIDATED, id: DEMO_FINISHED_RAT })))
    await open(DEMO_FINISHED_RAT)
    await screen.findByTestId('not-combined')
    expect(screen.queryByRole('button', { name: COMBINE_LABEL })).not.toBeInTheDocument()
  })

  it('shows a choice of the studies on a report, which has no data of its own', async () => {
    renderApp(`/studies/${DEMO_LIVE_REPORT}/dataset`)
    const choice = await screen.findByTestId('study-choice')
    expect(choice).toHaveTextContent('Combined data works on one study at a time.')
    expect(within(choice).getByRole('link', { name: 'Open Combined data of the rat study' })).toHaveAttribute('href', '/studies/DTXSID6020430_live_rat/dataset')
    expect(within(choice).getByRole('link', { name: 'Open Combined data of the mouse study' })).toHaveAttribute('href', '/studies/DTXSID6020430_live_mouse/dataset')
    expect(screen.queryByRole('button', { name: COMBINE_LABEL })).not.toBeInTheDocument()
  })
})
