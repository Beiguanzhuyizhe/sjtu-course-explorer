"""Best-effort read of section-level seat columns exposed in 自主选课.

This connector has no enrollment, withdrawal, payment, override or form-submit
operation. Only explicitly labelled category tabs and the '查询' button may
be activated. An unknown table is ignored rather than guessing its meaning.
"""

from __future__ import annotations

import asyncio

from playwright.async_api import Page

from ..domain.model import Kind, Snapshot
from .catalog import HEADERS, clean_header, read_catalog
from .school import SELECTION, verify_page
from .session import navigate

TABS = {
    "elective": ["通选课", "公共选修课", "公选课"],
    "general": ["通识核心课程", "通识核心课", "通识课"],
}


def selection_rows(
    tables: list[dict], term: str, kind: Kind, *, term_confirmed: bool = False
) -> Snapshot | None:
    rows = []
    for table in tables:
        heads = [clean_header(t) for t in table["heads"]]
        if any(not set(heads).intersection(HEADERS[k]) for k in ("name", "code", "section")):
            continue
        if not any(
            set(heads).intersection(HEADERS[k]) for k in ("remaining", "capacity", "eligibility")
        ):
            continue
        for line in table["rows"]:
            if len(line) != len(heads):
                continue
            record = dict(zip(heads, line, strict=True))
            section = next((record[h] for h in HEADERS["section"] if h in record), "")
            if term in section or term_confirmed:
                rows.append(record)
    if not rows:
        return None
    return read_catalog(rows, term, kind, "自主选课", scoped=True, allow_empty=True)


async def visible_seats(
    page: Page, term: str, kinds: list[Kind]
) -> tuple[dict[Kind, Snapshot], str]:
    await navigate(page, SELECTION)
    verify_page(page)
    await page.wait_for_function(
        """()=>document.readyState!=='loading' && !window.jQuery?.active""", timeout=16000
    )
    if await page.evaluate(
        """()=>/不属于选课阶段|暂未开放|不在选课时间/.test(document.body.innerText)"""
    ):
        return {}, "自主选课未开放，使用开课表及上年同期数据。"
    found = {}
    for kind in kinds:
        verify_page(page)
        clicked = await page.evaluate(
            """labels=>{
            for(const el of document.querySelectorAll('a,button,[role=tab]')){
                const text=el.innerText.trim().replace(/\\s+/g,'');
                if(!labels.includes(text)||!el.getBoundingClientRect().width||el.closest('tr,form[action*="save"]'))continue;
                el.click();return true;
            }
            return false;
        }""",
            TABS[kind],
        )
        if not clicked:
            continue
        await asyncio.sleep(0.7)
        await page.wait_for_function("()=>!window.jQuery?.active", timeout=25000)
        verify_page(page)
        await page.evaluate("""()=>{
            for(const btn of document.querySelectorAll('button')){
                if(btn.innerText.replace(/\\s+/g,'')==='查询' && btn.getBoundingClientRect().width){
                    btn.click();return;
                }
            }
        }""")
        await asyncio.sleep(0.7)
        await page.wait_for_function("()=>!window.jQuery?.active", timeout=25000)
        verify_page(page)
        tables = await page.evaluate("""()=>{
            const data=[];
            for(const t of document.querySelectorAll('table')){
                if(!t.getBoundingClientRect().width)continue;
                const heads=[];for(const cell of t.querySelectorAll('thead th'))heads.push(cell.textContent.trim());
                if(!heads.length)continue;
                const rows=[];
                for(const row of t.querySelectorAll('tbody tr')){
                    const values=[];
                    for(const cell of row.cells)values.push(cell.innerText.trim());
                    rows.push(values);
                }
                data.push({heads,rows});
            }
            return data;
        }""")
        result = selection_rows(tables, term, kind)
        if result and result.rows:
            found[kind] = result
    return found, (
        "仅对自主选课表中匹配的班使用系统数据。"
        if found
        else "自主选课未返回可核对的本学期班级容量或余量。"
    )
