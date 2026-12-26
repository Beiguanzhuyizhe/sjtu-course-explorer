"""Translate Chinese table headers to a small, source-independent enrollment model."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from explorer.domain.model import Kind, Section, Snapshot, check_term, normalized, now
from explorer.domain.schedule import parse_meetings

# Ambiguous names such as 可选人数 and 课容量 (course rather than section) are
# intentionally not used as a personal seat count.
HEADERS = {
    "code": ("课程号", "课程代码", "课程编号", "课程代号"),
    "name": ("课程名称", "课程名", "中文课程名称", "课程中文名"),
    "section": ("教学班名称", "教学班名", "教学班编号", "教学班号", "教学班", "选课课号", "班号"),
    "teacher": ("任课教师", "主讲教师", "教师姓名", "授课教师", "教师", "教师名"),
    "team": ("合上教师", "合班教师", "教师团队"),
    "module": ("通识课归属模块", "通识模块", "通识课模块", "归属模块"),
    "general": ("是否通识课", "通识课标记"),
    "kind": ("课程性质", "选课类别", "选课模块", "课程类型", "修读类别", "课程类别", "选课类型"),
    "department": ("开课院系", "开课单位", "开课学院", "院系", "开课部门"),
    "enrolled": ("选课人数", "已选人数", "已选", "已选学生数", "当前人数"),
    "capacity": (
        "教学班容量",
        "班容量",
        "教学班人数上限",
        "人数上限",
        "容量",
        "选课容量",
        "限选人数",
        "教学班最大人数",
        "教学班限选人数",
    ),
    "remaining": (
        "剩余名额",
        "余量",
        "剩余容量",
        "剩余人数",
        "可选余量",
        "余课容量",
        "剩余可选人数",
        "教学班余量",
        "余量(人)",
        "余量（人）",
    ),
    "eligibility": ("是否可选", "本人可选"),
    "when": ("课程安排", "上课时间", "时间安排", "上课时间地点", "上课时间及地点", "课表时间"),
    "location": ("教室", "上课地点", "上课教室", "地点"),
    "language": ("授课语言", "教学语言"),
    "credits": ("学分", "课程学分"),
    "note": ("选课备注", "选课限制", "备注", "选课要求", "不可选原因"),
    "year": ("学年", "开课学年"),
    "term": ("学期", "开课学期", "学年学期"),
}
KEYS = {v: k for k, names in HEADERS.items() for v in names}
MODULES = {
    "艺术": "艺术",
    "艺术修养": "艺术",
    "艺术类": "艺术",
    "艺术与审美": "艺术",
    "人文": "人文",
    "人文学科": "人文",
    "人文科学": "人文",
    "社科": "社科",
    "社会科学": "社科",
    "自科": "自科",
    "自然科学": "自科",
    "工程": "工程",
    "工程科学与技术": "工程",
    "工程科学与技术类": "工程",
    "工程技术": "工程",
}
ELECTIVE = {
    "通选",
    "通选课",
    "公共选修",
    "公共选修课",
    "公选",
    "公选课",
    "公共选修课程",
    "通选课程",
}
GENERAL = {"通识", "通识课", "通识核心课", "通识教育核心课", "通识核心课程", "通识教育核心课程"}
SECTION_TERM = re.compile(r"(?<!\d)(20\d\d)-(20\d\d)-([123])(?!\d)")


def clean_header(value: Any) -> str:
    return re.sub(r"[\ue000-\uf8ff\s↑↓▲▼:：*]", "", str(value or ""))


def get_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value).replace("\u00a0", " ").strip()


def val(row: Mapping[str, str], name: str) -> str:
    return next((row[key] for key in HEADERS[name] if row.get(key)), "")


def number(s: str, *, decimal=False):
    t = s.strip().removesuffix("人").removesuffix("学分").replace(",", "").strip()
    if not re.fullmatch(r"\d{1,7}(?:\.\d{1,3})?", t):
        return None
    v = float(t)
    if decimal:
        return v
    return int(v) if v.is_integer() else None


def modules(value: str):
    # Exact tokens exclude all year-specific labels and special programmes.
    return list(
        dict.fromkeys(
            MODULES[s.strip()] for s in re.split(r"[,，;；、|/\n]", value) if s.strip() in MODULES
        )
    )


def detect_kind(row: Mapping[str, str], *, scoped: Kind | None = None) -> Kind | None:
    t = {row.get(k, "").strip() for k in HEADERS["kind"]}
    if t & ELECTIVE:
        return "elective"
    if t & GENERAL or val(row, "general") in ("是", "1", "Y", "yes") or modules(val(row, "module")):
        return "general"
    if any(t) and (
        t
        & {
            "主修课程",
            "任选课",
            "专业选修课",
            "必修课",
            "新生研讨课",
            "专业必修课",
            "个性化课程",
            "专业核心课",
            "实践必修课",
        }
    ):
        return None
    if val(row, "general") in ("否", "0", "N") and scoped == "general":
        return None
    # An explicit scoped import or an actual 通选课 tab can supply the category.
    # "非通识" by itself never identifies an elective.
    return scoped


def _teacher(s: str) -> str:
    clean = re.sub(r"^\s*[A-Za-z]*\d{3,}\s*[|/]\s*", "", s)
    return re.split(r"[/\[（(【]", clean)[0].strip()


def _validate_term(row: Mapping[str, str], term: str):
    section, year, part = val(row, "section"), val(row, "year"), val(row, "term")
    match = SECTION_TERM.search(section + " " + part)
    if match and "-".join(match.groups()) != term:
        raise ValueError("教学班所属学期与所选学期不一致")
    if re.fullmatch(r"20\d\d(?:-20\d\d)?", year) and not term.startswith(year + "-"):
        raise ValueError("表内学年与所选学年不一致")
    sem = re.fullmatch(r"第?([123])学期|([123])", part)
    if sem and (sem[1] or sem[2]) != term[-1]:
        raise ValueError("表内学期与所选学期不一致")


def section_from_row(row: Mapping[str, str], term: str, kind: Kind, source: str, timestamp: str):
    def field(k):
        return val(row, k)

    _validate_term(row, term)
    code, section = field("code").strip().upper(), field("section")
    if not code or not field("name") or not section or code == "课程号":
        raise ValueError("缺少课程号、课程名称或教学班标识")
    if re.fullmatch(r"[0-9]{1,4}", section):
        section = f"({term})-{code}-{section.zfill(2)}"
    team = list(
        dict.fromkeys(filter(None, (_teacher(s) for s in re.split(r"[;；、,\n，]", field("team")))))
    )
    teacher = _teacher(field("teacher"))
    if not teacher and len(team) == 1:
        teacher = team[0]
    eligibility = {"是": "yes", "否": "no", "可选": "yes", "不可选": "no"}.get(
        field("eligibility"), "unknown"
    )
    when = field("when")
    meeting_list, uncertain = parse_meetings(when)
    return Section(
        term=term,
        kind=kind,
        code=code,
        name=field("name"),
        teacher=teacher,
        section=section,
        team=team,
        department=field("department"),
        modules=modules(field("module")) if kind == "general" else [],
        module_labels=field("module") if kind == "general" else "",
        credits=number(field("credits"), decimal=True),
        when=when.split("|")[0],
        meetings=meeting_list,
        time_uncertain=uncertain,
        location=field("location"),
        language=field("language"),
        note=field("note"),
        enrolled=number(field("enrolled")),
        capacity=number(field("capacity")),
        remaining=number(field("remaining")),
        eligibility=eligibility,
        source=source,
        observed=timestamp,
    )


def read_catalog(
    records: Iterable[Mapping[str, Any]],
    term: str,
    kind: Kind,
    source: str,
    *,
    scoped: bool = False,
    allow_empty: bool = False,
) -> Snapshot:
    check_term(term)
    seen = {}
    stamp = now()
    discarded = 0
    issues = []
    for index, raw in enumerate(records, 1):
        data = {clean_header(k): get_text(v) for k, v in raw.items() if clean_header(k) in KEYS}
        if not any(data.values()):
            continue
        if detect_kind(data, scoped=kind if scoped else None) != kind:
            discarded += 1
            continue
        try:
            section = section_from_row(data, term, kind, source, stamp)
        except ValueError as e:
            if "学期" in str(e) or "学年" in str(e):
                raise ValueError(f"第 {index} 条记录的学期不符，请重新选择") from e
            issues.append(f"第 {index} 条记录不完整，请检查课程号、名称与班号")
            continue
        previous = seen.get(section.section)
        if previous is not None and previous != section:
            raise ValueError(f"同一班号存在不同记录，请核对 {section.section} 的人数和排课")
        seen[section.section] = section
    if not seen and not allow_empty:
        reason = "没有识别到此类班级，请确认表格含有课程性质，或是单独导出的指定类别。"
        if issues:
            reason = issues[0]
        raise ValueError(reason)
    warnings = issues[:10]
    if issues:
        warnings.append(f"有 {len(issues)} 行不完整")
    if discarded:
        warnings.append(f"未纳入其他类型或类别不明的记录 {discarded} 行")
    return Snapshot(
        term=term,
        kind=kind,
        rows=list(seen.values()),
        source=source,
        observed=stamp,
        complete=not issues,
        warnings=warnings,
    )


def merge_updates(base: Snapshot, fresh: Snapshot) -> Snapshot:
    """Supplement a catalog from an explicit selection table, never by title alone."""
    if (base.term, base.kind) != (fresh.term, fresh.kind):
        raise ValueError("不能跨学期或跨课程类型合并")
    info = {r.section: r for r in fresh.rows}
    result = []
    warnings = list(dict.fromkeys(base.warnings + fresh.warnings))
    for item in base.rows:
        other = info.pop(item.section, None)
        if not other:
            result.append(item)
            continue
        if (
            item.code != other.code
            or normalized(item.name) != normalized(other.name)
            or (
                item.teacher
                and other.teacher
                and normalized(item.teacher) != normalized(other.teacher)
            )
        ):
            raise ValueError("教学班标识与课程或教师不匹配，请核对数据来源")
        updates = {
            k: getattr(other, k)
            for k in ("capacity", "enrolled", "remaining")
            if getattr(other, k) is not None
        }
        if ("enrolled" in updates or "capacity" in updates) and "remaining" not in updates:
            updates["remaining"] = None
        if other.eligibility != "unknown":
            updates["eligibility"] = other.eligibility
        if not item.teacher and other.teacher:
            updates["teacher"] = other.teacher
        if not item.meetings and other.meetings:
            updates.update(
                when=other.when, meetings=other.meetings, time_uncertain=other.time_uncertain
            )
        if not item.location and other.location:
            updates["location"] = other.location
        if other.note and other.note not in item.note:
            updates["note"] = "；".join(filter(None, (item.note, other.note)))
        if any(key in updates for key in ("enrolled", "capacity", "remaining")):
            updates.update(source=other.source, observed=other.observed)
        result.append(item.model_copy(update=updates))
    result.extend(info.values())
    return Snapshot(
        term=base.term,
        kind=base.kind,
        rows=result,
        source=base.source + " + " + fresh.source,
        complete=base.complete and fresh.complete,
        warnings=warnings,
    )
