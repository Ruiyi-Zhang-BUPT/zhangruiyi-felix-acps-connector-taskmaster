# 02: Local read-only HTTP status backend

**What to build:** `TASKMASTER_API_URL` selects a local HTTP status endpoint:
GET `<base>/status` with optional bearer token, returning the payload and a
normalised summary when recognized; network failures fail closed.

**Blocked by:** 01 (loadable connector that reads `.taskmaster` state natively)

**Status:** done (implemented, tested with a loopback HTTP fixture)

- [x] HTTP takes precedence over `TASKMASTER_HOME` when both are set.
- [x] `GET <base>/status` (or URL ending in `/status` as-is) with `Accept: application/json`.
- [x] `TASKMASTER_API_TOKEN` adds `Authorization: Bearer ...`; the token never appears in the result.
- [x] Tasks list or `taskCount` summary fields are normalised into `summary` (and `tasks` when present).
- [x] Non-2xx / invalid JSON -> `ConnectorError`; connection refused -> `ConnectorUnavailableError`.
