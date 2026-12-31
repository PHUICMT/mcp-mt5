"""compile must only let MetaEditor write its log next to the source or in the work folder."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_mt5 import server
from mcp_mt5.paths import MT5Layout

LOG_SWITCH = "/log:"
CLEAN_LOG = "Result: 0 errors, 0 warnings"
KEEP = "keep me"


@pytest.fixture
def editor_logs(tmp_path: Path, monkeypatch) -> list[Path]:
    """Stand in for MetaEditor: write a clean log and a binary, and remember every log path it was given."""
    install, data = tmp_path / "install", tmp_path / "data"
    install.mkdir()
    (install / "MetaEditor64.exe").write_bytes(b"")
    layout = MT5Layout(install=install, data=data, terminal_hash="A" * 32, edition="mt5")
    monkeypatch.setattr(server, "layout", lambda: layout)
    monkeypatch.delenv("MT5_WORK_DIR", raising=False)
    written: list[Path] = []

    def fake_editor(command, **_options):
        log = Path(next(part for part in command if part.startswith(LOG_SWITCH))[len(LOG_SWITCH):])
        assert log.resolve().is_relative_to(tmp_path), f"the test itself must stay in its folder: {log}"
        written.append(log)
        log.write_text(CLEAN_LOG, encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(server.subprocess, "run", fake_editor)
    return written


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "project" / "MyEA.mq5"
    path.parent.mkdir()
    path.write_text("void OnTick() {}", encoding="utf-8")
    return path


def compile_with_log(source: Path, log_file: object) -> dict:
    return server.compile(str(source), log_file=str(log_file), syntax_only=True)


def test_refuses_a_log_outside_the_project(editor_logs, source, tmp_path):
    victim = tmp_path / "other.log"
    victim.write_text(KEEP, encoding="utf-8")
    for log_file in (victim, source.parent / ".." / "other.log"):
        with pytest.raises(ToolError, match="log_file must be inside"):
            compile_with_log(source, log_file)
    assert victim.read_text(encoding="utf-8") == KEEP
    assert editor_logs == []


def test_refuses_a_folder_that_only_starts_with_the_same_name(editor_logs, source, tmp_path):
    neighbour = tmp_path / "project-other"
    neighbour.mkdir()
    with pytest.raises(ToolError, match="log_file must be inside"):
        compile_with_log(source, neighbour / "build.log")
    assert editor_logs == []


@pytest.mark.parametrize("file_name", ["MyEA.mq5", "start.bat", "build", "build.log.bat"])
def test_refuses_to_overwrite_other_file_types(editor_logs, source, file_name):
    before = source.read_text(encoding="utf-8")
    with pytest.raises(ToolError, match="log_file must end in .log"):
        compile_with_log(source, source.parent / file_name)
    assert source.read_text(encoding="utf-8") == before
    assert editor_logs == []


@pytest.mark.parametrize("file_name", ["start.bat:hidden.log", "bad?.log", "bad\n.log"])
def test_refuses_names_windows_reads_differently(editor_logs, source, file_name):
    with pytest.raises(ToolError, match="log_file has a character"):
        compile_with_log(source, f"{source.parent}/{file_name}")
    assert editor_logs == []


def test_refuses_a_link_that_leaves_the_project(editor_logs, source, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = source.parent / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("creating links needs a permission this account does not have")
    with pytest.raises(ToolError, match="log_file must be inside"):
        compile_with_log(source, link / "build.log")
    assert editor_logs == []


@pytest.mark.parametrize("relative", ["build.log", "logs/build.log", "BUILD.LOG", "ผลคอมไพล์.log"])
def test_accepts_a_log_inside_the_project(editor_logs, source, relative):
    log = source.parent / relative
    log.parent.mkdir(exist_ok=True)
    assert compile_with_log(source, log)["ok"] is True
    assert editor_logs == [log]


def test_accepts_a_log_in_the_configured_work_folder(editor_logs, source, tmp_path, monkeypatch):
    work = tmp_path / "work"
    monkeypatch.setenv("MT5_WORK_DIR", str(work))
    assert compile_with_log(source, work / "build.log")["ok"] is True
    assert editor_logs == [work / "build.log"]


def test_default_log_is_unchanged(editor_logs, source):
    assert server.compile(str(source), syntax_only=True)["ok"] is True
    assert editor_logs == [source.parent / ".mt5tmp" / "MyEA.syntax.log"]
