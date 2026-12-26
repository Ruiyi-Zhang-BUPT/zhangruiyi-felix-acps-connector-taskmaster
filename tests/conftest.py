"""Local fixtures for the TaskMaster connector tests.

A loopback ``http.server`` double implements ``GET /status`` and a helper
builds a ``.taskmaster`` directory with ``config.json``, ``tasks/tasks.json``
and ``state.json``.  These are fixtures, not a real TaskMaster installation.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        request = {
            "method": self.command,
            "path": self.path,
            "headers": {key.lower(): value for key, value in self.headers.items()},
            "body": body,
        }
        status, payload = self.server.responder(len(self.server.requests) + 1, request)
        self.server.requests.append(request)
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = _handle
    do_POST = _handle

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        pass


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, responder):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.responder = responder
        self.requests: list[dict[str, Any]] = []

    def handle_error(self, request, client_address):
        pass


@pytest.fixture
def http_server():
    """Start loopback HTTP servers; ``http_server(responder)`` returns the server."""
    servers: list[_Server] = []

    def start(responder: Callable[[int, dict[str, Any]], tuple[int, Any]]) -> _Server:
        server = _Server(responder)
        thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.fixture
def taskmaster_workspace(tmp_path: Path) -> SimpleNamespace:
    """A project directory with a populated ``.taskmaster`` state directory."""
    project = tmp_path / "project"
    home = project / ".taskmaster"
    (home / "tasks").mkdir(parents=True)
    (home / "config.json").write_text(
        json.dumps(
            {
                "projectName": "demo-project",
                "global": {"logLevel": "info"},
                "models": {"main": {"provider": "example", "modelId": "example-model"}},
            }
        ),
        encoding="utf-8",
    )
    (home / "tasks" / "tasks.json").write_text(
        json.dumps(
            {
                "master": {
                    "tasks": [
                        {
                            "id": 1,
                            "title": "Set up the workspace",
                            "status": "done",
                            "priority": "high",
                            "subtasks": [
                                {"id": 1, "status": "done"},
                                {"id": 2, "status": "done"},
                            ],
                        },
                        {
                            "id": 2,
                            "title": "Build the feature",
                            "status": "in-progress",
                            "priority": "medium",
                        },
                        {
                            "id": 3,
                            "title": "Review the result",
                            "status": "pending",
                            "priority": "low",
                        },
                    ]
                },
                "feature-x": {
                    "tasks": [
                        {"id": 1, "title": "Feature task", "status": "done", "priority": "low"}
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    (home / "state.json").write_text(
        json.dumps({"currentTag": "master"}), encoding="utf-8"
    )
    return SimpleNamespace(project=project, home=home)
