"""Portable spreadsheet-friendly CSV. Escape formula-like values at the export boundary."""

from __future__ import annotations

import csv
import io

from ..connectors.community import search_link
from ..connectors.session import COMMUNITY
from ..domain.advice import Candidate

STATUS = {
    "available": "有余量",
    "conflict": "冲突",
    "blocked": "限选",
    "uncertain": "待核实",
    "full": "无余量",
}
BASIS = {
    "official": "系统明示",
    "calculated": "容量扣减",
    "historical": "往届估计",
    "unknown": "未知",
}
MATCH = {
    "exact": "同课同师",
    "legacy": "同名同师异课号",
    "teacher": "仅同师其他课程",
    "none": "无匹配",
}


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def to_csv(items: list[Candidate]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "学期",
            "类别",
            "归属",
            "结论",
            "课程号",
            "教学班名称",
            "课程名称",
            "任课教师",
            "学分",
            "时间",
            "教室",
            "单位",
            "当前已选",
            "上年同期同师已选",
            "上年同期班级",
            "容量或估容",
            "余量或估余",
            "依据",
            "计算说明",
            "个人资格",
            "冲突",
            "社区评分",
            "评价数",
            "评价来源",
            "兴趣",
            "试排",
            "选课备注",
            "教务数据来源",
            "更新时间",
            "选课社区",
            "开课表归属原文",
            "兴趣依据",
        ]
    )
    for c in items:
        x = c.row
        url = f"{COMMUNITY}/course/{c.listing}" if c.listing else search_link(x.name)
        writer.writerow(
            map(
                safe,
                [
                    x.term,
                    "公选" if x.kind == "elective" else "通识",
                    "、".join(x.modules),
                    STATUS[c.status],
                    x.code,
                    x.section,
                    x.name,
                    x.teacher,
                    x.credits,
                    x.when,
                    x.location,
                    x.department,
                    x.enrolled,
                    c.seats.last_count,
                    "、".join(c.seats.matched),
                    c.seats.limit,
                    c.seats.free,
                    BASIS[c.seats.basis],
                    c.seats.reason,
                    {"yes": "可选", "no": "不可选", "unknown": "待核实"}[x.eligibility],
                    " / ".join(c.conflicts),
                    c.rating,
                    c.count,
                    MATCH[c.relation] if c.checked else "待查询",
                    "、".join(c.tags),
                    "是" if c.planned else "否",
                    x.note,
                    x.source,
                    x.observed,
                    url,
                    x.module_labels,
                    c.reason,
                ],
            )
        )
    return buf.getvalue().encode("utf-8-sig")
