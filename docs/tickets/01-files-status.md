# 01: Loadable connector that reads `.taskmaster` state natively

**What to build:** a `pilotdeck.taskmaster` connector the shared runtime loads
from its manifest, whose `status` capability reads a TaskMaster workspace from
`TASKMASTER_HOME` (project root or `.taskmaster` directory) and returns config
summary, tags, task counts, task briefs, state and warnings. Missing workspace
or env fails closed with `CAPABILITY_UNAVAILABLE`.

**Blocked by:** None (can start immediately)

**Status:** done (implemented, tested with a local fixture)

- [x] `acps-connector.json` valid `acps-r-connector/v0.2`, loads through `load_manifests`, `capabilities()` equals the manifest.
- [x] `TASKMASTER_HOME` accepts a project root or the `.taskmaster` directory directly.
- [x] Tagged and legacy `tasks.json` formats are parsed; summary counts/completion/subtasks and 200-capped task briefs are returned.
- [x] Missing `tasks.json` -> `configured: false` + warning; corrupted `tasks.json` -> `ConnectorError`.
- [x] `config.json` returns only `present`, sorted keys and `projectName`; state.json returned as parsed JSON.
- [x] Missing env, nonexistent home or non-TaskMaster dir -> `ConnectorUnavailableError`.
