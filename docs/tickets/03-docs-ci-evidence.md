# 03: Packaging, CI, documentation and honest acceptance record

**What to build:** the full repository standard and an acceptance record that
states what was verified (fixtures only) and that no real TaskMaster state
exists on the host.

**Blocked by:** 02 (local read-only HTTP status backend)

**Status:** done (implemented, documented)

- [x] pyproject (setuptools src-layout single module, pytest), Apache-2.0 LICENSE, README, CHANGELOG.
- [x] CI for Python 3.12/3.13, CodeQL, Dependabot.
- [x] docs/research.md, docs/spec.md, docs/tickets, docs/evidence red/green logs.
- [x] docs/acceptance/README.md records: no `task-master` CLI, no `.taskmaster` state, `TASKMASTER_*` unset; real-call G4 gap open.
