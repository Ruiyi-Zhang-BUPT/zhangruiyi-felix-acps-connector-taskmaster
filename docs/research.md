# Research: PilotDeck TaskMaster probe to an ACPs-native status connector

Date: 2026-12-26.

## Primary sources consulted

1. **G1 connector contract** (local, authoritative):
   `zhangruiyi-felix-acps-program/docs/refactor-scope/submissions/G1/external-connector-contract.md`,
   `.../G1/acps-native-architecture.md` §10, `.../connector-projects.md`.
   Fixed connector id `pilotdeck.taskmaster`, capability prefix, strict manifest,
   fail-closed `CAPABILITY_UNAVAILABLE`.
2. **G1 R-04 addendum**: TaskMaster probing is one of the four PilotDeck
   MCP-only capabilities to rewrite natively ("taskmaster.*（探测/状态，不启 MCP）").
3. **Original PilotDeck TaskMaster code**:
   * `repos/PilotDeck/ui/server/routes/taskmaster.js` - detects a
     `.taskmaster` directory per project, treats `tasks/tasks.json` and
     `config.json` as key files, parses both legacy `{tasks: [...]}` and tagged
     `{tag: {tasks: [...]}}` task documents, counts statuses (pending,
     in-progress, done, review, deferred, cancelled) and subtasks, computes a
     completion percentage and `lastModified`; installation detection shells
     out to `task-master --version`; MCP-server detection lives in
     `ui/server/utils/mcp-detector.js`.
   * Those detection routes are the semantics this connector replaces with
     native file/HTTP reads.
4. **Upstream TaskMaster** (eyaltoledano/claude-task-master):
   <https://github.com/eyaltoledano/claude-task-master> - the project uses the
   `.taskmaster` directory with `config.json`, `tasks/tasks.json`, `state.json`
   and `reports/`; its task documents can carry `id`, `title`, `status`,
   `priority`, `subtasks`.
5. **Local environment probe** (2026-12-26): `command -v task-master` is empty,
   `TASKMASTER_HOME` and `TASKMASTER_API_URL` are unset, and no `.taskmaster`
   directory exists under the workspace's top levels. No real TaskMaster
   installation/state is present on the host.

## Findings

* The original probe answered two questions: is TaskMaster usable here, and
  what does its task state look like? Both can be answered natively without any
  TaskMaster process: read the `.taskmaster` files (or ask a local read-only
  HTTP status service). Detection of the old tool-server configuration is
  explicitly not carried over (it would be protocol state).
* `tasks/tasks.json` has two shapes in the wild: legacy `{tasks: [...]}` and
  multi-tag `{tag: {tasks: [...]}}`. The route code normalises both and sums
  all tags; the connector does the same and reports the tag names.
* Status names use a hyphen (`in-progress`). The connector's summary exposes
  `in_progress` as a convenience key and the raw counts in `by_status`.
* A "status" capability must be honest about a partially initialised
  `.taskmaster` directory: missing `tasks/tasks.json` -> `configured: false`
  plus a warning, not an invented task count. A missing workspace (no
  `.taskmaster`) or no env configuration -> `CAPABILITY_UNAVAILABLE`.
* `config.json` can contain model/provider configuration; the connector only
  returns presence, top-level key names and `projectName`, never raw config
  values. An optional HTTP bearer token (`TASKMASTER_API_TOKEN`) is never
  echoed in the result.
* No TaskMaster CLI or state exists on this host, so local verification uses a
  populated `.taskmaster` fixture and a loopback `GET /status` server. This is
  contract testing only, not a real TaskMaster call.
