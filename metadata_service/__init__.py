"""
metadata_service — the experiment-metadata rules, served to other applications.

A small HTTP service with no study, no session and no file behind it (ADR-0048):
an application sends an experiment's description and what it wants laid over it,
and is told the result under this project's rules.  It serves

  - the controlled vocabularies and identifier formats (ui_api.vocabularies, the
    same lists the interface's fields are bound to),
  - the check of a statement against them, and
  - the authority order between a record, a person's statement and a guess
    (bmdx_pipe.metadata_authority).

Nothing here is a second copy of a rule: each call is the function this project
itself uses.  The first application to call it is BMDExpress Web Edition, which
keeps its projects (.bm2) itself and asks here what an experiment's description
may become.

Run it: ``python -m metadata_service --port 9400`` (loopback by default).
"""
