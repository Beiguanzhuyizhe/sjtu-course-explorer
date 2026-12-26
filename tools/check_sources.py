"""Interactive login smoke test. Inspect only the labels of study-related menus."""

import asyncio
from pathlib import Path

from playwright.async_api import Error

from explorer.connectors.session import COMMUNITY, SCHOOL, open_login, open_session, origin


async def check():
    async with open_session(Path(".local/session")) as context:
        school, community = await open_login(context)
        print("已打开教务系统和选课社区。请在浏览器内完成登录。", flush=True)
        previous = None
        for _ in range(3600):
            if not context.pages:
                return
            try:
                for tab in context.pages:
                    if origin(tab) == SCHOOL and "index_initMenu" in tab.url:
                        school = tab
                    elif origin(tab) == COMMUNITY:
                        community = tab
                ready = False
                if not school.is_closed() and origin(school) == SCHOOL:
                    ready = bool(await school.get_by_text("信息查询", exact=True).count())
                community_ready = (
                    not community.is_closed()
                    and origin(community) == COMMUNITY
                    and bool(await community.get_by_role("button", name="打开用户菜单").count())
                )
                status = f"教务菜单 {ready} | 社区用户菜单 {community_ready}"
                if previous != status:
                    print(status, flush=True)
                    previous = status
                if ready:
                    menus = await school.evaluate("""() => Array.from(document.querySelectorAll('a'))
                        .filter(a=>['选课','信息查询'].includes(a.textContent.trim()))
                        .map(a=>({menu:a.textContent.trim(),id:a.id,
                          entries:Array.from(a.parentElement.querySelectorAll('a'),e=>[e.textContent.trim().slice(0,42),e.id])}))""")
                    if menus:
                        print("教务菜单结构", menus, flush=True)
                        break
            except Error:
                pass
            await asyncio.sleep(2)
        while context.pages:
            if Path(".local/end-check").exists():
                Path(".local/end-check").unlink()
                break
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(check())
