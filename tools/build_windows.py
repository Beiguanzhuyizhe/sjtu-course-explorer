"""Create a clean Windows folder/zip from the built web assets and Python package.

Run from the repository root with python -m tools.build_windows.
The build manifest is positive: it never walks an application workspace or home folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend"
RELEASE = ROOT / "release"
APP = "CourseTide"


def run(command: list[str], *, folder=ROOT):
    subprocess.run(command, cwd=folder, check=True)


def static_files() -> list[Path]:
    bundle = WEB / "dist"
    assets = [bundle / "index.html", bundle / "tide.svg"]
    index = assets[0].read_text(encoding="utf-8")
    for extension in ("js", "css"):
        matches = re.findall(r'"/(assets/index-[\w-]+\.' + extension + ')"', index)
        if len(matches) != 1:
            raise SystemExit(f"无法确定首页的 {extension} 入口。")
        assets.append(bundle / matches[0])
    if len(assets) != 4 or any(not p.is_file() or p.is_symlink() for p in assets):
        raise SystemExit("请先生成一个全新的 frontend/dist。")
    return assets


def notices(folder: Path) -> None:
    docs = ["Course Tide / Bundled software notices"]
    license_path = Path(sys.base_prefix) / "LICENSE.txt"
    if license_path.exists():
        docs.extend(["Python", license_path.read_text(encoding="utf8", errors="replace")])
    # Include all runtime licenses present in the locked Python environment.
    for dist in sorted(metadata.distributions(), key=lambda package: package.name.lower()):
        if dist.name.lower() in {
            "pytest",
            "ruff",
            "pluggy",
            "iniconfig",
            "pygments",
            "altgraph",
            "pyinstaller-hooks-contrib",
            "pefile",
            "pywin32-ctypes",
        }:
            continue
        texts = set()
        docs.append(f"{dist.name} {dist.version}")
        for path in dist.files or []:
            if not path.name.lower().startswith(
                ("license", "copying", "notice", "thirdpartynotices")
            ):
                continue
            src = Path(dist.locate_file(path))
            if src.is_file() and src.suffix.lower() in (
                "",
                ".txt",
                ".rst",
                ".md",
                ".apache",
                ".mit",
            ):
                body = src.read_text(encoding="utf8", errors="replace")
                if body not in texts:
                    docs.append(body)
                    texts.add(body)
        if not texts:
            docs.append(
                dist.metadata.get("License-Expression")
                or dist.metadata.get("License")
                or "See upstream distribution"
            )
    for package in ("react", "react-dom", "scheduler", "lucide-react"):
        module = WEB / "node_modules" / package
        license_file = next(module.glob("LICENSE*"))
        version = json.loads((module / "package.json").read_text(encoding="utf-8"))["version"]
        docs.extend([f"{package} {version}", license_file.read_text(encoding="utf-8")])
    (folder / "THIRD_PARTY_NOTICES.txt").write_text("\n\n".join(docs), encoding="utf-8-sig")


def verify(folder: Path):
    internal = folder / "_internal"
    for item in [
        folder / f"{APP}.exe",
        folder / "THIRD_PARTY_NOTICES.txt",
        folder / "LICENSE.txt",
        folder / "使用说明.txt",
        internal / "ui" / "index.html",
        internal / "playwright" / "driver" / "node.exe",
        internal / "playwright" / "driver" / "package" / "cli.js",
    ]:
        if not item.is_file():
            raise SystemExit(f"发布包不完整，缺少 {item.relative_to(folder)}")
    blocked = {
        ".env",
        "cookies",
        "session",
        "profile",
        "courses.db",
        ".git",
        ".cache",
        ".local",
        "userdata",
        "login data",
        "local state",
        "node_modules",
    }
    for f in folder.rglob("*"):
        if not f.resolve().is_relative_to(folder.resolve()) or f.is_symlink():
            raise SystemExit("发布包内含目录以外的资源")
        if f.name.lower() in blocked or f.suffix.lower() in (
            ".csv",
            ".xlsx",
            ".db",
            ".pdf",
            ".xls",
            ".sqlite",
            ".har",
            ".key",
            ".log",
        ):
            raise SystemExit(f"发现非发布资源 {f.name}")
        if f.is_file() and f.suffix.lower() in (".html", ".js", ".css", ".txt", ".json", ".svg"):
            data = f.read_bytes()
            if re.search(rb"(?<![a-zA-Z0-9])sk-[a-zA-Z0-9_-]{24,}", data) or any(
                x in data for x in (str(Path.home()).encode(), str(ROOT).encode())
            ):
                raise SystemExit(f"发现本地路径或疑似密钥 {f.name}")


def make_zip(folder: Path, archive: Path):
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder.parent))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise SystemExit("压缩包校验失败。")
    with archive.open("rb") as f:
        checksum = hashlib.file_digest(f, "sha256").hexdigest()
    archive.with_suffix(".sha256").write_text(f"{checksum}  {archive.name}\n", encoding="ascii")
    print(archive.name, archive.stat().st_size, "bytes")


def main():
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Windows 发布包需在 64 位 Windows 构建。")
    cli = argparse.ArgumentParser()
    cli.add_argument("--built-ui", action="store_true", help="使用刚刚构建的网页")
    cli.add_argument("--target", default="windows", help="release 内的独立输出目录（不能已存在）")
    options = cli.parse_args()
    if (
        not options.target.isascii()
        or not options.target.replace("-", "").replace("_", "").isalnum()
    ):
        cli.error("构建目录名称只能含字母、数字、连字符与下划线。")
    name = options.target
    release = RELEASE / name
    build = ROOT / "build" / name
    if release.exists() or build.exists():
        cli.error("此输出目录已存在，请给 --target 指定新的名字。")
    release.mkdir(parents=True)
    build.mkdir(parents=True)
    if not options.built_ui:
        npm = shutil.which("npm.cmd")
        if not npm:
            raise SystemExit("需要 Node.js 和 npm。")
        run([npm, "ci"], folder=WEB)
        run([npm, "run", "build"], folder=WEB)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"][
        "version"
    ]
    for manifest in ("package.json", "package-lock.json"):
        frontend = json.loads((WEB / manifest).read_text(encoding="utf8"))
        if frontend["version"] != version:
            raise SystemExit(f"前端 {manifest} 与 Python 版本不一致")
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--noupx",
        "--log-level",
        "WARN",
        "--name",
        APP,
        "--distpath",
        str(release),
        "--workpath",
        str(build / "work"),
        "--specpath",
        str(build),
        "--paths",
        str(ROOT),
        "--icon",
        str(ROOT / "tools" / "tide.ico"),
    ]
    for p in static_files():
        rel = p.parent.relative_to(WEB / "dist")
        command += ["--add-data", str(p) + os.pathsep + (Path("ui") / rel).as_posix()]
    for module in (
        "uvicorn.logging",
        "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.lifespan.on",
    ):
        command += ["--hidden-import", module]
    command += [
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "tkinter",
        str(ROOT / "explorer" / "__main__.py"),
    ]
    run(command)
    folder = release / APP
    notices(folder)
    shutil.copyfile(ROOT / "LICENSE", folder / "LICENSE.txt")
    (folder / "使用说明.txt").write_text(
        (ROOT / "docs" / "windows.txt").read_text(encoding="utf8"), encoding="utf-8-sig"
    )
    verify(folder)
    make_zip(folder, release / f"{APP}-{version}-windows-x64.zip")


if __name__ == "__main__":
    main()
