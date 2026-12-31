"""Decide where MetaEditor may write a compile log: it replaces whatever file it is pointed at."""
from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp.exceptions import ToolError

from .target_name import has_forbidden_character

LOG_EXTENSION = ".log"


def checked_log_path(requested: str, allowed_folders: list[Path]) -> Path:
    """Return `requested` as a path, or raise when it is not a .log file inside one of `allowed_folders`."""
    path = Path(requested)
    if any(has_forbidden_character(part) for part in path.parts if part != path.anchor):
        raise ToolError(f"log_file has a character Windows does not allow in a file name: {requested!r}")
    if path.suffix.lower() != LOG_EXTENSION:
        raise ToolError(f"log_file must end in {LOG_EXTENSION}: {requested!r}")
    location = path.resolve()
    if not any(location.is_relative_to(folder.resolve()) for folder in allowed_folders):
        folders = " or ".join(str(folder) for folder in allowed_folders)
        raise ToolError(f"log_file must be inside {folders}: {requested!r}")
    return path
