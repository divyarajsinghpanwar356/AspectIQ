"""
Silent single-instance background server runner for AspectIQ.

Runs FastAPI (API + built React frontend SPA) on both 127.0.0.1:8000 and
127.0.0.1:5173 inside one lightweight Python process, with no console window
when invoked via pythonw.exe.
"""

from __future__ import annotations

import asyncio
import logging
import socket
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
VENV_SITE = BACKEND_DIR / ".venv" / "Lib" / "site-packages"
if VENV_SITE.is_dir() and str(VENV_SITE) not in sys.path:
    sys.path.insert(0, str(VENV_SITE))

LOG_FILE = BACKEND_DIR / "server.log"

# Redirect stdout/stderr safely when running under pythonw.exe (where both are None)
log_stream = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
if sys.stdout is None:
    sys.stdout = log_stream
if sys.stderr is None:
    sys.stderr = log_stream

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(log_stream)],
)
logger = logging.getLogger("aspectiq.runner")

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402


class MultiPortServer(uvicorn.Server):
    """Uvicorn server subclass that avoids duplicate signal handler conflicts."""

    def install_signal_handlers(self) -> None:
        return None


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """Return True if a TCP service is already listening on host:port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


async def serve_ports(ports: list[int]) -> None:
    """Serve the FastAPI app concurrently across all requested free ports."""
    servers = []
    for port in ports:
        if is_port_in_use(port):
            logger.info("Port %d is already in use; skipping bind.", port)
            continue
        config = uvicorn.Config(
            app=app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            access_log=True,
        )
        servers.append(MultiPortServer(config))

    if not servers:
        logger.info("AspectIQ ports are already active. Exiting duplicate runner.")
        return

    logger.info(
        "Starting AspectIQ permanent server on port(s): %s",
        ", ".join(str(s.config.port) for s in servers),
    )
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    try:
        asyncio.run(serve_ports([8000, 5173]))
    except Exception:
        logger.exception("AspectIQ background server crashed.")
