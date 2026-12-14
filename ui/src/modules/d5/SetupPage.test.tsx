import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SETUP_MEMBER, SETUP_REPORT, SETUP_STUDY, setPeopleElsewhere } from '../../api/mocks/d5'
import { renderApp } from '../../test/render'
import { DISCARD, PICK_PERSON, SAVE, UNSAVED } from './words'

/** Report setup (D5, first version): who wrote the report and how it is published. */

async function open(id: string) {
  const r = renderApp(`/studies/${id}/setup`)
  await screen.findByRole('heading', { level: 3, name: 'Report setup' })
  return r
}

const save = () => screen.getByRole('button', { name: SAVE })

describe('a study that is a report by itself', () => {
  it('offers the people stated on other reports to pick from, and adds the one picked as a row that can be changed', async () => {
    setPeopleElsewhere([
      { name: 'A. Silva', role: 'Study Scientist', affiliation: 'NIEHS', contribution: 'Conducted studies and evaluated data', roster: 'authors', from: 'DTXSID0000001' },
      { name: 'B. Okafor', role: '', affiliation: 'Contractor', contribution: 'Provided data management', roster: 'contributors', from: 'DTXSID0000001' },
    ])
    const { user } = await open(SETUP_STUDY)
    const authors = within(screen.getByTestId('roster-authors'))
    await user.click(authors.getByRole('combobox', { name: `Authors: ${PICK_PERSON}` }))
    await user.click(await screen.findByText('A. Silva, NIEHS (an author of DTXSID0000001)'))
    expect(screen.getByRole('textbox', { name: 'Authors 1: Name' })).toHaveValue('A. Silva')
    expect(screen.getByRole('textbox', { name: 'Authors 1: Affiliation' })).toHaveValue('NIEHS')
    expect(screen.getByRole('textbox', { name: 'Authors 1: Contribution' })).toHaveValue('Conducted studies and evaluated data')
    expect(screen.getByTestId('unsaved')).toHaveTextContent(UNSAVED)
    // a person already on the list is not offered again
    await user.click(authors.getByRole('combobox', { name: `Authors: ${PICK_PERSON}` }))
    expect(screen.queryByText('A. Silva, NIEHS (an author of DTXSID0000001)')).toBeNull()
    expect(await screen.findByText('B. Okafor, Contractor (a contributor of DTXSID0000001)')).toBeInTheDocument()
  }, 20000)

  it('offers no list to pick from when no other report states anybody', async () => {
    await open(SETUP_STUDY)
    expect(screen.queryByTestId('pick-authors')).toBeNull()
  })

  it('says what is not stated, and offers nothing to save until something is typed', async () => {
    await open(SETUP_STUDY)
    expect(screen.getByTestId('setup-summary')).toHaveTextContent('No author is stated')
    expect(screen.getByTestId('none-authors')).toHaveTextContent('No author is listed.')
    expect(screen.getByTestId('printed-authors')).toHaveTextContent('[authors pending]')
    expect(screen.getByTestId('printed-publication')).toHaveTextContent('DOI: to be assigned upon publication')
    // the strain designation is a study fact: stated on Study facts, not here
    expect(screen.queryByRole('textbox', { name: 'Strain designation' })).not.toBeInTheDocument()
    expect(save()).toBeDisabled()
    expect(screen.queryByTestId('unsaved')).not.toBeInTheDocument()
    expect(screen.getByTestId('setup-not-built')).toHaveTextContent('Which sections the report has is stated on the Report definition page')
  })

  it('an author typed and saved is what the report prints, and the page says it was saved', async () => {
    const { user } = await open(SETUP_STUDY)
    await user.click(screen.getByRole('button', { name: /Add an author/ }))
    await user.type(screen.getByRole('textbox', { name: 'Authors 1: Name' }), 'J.A. Smith')
    await user.type(screen.getByRole('textbox', { name: 'Authors 1: Role' }), 'Study Scientist')
    await user.type(screen.getByRole('textbox', { name: 'Authors 1: Affiliation' }), 'NIEHS')
    await user.type(screen.getByRole('textbox', { name: 'DOI' }), 'https://doi.org/10.22427/NIEHS-12')
    expect(screen.getByTestId('unsaved')).toHaveTextContent(UNSAVED)
    // not printed until saved
    expect(screen.getByTestId('printed-authors')).toHaveTextContent('[authors pending]')

    await user.click(save())
    expect(await screen.findByTestId('saved')).toHaveTextContent('Saved. The report prints these from now on.')
    expect(screen.getByTestId('printed-authors')).toHaveTextContent('J.A. Smith, Study Scientist, NIEHS')
    expect(screen.getByTestId('printed-publication')).toHaveTextContent('DOI: 10.22427/NIEHS-12')
    // the address form was reduced to the DOI, and the form holds what is on record
    expect(screen.getByRole('textbox', { name: 'DOI' })).toHaveValue('10.22427/NIEHS-12')
    expect(screen.getByTestId('setup-summary')).toHaveTextContent('No contributor is stated')
    expect(save()).toBeDisabled()
  })

  it('the order of the list is the order of the report: a row moves up, another is taken off', async () => {
    const { user } = await open(SETUP_STUDY)
    for (const [i, name] of ['First', 'Second'].entries()) {
      await user.click(screen.getByRole('button', { name: /Add an author/ }))
      await user.type(screen.getByRole('textbox', { name: `Authors ${i + 1}: Name` }), name)
    }
    await user.click(screen.getByRole('button', { name: 'Move author 2 up' }))
    expect(screen.getByRole('textbox', { name: 'Authors 1: Name' })).toHaveValue('Second')
    await user.click(screen.getByRole('button', { name: 'Take author 2 off the list' }))
    await user.click(save())
    await screen.findByTestId('saved')
    const printed = within(screen.getByTestId('printed-authors')).getAllByRole('listitem')
    expect(printed.map((li) => li.textContent)).toEqual(['Second'])
  })

  it('what is wrong is said where it is, and nothing is saved', async () => {
    const { user } = await open(SETUP_STUDY)
    await user.click(screen.getByRole('button', { name: /Add an author/ }))
    await user.type(screen.getByRole('textbox', { name: 'Authors 1: Role' }), 'Study Scientist')
    await user.type(screen.getByRole('textbox', { name: 'DOI' }), 'not a doi')
    await user.click(save())
    expect(await within(screen.getByTestId('roster-authors')).findByText('Row 1 of the authors names no person.')).toBeInTheDocument()
    expect(within(screen.getByTestId('publication')).getByText(/"not a doi" is not a DOI\./)).toBeInTheDocument()
    expect(screen.getByTestId('save-act')).toHaveTextContent('Nothing was saved')
    expect(screen.getByTestId('printed-authors')).toHaveTextContent('[authors pending]')
    // what was typed is still there to correct
    expect(screen.getByRole('textbox', { name: 'Authors 1: Role' })).toHaveValue('Study Scientist')
    expect(screen.getByTestId('unsaved')).toBeInTheDocument()
  })

  it('discarding puts the form back to what is on record', async () => {
    const { user } = await open(SETUP_STUDY)
    await user.type(screen.getByRole('textbox', { name: 'DOI' }), '10.22427/NIEHS-12')
    await user.click(screen.getByRole('button', { name: DISCARD }))
    expect(screen.getByRole('textbox', { name: 'DOI' })).toHaveValue('')
    expect(screen.queryByTestId('unsaved')).not.toBeInTheDocument()
  })
})

describe('a report over several studies, and a study of one', () => {
  it('the report states the people and the publication details, and points at each study’s facts for its strain', async () => {
    await open(SETUP_REPORT)
    const whose = screen.getByTestId('whose')
    expect(whose).toHaveTextContent('This report covers several studies.')
    expect(within(whose).getByRole('link', { name: /Open Study facts of the rat study/ })).toHaveAttribute('href', `/studies/${SETUP_REPORT}_rat/facts`)
    expect(screen.getByRole('textbox', { name: 'Authors 1: Name' })).toHaveValue('A. Author')
    expect(screen.getByTestId('publication')).toBeInTheDocument()
    expect(screen.queryByTestId('strain')).not.toBeInTheDocument()
  })

  it('a study of a report states nothing here, and links to the report', async () => {
    await open(SETUP_MEMBER)
    const whose = screen.getByTestId('whose')
    expect(whose).toHaveTextContent(`This study is part of the report ${SETUP_REPORT}.`)
    expect(within(whose).getByRole('link', { name: `Open Report setup of the report ${SETUP_REPORT}` })).toHaveAttribute('href', `/studies/${SETUP_REPORT}/setup`)
    expect(screen.queryByTestId('roster-authors')).not.toBeInTheDocument()
    expect(screen.queryByTestId('publication')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: SAVE })).not.toBeInTheDocument()
  })
})
