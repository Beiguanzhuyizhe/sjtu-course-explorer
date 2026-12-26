"""Use a synthetic school page and block every real network request."""

import asyncio
import os

import pytest
from playwright.async_api import Error, async_playwright

from explorer.connectors.catalog import merge_updates, read_catalog
from explorer.connectors.selection import opened_tables, selection_rows, visible_seats
from explorer.connectors.session import channels
from explorer.domain.seats import estimate


@pytest.mark.skipif(
    os.getenv("COURSE_TIDE_BROWSER_TESTS") != "1", reason="requires an installed browser"
)
def test_autonomous_selection_table_is_read_only():
    term = "2026-2027-2"
    section = f"({term})-DEMO-01"
    sample = f"""
    <meta charset="utf-8">
    <script>let events=[]</script>
    <button onclick="events.push('select')">选课</button>
    <button role="tab" onclick="events.push('tab')">通识教育核心课程</button>
    <button onclick="events.push('query')">查询</button>
    <table><thead><tr><th>课程</th></tr></thead>
    <tbody><tr><td>
       <table>
       <thead><tr><th>教学班名称</th><th>任课教师</th><th>班容量</th><th>余量</th><th>其他</th></tr></thead>
       <tbody>
       <tr><td>{section}</td><td>甲老师</td><td>60</td><td>4</td><td>非课程信息</td></tr>
       <tr hidden><td>{section}</td><td>甲老师</td><td>60</td><td>6</td><td>隐藏行</td></tr>
       </tbody></table>
    </td></tr></tbody>
    </table>
    """

    async def run():
        async with async_playwright() as pw:
            for ch in channels():
                try:
                    browser = await pw.chromium.launch(channel=ch, headless=True)
                    break
                except Error:
                    pass
            else:
                pytest.fail("请安装 Edge 或 Chrome")
            try:
                ctx = await browser.new_context()
                await ctx.route(
                    "**/*",
                    lambda route: route.fulfill(
                        body=sample, content_type="text/html; charset=utf-8"
                    ),
                )
                page = await ctx.new_page()
                unrelated = await ctx.new_page()
                await unrelated.goto("https://example.org/")
                raw, note = await visible_seats(page, ["general"])
                assert not note and len(raw["general"]) == 1
                assert await page.evaluate("events") == ["tab", "query"]
                tables = await opened_tables(ctx)
                assert tables == raw["general"]
                assert tables[0]["rows"] == [[section, "甲老师", "60", "4"]]
                assert await page.evaluate("events") == ["tab", "query"]
                assert await unrelated.evaluate("events") == []
                base = read_catalog(
                    [
                        {
                            "课程号": "DEMO",
                            "课程名称": "样课",
                            "教学班": section,
                            "任课教师": "甲老师",
                            "是否通识课": "是",
                        }
                    ],
                    term,
                    "general",
                    "样本",
                )
                live = selection_rows(tables, term, "general", base=base)
                assert live.rows[0].remaining == 4 and live.rows[0].capacity == 60
                assert selection_rows(tables, term, "general") is None
                tables[0]["rows"][0][1] = "乙老师"
                assert selection_rows(tables, term, "general", base=base) is None
                await check_compact_counts(ctx, page, base)
            finally:
                await browser.close()

    asyncio.run(run())


async def check_compact_counts(ctx, page, base):
    """A filled flag may coexist with a hidden and stale head count."""
    section = base.rows[0].section
    base.rows[0].enrolled = 36
    await page.set_content(f"""
        <table><thead><tr><th>教学班名称</th><th>状态</th><th>人数</th>
          <th>是否可选</th><th>余量</th></tr></thead><tbody>
        <tr><td><a class="showJc">{section}</a></td>
          <td class="full">已满</td>
          <td class="rsxx" style="display:none"><span class="jxbrs">40</span>/
            <span class="jxbrl">40</span></td><td>否</td><td></td></tr>
        <tr hidden><td><a class="showJc">{section}</a></td><td class="full">已满</td>
            <td class="rsxx"><span class="jxbrl">100</span></td></tr>
        <tr><td>无班号</td>
          <td class="rsxx"><span class="jxbrs">2</span>/<span class="jxbrl">4</span></td></tr>
        </tbody></table>
    """)
    before = await page.content()
    tables = await opened_tables(ctx)
    assert await page.content() == before
    assert tables[0]["rows"] == [[section, "", "40", "0", "否"]]
    update = selection_rows(tables, base.term, base.kind, base=base)
    result = merge_updates(base, update).rows[0]
    assert (result.enrolled, result.capacity, result.eligibility) == (36, 40, "no")
    assert estimate(result, []).free == 0
    await page.evaluate("""() => {
        document.querySelector('td.full').style.display='none';
        const counter=document.querySelector('td.rsxx');
        counter.style.display='';
        counter.querySelector('.jxbrs').textContent='36';
        counter.nextElementSibling.textContent='是';
    }""")
    tables = await opened_tables(ctx)
    assert tables[0]["rows"] == [[section, "36", "40", "", "是"]]
    live = selection_rows(tables, base.term, base.kind, base=base).rows[0]
    assert estimate(live, []).free == 4
    await page.evaluate(
        "()=>document.querySelector('td.rsxx').parentElement.cells[4].textContent='1'"
    )
    live = selection_rows(await opened_tables(ctx), base.term, base.kind, base=base).rows[0]
    assert estimate(live, []).free == 1 and live.eligibility == "yes"
