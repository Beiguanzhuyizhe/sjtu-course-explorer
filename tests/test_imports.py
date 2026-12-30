"""A preview can be abandoned safely and cannot be reused for other inputs."""

import asyncio
import io

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook

from explorer.api import create_app
from explorer.connectors.files import read_export

TERM = "2026-2027-2"
HEAD = "课程号,课程名称,班号,是否通识课"
A = "A1,示例一,01,是"
B = "A2,示例二,02,是"
ENDPOINT = f"/api/import?term={TERM}&kind=general&ext=csv"


def test_preview_confirm(tmp_path):
    app = create_app(tmp_path, tmp_path / "none")
    store = app.state.store

    async def run():
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1",
            headers={"X-Course-Tide": "local"},
            trust_env=False,
        ) as http:

            async def send(lines, extra=""):
                return await http.post(ENDPOINT + extra, content="\n".join([HEAD, *lines]).encode())

            assert (await send([A, B])).status_code == 200
            saved = store.version
            broken = [A, B.replace("示例二", "")]
            assert (await send(broken)).status_code == 409
            assert (await send([A])).status_code == 409
            diff = (await send(broken, "&preview=true")).json()
            assert (diff["before"], diff["after"], len(diff["removed"])) == (2, 1, 1)
            assert diff["confirm"] and "缺少课程名称" in diff["warnings"][0]
            confirm = "&confirmation=" + diff["token"]
            assert (await send([A], confirm)).status_code == 409
            assert (await send(broken, confirm + "&scoped=true")).status_code == 409
            assert store.version == saved and len(store.pair(TERM, "general").current.rows) == 2
            store.put_profile(store.profile(TERM))
            assert (await send(broken, confirm)).status_code == 409
            fresh = (await send(broken, "&preview=true")).json()
            assert (await send(broken, "&confirmation=" + fresh["token"])).status_code == 200
            current = store.pair(TERM, "general").current
            assert len(current.rows) == 1 and not current.complete
            assert (await send([], "&preview=true")).status_code == 400
            assert (await send([B], "&confirmation=" + fresh["token"])).status_code == 409
            assert store.pair(TERM, "general").current == current

    asyncio.run(run())


@pytest.mark.parametrize("ext", ["csv", "tsv", "xlsx", "xls"])
def test_file_formats(ext, monkeypatch):
    rows = [s.split(",") for s in (HEAD, A, B)]
    if ext == "xlsx":
        book = Workbook()
        for row in rows:
            book.active.append(row)
        out = io.BytesIO()
        book.save(out)
        data = out.getvalue()
    elif ext == "xls":
        from types import SimpleNamespace

        import xlrd

        sheet = SimpleNamespace(nrows=len(rows), row_values=rows.__getitem__)
        monkeypatch.setattr(
            xlrd,
            "open_workbook",
            lambda **kwargs: SimpleNamespace(
                sheet_by_index=lambda i: sheet, release_resources=lambda: None
            ),
        )
        data = b"mock"
    else:
        data = "\n".join(("\t" if ext == "tsv" else ",").join(row) for row in rows).encode()
    assert len(read_export(data, "table." + ext, TERM, "general").rows) == 2


def test_changed_workspace_rejects_stale_export_and_plan(tmp_path):
    app = create_app(tmp_path, tmp_path / "empty")
    store = app.state.store

    async def run():
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1",
            headers={"X-Course-Tide": "local"},
        ) as http:
            response = await http.post(ENDPOINT, content=f"{HEAD}\n{A}\n{B}".encode())
            version = response.json()["version"]
            store.put_profile(store.profile(TERM))
            assert (
                await http.post(f"/api/export?term={TERM}&kind=general", json={"version": version})
            ).status_code == 409
            assert (
                await http.post(
                    f"/api/plan?term={TERM}",
                    json={
                        "version": version,
                        "enabled": False,
                        "kind": "general",
                        "section": "old",
                    },
                )
            ).status_code == 409
            assert (
                await http.get(f"/api/courses?term={TERM}&kind=general&version={version}")
            ).status_code == 409
            scope = f"/api/export?term={TERM}&kind=general"
            keys = [f"({TERM})-A2-02", f"({TERM})-A1-01"]
            result = await http.post(
                scope, json={"sections": [*keys, keys[0]], "version": store.version}
            )
            assert result.status_code == 200
            import csv

            assert [
                r["教学班名称"]
                for r in csv.DictReader(io.StringIO(result.content.decode("utf-8-sig")))
            ] == keys

    asyncio.run(run())
