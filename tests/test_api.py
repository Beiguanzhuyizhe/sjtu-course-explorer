"""Run real HTTP requests in memory. No SJTU login or API key is required."""

import asyncio
import csv
import io

from httpx import ASGITransport, AsyncClient

from explorer.api import create_app
from explorer.connectors.deepseek import anonymize
from explorer.domain.model import Listing, Review


def client(app):
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://127.0.0.1:9333",
        headers={"X-Course-Tide": "local"},
        trust_env=False,
    )


TERM = "2026-2027-2"
LAST = "2025-2026-2"
KIND = "elective"
SERIES = f"term={TERM}&kind={KIND}"
PICK = {"section": f"({TERM})-TEST1120-01", "kind": "elective"}


def export_rows(term, n):
    return (
        "课程号,课程名称,教学班,任课教师,上课时间,选课人数,课程性质,学分,备注\n"
        f"TEST1120,造型艺术实践-油画,({term})-TEST1120-01,吴同学,星期二第9-10节{{1-9周(单)}},{n},公共选修课,2,=1+2\n"
        f"TEST1121,器乐赏析,({term})-TEST1121-01,范同学,星期五第9-10节{{1-9周}},{n},公共选修课,2,\n"
    ).encode()


def test_api(tmp_path):
    async def run():
        app = create_app(tmp_path, tmp_path / "no-ui")
        async with client(app) as http:

            async def post(path, **kw):
                resp = await http.post("/api/" + path, **kw)
                assert resp.status_code == 200, (path, resp.text)
                return resp.json()

            for previous, term, n in ((False, TERM, 17), (True, LAST, 52)):
                ret = await post(
                    f"import?{SERIES}&ext=csv&previous={previous}", content=export_rows(term, n)
                )
                assert ret["tables"][KIND]["count"] == 2
            wrong = await http.post(f"/api/import?{SERIES}&ext=csv", content=export_rows(LAST, 42))
            assert wrong.status_code == 400
            assert (await http.get(f"/api/courses?term={LAST}&kind=elective")).json() == []

            def listing(i, t, name):
                return Listing(
                    id=i,
                    code="TEST1120",
                    title=name,
                    teacher=t,
                    rating=4.8,
                    count=3,
                    reviews=[
                        Review(
                            id=x,
                            text=f"这门课讲授得条理分明，课堂会现场绘画。作业需要两个小时。体验{x}",
                        )
                        for x in [1, 2, 3]
                    ],
                )

            app.state.store.save_listings(
                [listing(4, "吴同学", "造型艺术实践-油画"), listing(5, "路人", "器乐赏析")]
            )
            await post("interests?term=" + TERM, json={"text": "美术"})
            data = (await http.get("/api/courses?" + SERIES)).json()
            assert len(data) == 2 and data[0]["rating"] == 4.8 and data[1]["rating"] is None
            assert data[0]["seats"]["free"] == 38 and data[0]["tags"] == ["美术"]
            await post(
                "schedule?term=" + TERM,
                json={
                    "term": TERM,
                    "entries": [{"name": "实验", "day": 2, "start": 9, "end": 10, "weeks": [1, 3]}],
                },
            )
            report = await post("plan?term=" + TERM, json={**PICK, "enabled": True})
            assert len(report["plans"]) == 1
            data = (await http.get("/api/courses?" + SERIES)).json()
            assert data[0]["status"] == "conflict" and data[0]["planned"]
            assert len((await post("detail?term=" + TERM, json=PICK))["digest"]["highlights"]) == 3
            export = await http.post("/api/export?" + SERIES, json={"sections": [PICK["section"]]})
            matrix = list(csv.reader(io.StringIO(export.content.decode("utf-8-sig"))))
            assert len(matrix) == 2 and len(matrix[0]) == len(matrix[1]) and "'=1+2" in matrix[1]
            assert "https://course.sjtu.plus/course/4" in matrix[1]
            await post("key", json={"key": "test-only-12345678"})
            assert "test-only" not in (await http.get("/api/status")).text
            other = create_app(tmp_path / "other", tmp_path / "other-ui")
            assert not other.state.store.terms() and not other.state.store.listings()
            app.state.connection.status.mismatch = True
            assert (await http.get("/api/courses?" + SERIES)).status_code == 409
            await post("reset")
            assert not app.state.store.listings()
            assert (await http.get("/api/courses?" + SERIES)).json() == []
            assert not (await http.get("/api/status")).json()["ai"]

    asyncio.run(run())


def test_local_boundary(tmp_path):
    async def run():
        async with client(create_app(tmp_path)) as http:
            assert (
                await http.get("/api/status", headers={"Host": "malicious.example"})
            ).status_code == 403
            assert (
                await http.get("/api/status", headers={"Origin": "https://bad.example"})
            ).status_code == 403
            assert (
                await http.get("/api/status", headers={"Sec-Fetch-Site": "cross-site"})
            ).status_code == 403
            assert (await http.get("/api/status", headers={"X-Course-Tide": ""})).status_code == 403
            assert (await http.post("/api/schedule/pdf", content=b"bad")).status_code == 400
            assert (
                await http.post("/api/sync", json={"term": TERM, "kinds": ["elective"]})
            ).status_code == 400
            assert (await http.get("/api/state?term=2026-2028-2")).status_code == 422
            assert (await http.get("/api/courses?term=2026-2027-2&kind=all")).status_code == 422

    asyncio.run(run())


def test_stale_tab_after_reset(tmp_path):
    async def run():
        async with client(create_app(tmp_path)) as http:
            before = (await http.get("/api/status")).json()["generation"]
            assert (await http.post("/api/reset")).status_code == 200
            stale = {"X-Course-Tide-Generation": before}
            after = (await http.get("/api/status", headers=stale)).json()["generation"]
            assert before != after
            assert (
                await http.post("/api/interests?term=" + TERM, headers=stale, json={"text": "文学"})
            ).status_code == 409
            assert not (await http.get("/api/state?term=" + TERM)).json()["profile"]["interests"][
                "text"
            ]

    asyncio.run(run())


def test_deidentification():
    for s in ("person@sjtu.edu.cn", "123456789", "https://anywhere.example", "sk-1234567890ab"):
        assert s not in anonymize("备注" + s)
