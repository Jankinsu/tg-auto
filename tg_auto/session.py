"""One interprocess lock for all Telegram session users."""
from __future__ import annotations
import asyncio
import fcntl
import os
from contextlib import asynccontextmanager
from pathlib import Path

@asynccontextmanager
async def session_lock(directory: Path, timeout: float = 120):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(directory / "session.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(fd, 0o600)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if loop.time() >= deadline:
                    raise TimeoutError("Telegram session is busy")
                await asyncio.sleep(0.2)
        yield
    finally:
        os.close(fd)
