"""Read the school's normal selection and timetable pages under the student's session."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable

from playwright.async_api import Error, Page

from ..domain.model import check_term
from .catalog import KEYS, clean_header
from .session import SCHOOL, TIMETABLE, navigate, origin

SELECTION = SCHOOL + "/xsxk/zzxkyzb_cxZzxkYzbIndex.html?gnmkdm=N253512&layout=default"
Progress = Callable[[str], Awaitable[None]]


class SourceError(RuntimeError):
    """Safe to display. Never propagate navigation or account details into the UI."""


def verify_page(page: Page):
    if page.is_closed() or origin(page) != SCHOOL:
        raise SourceError("教务登录已过期，请在连接窗口重新登录。")


async def select_term(page: Page, term: str):
    year, semester = check_term(term).rsplit("-", 1)
    for selector, label in (("xnm", year), ("xqm", semester)):
        # SJTU uses Chosen over native selects. Select by the displayed label,
        # not the semester's internal option value, which can differ from '2'.
        ok = await page.evaluate(
            """([id, label]) => {
                const el=document.getElementById(id);
                if (!el || !el.options) return false;
                for (let i=0; i<el.options.length; i++) {
                    const option=el.options[i];
                    if (option.textContent.trim()===label && !option.disabled) {
                        el.selectedIndex=i;
                        el.dispatchEvent(new Event('change',{bubbles:true}));
                        if(window.jQuery) window.jQuery(el).trigger('chosen:updated');
                        return el.options[el.selectedIndex]?.textContent.trim()===label;
                    }
                }
                return false;
            }""",
            [selector, label],
        )
        if not ok:
            raise SourceError(f"教务查询页没有可选的「{label}」，请核对学年学期。")


async def set_filter(page: Page, general_only: bool):
    ok = await page.evaluate(
        """only => {
        const input=document.querySelector('input[id="sftsk"], input[placeholder*="填写是或者否"]');
        if(!input) return !only;
        input.value=only?'是':'';
        input.dispatchEvent(new Event('input',{bubbles:true}));
        input.dispatchEvent(new Event('change',{bubbles:true}));
        return true;
    }""",
        general_only,
    )
    if not ok:
        raise SourceError("教务页的通识课筛选项已变化，请刷新后重试。")


# Only table cells bound to course fields are copied. No user profile,
# student roster, browser state, arbitrary page HTML or response dumps.
GRID = """() => {
    const grid=document.querySelector('.ui-jqgrid');
    if (!grid) return null;
    const heads=[];
    for (const n of grid.querySelectorAll('tr.ui-jqgrid-labels th')) heads.push(n.textContent.trim());
    const pager=grid.querySelector('.ui-paging-info');
    const chosen=grid.querySelector('select.ui-pg-selbox');
    const current=grid.querySelector('input.ui-pg-input');
    const rows=grid.querySelectorAll('tr.jqgrow');
    let busy=false;
    for (const n of grid.querySelectorAll('.loading,.ui-jqgrid-loading')) {
        if(n.getBoundingClientRect().width>0) busy=true;
    }
    const sizes=[];
    if(chosen) for(const o of chosen.options) sizes.push(Number(o.value));
    return {heads, size:chosen?chosen.value:'', page:current?Number(current.value):1,
        total:pager?pager.textContent.trim():'', n:rows.length,
        busy, sizes};
}"""


def record_count(text: str) -> int | None:
    hit = re.search(r"共\s*([\d,，]+)\s*条", text)
    if hit:
        return int(re.sub("[,，]", "", hit[1]))
    if any(x in text for x in ("无数据显示", "没有符合", "没有记录", "暂无数据")):
        return 0
    return None


async def wait_grid(page: Page, *, page_no=1, size=None, allow_empty=True) -> dict:
    """Wait for both the pager and its rows. A failed query must not mean 'zero seats'."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 45
    while loop.time() < deadline:
        verify_page(page)
        state = await page.evaluate(GRID)
        if state and not state["busy"] and state["page"] in (0, page_no):
            count = record_count(state["total"])
            current = int(state["size"] or "0")
            if count == 0 and not state["n"] and allow_empty:
                return state
            if count and current and (size is None or current == size):
                expected = min(current, count - (page_no - 1) * current)
                if expected > 0 and state["n"] == expected:
                    return state
        await asyncio.sleep(0.25)
    raise SourceError("未收到完整的教务查询结果，请检查登录、选课时段或表格格式。")


async def grid_rows(page: Page, heads: list[str]) -> list[dict]:
    cols = {
        i: clean_header(h)
        for i, h in enumerate(heads)
        if clean_header(h) in KEYS or clean_header(h) == "年级"
    }
    if not {"code", "section", "name"} <= {KEYS.get(k) for k in cols.values()}:
        raise SourceError("开课表表头已变化，需核对课程号、名称、教学班。")
    return await page.evaluate(
        """cols=>{
        const data=[];
        for (const row of document.querySelectorAll('.ui-jqgrid tr.jqgrow')) {
            const item={};
            for(const [index,name] of Object.entries(cols)){
                const cell=row.cells[Number(index)];
                if(cell) item[name]=cell.textContent.trim();
            }
            data.push(item);
        }
        return data;
    }""",
        cols,
    )


async def query_timetable(
    page: Page, term: str, *, general_only: bool, progress: Progress | None = None
):
    await navigate(page, TIMETABLE)
    verify_page(page)
    try:
        await page.wait_for_function(
            """()=>document.querySelector('select#xnm')?.options.length>1 &&
            document.querySelector('.ui-jqgrid') && document.querySelector('button[id^=btn_search]')""",
            timeout=16000,
        )
        await select_term(page, term)
        await set_filter(page, general_only)
        if progress:
            await progress(f"查询 {term} 开课表")
        clicked = await page.evaluate("""() => {
            const el=document.querySelector('button[id^=btn_search]');
            if(!el||el.textContent.replace(/\\s+/g,'')!=='查询')return false;
            el.click();
            return true;
        }""")
        if not clicked:
            raise SourceError("教务查询按钮已变化。")
        # Do not accept the grid's initial '无数据显示' placeholder until
        # the first request has finished and no request is still pending.
        await page.wait_for_function(
            """()=>!window.jQuery?.active &&
           !document.body.innerText.includes('请选择筛选条件')""",
            timeout=35000,
        )
        state = await wait_grid(page)
        count = record_count(state["total"])
        if not count:
            return []
        options = [n for n in state["sizes"] if 0 < n <= 800]
        size = max(options, default=int(state["size"]))
        if count > int(state["size"]) and size > int(state["size"]):
            await page.evaluate(
                """n=>{
                const selector=document.querySelector('.ui-jqgrid select.ui-pg-selbox');
                selector.value=String(n);
                selector.dispatchEvent(new Event('change',{bubbles:true}));
            }""",
                size,
            )
            state = await wait_grid(page, size=size)
        size = int(state["size"])
        if count > 30_000:
            raise SourceError("开课表大于单学期预期，请检查学年学期。")
        rows = []
        for page_no in range(1, 1 + (count + size - 1) // size):
            if page_no > 1:
                if not await page.evaluate("""()=>{
                    const n=document.querySelector('.ui-jqgrid-pager [id^=next_]');
                    if(!n||n.classList.contains('ui-state-disabled'))return false;
                    n.click();
                    return true;
                }"""):
                    raise SourceError("教务下一页不可用，未覆盖上次完整查询。")
                state = await wait_grid(page, page_no=page_no, size=size)
            if record_count(state["total"]) != count:
                raise SourceError("开课班次数在查询期间发生变化，请重试。")
            chunk = await grid_rows(page, state["heads"])
            if len(chunk) != state["n"]:
                raise SourceError("分页内容发生变化，请重新同步。")
            rows.extend(chunk)
            if progress:
                await progress(f"{term} 已核对 {len(rows):,} / {count:,} 行")
            if len(rows) < count:
                await asyncio.sleep(0.65)
        if len(rows) != count or len({r.get("教学班名称") for r in rows}) < len(rows):
            raise SourceError("开课表分页有重复或缺失，未将本批次标为完整。")
        return rows
    except Error:
        verify_page(page)
        raise SourceError("教务开课表读取超时或页面有变化，请重试。") from None
