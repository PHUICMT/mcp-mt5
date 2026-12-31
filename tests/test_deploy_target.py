"""deploy must never write outside Experts/ or Include/, whatever file name the client sends."""
from __future__ import annotations

from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from mcp_mt5 import server
from mcp_mt5.paths import MT5Layout

BINARY = b"compiled"


@pytest.fixture
def terminal(tmp_path: Path, monkeypatch) -> MT5Layout:
    install, data = tmp_path / "install", tmp_path / "data"
    install.mkdir()
    layout = MT5Layout(install=install, data=data, terminal_hash="A" * 32, edition="mt5")
    layout.experts_dir.mkdir(parents=True)
    layout.include_dir.mkdir(parents=True)
    monkeypatch.setattr(server, "layout", lambda: layout)
    return layout


@pytest.fixture
def expert(tmp_path: Path) -> Path:
    built = tmp_path / "build" / "MyEA.ex5"
    built.parent.mkdir()
    built.write_bytes(BINARY)
    return built


def files_under(folder: Path) -> set[Path]:
    return {path for path in folder.rglob("*") if path.is_file()}


UNSAFE_NAMES = [
    "../escaped.ex5",
    "..\\escaped.ex5",
    "../../../escaped.ex5",
    "sub/escaped.ex5",
    "sub\\escaped.ex5",
    "/escaped.ex5",
    "\\escaped.ex5",
    "C:\\escaped.ex5",
    "C:escaped.ex5",
    "\\\\server\\share\\escaped.ex5",
    "escaped.bat:stream.ex5",
    "escaped\x00.ex5",
    "escaped\n.ex5",
    "escaped?.ex5",
]


@pytest.mark.parametrize("name", UNSAFE_NAMES)
def test_deploy_refuses_a_name_that_is_not_a_plain_file_name(terminal, expert, tmp_path, name):
    before = files_under(tmp_path)
    with pytest.raises(ToolError, match="plain file name"):
        server.deploy(str(expert), name=name)
    assert files_under(tmp_path) == before


def test_deploy_refuses_an_absolute_path(terminal, expert, tmp_path):
    outside = tmp_path / "outside.ex5"
    with pytest.raises(ToolError, match="plain file name"):
        server.deploy(str(expert), name=str(outside))
    assert not outside.exists()


@pytest.mark.parametrize("name", ["startup.bat", "MyEA", "MyEA.mqh", "MyEA.ex4", "MyEA.ex5.exe", "MyEA.ex5 ", "MyEA.ex5."])
def test_deploy_refuses_to_change_the_file_type(terminal, expert, name):
    with pytest.raises(ToolError, match="must end in .ex5"):
        server.deploy(str(expert), name=name)
    assert files_under(terminal.experts_dir) == set()


def test_deploy_refuses_an_escaping_header_name(terminal, tmp_path):
    header = tmp_path / "Lib.mqh"
    header.write_text("#define LIB 1", encoding="utf-8")
    with pytest.raises(ToolError, match="plain file name"):
        server.deploy(str(header), name="..\\Experts\\Lib.mqh")
    assert files_under(terminal.mql_root) == set()


@pytest.mark.parametrize("name", ["Renamed.ex5", "My EA v1.2.ex5", "RENAMED.EX5", "..odd.ex5", "ทดสอบ.ex5"])
def test_deploy_still_renames_inside_the_folder(terminal, expert, name):
    result = server.deploy(str(expert), name=name)
    assert result["copied_to"] == str(terminal.experts_dir / name)
    assert (terminal.experts_dir / name).read_bytes() == BINARY


def test_deploy_without_a_name_keeps_the_source_name(terminal, expert):
    server.deploy(str(expert))
    assert (terminal.experts_dir / "MyEA.ex5").read_bytes() == BINARY


@pytest.mark.parametrize("ea_name", ["../escaped.ex5", "C:\\escaped.ex5", "startup.bat"])
def test_compile_and_deploy_refuses_the_name_before_compiling(terminal, tmp_path, monkeypatch, ea_name):
    source = tmp_path / "MyEA.mq5"
    source.write_text("void OnTick() {}", encoding="utf-8")
    compiled: list[str] = []
    monkeypatch.setattr(server, "compile", lambda path: compiled.append(path) or {"ok": True})
    with pytest.raises(ToolError):
        server.compile_and_deploy(str(source), ea_name=ea_name)
    assert compiled == []


def test_compile_and_deploy_still_renames(terminal, expert, monkeypatch):
    monkeypatch.setattr(server, "compile", lambda path: {"ok": True})
    result = server.compile_and_deploy(str(expert.with_suffix(".mq5")), ea_name="Renamed.ex5")
    assert result["ok"] is True
    assert (terminal.experts_dir / "Renamed.ex5").read_bytes() == BINARY


@pytest.mark.skipif(not server.LEGACY_TOOLS_ENABLED, reason="deprecated aliases are switched off")
@pytest.mark.parametrize("alias", ["deploy_ea", "install_include"])
def test_deprecated_aliases_are_covered_too(terminal, expert, alias):
    with pytest.raises(ToolError, match="plain file name"):
        getattr(server, alias)(str(expert), "../escaped.ex5")
