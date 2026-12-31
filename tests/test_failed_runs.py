"""A backtest that never ran must say so, and must not leave its tester process behind."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

from mcp_mt5 import process_tree, server
from mcp_mt5.parsers import parse_tester_journal_notes
from mcp_mt5.paths import MT5Layout
from mcp_mt5.runs import Run

REAL_END_WINDOWS_TREE = process_tree.end_windows_tree
LOGIN_FAILED = "QP\t2\t10:51:46.101\tNetwork\t'10000001': authorization on Broker-Demo failed (Invalid account)"
LOGIN_WORKED = "QP\t0\t10:51:50.000\tNetwork\t'10000001': authorized on Broker-Demo through Access Point"
TEST_PASSED = "Core 01\tTest passed in 0:00:03.120"


def test_a_failed_login_is_explained_without_the_account_number():
    out = parse_tester_journal_notes(LOGIN_FAILED)
    assert out["notes"]["login_failed"] == "Broker-Demo Invalid account"
    assert len(out["warnings"]) == 1 and "could not log in" in out["warnings"][0]
    assert "10000001" not in repr(out)


def test_a_later_login_clears_the_failure():
    assert parse_tester_journal_notes(f"{LOGIN_FAILED}\n{LOGIN_WORKED}")["warnings"] == []


def test_a_test_that_passed_offline_is_not_reported_as_failed():
    assert parse_tester_journal_notes(f"{LOGIN_FAILED}\n{TEST_PASSED}")["warnings"] == []


def test_a_run_without_a_report_warns_and_leaves_the_period_unknown(tmp_path: Path):
    data = tmp_path / "data"
    layout = MT5Layout(install=tmp_path / "install", data=data, terminal_hash="A" * 32, edition="mt5")
    layout.terminal_logs_dir.mkdir(parents=True)
    (layout.terminal_logs_dir / "20260101.log").write_text(LOGIN_FAILED, encoding="utf-8")
    config = tmp_path / "tester.ini"
    config.write_text("[Tester]\nFromDate=2026.06.01\nToDate=2026.09.01\nReport=never\n", encoding="utf-8")
    run = Run(run_id="failed", config=str(config), cmd=[], started=time.time() - 5)
    result = server._finalize_run(layout, config, portable=False)(run)
    assert result["report_path"] is None
    assert result["date_range"]["matched"] is None
    assert any("no report" in warning for warning in result["warnings"])
    assert any("could not log in" in warning for warning in result["warnings"])


class FakeProcess:
    pid = 4321

    def __init__(self, exited: bool):
        self.exited, self.killed = exited, False

    def poll(self):
        return 0 if self.exited else None

    def kill(self):
        self.killed = True


def test_nothing_is_ended_after_the_process_has_exited(ended_trees):
    process = FakeProcess(exited=True)
    process_tree.stop_process_tree(process)
    assert ended_trees == [] and process.killed is False


@pytest.mark.parametrize("platform, expected", [("win32", [4321]), ("linux", [])])
def test_the_tree_is_ended_on_windows_and_the_process_is_always_killed(monkeypatch, ended_trees, platform, expected):
    monkeypatch.setattr(process_tree.sys, "platform", platform)
    process = FakeProcess(exited=False)
    process_tree.stop_process_tree(process)
    assert ended_trees == expected and process.killed is True


@pytest.mark.skipif(sys.platform != "win32", reason="taskkill only exists on Windows")
def test_a_child_process_does_not_outlive_its_parent(monkeypatch):
    monkeypatch.setattr(process_tree, "end_windows_tree", REAL_END_WINDOWS_TREE)
    wait = "import time; time.sleep(60)"
    start_child = f"import subprocess, sys; child = subprocess.Popen([sys.executable, '-c', '{wait}']); print(child.pid, flush=True); child.wait()"
    parent = subprocess.Popen([sys.executable, "-c", start_child], stdout=subprocess.PIPE, text=True)
    child_id = parent.stdout.readline().strip()
    process_tree.stop_process_tree(parent)
    parent.wait(timeout=10)
    listed = subprocess.run(["tasklist", "/FI", f"PID eq {child_id}", "/NH"], capture_output=True, text=True).stdout
    assert "python" not in listed.lower()
