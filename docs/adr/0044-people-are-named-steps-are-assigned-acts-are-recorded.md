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

## Amended 2026-12-30: roles, in the lighter form

The maintainer asked for a page that manages the people, then for permissions, and chose
the lighter of two forms: roles the server honors on a picked name, with no sign-in.
It takes from `docs/plans/user-system-plan.md` the role as a bundle written by an
administrator, the first set after the kinds of expertise of the pre-flight checklist,
and "everybody sees everything". It leaves out sign-in, the one-time codes, grants per
section, and assignments of roles per report.

- **A role** is a named set of the workflow's steps, and may also carry the managing of
  the people and the roles (`workflow/roles.py`, `_roles.json` at the root of the store).
  The eight roles an installation starts from (among them Every step: all the steps, without the managing) are a first draft, changed on the Admin page.
- **A person holds roles** on every study of the installation, not per report.
- **In force** once an active person holds a role; until then nothing is refused, so an
  installation that never gives a role behaves as before.
- **In force,** a changing request of the interface on a study is refused unless its step
  is within the roles of the person picked (`not_within_roles`, naming who holds it), or
  when no name is picked (`no_name_picked`). A step within nobody's roles is refused to
  everybody but an administrator. The check is in the server's people middleware, by the
  request's address (`web_routes.act_recording.step_of`), not in `safeguards.guarded`:
  the address is where the step is known today.
- **Managing** (the names, the roles, who holds what) is an administrator's once an active
  person is one; while nobody is, anybody may, so nobody can be locked out.
- **Not checked:** the routes of the other front ends (`/api/` outside `/api/v2/`), the
  notebook, creating a study, and assigning a step. A request that is not a GET and saves
  nothing is treated as an act of its step.
- **It does not protect.** A name is picked, not proven: anybody may pick an
  administrator's name. The roles keep a person from the wrong step by mistake.

## Amended 2026-12-30 (later): a name with no role sees nothing, and asks for a role

The maintainer: "'none' means view only. make 'none' send an email to me at 2 addresses,
giving the name, and requesting a role. inform the user, and do not permit reading until
a role is assigned." This replaces "everybody sees everything" above.

- **In force, a person with no role, and nobody in particular, see nothing** of the
  interface: every `/api/v2/` request is refused (`no_role_yet`, `no_name_picked`) but
  the list of names (to pick one, to add one) and the asking for a role
  (`workflow.roles.read_verdict`, in the people middleware). The interface shows one
  screen in place of every page.
- **A request for a role** is made by that screen, once, by itself
  (`workflow/role_requests.py`): recorded in `_roles.json`, and sent as a message naming
  the person to the addresses an administrator states on the Admin page. Asked again
  within the hour, nothing new is sent. The person is told what became of it: sent, or
  recorded and not sent, and why. The Admin page marks who asked.
- **The mail server** is stated to the server process (`BMDX_SMTP_HOST`, `BMDX_SMTP_PORT`,
  `BMDX_SMTP_STARTTLS`, `BMDX_SMTP_USER`, `BMDX_SMTP_PASSWORD`, `BMDX_MAIL_FROM`); for the
  test instance, in its `instance.env`. Without it nothing is sent and the page says so.
- **The first role given is Administrator** (`first_role_is_administrator`): from then on
  a name with no role sees nothing, so somebody has to be able to give the roles.
- **Still read without a role:** the Bookshelf, the API page, the guide and the older
  `/api/` routes, which do not know who is asking. As before, a name is picked, not proven.
