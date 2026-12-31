"""Stop a terminal together with the tester processes it started."""
from __future__ import annotations

import subprocess
import sys


def end_windows_tree(process_id: int) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(process_id)], capture_output=True, check=False)


def stop_process_tree(process: subprocess.Popen) -> None:
    """Killing only terminal64.exe leaves its metatester64.exe running, so on Windows end the whole tree.

    Nothing is sent once the process has exited: Windows may have given its number to another program.
    """
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        end_windows_tree(process.pid)
    if process.poll() is None:
        process.kill()
