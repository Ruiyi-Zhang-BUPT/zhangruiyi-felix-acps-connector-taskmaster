# zhangruiyi-felix-acps-connector-taskmaster

ACPs-native connector for PilotDeck's TaskMaster probe
(`connector_id: pilotdeck.taskmaster`). It replaces the former TaskMaster tool
detection path with a direct in-process ACPs connector
(`acps-r-connector/v0.2`) that reads TaskMaster configuration and task state
**natively**: local `.taskmaster` files or a local read-only HTTP status
endpoint. No MCP/A2A server, SDK, endpoint or message is used, and the
TaskMaster CLI/process is never started.

## Capability

`pilotdeck.taskmaster.status` - input `{}`.

Returns a status object:

* `source: "files"`: `home`, `configured`, `config` (`present`, `keys`,
  `project_name`), `tags`, `summary`, `tasks` (id, title, status, priority,
  subtask_count; at most 200), `tasks_truncated`, `state`, `last_modified`,
  `warnings`.
* `source: "http"`: `endpoint`, the raw `status` JSON, plus `summary`/`tasks`
  when the payload has a `tasks` list, `taskCount` summary fields, or a
  `summary` object.

`summary` fields: `total`, `completed` (done), `pending`, `in_progress`
(`in-progress`), `review`, `deferred`, `cancelled`, `other`, `subtasks`,
`completion_percentage`, `by_status`.

`allowed_purposes: ["tool-invocation", "task-status"]`,
`max_data_class: internal`, `allow_raw_sensitive: false`, `retention_days: 30`.

## Install and register

```sh
python -m pip install -e ".[test]"
export ACPS_CONNECTOR_SPECS=/abs/path/to/zhangruiyi-felix-acps-connector-taskmaster/acps-connector.json
```

Entrypoint: `acps_connector_taskmaster:CONNECTOR`. The shared runtime imports
it and checks `capabilities()` against the manifest.

## Environment

| variable | meaning |
|---|---|
| `TASKMASTER_HOME` | TaskMaster project root (containing `.taskmaster/`) **or** the `.taskmaster` directory itself |
| `TASKMASTER_API_URL` | local read-only HTTP endpoint base URL; when set it takes precedence over `TASKMASTER_HOME` |
| `TASKMASTER_API_TOKEN` | optional bearer token for the HTTP status endpoint; never returned or logged |
| `TASKMASTER_TIMEOUT_SECONDS` | HTTP timeout, default 15 (max 300) |

### Files backend

Reads `config.json`, `tasks/tasks.json` and `state.json` under the resolved
`.taskmaster` directory. `tasks.json` supports both the legacy
`{"tasks": [...]}` shape and the tagged `{"<tag>": {"tasks": [...]}}` shape (a
bare list is also accepted). `config.json` is reduced to presence, sorted
top-level keys and `projectName` - model/provider details are not returned.
Missing `tasks/tasks.json` is reported with `configured: false` and a warning;
invalid JSON in an existing `tasks.json` raises `ConnectorError`; missing or
unparsable `config.json`/`state.json` only add warnings. A home without a
`.taskmaster` directory (and no state files) raises `ConnectorUnavailableError`.

### HTTP backend

`GET <TASKMASTER_API_URL>/status` (or the URL as-is when it already ends with
`/status`), `Accept: application/json`, optional
`Authorization: Bearer <TASKMASTER_API_TOKEN>`. The JSON object response is
returned under `status`. Non-2xx or invalid JSON -> `ConnectorError`;
unreachable/timeout -> `ConnectorUnavailableError`.

## Error semantics

* `ConnectorUnavailableError` (prefix `CAPABILITY_UNAVAILABLE:`): neither
  `TASKMASTER_HOME` nor `TASKMASTER_API_URL` configured, home is not a
  TaskMaster workspace, invalid timeout, HTTP endpoint unreachable. The runtime
  audits an error and returns `CAPABILITY_UNAVAILABLE`.
* `ConnectorInputError`: non-object payload, unknown fields, unknown
  capability id.
* `ConnectorError`: corrupted `tasks.json`, HTTP non-2xx, invalid HTTP JSON.

## Tests

```sh
PYTHONPATH=src python -m pytest                 # 19 connector tests
PYTHONPATH=src:<acps-refactored>/src python -m pytest   # + shared loader contract test
```

Fixtures: a populated `.taskmaster` directory (`tests/conftest.py`) and a
loopback `http.server` implementing `GET /status`. They are fixtures, not a
real TaskMaster installation. See `docs/evidence/` and
`docs/acceptance/README.md`.

## Documentation

* `docs/research.md` - primary sources and findings
* `docs/spec.md` - specification (to-spec template)
* `docs/tickets/` - vertical-slice tickets
* `docs/acceptance/README.md` - G4 evidence status and commands

## License

Apache-2.0. See `LICENSE`.
