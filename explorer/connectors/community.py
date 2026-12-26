"""Read-only paginated search and reviews from the student course community."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from urllib.parse import urlencode

from playwright.async_api import Error, Page

from ..domain.model import Listing, Review, Section, normalized
from ..domain.reviews import relevant
from .school import SourceError
from .session import COMMUNITY, navigate, origin

Progress = Callable[[str], Awaitable[None]]
RESULTS = re.compile(r"共\s*([\d,]+)\s*门课程")
CARD = 'main a[href^="/course/"]'
NEXT = 'nav [aria-label="Go to next page"]'


def parse_card(href: str, content: str) -> Listing:
    match = re.fullmatch(r"/course/(\d+)/?", href)
    fields = [k.strip() for k in content.splitlines() if k.strip()]
    if not match or len(fields) < 4:
        raise ValueError("社区课程卡片的格式已更新")
    count = re.search(r"(\d+)\s*条点评", content)
    score = re.search(r"(?:^|\n)\s*([0-5](?:\.\d+)?)\s*(?:/\s*5)?\s*\n\s*\d+\s*条点评", content)
    return Listing(
        id=int(match[1]),
        code=fields[0],
        teacher=fields[1],
        title=fields[2],
        department=fields[3],
        rating=float(score[1]) if score else None,
        count=int(count[1]) if count else 0,
    )


def parse_review(href: str, description: str, body: str, likes: str) -> Review | None:
    number = re.fullmatch(r"/review/(\d+)/?", href)
    if not body.strip() or not number:
        return None
    term = re.search(r"20\d\d-20\d\d-[123]", description)
    return Review(
        id=int(number[1]),
        term=term[0] if term else "",
        text=body,
        likes=int(likes) if likes.isdecimal() else 0,
    )


def search_link(q: str) -> str:
    return COMMUNITY + "/course?" + urlencode({"q": q, "page": 1})


async def check_community(page: Page):
    if origin(page) != COMMUNITY:
        raise SourceError("请先登录选课社区。")
    try:
        await page.get_by_role("button", name="打开用户菜单").wait_for(timeout=10000)
    except Error:
        raise SourceError("选课社区登录已过期或页面未加载，请在连接窗口登录。") from None


async def _next(page: Page, selector: str, old_first: str) -> bool:
    button = page.locator(NEXT).first
    if not await button.count() or await button.get_attribute("aria-disabled") == "true":
        return False
    if not await button.is_enabled() or not await button.is_visible():
        return False
    await asyncio.sleep(0.75)
    await button.click(timeout=5000)
    await page.wait_for_function(
        """([selector, prev])=>{
        const el=document.querySelector(selector);
        return el&&el.getAttribute('href')!==prev;
    }""",
        arg=[selector, old_first],
        timeout=14000,
    )
    return True


async def cards(page: Page, progress: Progress | None = None) -> list[Listing]:
    result = {}
    total = None
    while True:
        await page.wait_for_function(
            """()=>/共\\s*[\\d,]+\\s*门课程/.test(document.querySelector('main')?.innerText||'') &&
          (document.querySelector('main a[href^="/course/"]') || /共\\s*0\\s*门课程/.test(document.body.innerText))""",
            timeout=15000,
        )
        line = await page.locator("main").inner_text()
        value = int(RESULTS.search(line)[1].replace(",", ""))
        if total is None:
            total = value
        if total > 3000 or total != value:
            raise SourceError("社区返回了未筛选或变动中的课程目录，稍后再试。")
        part = await page.locator(CARD).evaluate_all(
            "els=>els.map(el=>[el.getAttribute('href'),el.innerText])"
        )
        old = len(result)
        for href, body in part:
            item = parse_card(href, body)
            result[item.id] = item
        if progress:
            await progress(f"社区课程 {len(result)} / {total}")
        if len(result) == total:
            return list(result.values())
        if len(result) <= old or not await _next(page, CARD, part[0][0]):
            raise SourceError(f"社区分页不完整，读取 {len(result)} / {total} 条。")


async def elective_index(page: Page, progress: Progress | None = None):
    await navigate(page, COMMUNITY + "/course")
    await check_community(page)
    await page.get_by_text("全部课程类别", exact=True).first.click()
    option = page.get_by_role("option", name=re.compile(r"^通选\s*[\d,]*$"))
    label = await option.inner_text()
    count = re.search(r"[\d,]+", label)
    await option.click()
    if count:
        await page.get_by_text(re.compile(rf"共\s*{count[0]}\s*门课程")).first.wait_for(
            timeout=18000
        )
    else:
        await page.wait_for_function(
            """()=>/通选/.test(document.querySelector('main a[href^="/course/"]')?.innerText || '')"""
        )
    return await cards(page, progress)


class Community:
    def __init__(self, page: Page, seed: list[Listing] | None = None):
        self.page = page
        self.index = {i.id: i for i in (seed or [])}
        self.searched = set()

    async def search(self, query: str):
        if not query or query in self.searched:
            return
        await asyncio.sleep(0.8)
        await navigate(self.page, search_link(query))
        await check_community(self.page)
        field = self.page.get_by_placeholder(re.compile("搜索课程名"))
        await field.first.wait_for(timeout=15000)
        if (await field.first.input_value()).strip() != query.strip():
            raise SourceError("选课社区未应用搜索条件。")
        try:
            for item in await cards(self.page):
                if item.id not in self.index or not self.index[item.id].reviews:
                    self.index[item.id] = item
            self.searched.add(query)
        except Error:
            raise SourceError("社区搜索页面未响应，请稍后重试。") from None

    async def match(self, row: Section) -> list[Listing]:
        if not row.teacher:
            return []
        for q in [row.name, row.code, row.teacher]:
            prior = relevant(row, self.index.values())
            # A legacy card alone does not rule out a newer card with the current code.
            if any(i.relation == "exact" and i.count for i in prior) or (
                row.name in self.searched
                and any(
                    i.relation in ("exact", "legacy") and (i.rating is not None or i.count)
                    for i in prior
                )
            ):
                break
            await self.search(q)
        return relevant(row, self.index.values())

    async def details(self, item: Listing) -> Listing:
        if not item.count:
            return item
        page = self.page
        await asyncio.sleep(0.8)
        await navigate(page, COMMUNITY + f"/course/{item.id}")
        await check_community(page)
        found = {}
        selector = 'article a[href^="/review/"]'
        for _ in range(1 + item.count):
            await page.locator(selector).first.wait_for(timeout=14000)
            if normalized(item.title) not in normalized(await page.locator("main").inner_text()):
                raise SourceError("社区课程标题已变化，请重新同步评分。")
            parts = await page.locator("article").evaluate_all("""els=>els.map(a=>{
                const link=a.querySelector('a[href^="/review/"]');
                const block=a.querySelector('.review-markdown');
                const like=Array.from(a.querySelectorAll('button')).find(b=>/^\\d+$/.test(b.innerText.trim()));
                return [link?.getAttribute("href")||"",a.innerText.slice(0,400),block?.innerText||"",like?.innerText?.trim()||""];
            }).filter(p=>p[0])""")
            old = len(found)
            for args in parts:
                review = parse_review(*args)
                if review:
                    found[review.id] = review
            if (
                len(found) == old
                or len(found) >= item.count
                or not await _next(page, selector, parts[0][0])
            ):
                break
        if not found:
            raise SourceError("社区点评格式已变化，可直接打开社区原页。")
        result = item.model_copy(update={"reviews": list(found.values())})
        self.index[item.id] = result
        return result
