# Spec: pilotdeck.taskmaster - ACPs-native TaskMaster status connector

Status: implemented (v0.1.0). Contract source: G1
`external-connector-contract.md`, `connector-projects.md`, user rulings
R-04/R-05.

## Problem Statement

PilotDeck's TaskMaster probe depends on detecting a TaskMaster tool server and
reading its state through the old tool protocol. The programme requires every
MCP-only capability to be rewritten as an ACPs-native connector in its own
repository, loaded by the shared ACPs-R v0.2 runtime. The replacement must
report TaskMaster configuration/task status natively, without starting any
TaskMaster process, and must fail honestly when no TaskMaster state is
available.

## Solution

A standalone Python connector `pilotdeck.taskmaster` exposing one capability:
`pilotdeck.taskmaster.status`. It reads a TaskMaster `.taskmaster` directory
(`TASKMASTER_HOME`) natively - `config.json`, `tasks/tasks.json` (legacy and
tagged formats) and `state.json` - or GETs a local read-only status endpoint
(`TASKMASTER_API_URL`). It returns normalised summary statistics, task briefs
and warnings; missing state raises `CAPABILITY_UNAVAILABLE`. No TaskMaster
CLI/service is started and there is no MCP/A2A configuration.

## User Stories

1. As a PilotDeck operator, I want `pilotdeck.taskmaster.status` to report TaskMaster configuration and task state without starting a TaskMaster process, so that the old probe works natively.
2. As an operator, I want `TASKMASTER_HOME` to accept a project root containing `.taskmaster` or the `.taskmaster` directory itself, so that either path style works.
3. As an operator, I want `tasks/tasks.json` read in both the legacy `{"tasks": [...]}` and the tagged `{"<tag>": {"tasks": [...]}}` formats, so that existing projects are not broken.
4. As an operator, I want summary counts by status, a completion percentage, subtask count and task briefs, so that a status card can be rendered.
5. As an operator, I want a partially initialised `.taskmaster` directory to report `configured: false` with warnings instead of invented numbers.
6. As an operator, I want a missing `TASKMASTER_HOME`/`TASKMASTER_API_URL` setup or a non-TaskMaster directory to raise `CAPABILITY_UNAVAILABLE`, so that misconfiguration fails closed.
7. As an operator, I want a corrupted `tasks/tasks.json` to raise `ConnectorError` (not an empty success), so that data corruption is not hidden.
8. As a security reviewer, I want `config.json` reduced to presence, key names and `projectName`, so that model/provider configuration is not exposed.
9. As an operator, I want to point `TASKMASTER_API_URL` at a local read-only status endpoint, so that a sidecar state service can serve the connector without any tool protocol.
10. As an operator, I want an optional `TASKMASTER_API_TOKEN` bearer token that is never returned in the result, so that a local endpoint can be protected.
11. As the ACPs runtime, I want `capabilities()` to equal the manifest and the capability id to carry the `pilotdeck.taskmaster.` prefix, so that the strict loader accepts the connector.
12. As a policy author, I want `allowed_purposes = [tool-invocation, task-status]`, `max_data_class = internal`, `allow_raw_sensitive = false`, so that policy can be exercised.
13. As a tester, I want a populated `.taskmaster` fixture and a loopback HTTP fixture to exercise both sources on CI.
14. As an auditor, I want an explicit statement that no TaskMaster installation/state exists on the authoring host, so that fixture tests are not reported as G4 completion.

## Implementation Decisions

- Manifest: `connector_id = pilotdeck.taskmaster`, `version = 0.1.0`, entrypoint `acps_connector_taskmaster:CONNECTOR`, shared demo-valid agent AIC as `provider_aic`.
- One capability: `pilotdeck.taskmaster.status`, empty-object input (`additionalProperties: false`).
- Data: purposes `[tool-invocation, task-status]`, `max_data_class = internal`, `allow_raw_sensitive = false`, `retention_days = 30`.
- Errors: `ConnectorUnavailableError` (code `CAPABILITY_UNAVAILABLE`, prefix `CAPABILITY_UNAVAILABLE:`), `ConnectorInputError` (`ValueError`), `ConnectorError` base.
- Environment read per invocation: `TASKMASTER_HOME`, `TASKMASTER_API_URL` (HTTP takes precedence when set), `TASKMASTER_API_TOKEN`, `TASKMASTER_TIMEOUT_SECONDS` (default 15, (0, 300]).
- Files: `_resolve_home` accepts a directory with `tasks/tasks.json`, `config.json` or `state.json` directly, otherwise its `.taskmaster` child; anything else is unavailable. `tasks.json` parsing normalises legacy/tagged/list forms; every task must be an object. Summary counts use `by_status` keyed by raw status string plus `completed` (done), `pending`, `in_progress`, `review`, `deferred`, `cancelled`, `other`, `subtasks` and `completion_percentage`.
- Missing `config.json` / `state.json` / `tasks/tasks.json` append warnings (`tasks.json` missing also sets `configured: false`); unparsable config/state add warnings; unparsable `tasks.json` raises `ConnectorError`.
- `config` result contains `present`, sorted `keys` and `project_name` only. `state` is returned as parsed JSON. `last_modified` is the UTC ISO time of `tasks.json`. Task briefs are capped at 200 with `tasks_truncated`.
- HTTP: `GET <TASKMASTER_API_URL>/status` (or as-is when ending in `/status`), optional `Authorization: Bearer <token>`, response must be a JSON object, 2 MB cap. Non-2xx/invalid JSON -> `ConnectorError`; network errors/timeouts -> `ConnectorUnavailableError`. The raw object is under `status`; if it has a `tasks` list, or `taskCount` summary fields, or a `summary` object, a normalised `summary`/`tasks` is added.
- Standard library only; no MCP/A2A SDK, config or endpoint.

## Testing Decisions

- Public seam: `CONNECTOR.capabilities()` / `CONNECTOR.invoke(...)`, the manifest, and the shared-loader contract test.
- Files fixture: a populated `.taskmaster` directory with tagged tasks (4 tasks, mixed statuses, 2 subtasks), config and state. Tests cover project-root and direct-directory homes, legacy format, missing tasks file (unconfigured + warning), corrupted tasks JSON, missing env, nonexistent home, non-TaskMaster dir.
- HTTP fixture: loopback `GET /status`; tests cover bearer header and non-leak, `/status` suffix, task list and taskCount summaries, non-2xx, invalid JSON, connection refused, timeout env.
- Validation: non-object payload, unknown fields, unknown capability id.
- TDD evidence: `docs/evidence/red.txt` (module missing) and `docs/evidence/green.txt`.
- Loader contract test skips when `acps_refactored` is not on `PYTHONPATH`.
- Fixtures are contract tests only; `docs/acceptance/README.md` records the absence of real TaskMaster state.

## Out of Scope

- Starting TaskMaster, running the TaskMaster CLI, or executing tasks.
- Editing tasks (add/update/status changes), PRD parsing, reports.
- Detecting an old tool-server configuration in `.mcp.json` or similar (protocol state is not part of the ACPs connector).
- MCP/A2A compatibility.

## Further Notes

- No TaskMaster installation or `.taskmaster` state exists on the authoring
  host; real acceptance needs a machine with such a workspace.
- The HTTP `/status` shape is this connector's documented local contract;
  payloads with only `tasks` or `taskCount`-style fields are normalised.
