"""Shared fixtures: keep the module-level layout cache from leaking between tests."""
from __future__ import annotations

import pytest

from mcp_mt5 import process_tree, server


@pytest.fixture(autouse=True)
def _isolate_layout_cache():
    server.reset_layout_cache()
    server._spawned_pids.clear()
    yield
    server.reset_layout_cache()
    server._spawned_pids.clear()


@pytest.fixture(autouse=True)
def ended_trees(monkeypatch):
    """Tests use made-up process numbers, which may belong to a real program on this computer."""
    ended: list[int] = []
    monkeypatch.setattr(process_tree, "end_windows_tree", ended.append)
    return ended
