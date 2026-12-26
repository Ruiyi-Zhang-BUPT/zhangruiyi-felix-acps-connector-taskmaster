"""Behavioral tests for the ACPs-native PilotDeck TaskMaster status connector.

Reads a real local ``.taskmaster`` directory fixture or a loopback HTTP status
endpoint fixture.  No TaskMaster CLI/process is installed or started.
"""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path

import pytest

import acps_connector_taskmaster as connector_module
from acps_connector_taskmaster import (
    CONNECTOR,
    ConnectorError,
    ConnectorInputError,
    ConnectorUnavailableError,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((REPO_ROOT / "acps-connector.json").read_text(encoding="utf-8"))
STATUS = "pilotdeck.taskmaster.status"


def _unused_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "TASKMASTER_HOME",
        "TASKMASTER_API_URL",
        "TASKMASTER_API_TOKEN",
        "TASKMASTER_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)


def test_manifest_and_connector_capabilities_are_identical():
    declared = CONNECTOR.capabilities()
    assert declared == MANIFEST["capabilities"]
    assert [item["id"] for item in declared] == [STATUS]
    assert declared[0]["id"].startswith("pilotdeck.taskmaster.")
    assert len(declared[0]["allowed_purposes"]) >= 2
    assert MANIFEST["connector_id"] == "pilotdeck.taskmaster"
    assert MANIFEST["entrypoint"] == "acps_connector_taskmaster:CONNECTOR"
    assert set(MANIFEST) == {
        "schema",
        "api_version",
        "connector_id",
        "version",
        "entrypoint",
        "provider_aic",
        "capabilities",
    }


def test_capabilities_returns_a_defensive_copy():
    first = CONNECTOR.capabilities()
    first[0]["id"] = "mutated"
    assert CONNECTOR.capabilities()[0]["id"] == STATUS


def test_files_mode_reads_config_tasks_and_state(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    result = CONNECTOR.invoke(STATUS, {})

    assert result["ok"] is True
    assert result["source"] == "files"
    assert result["home"] == str(taskmaster_workspace.home)
    assert result["configured"] is True
    assert result["tags"] == ["master", "feature-x"]
    assert result["warnings"] == []
    assert result["state"] == {"currentTag": "master"}
    assert result["config"] == {
        "present": True,
        "keys": ["global", "models", "projectName"],
        "project_name": "demo-project",
    }
    summary = result["summary"]
    assert summary["total"] == 4
    assert summary["completed"] == 2
    assert summary["pending"] == 1
    assert summary["in_progress"] == 1
    assert summary["review"] == 0
    assert summary["subtasks"] == 2
    assert summary["completion_percentage"] == 50
    assert summary["by_status"] == {"done": 2, "in-progress": 1, "pending": 1}
    assert result["tasks_truncated"] is False
    assert result["tasks"][0] == {
        "id": 1,
        "title": "Set up the workspace",
        "status": "done",
        "priority": "high",
        "subtask_count": 2,
    }
    assert [task["title"] for task in result["tasks"]] == [
        "Set up the workspace",
        "Build the feature",
        "Review the result",
        "Feature task",
    ]
    assert isinstance(result["last_modified"], str)


def test_home_may_point_directly_at_the_taskmaster_directory(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.home))
    result = CONNECTOR.invoke(STATUS, {})
    assert result["summary"]["total"] == 4
    assert result["home"] == str(taskmaster_workspace.home)


def test_legacy_tasks_format_is_supported(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    (taskmaster_workspace.home / "tasks" / "tasks.json").write_text(
        json.dumps(
            {
                "tasks": [
                    {"id": 1, "title": "One", "status": "done"},
                    {"id": 2, "title": "Two", "status": "pending"},
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    result = CONNECTOR.invoke(STATUS, {})
    assert result["tags"] == []
    assert result["summary"]["total"] == 2
    assert result["summary"]["completed"] == 1
    assert result["summary"]["pending"] == 1


def test_missing_tasks_file_is_reported_as_unconfigured_with_warning(
    taskmaster_workspace, monkeypatch
):
    _clear_env(monkeypatch)
    (taskmaster_workspace.home / "tasks" / "tasks.json").unlink()
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    result = CONNECTOR.invoke(STATUS, {})
    assert result["configured"] is False
    assert result["summary"]["total"] == 0
    assert result["summary"]["completion_percentage"] == 0
    assert result["tasks"] == []
    assert any("tasks/tasks.json" in warning for warning in result["warnings"])


def test_corrupted_tasks_json_is_a_connector_error(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    (taskmaster_workspace.home / "tasks" / "tasks.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    with pytest.raises(ConnectorError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert not isinstance(excinfo.value, ConnectorUnavailableError)
    assert "tasks.json" in str(excinfo.value)


def test_missing_home_env_is_capability_unavailable(monkeypatch):
    _clear_env(monkeypatch)
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"
    assert str(excinfo.value).startswith("CAPABILITY_UNAVAILABLE:")
    assert "TASKMASTER_HOME" in str(excinfo.value)


def test_nonexistent_home_is_capability_unavailable(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(tmp_path / "no-such-dir"))
    with pytest.raises(ConnectorUnavailableError):
        CONNECTOR.invoke(STATUS, {})


def test_home_without_taskmaster_state_is_capability_unavailable(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    empty = tmp_path / "empty-project"
    empty.mkdir()
    monkeypatch.setenv("TASKMASTER_HOME", str(empty))
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert "not a TaskMaster workspace" in str(excinfo.value)


def test_http_mode_reads_status_endpoint_with_bearer_token(
    taskmaster_workspace, http_server, monkeypatch
):
    _clear_env(monkeypatch)
    captured: list[dict] = []

    def responder(_n, request):
        captured.append(request)
        return 200, {
            "currentTag": "master",
            "tasks": [
                {"id": 1, "title": "A", "status": "done"},
                {"id": 2, "title": "B", "status": "pending"},
            ],
        }

    server = http_server(responder)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("TASKMASTER_API_URL", base)
    monkeypatch.setenv("TASKMASTER_API_TOKEN", "secret-token-value")
    # HOME is set too: the HTTP endpoint takes precedence.
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))

    result = CONNECTOR.invoke(STATUS, {})
    assert result["ok"] is True
    assert result["source"] == "http"
    assert result["endpoint"] == base + "/status"
    assert result["status"]["currentTag"] == "master"
    assert result["summary"]["total"] == 2
    assert result["summary"]["completed"] == 1
    assert result["summary"]["pending"] == 1
    assert [task["title"] for task in result["tasks"]] == ["A", "B"]
    assert "secret-token-value" not in json.dumps(result)

    assert len(captured) == 1
    request = captured[0]
    assert request["method"] == "GET"
    assert request["path"] == "/status"
    assert request["headers"]["authorization"] == "Bearer secret-token-value"


def test_http_url_with_status_suffix_is_used_as_is(http_server, monkeypatch):
    _clear_env(monkeypatch)
    server = http_server(lambda _n, _r: (200, {"taskCount": 5, "completed": 2, "pending": 2, "inProgress": 1, "completionPercentage": 40}))
    monkeypatch.setenv("TASKMASTER_API_URL", f"http://127.0.0.1:{server.server_address[1]}/status")
    result = CONNECTOR.invoke(STATUS, {})
    assert result["endpoint"].endswith("/status")
    assert server.requests[0]["path"] == "/status"
    assert result["summary"]["total"] == 5
    assert result["summary"]["completed"] == 2
    assert result["summary"]["pending"] == 2
    assert result["summary"]["in_progress"] == 1
    assert result["summary"]["completion_percentage"] == 40
    assert "authorization" not in server.requests[0]["headers"]


def test_http_500_is_a_connector_error(http_server, monkeypatch):
    _clear_env(monkeypatch)
    server = http_server(lambda _n, _r: (500, {"error": "boom"}))
    monkeypatch.setenv("TASKMASTER_API_URL", f"http://127.0.0.1:{server.server_address[1]}")
    with pytest.raises(ConnectorError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert "500" in str(excinfo.value)


def test_http_invalid_json_is_a_connector_error(http_server, monkeypatch):
    _clear_env(monkeypatch)
    server = http_server(lambda _n, _r: (200, b"not-json"))
    monkeypatch.setenv("TASKMASTER_API_URL", f"http://127.0.0.1:{server.server_address[1]}")
    with pytest.raises(ConnectorError):
        CONNECTOR.invoke(STATUS, {})


def test_http_connection_refused_is_capability_unavailable(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_API_URL", f"http://127.0.0.1:{_unused_port()}")
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"


def test_invalid_timeout_env_is_capability_unavailable(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    monkeypatch.setenv("TASKMASTER_TIMEOUT_SECONDS", "soon")
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(STATUS, {})
    assert "TASKMASTER_TIMEOUT_SECONDS" in str(excinfo.value)


def test_payload_must_be_an_empty_object(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(STATUS, {"unexpected": True})
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(STATUS, [])


def test_unknown_capability_is_rejected(taskmaster_workspace, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TASKMASTER_HOME", str(taskmaster_workspace.project))
    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke("pilotdeck.taskmaster.start", {})


def test_module_exposes_the_connector_object_and_error_hierarchy():
    assert connector_module.CONNECTOR is CONNECTOR
    assert issubclass(ConnectorUnavailableError, ConnectorError)
    assert issubclass(ConnectorInputError, ConnectorError)
    assert issubclass(ConnectorInputError, ValueError)
    assert sys.modules[__name__] is not None
