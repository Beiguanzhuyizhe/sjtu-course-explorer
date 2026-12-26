"""Read displayed fields in 自主选课, never an enrollment or withdrawal control.

Automatic mode opens the two category tabs and their ordinary 查询 buttons.
The optional already-open-page mode does not click, fill or navigate at all.
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

from playwright.async_api import BrowserContext, Error, Frame, Page

from ..domain.model import Kind, Snapshot, normalized
from .catalog import KEYS, SECTION_TERM, clean_header, read_catalog, val
from .school import SELECTION, verify_page
from .session import navigate

TABS = {
    "elective": ["通选课", "通选课程", "公共选修课", "公共选修课程", "公选课"],
    "general": ["通识核心课程", "通识核心课", "通识课", "通识教育核心课", "通识教育核心课程"],
}
SOURCE = "自主选课"
SEAT_FIELDS = {"remaining", "capacity", "eligibility"}
Tables = list[dict]


def _on_selection(url: str) -> bool:
    actual, expected = urlsplit(url), urlsplit(SELECTION)
    return (actual.scheme, actual.netloc, actual.path) == (
        expected.scheme,
        expected.netloc,
        expected.path,
    )


def selection_rows(
    tables: Tables,
    term: str,
    kind: Kind,
    *,
    term_confirmed: bool = False,
    base: Snapshot | None = None,
) -> Snapshot | None:
    """Resolve nested section tables by exact, term-specific identifier in the official roster."""
    if base and (base.term, base.kind) != (term, kind):
        raise ValueError("余量核对的学期或类别不匹配")
    index = {row.section: row for row in base.rows} if base else {}
    rows = []
    for table in tables:
        heads = [clean_header(t) for t in table["heads"]]
        fields = {KEYS[h] for h in heads if h in KEYS}
        if "section" not in fields or not fields & SEAT_FIELDS:
            continue
        relevant_heads = [h for h in heads if h in KEYS]
        if len(relevant_heads) != len(set(relevant_heads)):
            continue
        for line in table["rows"]:
            if len(line) != len(heads):
                continue
            record = dict(zip(heads, line, strict=True))
            section = val(record, "section")
            stamp = SECTION_TERM.search(section)
            if stamp and stamp[0] != term:
                continue
            if not stamp and not term_confirmed:
                continue
            code = val(record, "code").upper()
            if code and section.isdigit() and len(section) <= 4:
                section = f"({term})-{code}-{section.zfill(2)}"
            if base:
                ref = index.get(section)
                if not ref or (code and code != ref.code):
                    continue
                name = val(record, "name")
                if name and normalized(name) != normalized(ref.name):
                    continue
                record.update(课程号=ref.code, 课程名称=ref.name, 教学班名称=ref.section)
            if not (val(record, "code") and val(record, "name") and section):
                continue
            rows.append(record)
    if not rows:
        return None
    snap = read_catalog(rows, term, kind, SOURCE, scoped=True, allow_empty=True)
    snap.rows = [
        row
        for row in snap.rows
        if (row.capacity is not None or row.remaining is not None or row.eligibility != "unknown")
        and not (
            base
            and row.teacher
            and index[row.section].teacher
            and normalized(row.teacher) != normalized(index[row.section].teacher)
        )
    ]
    return snap if snap.rows else None


# Copy only allow-listed table columns. Use the table's own rows so nested
# details never inherit a different parent's course, teacher or section.
_TABLES = r"""keys=>{
    const out=[];
    const clean=s=>s.replace(/[\ue000-\uf8ff\s↑↓▲▼:：*]/g,"");
    function visible(e){
        return e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden'
            && !e.closest('[hidden],[aria-hidden=true]');
    }
    function read(t,header){
        if(!header)return;
        const labels=Array.from(header.cells,c=>clean(c.innerText));
        const columns=labels.map((name,i)=>[name,i]).filter(([name])=>Object.hasOwn(keys,name));
        if(!columns.some(([n])=>keys[n]==='section') ||
            !columns.some(([n])=>['capacity','remaining','eligibility'].includes(keys[n])))return;
        const rows=[];
        for(const body of t.tBodies)for(const tr of body.rows){
            if(tr===header || !visible(tr) || tr.cells.length!==labels.length || tr.querySelector('table'))continue;
            rows.push(columns.map(([,n])=>visible(tr.cells[n])?tr.cells[n].innerText.trim():''));
        }
        if(rows.length)out.push({heads:columns.map(([name])=>name),rows});
    }
    for(const t of document.querySelectorAll('table')){
        if(!visible(t)) continue;
        const external=t.classList.contains('ui-jqgrid-btable')?
          t.closest('.ui-jqgrid')?.querySelector('.ui-jqgrid-labels'):null;
        const header=external || (t.tHead?.rows.length?t.tHead.rows[t.tHead.rows.length-1]:null)
          || Array.from(t.rows).find(r=>r.querySelector(':scope > th'));
        read(t,header);
    }
    return out;
}"""


async def read_tables(frame: Frame) -> Tables:
    if not _on_selection(frame.url):
        return []
    return await frame.evaluate(_TABLES, KEYS)


async def opened_tables(ctx: BrowserContext) -> Tables:
    result = []
    for pg in ctx.pages:
        for frame in pg.frames:
            if not _on_selection(frame.url):
                continue
            try:
                result.extend(await read_tables(frame))
            except Error:
                continue
    return result


async def _ready(page: Page):
    await page.wait_for_function(
        "()=>document.readyState!=='loading' && !window.jQuery?.active", timeout=22000
    )
    verify_page(page)
    if not _on_selection(page.url):
        raise ValueError("当前页面不是自主选课查询，未读取余量。")


async def visible_seats(page: Page, kinds: list[Kind]) -> tuple[dict[Kind, Tables], str]:
    await navigate(page, SELECTION)
    await _ready(page)
    if await page.evaluate(
        "()=>/不属于选课阶段|暂未开放|不在选课时间/.test(document.body.innerText)"
    ):
        return {}, "自主选课未开放，使用开课表及上年同期数据。"
    found = {}
    for kind in kinds:
        await _ready(page)
        clicked = await page.evaluate(
            r"""labels=>{
              for(const el of document.querySelectorAll('a,button,[role=tab]')){
                if(!labels.includes(el.innerText.trim().replace(/\s+/g,''))||!el.getBoundingClientRect().width||
                   el.closest('tr,form[action*="save"]')||el.disabled)continue;
                el.click();return true;
              }
              return false;
            }""",
            TABS[kind],
        )
        if not clicked:
            continue
        await asyncio.sleep(0.7)
        await _ready(page)
        await page.evaluate(r"""()=>{
            for(const el of document.querySelectorAll('button')){
                if(el.innerText.replace(/\s+/g,'')==='查询' && el.getBoundingClientRect().width &&
                    !el.disabled && !el.closest('tr,form[action*="save"]')){
                    el.click();return;
                }
            }
        }""")
        await asyncio.sleep(0.7)
        await _ready(page)
        tables = await read_tables(page.main_frame)
        if tables:
            found[kind] = tables
    return found, "" if found else "自主选课未返回可核对的班级容量或余量。"
