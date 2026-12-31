"""Check the file name a client asks for before anything is copied into the terminal's folders."""
from __future__ import annotations

from pathlib import PureWindowsPath
from typing import Optional

from mcp.server.fastmcp.exceptions import ToolError

# Windows rules on every platform: under WSL a backslash is an ordinary character, but the folder is still Windows'.
FORBIDDEN_CHARACTERS = frozenset('<>:"/\\|?*')
FIRST_PRINTABLE_CHARACTER = " "


def has_forbidden_character(name: str) -> bool:
    return any(character in FORBIDDEN_CHARACTERS or character < FIRST_PRINTABLE_CHARACTER for character in name)


def target_file_name(requested: Optional[str], default: str, extension: str) -> str:
    """Return the name to write, or raise when `requested` could land in another folder or change the file type."""
    if not requested:
        return default
    if has_forbidden_character(requested):
        raise ToolError(f"name must be a plain file name without a folder or drive: {requested!r}")
    if PureWindowsPath(requested).suffix.lower() != extension.lower():
        raise ToolError(f"name must end in {extension}: {requested!r}")
    return requested
