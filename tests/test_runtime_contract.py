"""Shared-runtime loader contract (skipped when acps-refactored is not on PYTHONPATH)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_manifest_loads_through_the_shared_runtime_contract(monkeypatch):
    contract = pytest.importorskip(
        "acps_refactored.native_runtime.connector_contract",
        reason="run with acps-refactored/src on PYTHONPATH to exercise the shared loader",
    )
    monkeypatch.setenv("ACPS_CONNECTOR_SPECS", str(REPO_ROOT / "acps-connector.json"))

    paths = contract.parse_connector_specs(os.environ["ACPS_CONNECTOR_SPECS"])
    loaded = contract.load_manifests(paths, aic_salt="0x1234")

    assert len(loaded) == 1
    connector = loaded[0]
    assert connector.connector_id == "pilotdeck.taskmaster"
    assert connector.version == "0.1.0"
    assert connector.capability_count == 1
    assert connector.origin == "pilotdeck.taskmaster"
    assert connector.connector.capabilities() == list(connector.capabilities)
    assert connector.health_view()["connector_id"] == "pilotdeck.taskmaster"
    assert len(connector.manifest_sha256) == 64
