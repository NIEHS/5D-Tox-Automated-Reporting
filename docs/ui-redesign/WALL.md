# The wall around the earlier interface (lifted 2026-12-11)

A record. There is no wall now.

**What it was.** From 2026-10-14 the interface was designed from scratch, from
the workflow, the data and the people who use it. So that the design would not
be modeled on the screens built before, the earlier interface was off limits to
everyone building the new one: its source (`wizard-ui/`), its built bundle, its
browser tests (`tests/e2e/`), the Compare page's two files, eight documents that
described its screens, and the memory notes about them. The new interface was
built on a branch of its own (`ui-redesign`) in a checkout that left those
files out. Two things were allowed throughout: the Bookshelf, which is kept, and
the notebook, the workflow without its safeguards.

**How it ended.** On 2026-12-11 the maintainer lifted it:

- `ui-redesign` was merged into `main` (a fast-forward; the tag
  `before-ui-merge-2026-12-11` marks where `main` stood);
- the earlier interface was retired: `wizard-ui/`, the `/workflow` pages, the
  browser tests and the eight documents were removed in one commit
  ("retire the earlier interface"). They remain in git history;
- the settings that denied reading those paths were removed;
- on 2026-12-14 the second checkout (`/workspace/rlm-bmdx-ui`), the local
  `ui-redesign` branch and the build team's four worktrees were removed, and
  the test instance's script was changed to promote `main`.

**What stayed.** The Compare page (`web_routes/compare_routes.py`,
`rendering/bits_compare_page.py`), which the Bookshelf uses. The four read-only
study routes first served under `/api/wizard/…`: since 2026-12-14 they are
`/api/study/…` (`web_routes/study_read_routes.py`), and the earlier addresses
still answer. Every other route, the core and the notebook.

**What still holds from it.** The design comes from the workflow, and the
interface's first purpose is idiot-proofing (`HANDOFF.md` §2).
