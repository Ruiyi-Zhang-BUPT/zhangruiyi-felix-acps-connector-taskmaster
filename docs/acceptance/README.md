# Acceptance and G4 evidence status - pilotdeck.taskmaster

Date: 2026-12-26.

## Pin

- connector_id: `pilotdeck.taskmaster`, version `0.1.0`
- manifest: `acps-connector.json`
- capability: `pilotdeck.taskmaster.status`
- manifest sha256: `f9c2a3aa651a029717c13d9c6f16fd54cfb437f1bab077cfa4b7cf4524b17642`
- git commit: recorded in the hand-off message and `git log -1`.

## Verified locally - fixture / contract tests only

```sh
PYTHONPATH=src:<zhangruiyi-felix-acps-program>/acps-refactored/src \
  <acps-refactored>/.venv/bin/python -m pytest -o addopts= -q
```

Result: `20 passed` (19 connector tests + 1 shared-loader contract test).
Evidence: `docs/evidence/red.txt`, `docs/evidence/green.txt`.

Covered: loader acceptance; file mode with a populated `.taskmaster` fixture
(tagged and legacy tasks, config, state); home as project root or `.taskmaster`
directory; missing tasks file warning; corrupted tasks JSON; missing env /
nonexistent home / non-TaskMaster dir -> `CAPABILITY_UNAVAILABLE`; HTTP mode
(bearer header, non-leak, `/status` suffix, task list and taskCount summaries,
500, invalid JSON, connection refused); timeout env; input validation.

## NOT verified: real TaskMaster state / endpoint

Local probe on 2026-12-26:

- `command -v task-master` -> empty (TaskMaster CLI not installed);
- `TASKMASTER_HOME` and `TASKMASTER_API_URL` are unset;
- no `.taskmaster` directory exists in the workspace's top levels.

The tests use a hand-written `.taskmaster` fixture and a loopback HTTP fixture;
**no real TaskMaster installation or real TaskMaster state was read**. G4
status: **unverified gap (no TaskMaster state installed on this host)**.

To close the gap on a machine with TaskMaster state:

```sh
export TASKMASTER_HOME=/path/to/project-with-.taskmaster   # or its .taskmaster dir
# or a local status endpoint: export TASKMASTER_API_URL=http://127.0.0.1:PORT
# load the manifest via ACPS_CONNECTOR_SPECS and invoke through the runtime:
#   pilotdeck.taskmaster.status {}
```

Record the returned summary/tags and the manifest sha of the tested commit then.

## Notes

- The connector never starts `task-master` or a TaskMaster service and carries
  no MCP/A2A configuration.
- `config.json` values are reduced to key names + `projectName`; tokens are
  never part of the result.
