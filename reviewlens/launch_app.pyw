"""
One-click desktop launcher for AspectIQ.

Ensures the AspectIQ background server is running, waits until it responds,
and opens AspectIQ in a standalone browser app window (Edge or Chrome),
falling back to the system default browser.
"""

from __future__ import annotations

import os
import subprocess
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
PYTHONW = BACKEND_DIR / ".venv" / "Scripts" / "pythonw.exe"
SERVER_SCRIPT = BACKEND_DIR / "run_server.pyw"
HEALTH_URL = "http://127.0.0.1:8000/api/health"
APP_URL = "http://127.0.0.1:8000"


def is_server_ready() -> bool:
    """Return True if the ReviewLens backend responds HTTP 200 on /api/health."""
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.0) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def start_background_server() -> None:
    """Spawn run_server.pyw silently as a detached background process."""
    if not PYTHONW.is_file():
        raise FileNotFoundError(f"Virtual environment pythonw.exe not found at {PYTHONW}")

    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    subprocess.Popen(
        [str(PYTHONW), str(SERVER_SCRIPT)],
        cwd=str(BACKEND_DIR),
        creationflags=creation_flags,
        close_fds=True,
    )


def open_app_window() -> None:
    """Open ReviewLens in Chrome/Edge standalone app mode, or default browser."""
    browser_candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    ]
    for browser in browser_candidates:
        if browser.is_file():
            subprocess.Popen([str(browser), f"--app={APP_URL}"], close_fds=True)
            return

    webbrowser.open(APP_URL)


def main() -> None:
    if not is_server_ready():
        start_background_server()
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            if is_server_ready():
                break
            time.sleep(0.3)

    open_app_window()


if __name__ == "__main__":
    main()
