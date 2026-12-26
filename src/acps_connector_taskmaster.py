"""ACPs-native connector: PilotDeck TaskMaster status via native config/state.

A direct ACPs-native rewrite of the PilotDeck TaskMaster probe.  The original
UI detected a TaskMaster installation/configuration and read task state through
a TaskMaster tool server.  This connector reads the same state natively:

* **files** - ``TASKMASTER_HOME`` points at a TaskMaster project root (with a
  ``.taskmaster`` directory) or directly at the ``.taskmaster`` directory.
  The connector reads ``config.json``, ``tasks/tasks.json`` (legacy
  ``{"tasks": [...]}`` or tagged ``{"<tag>": {"tasks": [...]}}``) and
  ``state.json``, and returns summary statistics plus task briefs.
* **http** - ``TASKMASTER_API_URL`` points at a local read-only status endpoint:
  the connector GETs ``<base>/status`` (or the URL as-is when it already ends in
  ``/status``), with an optional ``Authorization: Bearer <TASKMASTER_API_TOKEN>``.
  A JSON object is returned under ``status`` and, when it contains tasks or
  task-count fields, a normalised ``summary`` is added.

It never starts the TaskMaster CLI or a TaskMaster service, and there is no
protocol server, SDK or port of its own.  The shared runtime imports this
module in-process and calls ``CONNECTOR.invoke``.

Environment (read on each invocation, never accepted as payload fields):

* ``TASKMASTER_HOME`` - TaskMaster project root or ``.taskmaster`` directory.
* ``TASKMASTER_API_URL`` - local HTTP status endpoint (takes precedence over
  ``TASKMASTER_HOME`` when both are set).
* ``TASKMASTER_API_TOKEN`` - optional bearer token for the HTTP endpoint; it is
  never included in the result.
* ``TASKMASTER_TIMEOUT_SECONDS`` - HTTP timeout, default 15 (max 300).

Missing or unreadable TaskMaster state raises a ``CAPABILITY_UNAVAILABLE``
error; a present but corrupted ``tasks/tasks.json`` raises ``ConnectorError``.
"""

from __future__ import annotations

import copy
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONNECTOR_ID = "pilotdeck.taskmaster"
VERSION = "0.1.0"
STATUS_CAPABILITY = "pilotdeck.taskmaster.status"

DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_TIMEOUT_SECONDS = 300.0
MAX_RESPONSE_BYTES = 2_000_000
MAX_TASKS_RETURNED = 200
USER_AGENT = f"zhangruiyi-felix-acps-connector-taskmaster/{VERSION}"
_KNOWN_STATUSES = ("pending", "in-progress", "done", "review", "deferred", "cancelled")

CAPABILITIES: list[dict[str, Any]] = [
    {
        "id": STATUS_CAPABILITY,
        "title": "TaskMaster 状态",
        "description": (
            "原生读取 TaskMaster 本地 .taskmaster 配置与任务状态（TASKMASTER_HOME），"
            "或已配置的本地只读 HTTP 状态端点（TASKMASTER_API_URL）；返回任务统计、"
            "任务摘要与告警，不启动 TaskMaster 进程或协议服务。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "allowed_purposes": ["tool-invocation", "task-status"],
        "max_data_class": "internal",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    }
]


class ConnectorError(RuntimeError):
    """A TaskMaster status read could not complete; the runtime fails closed."""


class ConnectorInputError(ConnectorError, ValueError):
    """The payload or capability id violates the declared contract."""


class ConnectorUnavailableError(ConnectorError):
    """TaskMaster state/configuration or the HTTP status endpoint is unavailable."""

    code = "CAPABILITY_UNAVAILABLE"

    def __init__(self, message: str) -> None:
        super().__init__(f"CAPABILITY_UNAVAILABLE: {message}")


# ---------------------------------------------------------------------------
# Validation / environment
# ---------------------------------------------------------------------------


def _validate_payload(payload: Any) -> None:
    if not isinstance(payload, dict):
        raise ConnectorInputError("payload must be a JSON object")
    unknown = sorted(set(payload))
    if unknown:
        raise ConnectorInputError(f"unknown field(s): {', '.join(unknown)}")


def _timeout_seconds() -> float:
    raw = os.environ.get("TASKMASTER_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConnectorUnavailableError(
            "TASKMASTER_TIMEOUT_SECONDS must be a positive number"
        ) from exc
    if not 0 < value <= MAX_TIMEOUT_SECONDS:
        raise ConnectorUnavailableError(
            f"TASKMASTER_TIMEOUT_SECONDS must be between 0 and {MAX_TIMEOUT_SECONDS:g}"
        )
    return value


def _resolve_home() -> Path:
    raw = os.environ.get("TASKMASTER_HOME", "").strip()
    if not raw:
        raise ConnectorUnavailableError(
            "TASKMASTER_HOME is not set and TASKMASTER_API_URL is not configured"
        )
    base = Path(raw).expanduser()
    if not base.is_dir():
        raise ConnectorUnavailableError(f"TASKMASTER_HOME is not a directory: {raw}")
    if (
        (base / "tasks" / "tasks.json").is_file()
        or (base / "config.json").is_file()
        or (base / "state.json").is_file()
    ):
        return base
    nested = base / ".taskmaster"
    if nested.is_dir():
        return nested
    raise ConnectorUnavailableError(
        "TASKMASTER_HOME is not a TaskMaster workspace "
        f"(no .taskmaster directory or state files): {raw}"
    )


# ---------------------------------------------------------------------------
# Task document parsing and summaries
# ---------------------------------------------------------------------------


def _parse_tasks_document(raw: Any) -> tuple[list[str], list[dict[str, Any]]]:
    if isinstance(raw, list):
        tags: list[str] = []
        tasks = raw
    elif isinstance(raw, dict):
        if isinstance(raw.get("tasks"), list):
            tags = []
            tasks = raw["tasks"]
        else:
            tags = []
            tasks = []
            for tag, value in raw.items():
                if isinstance(value, dict) and isinstance(value.get("tasks"), list):
                    tags.append(str(tag))
                    tasks.extend(value["tasks"])
            if not tags and raw:
                raise ConnectorError("TaskMaster tasks.json has an unrecognized shape")
    else:
        raise ConnectorError("TaskMaster tasks.json must contain a JSON object or array")
    for task in tasks:
        if not isinstance(task, dict):
            raise ConnectorError("TaskMaster tasks.json contains a non-object task")
    return tags, tasks


def _summarize(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    subtasks = 0
    for task in tasks:
        status = task.get("status", "pending")
        key = status if isinstance(status, str) and status else "unknown"
        counts[key] = counts.get(key, 0) + 1
        children = task.get("subtasks")
        if isinstance(children, list):
            subtasks += len(children)
    total = len(tasks)
    completed = counts.get("done", 0)
    known = sum(counts.get(name, 0) for name in _KNOWN_STATUSES)
    return {
        "total": total,
        "completed": completed,
        "pending": counts.get("pending", 0),
        "in_progress": counts.get("in-progress", 0),
        "review": counts.get("review", 0),
        "deferred": counts.get("deferred", 0),
        "cancelled": counts.get("cancelled", 0),
        "other": total - known,
        "subtasks": subtasks,
        "completion_percentage": round(completed * 100 / total) if total else 0,
        "by_status": counts,
    }


def _brief_tasks(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    briefs: list[dict[str, Any]] = []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        children = task.get("subtasks")
        briefs.append(
            {
                "id": task.get("id"),
                "title": task.get("title"),
                "status": task.get("status", "pending"),
                "priority": task.get("priority"),
                "subtask_count": len(children) if isinstance(children, list) else 0,
            }
        )
    return briefs


def _int_or(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value


def _summary_from_counts(payload: dict[str, Any]) -> dict[str, Any]:
    total = _int_or(payload.get("taskCount"))
    completed = _int_or(payload.get("completed"))
    pending = _int_or(payload.get("pending"))
    in_progress = _int_or(payload.get("inProgress"))
    review = _int_or(payload.get("review"))
    deferred = _int_or(payload.get("deferred"))
    cancelled = _int_or(payload.get("cancelled"))
    if isinstance(payload.get("completionPercentage"), int) and not isinstance(
        payload.get("completionPercentage"), bool
    ):
        pct = payload["completionPercentage"]
    else:
        pct = round(completed * 100 / total) if total else 0
    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "in_progress": in_progress,
        "review": review,
        "deferred": deferred,
        "cancelled": cancelled,
        "other": max(total - (completed + pending + in_progress + review + deferred + cancelled), 0),
        "subtasks": _int_or(payload.get("subtaskCount")),
        "completion_percentage": pct,
        "by_status": {
            "done": completed,
            "pending": pending,
            "in-progress": in_progress,
            "review": review,
            "deferred": deferred,
            "cancelled": cancelled,
        },
    }


# ---------------------------------------------------------------------------
# Files backend
# ---------------------------------------------------------------------------


def _files_status() -> dict[str, Any]:
    home = _resolve_home()
    warnings: list[str] = []

    config_info: dict[str, Any] = {"present": False, "keys": [], "project_name": None}
    config_path = home / "config.json"
    if config_path.is_file():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            warnings.append("config.json could not be parsed")
        else:
            if isinstance(config, dict):
                project_name = config.get("projectName")
                config_info = {
                    "present": True,
                    "keys": sorted(config),
                    "project_name": project_name if isinstance(project_name, str) else None,
                }
            else:
                warnings.append("config.json is not a JSON object")
    else:
        warnings.append("config.json not found")

    state: Any = None
    state_path = home / "state.json"
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            warnings.append("state.json could not be parsed")
    else:
        warnings.append("state.json not found")

    tags: list[str] = []
    tasks: list[dict[str, Any]] = []
    last_modified: str | None = None
    configured = False
    tasks_path = home / "tasks" / "tasks.json"
    if tasks_path.is_file():
        try:
            raw = json.loads(tasks_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConnectorError(
                f"TaskMaster tasks.json is not valid JSON: {tasks_path}"
            ) from exc
        tags, tasks = _parse_tasks_document(raw)
        configured = True
        try:
            last_modified = datetime.fromtimestamp(
                tasks_path.stat().st_mtime, tz=timezone.utc
            ).isoformat()
        except OSError:
            last_modified = None
    else:
        warnings.append("tasks/tasks.json not found")

    briefs = _brief_tasks(tasks)
    return {
        "ok": True,
        "source": "files",
        "home": str(home),
        "configured": configured,
        "config": config_info,
        "tags": tags,
        "summary": _summarize(tasks),
        "tasks": briefs[:MAX_TASKS_RETURNED],
        "tasks_truncated": len(briefs) > MAX_TASKS_RETURNED,
        "state": state,
        "last_modified": last_modified,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# HTTP backend
# ---------------------------------------------------------------------------


def _http_result(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {
        "ok": True,
        "source": "http",
        "endpoint": endpoint,
        "status": payload,
    }
    tasks = payload.get("tasks")
    if isinstance(tasks, list):
        dict_tasks = [task for task in tasks if isinstance(task, dict)]
        briefs = _brief_tasks(dict_tasks)
        result["summary"] = _summarize(dict_tasks)
        result["tasks"] = briefs[:MAX_TASKS_RETURNED]
        result["tasks_truncated"] = len(briefs) > MAX_TASKS_RETURNED
    elif isinstance(payload.get("taskCount"), int) and not isinstance(
        payload.get("taskCount"), bool
    ):
        result["summary"] = _summary_from_counts(payload)
    elif isinstance(payload.get("summary"), dict):
        result["summary"] = payload["summary"]
    return result


def _http_status(timeout: float) -> dict[str, Any]:
    raw_url = os.environ.get("TASKMASTER_API_URL", "").strip()
    parsed = urllib.parse.urlsplit(raw_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConnectorUnavailableError("TASKMASTER_API_URL must be an http(s) URL")
    endpoint = raw_url.rstrip("/")
    if not endpoint.endswith("/status"):
        endpoint = endpoint + "/status"
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    token = os.environ.get("TASKMASTER_API_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(endpoint, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise ConnectorError(
            f"TaskMaster status endpoint returned HTTP {exc.code}"
        ) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise ConnectorUnavailableError(
            f"TaskMaster status endpoint is unavailable: {endpoint} ({type(exc).__name__})"
        ) from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ConnectorError(
            f"TaskMaster status endpoint response exceeds {MAX_RESPONSE_BYTES} bytes"
        )
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConnectorError("TaskMaster status endpoint returned invalid JSON") from exc
    if not isinstance(payload, dict):
        raise ConnectorError("TaskMaster status endpoint response must be a JSON object")
    return _http_result(endpoint, payload)


class Connector:
    """The ACPs connector object referenced by the manifest entrypoint."""

    connector_id = CONNECTOR_ID
    version = VERSION

    def capabilities(self) -> list[dict[str, Any]]:
        """Return a defensive copy of the declared capabilities."""
        return copy.deepcopy(CAPABILITIES)

    def invoke(self, capability_id: str, payload: dict) -> dict[str, Any]:
        """Read TaskMaster configuration/task state from files or the local HTTP endpoint."""
        if capability_id != STATUS_CAPABILITY:
            raise ConnectorInputError(f"unknown capability: {capability_id!r}")
        _validate_payload(payload)
        timeout = _timeout_seconds()
        if os.environ.get("TASKMASTER_API_URL", "").strip():
            return _http_status(timeout)
        return _files_status()


CONNECTOR = Connector()
