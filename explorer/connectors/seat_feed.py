"""Listen to two read-only responses produced by an actual 自主选课 frame.

No requests are constructed or replayed. Responses for personal selections,
authentication and enrollment actions are never parsed.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from urllib.parse import urlsplit

from playwright.async_api import BrowserContext, Error, Frame, Page, Response

from .school import SELECTION
from .seat_counts import Counts, ResponseKind, SelectionCounts
from .session import SCHOOL

_ROUTES: dict[str, ResponseKind] = {
    "/xsxk/zzxkyzb_cxZzxkYzbPartDisplay.html": "list",
    "/xsxk/zzxkyzbjk_cxJxbWithKchZzxkYzb.html": "detail",
}


def _school_path(url: str) -> str:
    parts = urlsplit(url)
    return parts.path if f"{parts.scheme}://{parts.netloc}" == SCHOOL else ""


def on_selection(url: str) -> bool:
    return _school_path(url) == urlsplit(SELECTION).path


class SeatFeed:
    def __init__(self):
        self._frames: dict[Frame, SelectionCounts] = {}
        self._tasks: set[asyncio.Task] = set()

    def _clear(self, frame: Frame):
        self._frames.pop(frame, None)

    def _close_page(self, page: Page):
        for frame in list(self._frames):
            if frame.page is page:
                self._clear(frame)

    def _observe_page(self, page: Page):
        page.on("framenavigated", self._clear)
        page.on("framedetached", self._clear)
        page.on("close", self._close_page)

    def _response(self, response: Response):
        kind = _ROUTES.get(_school_path(response.url))
        if not kind or response.request.resource_type not in ("xhr", "fetch"):
            return
        try:
            frame = response.frame
        except Error:
            return
        if not on_selection(frame.url) or frame.is_detached():
            return
        current = self._frames.setdefault(frame, SelectionCounts())
        task = asyncio.create_task(self._collect(response, kind, current, monotonic()))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _collect(
        self, response: Response, kind: ResponseKind, current: SelectionCounts, received: float
    ):
        data = None
        try:
            if response.status == 200:
                data = await asyncio.wait_for(response.json(), timeout=5)
        except (Error, ValueError, TimeoutError):
            pass
        current.add(kind, data, received=received)

    @asynccontextmanager
    async def watch(self, context: BrowserContext):
        """All observation and frame state end with the dedicated connection."""
        for page in context.pages:
            self._observe_page(page)
        context.on("page", self._observe_page)
        context.on("response", self._response)
        try:
            yield
        finally:
            context.remove_listener("response", self._response)
            context.remove_listener("page", self._observe_page)
            for page in context.pages:
                page.remove_listener("framenavigated", self._clear)
                page.remove_listener("framedetached", self._clear)
                page.remove_listener("close", self._close_page)
            pending = tuple(self._tasks)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            self._frames.clear()

    async def read(self, pages: list[Page]) -> list[Counts]:
        if self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)
        return [
            count
            for frame, data in self._frames.items()
            if frame.page in pages
            and not frame.page.is_closed()
            and not frame.is_detached()
            and on_selection(frame.url)
            for count in data.read(monotonic())
        ]
