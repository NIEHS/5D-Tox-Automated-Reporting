/* The stops of the tour, page set by page set, in the order they are visited (tour.js shows them).
 *
 * A stop: `view` is the part of the page it is on (its hash), `at` what it points to (the first
 * such element that can be seen; none, and the words stand in the middle), `title` and `says`.
 * The words address nobody, and say what a part is for before how it is worked.
 */
'use strict';
window.TOUR_PAGES = [
  { path: 'clinpath/', name: 'Clinical pathology', stops: [
    { title: 'Clinical pathology and organ weights',
      says: 'These pages hold the clinical chemistry, hematology and organ weights of Open TG-GATEs as BMDExpress analyzed them: a Williams trend test, the engine\u2019s own effect levels, a benchmark dose by model averaging, and a defined category analysis. One run is one chemical, given once or daily, at one time point, for one kind of data. The tour has a stop for each part; it changes nothing on the way.' },
    { view: '#glance', at: '#glance .cards', title: 'At a glance: the counts',
      says: 'How many endpoints were measured, how many came through the trend test, and how many reached a benchmark dose or an effect level. The second row counts the category analysis.' },
    { view: '#glance', at: '#g-outcomes', title: 'How the endpoints came out',
      says: 'Every endpoint through the trend test, by kind of data and dosing. Green reached a benchmark dose, blue an effect level only, gray responds by the trend test alone. A click on a bar lists those endpoints.' },
    { view: '#glance', at: '#g-sensitive', title: 'The lowest benchmark doses',
      says: 'The most sensitive endpoint of each chemical, as a share of the highest dose tested so chemicals given at very different doses can be compared. Doses that fail the usual checks are left out unless asked for.' },
    { view: '#glance', at: '#g-categories', title: 'The defined categories',
      says: 'The category analysis by category, over every run. A star marks a category where the mapping and the archive disagree. A click lists the category.' },
    { view: '#list', at: '#list-controls', title: 'All endpoints: what is listed',
      says: 'The list starts at one endpoint in every chemical. The chemical box takes the first letters of a name and offers the names that begin that way. The kind of data, the endpoint and the category go together: each offers only what the others leave possible. Defaults returns to the first view; Clear lists everything. What is chosen here is remembered for the next visit.' },
    { view: '#list', at: '#p-list', title: 'Dose/Response',
      says: 'The rows listed, drawn: each point is one group of rats, at its group mean, spread sideways within its dose. Each dose has a box and whiskers. A box dragged around points keeps the chemicals with a point inside it, in the chart and the table alike. A click on a point opens its run.' },
    { view: '#list', at: '#chart-controls', title: 'What the chart shows',
      says: 'Across is the dose level, or the dose in mg/kg. Up is the change from the control group, or the group mean itself when one endpoint is listed. The box and whiskers can be turned off.' },
    { view: '#list', at: '#list-table', block: 'start', title: 'The table, and choosing rows',
      says: 'One row is one endpoint of one run, with BMDExpress\u2019s effect levels and benchmark dose, the NTP biostats level beside them for comparison, and the category. A click on a row chooses it, up to six: a chosen row is drawn on the chart in a color and shape of its own and gets a tab above the list that opens its run. A heading sorts.' },
    { view: '#run/0209/15day/hematology', at: '#p-dose', title: 'One run in depth',
      says: 'Every rat of one run, by dose, for one endpoint, with the group means, the benchmark dose and its bounds, and the effect levels. The buttons above the chart change the endpoint. This run is amiodarone, hematology, day 15.' },
    { view: '#run/0209/15day/hematology', at: '#run table.t', block: 'start', title: 'Every endpoint of the run',
      says: 'What BMDExpress gave for each endpoint that came through the trend test, whether its dose passes the usual checks, and the NTP biostats reading, which is computed here and decides nothing. Below it are the run\u2019s defined categories, with a note where the mapping and the archive disagree.' },
    { view: '#about', at: '#about h2', block: 'start', title: 'How this was done',
      says: 'The settings given to BMDExpress, why the effect levels are the engine\u2019s own, what the checks are, how the categories were run on the saved projects, and why the histopathology is not here.' },
  ] },
  { path: 'catreg/', name: 'Histopathology', stops: [
    { view: '#glance', at: '#glance', block: 'start', title: 'Histopathology: categorical regression',
      says: 'The histopathology is the one part that is not BMDExpress. The severity of each finding is fitted against dose and time with EPA\u2019s CatReg, which gives an extra risk dose. Where no curve can be fitted, a lowest effect level is called from incidence alone.' },
    { at: '#sets', title: 'Two sets of fits',
      says: 'Dose and time together, one fit per test; or dose alone, one fit per time point. The pages show one set at a time.' },
    { view: '#list', at: '#list', block: 'start', title: 'All findings',
      says: 'Every organ and finding of every test, with its verdict. A row opens its fit.' },
    { view: '#about', at: '#about h2', block: 'start', title: 'How this was done',
      says: 'The model, what was made of the pathologists\u2019 records, the verdicts, and where each chart comes from.' },
  ] },
  { path: 'expression/', name: 'Gene expression', stops: [
    { view: '#glance', at: '#glance', block: 'start', title: 'Gene expression: benchmark doses',
      says: 'The arrays through BMDExpress, one test, organ and time point at a time. The runs take several days, and these pages show them as they stand: how many are done, and how many probe sets come through each step.' },
    { view: '#runs', at: '#runs', block: 'start', title: 'All runs',
      says: 'Every run with its counts. A finished run opens in depth, with its genes.' },
  ] },
  { path: 'explore/', name: 'Explore the data', stops: [
    { view: '#overview', at: '#main', block: 'start', title: 'The data itself',
      says: 'The archive before any modeling: the compounds, the tests, the animals and what was measured in them.' },
    { at: '#nav', title: 'Ways in',
      says: 'By compound, by endpoint, by finding or by gene; compounds whose responses resemble each other; and genes set against findings. \u201cThe numbers\u201d says where each figure comes from. That is the last stop.' },
  ] },
];
