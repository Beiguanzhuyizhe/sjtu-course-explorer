"""Loopback-only HTTP boundary for local one-person use."""

from __future__ import annotations

import asyncio
import re
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from playwright.async_api import Error
from pydantic import Field, SecretStr, ValidationError

from .connectors.deepseek import AIError, DeepSeek, configured_key
from .connectors.files import MAX_BYTES, read_export
from .connectors.pdf_schedule import parse_pdf
from .connectors.school import SourceError
from .domain.advice import Pick
from .domain.model import Kind, Record, Schedule, Term, now, prior
from .services.ai import InterestInput, save_interests, summarize
from .services.catalog import import_snapshot, preview_import
from .services.connection import Connection
from .services.export import to_csv
from .services.sync import Request as SyncRequest
from .services.sync import Sync
from .services.workspace import detail, get_section, list_courses, overview, set_pick
from .storage.store import Store


class Key(Record):
    key: SecretStr


class PlanEdit(Pick):
    enabled: bool
    version: int | None = None


class ExportOptions(Record):
    version: int | None = None
    sections: list[str] | None = Field(default=None, max_length=20000)


def ui_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "ui"
    return Path(__file__).resolve().parents[1] / "frontend" / "dist"


def create_app(folder: Path, frontend: Path | None = None) -> FastAPI:
    store = Store(folder)
    connection = Connection(store)
    syncing = Sync(store, connection)
    ai = DeepSeek(configured_key())
    ai_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        await syncing.cancel()
        await connection.close()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.instance = secrets.token_hex(12)
    app.state.store = store
    app.state.connection = connection
    app.state.sync = syncing

    @app.middleware("http")
    async def local_only(req: Request, call_next):
        host = req.headers.get("host", "")
        origin = req.headers.get("origin")
        if not re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", host):
            return Response(status_code=403)
        if origin and origin != f"http://{host}":
            return Response(status_code=403)
        if req.url.path.startswith("/api/"):
            if req.headers.get("x-course-tide") != "local" or req.headers.get(
                "sec-fetch-site", "same-origin"
            ) not in ("same-origin", "none"):
                return Response(status_code=403)
            generation = req.headers.get("x-course-tide-generation")
            if generation and generation != store.generation and req.url.path != "/api/status":
                return JSONResponse(
                    {"detail": "本机工作区已切换，请重新加载页面。"}, status_code=409
                )
            if req.method != "GET":
                length = req.headers.get("content-length", "")
                limit = MAX_BYTES if req.url.path.endswith(("/import", "/pdf")) else 1024 * 1024
                if (
                    not length.isdecimal()
                    or int(length) > limit
                    or "transfer-encoding" in req.headers
                ):
                    return JSONResponse({"detail": "上传文件或请求过大。"}, status_code=413)
            if connection.status.mismatch and req.url.path not in (
                "/api/status",
                "/api/reset",
                "/api/disconnect",
            ):
                return JSONResponse(
                    {"detail": "检测到教务账号变化，请在数据连接页切换用户。"}, status_code=409
                )
        res = await call_next(req)
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
        )
        res.headers["Cache-Control"] = "no-store"
        return res

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def invalid(req, exc):
        return JSONResponse(
            {"detail": "输入内容有误，请检查学期、时间或字段格式。"}, status_code=422
        )

    @app.exception_handler(ValueError)
    @app.exception_handler(AIError)
    @app.exception_handler(SourceError)
    async def safe_error(req, exc):
        return JSONResponse({"detail": str(exc)[:250]}, status_code=400)

    @app.exception_handler(Error)
    async def browser_error(req, exc):
        return JSONResponse({"detail": "页面加载失败，请检查连接并重试。"}, status_code=502)

    def idle():
        if syncing.job.running or syncing.review_lock.locked() or ai_lock.locked():
            raise HTTPException(409, "还有查询正在进行，请等它完成或先停止查询。")

    @app.get("/api/status")
    async def status():
        return {
            "instance": app.state.instance,
            "generation": store.generation,
            "version": store.version,
            "connection": connection.status,
            "job": syncing.job,
            "ai": ai.enabled,
            "model": ai.model,
            "now": now(),
        }

    @app.post("/api/connect")
    async def connect():
        await connection.open()
        return connection.status

    @app.post("/api/disconnect")
    async def disconnect(forget: bool = False):
        idle()
        await connection.close(forget=forget)
        return connection.status

    @app.post("/api/sync")
    async def start(command: SyncRequest):
        syncing.start(command)
        return syncing.job

    @app.post("/api/cancel")
    async def cancel():
        await syncing.cancel()
        return syncing.job

    @app.get("/api/state")
    async def state(term: Term):
        return overview(store, term)

    @app.get("/api/courses")
    async def courses(term: Term, kind: Kind, version: int | None = None):
        if version is not None and store.version != version:
            raise HTTPException(409, "课程已更新，正在重新读取。")
        return list_courses(store, term, kind, ai.model)

    @app.post("/api/detail")
    async def read_detail(term: Term, pick: Pick):
        return detail(store, term, pick, ai.model)

    @app.post("/api/reviews")
    async def reviews(term: Term, pick: Pick, force: bool = False):
        await syncing.read_reviews(get_section(store, term, pick), force)
        return detail(store, term, pick, ai.model)

    @app.post("/api/summary")
    async def summary(term: Term, pick: Pick):
        async with ai_lock:
            await summarize(store, term, pick, ai)
            return detail(store, term, pick, ai.model)

    @app.post("/api/key")
    async def set_key(data: Key):
        nonlocal ai
        key = data.key.get_secret_value().strip()
        if key and not re.fullmatch(r"[A-Za-z0-9._-]{12,256}", key):
            raise ValueError("密钥格式不正确。")
        ai = DeepSeek(key)
        return {"enabled": ai.enabled}

    @app.post("/api/interests")
    async def interests(term: Term, preferences: InterestInput):
        async with ai_lock:
            return await save_interests(store, term, ai, preferences)

    @app.post("/api/plan")
    async def plan(term: Term, edit: PlanEdit):
        if edit.version is not None and store.version != edit.version:
            raise HTTPException(409, "课程数据已更新，请刷新后核对试排。")
        set_pick(store, term, Pick(kind=edit.kind, section=edit.section), edit.enabled)
        return overview(store, term)

    @app.post("/api/schedule/pdf")
    async def pdf(request: Request):
        try:
            return await asyncio.to_thread(parse_pdf, await request.body())
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("课表文件无法解析，请重新导出原始 PDF。") from exc

    @app.post("/api/schedule")
    async def schedule(term: Term, schedule: Schedule):
        if term != schedule.term:
            raise ValueError("课表学期与当前学期不符。")
        profile = store.profile(term)
        profile.schedule = schedule
        store.put_profile(profile)
        return overview(store, term)

    @app.post("/api/import")
    async def upload(
        request: Request,
        term: Term,
        kind: Kind,
        ext: str,
        previous: bool = False,
        scoped: bool = False,
        preview: bool = False,
        confirmation: str | None = None,
    ):
        idle()
        generation, version = store.generation, store.version
        if ext not in ("csv", "tsv", "xls", "xlsx"):
            raise ValueError("支持 XLS、XLSX、CSV 和 TSV")
        try:
            content = await request.body()
            snapshot = await asyncio.to_thread(
                read_export,
                content,
                "catalog." + ext,
                prior(term) if previous else term,
                kind,
                scoped=scoped,
            )
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("开课表无法读取，请确认格式及表头。") from exc
        idle()
        if generation != store.generation:
            raise HTTPException(409, "工作区已切换，未导入课程。")
        if version != store.version:
            raise HTTPException(409, "课程数据已更新，请重新预览。")
        change = preview_import(store, term, snapshot, previous, content, scoped, ext)
        if preview:
            return change
        if confirmation is not None and confirmation != change["token"]:
            raise HTTPException(409, "预览已失效，请重新预览当前文件。")
        if change["confirm"] and confirmation is None:
            return JSONResponse(
                {"detail": "导入会影响现有班级或含不完整记录，请先预览并确认。", "preview": change},
                status_code=409,
            )
        import_snapshot(store, term, snapshot, previous)
        return overview(store, term)

    @app.post("/api/export")
    async def export(term: Term, kind: Kind, options: ExportOptions):
        if options.version is not None and options.version != store.version:
            raise HTTPException(409, "课程数据已更新，请刷新筛选结果后再导出。")
        rows = list_courses(store, term, kind, ai.model)
        if options.sections is not None:
            indexed = {item.row.section: item for item in rows}
            rows = [indexed[key] for key in dict.fromkeys(options.sections) if key in indexed]
        return Response(
            to_csv(rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{term}-{kind}.csv"'},
        )

    @app.post("/api/clear")
    async def clear(term: Term):
        idle()
        store.clear_term(term)
        return overview(store, term)

    @app.post("/api/reset")
    async def reset():
        nonlocal ai
        idle()
        await connection.close(forget=True)
        store.clear()
        ai = DeepSeek()
        syncing.job = type(syncing.job)()
        return {"cleared": True}

    web = frontend or ui_dir()
    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True))
    return app
