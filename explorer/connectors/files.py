"""File import is an optional adapter, not a prerequisite for school sync."""

import csv
import io
import zipfile
from itertools import islice
from pathlib import Path

from .catalog import KEYS, clean_header, read_catalog

MAX_BYTES = 12 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLS = 140


def _matrix(content: bytes, suffix: str):
    if suffix in (".csv", ".tsv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("gb18030")
        sep = (
            "\t"
            if suffix == ".tsv" or text.split("\n")[0].count("\t") > text.split("\n")[0].count(",")
            else ","
        )
        yield from csv.reader(io.StringIO(text), delimiter=sep)
    elif suffix == ".xlsx":
        from openpyxl import load_workbook

        with zipfile.ZipFile(io.BytesIO(content)) as fp:
            if (
                sum(item.file_size for item in fp.infolist()) > 64 * 1024 * 1024
                or len(fp.infolist()) > 1500
            ):
                raise ValueError("工作簿解压后过大，请只保留开课表")
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        try:
            ws = wb.worksheets[0]
            if ws.max_column and ws.max_column > MAX_COLS:
                raise ValueError("工作簿列数过多")
            yield from ws.iter_rows(values_only=True)
        finally:
            wb.close()
    elif suffix == ".xls":
        import xlrd

        workbook = xlrd.open_workbook(file_contents=content, on_demand=True)
        try:
            sheet = workbook.sheet_by_index(0)
            for i in range(sheet.nrows):
                yield sheet.row_values(i)
        finally:
            workbook.release_resources()
    else:
        raise ValueError("支持 XLS、XLSX、CSV 或 TSV 格式")


def read_export(content: bytes, filename: str, term: str, kind: str, *, scoped: bool = False):
    if len(content) > MAX_BYTES:
        raise ValueError("请使用 12 MB 以内的开课表")
    table = iter(_matrix(content, Path(filename).suffix.lower()))
    for row in islice(table, 25):
        keys = [clean_header(k) for k in row]
        if {KEYS.get(k) for k in keys} >= {"name", "code", "section"}:
            break
    else:
        raise ValueError("首张表需包含课程号、课程名称、教学班名称或班号")

    def records():
        for i, row in enumerate(table):
            if i >= MAX_ROWS or len(row) > MAX_COLS:
                raise ValueError("开课表过大，请缩小导出范围")
            yield {k: v for k, v in zip(keys, row, strict=False) if k in KEYS}

    return read_catalog(records(), term, kind, "教务导出", scoped=scoped)
