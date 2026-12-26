"""One local process serves the app and owns its dedicated authorization window."""

from __future__ import annotations

import argparse
import asyncio
import os
import socket
import sys
import webbrowser
from pathlib import Path

import uvicorn

from explorer.api import create_app, ui_dir


def home() -> Path:
    if sys.platform == "win32" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "CourseTide"
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "course-tide"


async def serve(options):
    if not (ui_dir() / "index.html").is_file():
        raise SystemExit("请先在 frontend 目录运行 npm ci 和 npm run build。")
    app = create_app(options.data_dir)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", options.port))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                access_log=False,
                log_level="warning",
                host="127.0.0.1",
                proxy_headers=False,
                ws="none",
            )
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started and not task.done():
            await asyncio.sleep(0.05)
        if server.started:
            print(f"课海 · Course Tide  {url}\n保留窗口以继续使用，按 Ctrl+C 退出。", flush=True)
            if not options.no_browser:
                webbrowser.open(url)
        await task


def main():
    parser = argparse.ArgumentParser(description="课海 · 交大选课查询")
    parser.add_argument("--data-dir", type=Path, default=home(), help="本机私有数据目录")
    parser.add_argument("--port", type=int, default=0, help="回环端口，0 为自动分配")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
