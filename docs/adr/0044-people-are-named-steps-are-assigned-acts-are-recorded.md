# ADR-0044: People are named, steps are assigned, acts are recorded; nobody is refused

Date: 2026-12-08. Status: Accepted (the maintainer: "a rudimentary user system that
enables assigning identities to steps in building and approval"; chose: pick a name,
no code; an act by someone else is allowed, recorded and shown; first a server
setting, then always on). Supersedes the position of 2026-10-28 (no people in the code) in part;
a first cut of `docs/plans/user-system-plan.md` stage 1, with assignments.

## Context

Approvals and decisions recorded when, never who. The plan of 2026-11-19 describes a
full system (one-time codes, grants, roles, checks at the door, two ports). The
maintainer asked for a rudimentary version first.

## Decision

1. **A person is a name on a list** (`_people.json` at the root of the sessions
   store): an id that never changes, active or not, never deleted.
2. **A person says who they are by picking their name.** The front end sends the id
   with each request (`X-Bmdx-Person`); the server makes that person the one acting
   for the length of the request (`common.actor`). Nothing checks the claim: this
   identifies, it does not protect.
3. **Steps are assigned per study or report** (`responsibilities.json`): the building
   steps and the approval steps of `workflow.people.STEPS`, each to one person or to
   nobody.
4. **An assignment refuses nobody.** Whoever does a step, the act goes through and is
   recorded under their name; the page shows where someone other than the assigned
   person acted. `safeguards` is unchanged.
5. **Every changing act through a front end is recorded** (`acts.jsonl` in the
   session): when, who, which step, what, by one middleware. The records that had an
   empty place for a person get it: section history `user`, a reference verdict's `by`.
6. **Always on.** First decided as off unless `BMDX_PEOPLE` was set when the server
   started; the maintainer removed the switch the same day ("let's not have it turned
   off at all"): one behavior everywhere, and the tour can show it.
7. **None of it is report content**: assigning or acting does not put a check out of
   date.

## Consequences

- The notebook and the command line record nobody, as before.
- Acts done with no name picked are recorded with no
  person ("nobody in particular").
- Not done, and still the plan's: one-time codes, grants and roles, refusal at the
  door, "what is waiting for whom" across reports, the two ports, in-app text editing.
