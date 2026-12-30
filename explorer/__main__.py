"""Serve the built UI and the read-only data API on one loopback socket."""

from __future__ import annotations

import argparse
import asyncio
import io
import os
import socket
import sys
import webbrowser
from pathlib import Path

import uvicorn

from explorer.api import create_app, ui_dir
from explorer.instance import announce, reserve


def home() -> Path:
    if sys.platform == "win32" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "CourseTide"
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "course-tide"


def show(port: int, browser: bool, *, running=False):
    # The frozen app can inherit an ANSI code page when stdout is a pipe.
    # Preserve terminal settings, but always emit the redirected banner as UTF-8.
    if isinstance(sys.stdout, io.TextIOWrapper) and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    url = f"http://127.0.0.1:{port}/"
    print(f"课海 · Course Tide  {url}", flush=True)
    if not running:
        print("保留窗口以继续使用，按 Ctrl+C 退出。", flush=True)
    if browser:
        webbrowser.open(url)


async def serve(options):
    if not (ui_dir() / "index.html").is_file():
        raise SystemExit("请先在 frontend 目录运行 npm ci 和 npm run build。")
    app = create_app(options.data_dir)
    # Keep the secret out of subsequent child processes.
    os.environ.pop("COURSE_TIDE_DEEPSEEK_KEY", None)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", options.port))
        except OSError:
            if not options.port:
                raise
            print("指定端口正在使用，改用系统分配的端口。", flush=True)
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                access_log=False,
                log_level="warning",
                host="127.0.0.1",
                proxy_headers=False,
                ws="none",
                http="h11",
                loop="asyncio",
                lifespan="on",
            )
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started and not task.done():
            await asyncio.sleep(0.05)
        if server.started:
            announce(options.data_dir, port, app.state.instance)
            show(port, not options.no_browser)
        await task


def main():
    parser = argparse.ArgumentParser(description="课海 · 交大选课查询")
    parser.add_argument("--data-dir", type=Path, default=home(), help="本机私有数据目录")
    parser.add_argument("--port", type=int, default=0, help="回环端口，0 为自动分配")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口应在 0 到 65535 之间")
    args.data_dir = args.data_dir.resolve()
    if args.data_dir.is_relative_to(ui_dir().resolve()):
        parser.error("私有数据目录必须位于网页目录以外")
    try:
        with reserve(args.data_dir) as existing:
            if existing:
                show(existing, not args.no_browser, running=True)
            else:
                asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError) as exc:
        raise SystemExit("本机服务未能启动，请确认工作区可读写并检查现有窗口。") from exc


if __name__ == "__main__":
    main()
