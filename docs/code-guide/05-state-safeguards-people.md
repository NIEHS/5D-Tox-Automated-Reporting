# 5. State, safeguards and people

How the application knows where a study stands, what it refuses and why, and who
did what. [Back to the guide](README.md).

## State is worked out, never stored

Nothing in the code sets a status. Every question about where a study stands is
answered by a function that looks at the study's folder and computes the answer
fresh. The questions and their functions:

| Question | Function | Looks at |
|---|---|---|
| How far have the data steps come? | `workflow.phases.derive_phase` | which of the files, the check's report, the dataset and the data approval exist |
| What may be done now, and what comes next? | `LEGAL_ACTIONS`, `NEXT_STEP` in `workflow.phases` | the phase |
| Is the dataset still built from the files as they are? | `workflow.integration_basis` | the recorded basis against the files now |
| Is a section ready to be worked on? | `workflow.section_readiness` | which sections are approved, and a table of which depends on which |
| Is a section out of date? | `workflow.currency` | the hash its content was made under, against the hash now |
| May a machine overwrite this section? | `workflow.ownership` `may_machine_write` | whether a person has approved or edited it |
| What does a reprocess do to each section? | `workflow.reprocess` | who wrote it (code or model) and whether it is approved |
| What does publishing wait for? | `workflow.publish_gate`, listed by `workflow.publish_checks` | all of the above, and more (below) |

`workflow.engine.WorkflowEngine(dtxsid).state()` gathers the first of these into
one answer for a front end. `workflow.store` is the seam through which the
engine reads the folder, so a test can hand it a pretend study.

The benefit is plain: a status cannot disagree with the files, because it is
read off them. The cost is that every reader must ask, and none may remember.

## The publish gate

`WorkflowEngine.publish_readiness()` returns the list of things publishing still
waits for (*blockers*). `workflow.publish_checks.CHECKS` is the list of checks, in
the order they are cleared, each with the question it asks:

| Check | Asks |
|---|---|
| `studies` | does the report cover at least one study, each existing and processed? |
| `method` | did a person choose each study's method, and was everything computed under the method and facts as they stand now? |
| `definition` | can the report's definition be read? |
| `comparisons` | does each computed table agree with the laboratory's own summary among the files? |
| `pending` | is anything the report prints still missing (authors, the test article's name, a section with no text)? |
| `stale_llm_sections` | is any model-written section out of date with the data? |
| `approvals` | is every section that is approved one by one approved? |
| `bmd_review` | has every flagged benchmark dose a reviewer's decision, applied by Process? |
| `citations` | were the citations checked on the report as it stands, without error? |
| `references` | has a person validated every reference and every citing sentence, rejecting none? |
| `coherence` | has every pair of statements a model found to contradict each other a person's answer? (Only of a check made on the text as it stands; publishing does not wait for the check to be run, ADR-0046) |

A report with no blockers is final. With blockers it can still be rendered, but
only marked as a draft (`safeguards.publish`).

## The gate on every section write

`workflow.section_writes` is the one function through which every write to a
section file passes, whoever asks: Process, a model, a person's edit, a restore.
It does two things:

- refuses a machine's write over a section a person owns (approved or edited),
  unless the act says it replaces the section and why;
- files the version it replaces under `history/<section>/`, with the cause.

So nothing written is ever lost, and "who changed this section, and why" has an
answer on disk. `workflow.labels` and `workflow.guard` hold the underlying idea
(ADR-0015): a person asserts *facts* about content (drafted, approved…), and how
hard the content is to change is derived from those facts.

## The safeguards

`safeguards/` is a layer of its own (ADR-0031). The core steps do the work; the
safeguards decide whether a person should be doing that work now.

```
   a page, a route, the command line
                │
                ▼
   safeguards.guarded.<step>      1. may this act run now?   (acts, sections, inputs, sources, publish, knowledge)
                │                 2. if not: a refusal, in plain words
                ▼
   workflow.steps.<step>          3. the work
```

| Module | Refuses |
|---|---|
| `safeguards.acts` | an act outside the legal acts of the phase; Process before a person chose the method; a data act on a published book's companion or on a report that has no data of its own; deleting what may not be deleted |
| `safeguards.sections` | a machine overwriting a person's section; a person's replacing or reopening one without a reason |
| `safeguards.inputs` | a stated value outside the controlled vocabulary; Process while a study parameter is neither recorded nor stated |
| `safeguards.sources` | writing a Background without its sources |
| `safeguards.publish` | shipping as final while the gate has blockers |
| `safeguards.knowledge` | a report reading a knowledge base that cannot ground its interpretation; a crawl query that would tie a test article to genes in a search sent to a public service |
| `safeguards.guarded` | nothing itself: it is the list of guarded steps, each a check followed by the core step |
| `safeguards.refusals` | nothing itself: it is every refusal's words |

### A refusal

Every "no" has the same shape (`safeguards.refusals`):

- a **code** from a closed list (`phase_not_allowed`, `method_not_chosen`,
  `read_only_session`…). An error the list does not know is `unexpected`, never
  passed off as a nearer one;
- **say**: what happened and what to do, in a toxicologist's words;
- **fix**: the place in the workflow where the cause is cleared. A front end
  turns that into a link to its own page.

The words address nobody ("The study's files have not been checked yet", not
"you have not…") and are in American spelling. A test reads every refusal and
fails on a "you" (`tests/unit/test_refusals.py`).

### What the layering guarantees

- No core package imports `safeguards`. The core can be run bare.
- `safeguards` imports no front end.
- The notebook calls the core directly. It is the workflow with the idiot-proofing
  taken off, on purpose.

Tests enforce the first two (`tests/unit/test_safeguards_layering.py`).

A different kind of rule lives in the core itself, because it must hold for
every caller including the notebook: nothing written is lost, a merge completes
or leaves the study as it was, unpublished data never go to a public model.

## People

ADR-0044, in `workflow.people`. Three plain files:

- **the people** of the installation: `sessions/_people.json`. A person is a name
  with an id that never changes. Nobody is deleted, because a record may name
  them.
- **assignments**: `responsibilities.json` in a study, mapping each step (the
  building steps and the approval steps) to a person.
- **acts**: `acts.jsonl` in a study, one line per changing request: when, who,
  which step, about what.

How an act gets recorded: a front end says who is acting for the length of one
request (`common.actor`); the server's middleware hands each changing request to
`web_routes.act_recording`, which works out which step the address belongs to and
what it names, and `workflow.people` writes the line.

What this is not: protection. A person picks their name and nothing checks it.
An assignment refuses nobody; an act by someone else is simply recorded as
theirs. There is no access control anywhere in the application.

## The routes

`web_routes/` is the HTTP layer. `background_server.py` assembles the application;
start it with `./run-server.sh`. A route is meant to be thin: read the request,
call the guarded step, send back the answer or the refusal
(`refusal_response.py`).

- The routes named `v2_*` belong to the new interface.
- `web_routes/api_guide.yaml` lists every route by workflow step for the page at
  `/docs`. A new route needs an entry there; a test checks it.
- `docs/ui-redesign/http-api.md` describes the routes that existed before the
  interface was built.

## For more depth

`docs/ui-redesign/WORKFLOW-AND-SAFEGUARDS.md` goes
through this chapter's ground at length: every refusal code, every guarded step
and worked examples of one refusal followed from the core to the screen. It was
written 2026-10-24, so its account of what the interface has built is out of
date, but its account of the core and the safeguards still holds in outline.
