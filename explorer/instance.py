"""Allow one local process per private workspace, including on double-click."""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path


def _acquire(file):
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _active(address: Path) -> int:
    """Only open a number on 127.0.0.1 after the existing process identifies itself."""
    for _ in range(25):
        try:
            info = json.loads(address.read_text(encoding="ascii"))
            port = int(info["port"])
            if not 0 < port <= 65535 or not info["instance"]:
                raise ValueError()
            client = HTTPConnection("127.0.0.1", port, timeout=0.4)
            try:
                client.request("GET", "/api/status", headers={"X-Course-Tide": "local"})
                response = client.getresponse()
                if (
                    response.status == 200
                    and json.loads(response.read(32768))["instance"] == info["instance"]
                ):
                    return port
            finally:
                client.close()
        except (HTTPException, OSError, ValueError, LookupError, TypeError):
            pass
        time.sleep(0.12)
    raise RuntimeError("已有课海窗口正在使用该工作区，请稍后再启动。")


@contextmanager
def reserve(folder: Path):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    address = folder / "local-instance.json"
    with (folder / ".instance.lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        try:
            _acquire(lock)
        except OSError:
            yield _active(address)
            return
        # OS advisory locks are released even after an unexpected process exit.
        try:
            yield None
        finally:
            address.unlink(missing_ok=True)


def announce(folder: Path, port: int, identifier: str):
    (folder / "local-instance.json").write_text(
        json.dumps({"port": port, "instance": identifier}), encoding="ascii"
    )
