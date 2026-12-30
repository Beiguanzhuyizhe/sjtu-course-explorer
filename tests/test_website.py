"""Run the real website in an empty private directory. No user files, secrets or external content.

Set COURSE_TIDE_BROWSER_TESTS=1. Set COURSE_TIDE_ZIP to exercise an extracted release instead.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from playwright.sync_api import Error, expect, sync_playwright

from explorer.connectors.session import channels

pytestmark = pytest.mark.skipif(
    os.getenv("COURSE_TIDE_BROWSER_TESTS") != "1",
    reason="requires a built website and a Chromium browser",
)
TERM = "2026-2027-2"
LAST = "2025-2026-2"
HEADERS = {"X-Course-Tide": "local"}


def server_command(tmp_path: Path):
    zip_path = os.getenv("COURSE_TIDE_ZIP")
    if not zip_path:
        return [sys.executable, "-m", "explorer"]
    dest = tmp_path / "测试软件"
    with zipfile.ZipFile(zip_path) as z:
        for entry in z.infolist():
            target = (dest / entry.filename).resolve()
            assert target.is_relative_to((dest / "CourseTide").resolve())
        z.extractall(dest)
    return [str(dest / "CourseTide" / "CourseTide.exe")]


@pytest.fixture
def occupied_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        yield sock.getsockname()[1]


@pytest.fixture
def localhost(tmp_path_factory, occupied_port):
    root = tmp_path_factory.mktemp("ui")
    workspace = root / "临时用户"
    args = [
        *server_command(root),
        "--no-browser",
        "--data-dir",
        str(workspace),
        "--port",
        str(occupied_port),
    ]
    env = {k: v for k, v in os.environ.items() if not k.startswith("COURSE_TIDE_")}
    popen_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    env["PYTHONIOENCODING"] = "cp1252"
    log = root / "startup.log"
    with (
        log.open("wb") as output,
        subprocess.Popen(args, env=env, creationflags=popen_flags, stdout=output) as server,
    ):
        try:
            address = workspace / "local-instance.json"
            for _ in range(600):
                assert server.poll() is None, "网站提前退出"
                if address.is_file() and address.stat().st_size:
                    break
                time.sleep(0.05)
            data = json.loads(address.read_text(encoding="ascii"))
            assert data["port"] != occupied_port
            local = "http://127.0.0.1:" + str(data["port"])
            again = subprocess.run(
                args,
                timeout=15,
                env=env,
                capture_output=True,
                creationflags=popen_flags,
                check=False,
            )
            assert again.returncode == 0, again.stderr.decode("utf8", errors="replace")
            assert local.encode("ascii") in again.stdout
            assert "课海" in again.stdout.decode("utf8")
            first = log.read_text(encoding="utf8")
            assert "指定端口正在使用" in first and "课海" in first and local in first
            yield local
        finally:
            if server.poll() is None:
                if os.name == "nt" and not os.getenv("COURSE_TIDE_ZIP"):
                    # Windows venv launchers delegate to a child that holds the workspace lock.
                    subprocess.run(
                        ["taskkill.exe", "/T", "/F", "/PID", str(server.pid)],
                        check=True,
                        capture_output=True,
                        timeout=12,
                        creationflags=popen_flags,
                    )
                else:
                    server.terminate()
                server.wait(timeout=12)


@pytest.fixture
def browser_ctx(localhost):
    with sync_playwright() as driver:
        for channel in channels():
            try:
                browser = driver.chromium.launch(channel=channel, headless=True)
                break
            except Error:
                pass
        else:
            pytest.fail("请安装 Edge 或 Chrome")
        ctx = browser.new_context(
            base_url=localhost, viewport={"width": 1366, "height": 820}, reduced_motion="reduce"
        )
        ctx.set_default_timeout(6000)
        ctx.route(
            "**/*",
            lambda r: r.continue_() if r.request.url.startswith(localhost + "/") else r.abort(),
        )
        yield ctx
        ctx.close()
        browser.close()


def catalog(term, kind):
    rows = [
        "课程号,课程名称,教学班名称,任课教师,上课时间,选课人数,课程性质,通识课归属模块,学分,教学班容量,余量"
    ]
    if kind == "elective":
        examples = [("造型艺术实践", "一", 1, ""), ("机器人实验", "二", 11, "")]
        examples.extend((f"课例{i:02d}", "三", 3, "") for i in range(26))
        nature = "公共选修课"
    else:
        examples = [
            ("星图绘制", "四", 3, "人文学科(2022)；自然科学"),
            ("工坊", "五", 5, "工程科学与技术"),
            ("版画", "五", 7, "艺术修养(2022)"),
        ]
        nature = "通识课"
    for i, (name, day, start, module) in enumerate(examples):
        code = ("EX" if kind == "elective" else "GE") + str(1200 + i)
        count = 52 if term == LAST else 17
        evidence = {0: "30,2", 1: "20,"}.get(i, ",") if kind == "elective" and term == TERM else ","
        rows.append(
            f"{code},{name},({term})-{code}-01,甲老师,星期{day}第{start}-{start + 1}节{{1-9周}},{count},{nature},{module},2,{evidence}"
        )
    return "\n".join(rows).encode("utf8")


def button(element, label):
    return element.get_by_role("button", name=label, exact=True)


def navigate(pg, page):
    pg.locator('nav a[href="#' + page + '"]').click()


def import_tables(pg, kind):
    for term in (TERM, LAST):
        navigate(pg, "sources")
        button(pg, "导入教务导出文件").click()
        dialog = pg.get_by_role("dialog")
        dialog.locator("select").nth(0).select_option(kind)
        dialog.locator("select").nth(1).select_option("true" if term == LAST else "false")
        dialog.locator("input[type=file]").set_input_files(
            {"name": "开课表.csv", "mimeType": "text/csv", "buffer": catalog(term, kind)}
        )
        with pg.expect_response(re.compile("/api/import")) as response:
            button(dialog, "导入").click()
        assert response.value.ok, response.value.text()
        expect(dialog).not_to_be_visible()
        pg.wait_for_url("**/#courses*")
    expect(pg.locator(".course-name").first).to_be_visible()


def choose_term(pg, part):
    dialog = pg.get_by_role("dialog")
    button(pg, "切换学期").click()
    dialog.locator("select").first.select_option("2026")
    dialog.locator("select").last.select_option(part)
    button(dialog, "切换学期").click()
    expect(dialog).not_to_be_visible()


def verify_width(pg):
    for width in [360, 390, 768, 1024, 1440]:
        pg.set_viewport_size({"width": width, "height": 820})
        pg.evaluate("() => new Promise(ok => requestAnimationFrame(()=>requestAnimationFrame(ok)))")
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, (pg.url, width)


def test_ui_journey(browser_ctx, localhost):
    pg = browser_ctx.new_page()
    errors = []
    pg.on("pageerror", lambda exc: errors.append(str(exc)))
    pg.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)

    def api(url):
        res = pg.request.get("/api/" + url, headers=HEADERS)
        assert res.ok
        return res.json()

    assert not api("status")["ai"]
    assert not api("state?term=" + TERM)["saved_terms"]
    pg.goto("/#home?term=" + TERM)
    button(pg, "连接教务系统").click()
    expect(button(pg, "打开登录窗口")).to_be_visible()
    button(pg, "关闭").click()
    verify_width(pg)
    import_tables(pg, "elective")
    rows = pg.locator(".course-name")
    expect(rows).to_have_count(28)
    seat = pg.get_by_label("余量", exact=True)
    seat.select_option("official")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("造型艺术实践")
    seat.select_option("calculated")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("机器人实验")
    expect(pg).to_have_url(re.compile("seat=calculated"))
    pg.reload()
    expect(rows).to_have_count(1)
    expect(pg.locator(".remaining").last).to_contain_text("3 人")
    seat.select_option("historical")
    expect(rows).to_have_count(26)
    seat.select_option("available")
    expect(rows).to_have_count(28)
    verify_width(pg)
    pg.get_by_label("搜索课程").fill("课例")
    expect(rows).to_have_count(26)
    rows.last.scroll_into_view_if_needed()
    before = pg.evaluate("window.scrollY")
    assert before > 700
    rows.last.click()
    expect(pg.get_by_text("估余 38 人", exact=True)).to_be_visible()
    expect(pg.get_by_role("link", name="社区搜索")).to_have_attribute(
        "href", re.compile(r"^https://course\.sjtu\.plus/course\?")
    )
    verify_width(pg)
    button(pg, "返回列表").click()
    expect(rows).to_have_count(26)
    pg.wait_for_function("s=>Math.abs(scrollY-s)<4", arg=before)
    with pg.expect_download() as download:
        button(pg, "导出当前清单").click()
    lines = download.value.path().read_text(encoding="utf-8-sig").splitlines()
    assert len(lines) == 27 and all("课例" in line for line in lines[1:])
    button(pg, "重置筛选").click()
    expect(rows).to_have_count(28)

    navigate(pg, "discover")
    interests = pg.get_by_label("兴趣描述")
    interests.fill("美术")
    button(pg, "寻找课程").click()
    expect(pg.locator("article")).to_have_count(1)
    expect(pg.locator("article")).to_contain_text("造型艺术实践")
    verify_width(pg)
    interests.fill("机器人")
    button(pg, "重新匹配").click()
    expect(pg.locator("article")).to_contain_text("机器人实验")
    navigate(pg, "schedule")
    button(pg, "手动添加").click()
    pg.get_by_placeholder("例如，实验课").fill("个人实验")
    pg.get_by_role("dialog").get_by_label("结束节").select_option("3")
    button(pg, "保存时段").click()
    expect(button(pg, "编辑 个人实验")).to_be_visible()
    verify_width(pg)
    navigate(pg, "courses")
    expect(rows).to_have_count(27)
    expect(button(pg, "造型艺术实践")).not_to_be_visible()
    navigate(pg, "schedule")
    expect(pg.locator(".calendar .event")).to_have_count(1)
    button(pg, "查找周一第4节的课").click()
    expect(pg.get_by_label("节次", exact=True)).to_have_value("4")
    expect(rows).to_have_count(0)
    navigate(pg, "schedule")
    button(pg, "查找周二11至12节的课").click()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("机器人实验")
    button(pg, "加入试排 机器人实验").click()
    expect(button(pg, "移出试排 机器人实验")).to_be_visible()
    navigate(pg, "schedule")
    expect(button(pg, "移出 机器人实验")).to_be_visible()
    button(pg, "移出 机器人实验").click()
    expect(button(pg, "移出 机器人实验")).not_to_be_visible()

    import_tables(pg, "general")
    expect(rows).to_have_count(3)
    button(pg, "自科").click()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("星图绘制")
    button(pg, "查看本模块全部班级").click()
    expect(rows).to_have_count(1)
    button(pg, "工程").click()
    button(pg, "工坊").click()
    button(pg, "返回列表").click()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("工坊")
    button(pg, "艺术").click()
    expect(rows).to_have_count(0)
    choose_term(pg, "1")
    expect(pg.get_by_text("还没有这学期的通识课")).to_be_visible()
    assert not api("state?term=2026-2027-1")["profile"]["schedule"]["entries"]
    choose_term(pg, "2")
    expect(rows).to_have_count(3)
    navigate(pg, "sources")
    verify_width(pg)
    second = browser_ctx.new_page()
    second.goto("/#discover?kind=elective&term=" + TERM)
    expect(second.get_by_label("兴趣描述")).to_have_value("机器人")
    button(pg, "管理数据").click()
    button(pg, "切换用户").click()
    button(pg, "确定清除").click()
    expect(button(pg, "连接教务系统")).to_be_visible()
    expect(button(second, "连接教务系统")).to_be_visible(timeout=12000)
    state = api("state?term=" + TERM)
    assert (
        not state["plans"]
        and not state["saved_terms"]
        and not state["profile"]["interests"]["text"]
    )
    assert not state["profile"]["schedule"]["entries"] and not state["tables"]
    assert not errors, errors
    second.close()
    pg.close()


def test_import_hides_old_rows_until_new_course_list_arrives(browser_ctx):
    pg = browser_ctx.new_page()
    pg.goto("/#home?term=" + TERM)
    import_tables(pg, "elective")
    expect(button(pg, "加入试排 机器人实验")).to_be_visible()
    navigate(pg, "sources")
    button(pg, "导入教务导出文件").click()
    dialog = pg.get_by_role("dialog")
    rows = catalog(TERM, "elective").decode().replace("机器人实验", "机器人设计")
    dialog.locator("input[type=file]").set_input_files(
        {"name": "new.csv", "mimeType": "text/csv", "buffer": rows.encode()}
    )
    pending = []
    pg.route("**/api/courses?*", lambda route: pending.append(route))
    with pg.expect_request("**/api/courses?*"):
        button(dialog, "导入").click()
    pg.wait_for_url("**/#courses*")
    pg.evaluate("() => new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))")
    assert not button(pg, "加入试排 机器人实验").is_visible()
    assert pending
    for route in pending:
        route.continue_()
    pg.unroute("**/api/courses?*")
    with pg.expect_response("**/api/plan?*") as response:
        button(pg, "加入试排 机器人设计").click()
    assert response.value.ok
    expect(button(pg, "移出试排 机器人设计")).to_be_visible()
    pg.close()


def test_changed_plan_and_import_preview(browser_ctx):
    pg = browser_ctx.new_page()
    pg.goto("/#home?term=" + TERM)
    import_tables(pg, "elective")
    button(pg, "加入试排 机器人实验").click()
    expect(button(pg, "移出试排 机器人实验")).to_be_visible()
    rows = catalog(TERM, "elective").decode().splitlines()
    rows[2] = rows[2].replace("甲老师", "乙老师")
    rows[3] = rows[3].replace("课例00", "")

    def preview():
        navigate(pg, "sources")
        button(pg, "导入教务导出文件").click()
        dialog = pg.get_by_role("dialog")
        dialog.locator("input[type=file]").set_input_files(
            {"name": "changed.csv", "mimeType": "text/csv", "buffer": "\n".join(rows).encode()}
        )
        button(dialog, "导入").click()
        expect(dialog).to_contain_text("原有 28 个班，导入后 27 个班")
        expect(dialog).to_contain_text("试排受影响")
        return dialog

    def state():
        return pg.request.get("/api/state?term=" + TERM, headers=HEADERS).json()

    dialog = preview()
    verify_width(pg)
    button(dialog, "关闭").click()
    assert state()["tables"]["elective"]["count"] == 28
    assert state()["plans"][0]["teacher"] == "甲老师"
    pg.set_viewport_size({"width": 1366, "height": 820})
    dialog = preview()
    button(dialog, "确认替换").click()
    expect(dialog).not_to_be_visible()
    assert not state()["plans"] and state()["pending"][0]["reason"] == "教师有变化"
    navigate(pg, "schedule")
    button(pg, "确认新安排").click()
    expect(button(pg, "移出 机器人实验")).to_be_visible()
    assert state()["plans"][0]["teacher"] == "乙老师"
    pg.route(
        "**/api/schedule/pdf",
        lambda r: r.fulfill(
            json={
                "term": TERM,
                "entries": [{"name": "示例", "day": 1, "start": 1, "end": 2, "weeks": [1]}],
                "warnings": [],
            }
        ),
    )
    pg.locator("input[type=file]").set_input_files(
        {"name": "demo.pdf", "mimeType": "application/pdf", "buffer": b"fixture"}
    )
    button(pg, "取消预览").click()
    assert not state()["profile"]["schedule"]["entries"]
    pg.close()


def test_close_pending_preview_then_reload_changed_workspace(browser_ctx):
    pg = browser_ctx.new_page()
    pg.goto("/#home?term=" + TERM)
    navigate(pg, "sources")
    button(pg, "导入教务导出文件").click()
    dialog = pg.get_by_role("dialog")
    dialog.locator("input[type=file]").set_input_files(
        {"name": "demo.csv", "mimeType": "text/csv", "buffer": catalog(TERM, "elective")}
    )
    waiting = []

    def delay(route):
        waiting.append(route)

    pg.route("**/api/import?*", delay)
    with pg.expect_request("**/api/import?*"):
        button(dialog, "导入").click()
    button(dialog, "关闭").click()
    expect(dialog).not_to_be_visible()
    assert len(waiting) == 1 and "preview=true" in waiting[0].request.url
    result = waiting[0].fetch()
    assert result.ok and not result.json()["confirm"]
    with pg.expect_response("**/api/import?*"):
        waiting[0].fulfill(response=result)
    pg.evaluate("() => new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))")
    assert len(waiting) == 1
    assert not pg.request.get("/api/state?term=" + TERM, headers=HEADERS).json()["tables"]
    assert pg.request.post("/api/reset", headers=HEADERS, data={}).ok
    pg.evaluate("() => { location.hash='courses?kind=general&term=2026-2027-1' }")
    expect(button(pg, "连接教务系统")).to_be_visible(timeout=12000)
    pg.close()
