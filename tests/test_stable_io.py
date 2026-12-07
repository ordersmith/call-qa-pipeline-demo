# -*- coding: utf-8 -*-
"""Детерминированная запись: байты совпадают, метаданные фиксированы, замена атомарна."""
import io
import os
import zipfile
import hashlib
import datetime as dt

import pandas as pd
from openpyxl import Workbook, load_workbook

from demo.stable_io import (
    stabilize_xlsx_bytes, save_workbook, write_csv, atomic_write_bytes, write_zip,
)

# SHA-256 эталонной книги (см. _sample_workbook); при изменении содержимого обновить.
PINNED_SHA = "eee19781654c10ddc3ba9cd63069d15bb5ff20779b7ad3349144b0e1e0f8a621"


def _sample_workbook():
    wb = Workbook()
    ws = wb.active
    ws.title = "лист1"
    ws.append(["Логин", "ID", "Категория"])
    ws.append(["PetrovaIM", 1001, "Грубость"])
    return wb


def test_two_saves_identical_bytes():
    b1 = stabilize_xlsx_bytes(_wb_bytes(_sample_workbook()))
    b2 = stabilize_xlsx_bytes(_wb_bytes(_sample_workbook()))
    assert b1 == b2


def _wb_bytes(wb):
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_pinned_sha():
    data = stabilize_xlsx_bytes(_wb_bytes(_sample_workbook()))
    assert hashlib.sha256(data).hexdigest() == PINNED_SHA


def test_zip_metadata_fixed():
    data = stabilize_xlsx_bytes(_wb_bytes(_sample_workbook()))
    z = zipfile.ZipFile(io.BytesIO(data))
    for info in z.infolist():
        assert info.date_time == (1980, 1, 1, 0, 0, 0)
        assert info.create_system == 3
        assert info.compress_type == zipfile.ZIP_STORED
    core = z.read("docProps/core.xml").decode("utf-8")
    assert core.count("1980-01-01T00:00:00Z") == 2  # и created, и modified
    # содержимое книги читается обратно
    wb = load_workbook(io.BytesIO(data))
    assert wb["лист1"]["A2"].value == "PetrovaIM"


def test_save_workbook_atomic(tmp_path):
    path = tmp_path / "out.xlsx"
    wb = _sample_workbook()
    assert save_workbook(wb, path) is True
    first = path.read_bytes()
    assert save_workbook(wb, path) is False       # байты не изменились -> файл не тронут
    assert path.read_bytes() == first
    assert not list(tmp_path.glob("*.tmp"))


def test_csv_lf_and_atomic(tmp_path):
    df = pd.DataFrame({"а": [1, 2], "б": ["x", "y"]})
    path = tmp_path / "out.csv"
    assert write_csv(df, path) is True
    raw = path.read_bytes()
    assert b"\r\n" not in raw
    assert raw.endswith(b"\n")
    assert write_csv(df, path) is False


def test_atomic_write_bytes(tmp_path):
    path = tmp_path / "f.bin"
    assert atomic_write_bytes(path, b"abc") is True
    assert atomic_write_bytes(path, b"abc") is False
    assert atomic_write_bytes(path, b"xyz") is True
    assert path.read_bytes() == b"xyz"


def test_write_zip_metadata(tmp_path):
    path = tmp_path / "a.zip"
    write_zip(path, [("внутри.txt", "привет".encode("utf-8"))])
    z = zipfile.ZipFile(path)
    info = z.infolist()[0]
    assert info.date_time == (1980, 1, 1, 0, 0, 0)
    assert info.create_system == 3
    assert z.read("внутри.txt") == "привет".encode("utf-8")
