"""Official classification via 信息查询 → 教学进度查询导出 → 课程性质."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

from playwright.async_api import BrowserContext, Error, Page

from ..domain.model import Section, Snapshot, check_term, normalized
from .catalog import number, read_catalog
from .school import Progress, SourceError, record_count, select_term, verify_page, wait_grid
from .session import SCHOOL, origin


async def progress_page(context: BrowserContext) -> Page:
    portal = next(
        (p for p in context.pages if origin(p) == SCHOOL and "index_initMenu" in p.url), None
    )
    if not portal:
        raise SourceError("请先连接教学信息网，并保持教务首页打开。")
    try:
        async with context.expect_page(timeout=14000) as event:
            ok = await portal.evaluate("""()=>{
                for(const a of document.querySelectorAll('a')){
                    if(a.textContent.trim()==='教学进度查询导出'){a.click();return true;}
                }
                return false;
            }""")
            if not ok:
                raise SourceError("未在信息查询中找到教学进度查询导出。")
        page = await event.value
        await page.wait_for_load_state("domcontentloaded")
        verify_page(page)
        if (await page.title()).strip() != "教学进度查询导出":
            raise SourceError("教务菜单已变更，请重新连接。")
        return page
    except Error:
        raise SourceError("教务教学进度查询未能打开，请检查登录。") from None


@dataclass
class Roll:
    term: str
    classes: dict[str, str] = field(default_factory=dict)
    records: int = 0
    credits: dict[str, float] = field(default_factory=dict)

    def add(self, data: list[list[str]]):
        for year, part, nature, section, title, *extra in data:
            if year + "-" + part != self.term or nature != "公共选修课":
                raise SourceError("教学进度页返回了其他学期或类型的数据。")
            if not section or not title:
                raise SourceError("教学进度中缺少教学班名称。")
            if section in self.classes and normalized(self.classes[section]) != normalized(title):
                raise SourceError("教学进度中同一个班号对应多门课程。")
            if extra and (points := number(extra[0], decimal=True)) is not None:
                if section in self.credits and self.credits[section] != points:
                    raise SourceError("教学进度中同一班号的学分不一致。")
                self.credits[section] = points
            self.classes[section] = title
            self.records += 1


async def public_sections(page: Page, term: str, progress: Progress | None = None) -> Roll:
    roll = Roll(check_term(term))
    verify_page(page)
    try:
        await page.wait_for_function(
            """()=>document.querySelector('select#kcxzdm')?.options.length>1
           &&document.querySelector('.ui-jqgrid')&&!window.jQuery?.active""",
            timeout=20000,
        )
        await select_term(page, term)
        applied = await page.evaluate("""()=>{
            const box=document.querySelector('select#kcxzdm');
            const btn=document.querySelector('button#search_go');
            if(!btn || btn.textContent.trim()!=='查询')return false;
            for(const opt of box.options){
                if(opt.textContent.trim()==='公共选修课' && !opt.disabled){
                    box.selectedIndex=opt.index;
                    box.dispatchEvent(new Event('change',{bubbles:true}));
                    if(window.jQuery) window.jQuery(box).trigger('chosen:updated');
                    btn.click();return true;
                }
            }
            return false;
        }""")
        if not applied:
            raise SourceError("教务未提供公共选修课筛选项。")
        await asyncio.sleep(0.65)
        await page.wait_for_function("()=>!window.jQuery?.active", timeout=60000)
        state = await wait_grid(page)
        total = record_count(state["total"])
        if total == 0:
            return roll
        if total is None or total > 100_000:
            raise SourceError("无法确认教学进度查询的记录总数。")
        size = max((n for n in state["sizes"] if 0 < n <= 800), default=int(state["size"]))
        if int(state["size"]) < total and size > int(state["size"]):
            await page.evaluate(
                """n=>{
                const box=document.querySelector('select.ui-pg-selbox');
                box.value=String(n);
                box.dispatchEvent(new Event('change',{bubbles:true}));
            }""",
                size,
            )
            state = await wait_grid(page, size=size)
        size = int(state["size"])
        seen = set()
        for page_no in range(1, 1 + (total + size - 1) // size):
            if page_no > 1:
                await asyncio.sleep(0.75)
                await page.evaluate(
                    """()=>document.querySelector('.ui-jqgrid-pager [id^=next_]').click()"""
                )
                state = await wait_grid(page, page_no=page_no, size=size)
            if record_count(state["total"]) != total:
                raise SourceError("公选课目录在读取过程中有变化，请刷新。")
            heads = [re.sub(r"\s+", "", h) for h in state["heads"]]
            keys = ["学年", "学期", "课程性质", "教学班", "课程名称"]
            if not set(keys).issubset(heads):
                raise SourceError("教学进度页表头发生变化。")
            if "学分" in heads:
                keys.append("学分")
            data = await page.evaluate(
                """cols=>{
                const out=[];
                for (const row of document.querySelectorAll('.ui-jqgrid tr.jqgrow')){
                    const item=[];
                    for (const i of cols) item.push(row.cells[i].textContent.trim());
                    out.push(item);
                }
                return out;
            }""",
                [heads.index(k) for k in keys],
            )
            sig = tuple(entry[3] for entry in data)
            if sig in seen and len(set(sig)) > 1:
                raise SourceError("公选课目录分页重复，请重试。")
            seen.add(sig)
            roll.add(data)
            if progress:
                await progress(f"{term} 核对公选课目录 {roll.records} / {total} 条")
        if roll.records != total:
            raise SourceError("教学进度查询分页不完整。")
        return roll
    except Error:
        verify_page(page)
        raise SourceError("教学进度页查询超时，请稍后重试。") from None


def crosswalk(roll: Roll, raw: list[dict]) -> Snapshot:
    """Keep unmatched classes visible and explicitly mark missing course data."""
    check_term(roll.term)
    selected = []
    remaining = dict(roll.classes)
    for item in raw:
        section = item.get("教学班名称", "")
        name = remaining.get(section)
        if not name or normalized(name) != normalized(item.get("课程名称", "")):
            continue
        if item.get("是否通识课") == "是":
            continue
        selected.append({**item, "课程性质": "公共选修课"})
        del remaining[section]
    snapshot = read_catalog(
        selected, roll.term, "elective", "教学进度 · 公共选修课 × 上课课程查询", allow_empty=True
    )
    if remaining:
        snapshot.warnings.append(
            f"公选目录有 {len(remaining)} 个班未能与开课表对应，时间或人数待核实。"
        )
        snapshot.complete = False
        for section, name in remaining.items():
            code = section.removeprefix(f"({roll.term})-").split("-")[0]
            snapshot.rows.append(
                Section(
                    term=roll.term,
                    kind="elective",
                    code=code or "未知",
                    section=section,
                    name=name,
                    credits=roll.credits.get(section),
                    source="教学进度 · 公共选修课",
                    time_uncertain=True,
                )
            )
    return snapshot
