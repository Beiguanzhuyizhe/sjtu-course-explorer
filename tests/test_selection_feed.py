"""Dedicated selection page only, with all network calls replaced by test data."""

import asyncio
import os

import pytest
from playwright.async_api import Error, async_playwright

from explorer.connectors.school import SELECTION
from explorer.connectors.seat_feed import SeatFeed
from explorer.connectors.session import SCHOOL, channels

LIST = "/xsxk/zzxkyzb_cxZzxkYzbPartDisplay.html"
DETAIL = "/xsxk/zzxkyzbjk_cxJxbWithKchZzxkYzb.html"
HELD = "/xsxk/zzxkyzb_cxZzxkYzbChoosedDisplay.html"


@pytest.mark.skipif(os.getenv("COURSE_TIDE_BROWSER_TESTS") != "1", reason="requires browser")
def test_counts_require_two_read_actions_in_the_same_document():
    async def run():
        async with async_playwright() as pw:
            for channel in channels():
                try:
                    browser = await pw.chromium.launch(channel=channel, headless=True)
                    break
                except Error:
                    pass
            else:
                pytest.fail("需要 Edge 或 Chrome")
            try:
                ctx = await browser.new_context()
                hits = []

                async def respond(route):
                    url = route.request.url.split("?")[0]
                    if route.request.resource_type == "document":
                        await route.fulfill(content_type="text/html", body="<h1>Test</h1>")
                        return
                    hits.append(url)
                    if url.endswith(LIST):
                        await route.fulfill(
                            json={
                                "tmpList": [
                                    {
                                        "jxb_id": "a",
                                        "jxbmc": "(2026-2027-2)-X-02",
                                        "kcmc": "纸艺",
                                        "kch": "X",
                                        "yxzrs": "35",
                                        "jxbrs": "120",
                                        "private": "do not retain",
                                    }
                                ]
                            }
                        )
                    elif url.endswith(DETAIL):
                        await route.fulfill(json=[{"jxb_id": "a", "jxbrl": "50"}])
                    else:
                        await route.fulfill(json=[{"jxb_id": "a", "jxbrs": "300", "jxbrl": "110"}])

                await ctx.route("**/*", respond)
                feed = SeatFeed()
                first = await ctx.new_page()

                async def query(page, path):
                    await page.evaluate(
                        "async p=> {await (await fetch(p,{method:'POST'})).json()}", path
                    )

                async with feed.watch(ctx):
                    await first.goto(SELECTION)
                    second = await ctx.new_page()
                    await second.goto(SELECTION)
                    foreign = await ctx.new_page()
                    await foreign.goto(SCHOOL + "/not-selection")
                    await query(first, LIST)
                    await query(second, DETAIL)
                    await query(first, HELD)
                    await query(foreign, LIST)
                    await query(foreign, DETAIL)
                    assert not await feed.read(ctx.pages)
                    assert len(hits) == 5
                    await query(first, DETAIL)
                    counts = await feed.read([first])
                    assert [(x.enrolled, x.capacity) for x in counts] == [(35, 50)]
                    assert len(hits) == 6
                    await first.reload()
                    assert not await feed.read(ctx.pages)
                    await query(second, LIST)
                    assert len(await feed.read(ctx.pages)) == 1
                    await second.close()
                    assert not await feed.read(ctx.pages)
                assert not feed._frames
                assert not feed._tasks
                await ctx.close()
            finally:
                await browser.close()

    asyncio.run(run())
