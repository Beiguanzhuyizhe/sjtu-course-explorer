"""Manage a dedicated browser profile through a single asyncio task for its entire lifetime."""

from __future__ import annotations

import asyncio
import shutil
from contextlib import suppress

from playwright.async_api import BrowserContext, Error
from pydantic import BaseModel

from ..connectors.login import login_state, show_login
from ..connectors.school import SourceError
from ..connectors.seat_feed import SeatFeed
from ..connectors.session import COMMUNITY, SCHOOL, open_session, origin
from ..storage.store import Store


class ConnectionStatus(BaseModel):
    opened: bool = False
    school: bool = False
    community: bool = False
    mismatch: bool = False
    opening: bool = False
    note: str = ""


class Connection:
    def __init__(self, store: Store):
        self.store = store
        self.profile = store.folder / "session"
        self.ctx: BrowserContext | None = None
        self.seats = SeatFeed()
        self.status = ConnectionStatus()
        self._task: asyncio.Task | None = None
        self._quit = asyncio.Event()

    def require(self, *, school: bool = False, community: bool = False) -> BrowserContext:
        if self.status.mismatch:
            raise SourceError("教务账号已变化，请在数据连接页切换用户后再连接。")
        if not self.ctx or not self.status.opened:
            raise SourceError("请先在数据连接页打开独立登录窗口。")
        if school and not self.status.school:
            raise SourceError("请在独立窗口登录教学信息网。")
        if community and not self.status.community:
            raise SourceError("请在独立窗口登录选课社区。")
        return self.ctx

    async def refresh(self):
        if self.ctx and self.ctx.pages:
            checked = await login_state(self.ctx)
            owner = self.store.owner()
            if checked.school and not checked.marker:
                self.status = ConnectionStatus(
                    opened=True,
                    community=checked.community and not self.status.mismatch,
                    mismatch=self.status.mismatch,
                    note="请保留有本人账号信息的教务首页，再发起同步。",
                )
                return
            if checked.school and checked.marker and not owner:
                self.store.bind(checked.marker)
            mismatch = bool(owner and checked.school and owner != checked.marker)
            self.status = ConnectionStatus(
                opened=True,
                school=checked.school and not mismatch,
                community=checked.community and not mismatch,
                mismatch=mismatch or self.status.mismatch,
                note=("检测到教务账号变更，请先切换用户。" if mismatch else ""),
            )

    async def open(self):
        if self.status.mismatch:
            raise SourceError("请先切换用户。")
        if self._task and not self._task.done():
            if self.ctx and not self.status.opening:
                for site, ready in (
                    (SCHOOL, self.status.school),
                    (COMMUNITY, self.status.community),
                ):
                    if not ready:
                        tab = next((p for p in self.ctx.pages if origin(p) == site), None)
                        if tab:
                            await tab.bring_to_front()
                        else:
                            await show_login(self.ctx)
                        return
                if self.ctx.pages:
                    await self.ctx.pages[0].bring_to_front()
            return
        self._quit = asyncio.Event()
        self.status = ConnectionStatus(opening=True, note="正在打开独立登录窗口")
        self._task = asyncio.create_task(self._run())

    async def _run(self):
        note = ""
        try:
            async with open_session(self.profile) as ctx, self.seats.watch(ctx):
                self.ctx = ctx
                await show_login(ctx)
                while not self._quit.is_set() and ctx.pages:
                    await self.refresh()
                    try:
                        await asyncio.wait_for(self._quit.wait(), timeout=2.0)
                    except TimeoutError:
                        pass
        except Error:
            note = "登录窗口已关闭，可重新连接。"
        except RuntimeError:
            note = (
                "无法打开连接窗口，请确认 Edge 或 Chrome 可用，并关闭占用此工作区的其他课海窗口。"
            )
        except (OSError, ValueError):
            note = "连接中断，请重新打开登录窗口。"
        finally:
            self.ctx = None
            self.status = ConnectionStatus(note=note, mismatch=self.status.mismatch)

    async def close(self, *, forget: bool = False):
        self._quit.set()
        if self._task and not self._task.done():
            try:
                await asyncio.wait_for(asyncio.shield(self._task), timeout=10)
            except TimeoutError:
                self._task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._task
        if forget:
            if self.profile.exists():
                if (
                    self.profile.is_symlink()
                    or self.profile.is_junction()
                    or self.profile.resolve() != self.store.folder / "session"
                ):
                    raise ValueError("浏览器目录不在课海工作区，无法安全清除。")
                try:
                    shutil.rmtree(self.profile)
                except OSError:
                    raise ValueError("登录文件被占用，请先关闭独立浏览器后再清除。") from None
            self.status = ConnectionStatus()
