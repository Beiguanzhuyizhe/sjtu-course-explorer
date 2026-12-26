"""Read displayed fields in 自主选课, never an enrollment or withdrawal control.

Automatic mode opens the two category tabs and their ordinary 查询 buttons.
The optional already-open-page mode does not click, fill or navigate at all.
"""

from __future__ import annotations

import asyncio

from playwright.async_api import BrowserContext, Error, Frame, Page

from ..domain.model import Kind, Snapshot, normalized
from .catalog import KEYS, SECTION_TERM, clean_header, read_catalog, val
from .school import SELECTION, verify_page
from .seat_feed import on_selection
from .session import navigate

TABS = {
    "elective": ["通选课", "通选课程", "公共选修课", "公共选修课程", "公选课"],
    "general": ["通识核心课程", "通识核心课", "通识课", "通识教育核心课", "通识教育核心课程"],
}
SOURCE = "自主选课"
SEAT_FIELDS = {"remaining", "capacity", "eligibility"}
Tables = list[dict]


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


# Read both labelled columns and the portal's compact headcount cell. A visible
# "已满" is authoritative even if the roster has fewer students than the limit.
# Some portal pages replace Array methods, so use ordinary loops here.
_TABLES = r"""keys=>{
    const out=[];
    const compact=new Map();
    const clean=s=>s.replace(/[\ue000-\uf8ff\s↑↓▲▼:：*]/g,"");
    function visible(e){
        return e && e.getClientRects().length>0 && getComputedStyle(e).visibility!=='hidden'
            && !e.closest('[hidden],[aria-hidden=true]');
    }
    for (const cell of document.querySelectorAll('td.rsxx')) {
        const tr=cell.closest('tr');
        if (!visible(tr) || tr.querySelector('table') || tr.querySelectorAll('td.rsxx').length!==1)continue;
        const ids=tr.querySelectorAll('a.showJc,a[onclick*="showJcInfo"]');
        if (ids.length!==1 || !visible(ids[0]))continue;
        const section=ids[0].textContent.trim();
        const status=tr.querySelector(':scope > td.full');
        const full=(visible(status) && clean(status.innerText)==='已满') ||
            (visible(cell) && /^\s*已满/.test(cell.innerText));
        if (!full && (!visible(cell) || visible(status)))continue;
        const cap=cell.querySelector('.jxbrl')?.textContent.trim()||'';
        const num=cell.querySelector('.jxbrs')?.textContent.trim()||'';
        const limit=/^\d{1,5}$/.test(cap) && Number(cap)>0 ? cap : '';
        if (!full && (!limit || !/^\d{1,5}$/.test(num)))continue;
        // A masked headcount can be stale. Keep the timetable count when full.
        compact.set(tr, [section, full?'':num, limit, full?'0':'','']);
    }
    function read(t,header){
        if(!header)return;
        const heads=[],columns=[],fields=new Set();
        for(const c of header.cells){
            const name=clean(c.innerText);
            if (!Object.hasOwn(keys,name))continue;
            heads.push(name); columns.push(c.cellIndex); fields.add(keys[name]);
        }
        if(!fields.has('section') || !(fields.has('capacity') || fields.has('remaining') || fields.has('eligibility')))return;
        const rows=[];
        for(const body of t.tBodies)for(const tr of body.rows){
            if(tr===header || !visible(tr) || tr.cells.length!==header.cells.length || tr.querySelector('table'))continue;
            const row=[];
            for(const n of columns)row.push(visible(tr.cells[n])?tr.cells[n].innerText.trim():'');
            const counter=compact.get(tr);
            if(counter){
                for(let i=0;i<heads.length;i++){
                    if(keys[heads[i]]==='eligibility')counter[4]=row[i];
                    if(keys[heads[i]]==='remaining' && counter[3]!== '0' && /^\d{1,5}$/.test(row[i]))
                        counter[3]=row[i];
                }
                continue;
            }
            rows.push(row);
        }
        if(rows.length)out.push({heads,rows});
    }
    for(const t of document.querySelectorAll('table')){
        if(!visible(t)) continue;
        const external=t.classList.contains('ui-jqgrid-btable')?
          t.closest('.ui-jqgrid')?.querySelector('.ui-jqgrid-labels'):null;
        const header=external || (t.tHead?.rows.length?t.tHead.rows[t.tHead.rows.length-1]:null)
          || t.querySelector(':scope > tbody > tr > th')?.parentElement;
        read(t,header);
    }
    if(compact.size)out.push({
        heads:['教学班名称','已选人数','教学班容量','余量','是否可选'],
        rows:[...compact.values()]
    });
    return out;
}"""


async def read_tables(frame: Frame) -> Tables:
    if not on_selection(frame.url):
        return []
    return await frame.evaluate(_TABLES, KEYS)


async def opened_tables(ctx: BrowserContext) -> Tables:
    result = []
    for pg in ctx.pages:
        for frame in pg.frames:
            if not on_selection(frame.url):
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
    if not on_selection(page.url):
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
