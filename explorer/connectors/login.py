"""Open the two official sign-in flows and only check public UI indicators."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass

from playwright.async_api import BrowserContext, Error, Page

from .session import COMMUNITY, PORTAL, SCHOOL, navigate, origin


@dataclass
class Login:
    school: bool = False
    community: bool = False
    # For change detection inside the current session only. Not persisted or returned.
    marker: str = ""


async def login_state(context: BrowserContext) -> Login:
    state = Login()
    for page in reversed(context.pages):
        if page.is_closed():
            continue
        try:
            if origin(page) == SCHOOL and "index_initMenu" in page.url and not state.school:
                identity = await page.evaluate("""() => {
                    const links=Array.from(document.querySelectorAll('a,button'));
                    const menu=links.find(a=>a.textContent.trim()==='信息查询');
                    if(!menu)return null;
                    const user=document.querySelector('.navbar-right .dropdown-toggle, .navbar-right a, .user-info a, a[href*="grxx"]');
                    return user?.innerText.trim()||'';
                }""")
                state.school = identity is not None
                if identity:
                    state.marker = hashlib.sha256(identity.encode()).hexdigest()
            elif origin(page) == COMMUNITY and not state.community:
                state.community = bool(
                    await page.get_by_role("button", name="打开用户菜单").count()
                )
        except Error:
            continue
    return state


async def _signin(page: Page, school: bool):
    try:
        await navigate(page, PORTAL if school else COMMUNITY + "/course")
        # Enter university SSO only via the link offered by the login page.
        # All secrets, challenges, and any account selection stay in the browser.
        if school and origin(page) == SCHOOL and "login_slogin" in page.url:
            link = page.get_by_role("link", name="通过jAccount登录")
            if await link.count() == 1:
                await link.click(timeout=8000)
    except (RuntimeError, Error):
        # Keep the browser available for interactive retry.
        pass


async def show_login(context: BrowserContext):
    state = await login_state(context)
    pending = []
    for school, ready in ((False, state.community), (True, state.school)):
        if ready:
            continue
        blank = next((p for p in context.pages if p.url == "about:blank"), None)
        page = blank or await context.new_page()
        await _signin(page, school)
        pending.append(page)
    if pending and not pending[-1].is_closed():
        await pending[-1].bring_to_front()
    return await login_state(context)


async def wait_login(context: BrowserContext, seconds: int = 180):
    for _ in range(seconds):
        state = await login_state(context)
        if (state.school and state.community) or not context.pages:
            return state
        await asyncio.sleep(1)
    return await login_state(context)
