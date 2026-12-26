"""An isolated browser managed by the application, never the user's daily profile."""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import BrowserContext, Error, Page, async_playwright

SCHOOL = "https://i.sjtu.edu.cn"
PORTAL = SCHOOL + "/xtgl/index_initMenu.html?jsdm=xs&echarts=1"
TIMETABLE = SCHOOL + "/design/viewFunc_cxDesignFuncPageIndex.html?gnmkdm=N2199113&layout=default"
COMMUNITY = "https://course.sjtu.plus"


def origin(page: Page) -> str:
    url = urlsplit(page.url)
    return f"{url.scheme}://{url.netloc}"


def channels() -> list[str | None]:
    requested = os.getenv("COURSE_BROWSER")
    if requested in ("chrome", "msedge", "chromium"):
        return [requested if requested != "chromium" else None]
    if sys.platform == "win32":
        return ["msedge", "chrome", None]
    return ["chrome", None, "msedge"]


@asynccontextmanager
async def open_session(profile: Path, *, visible: bool = True):
    """Profile is private to the current local user. No storage_state or cookie export."""
    profile = profile.resolve()
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    async with async_playwright() as pw:
        for channel in channels():
            try:
                context = await pw.chromium.launch_persistent_context(
                    profile,
                    channel=channel,
                    headless=not visible,
                    accept_downloads=False,
                    viewport={"width": 1360, "height": 840},
                    args=["--disable-sync", "--no-first-run", "--disable-features=msEdgeSidebarV2"],
                    timeout=18000,
                )
                break
            except Error as e:
                if profile.as_posix().lower() in str(e).lower() and "ProcessSingleton" in str(e):
                    raise RuntimeError("此连接窗口正在使用中，请先关闭该窗口。") from None
        else:
            raise RuntimeError(
                "无法启动独立浏览器。请确认 Edge 或 Chrome 已安装，且同步窗口没有被占用。"
            )
        try:
            context.set_default_timeout(9000)
            yield context
        finally:
            await context.close()


async def navigate(page: Page, url: str):
    if (
        urlsplit(url).netloc not in ("i.sjtu.edu.cn", "course.sjtu.plus")
        or urlsplit(url).scheme != "https"
    ):
        raise ValueError("仅支持学校和选课社区的 HTTPS 页面")
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=35000)
    except Error as exc:
        detail = next((t for t in str(exc).split() if t.startswith("net::")), "超时或跳转未完成")
        raise RuntimeError(f"访问 {urlsplit(url).netloc} 失败，{detail}") from None


async def open_login(context: BrowserContext):
    school = context.pages[0] if context.pages else await context.new_page()
    community = await context.new_page()
    await navigate(community, COMMUNITY + "/course")
    await navigate(school, PORTAL)
    await school.bring_to_front()
    return school, community
