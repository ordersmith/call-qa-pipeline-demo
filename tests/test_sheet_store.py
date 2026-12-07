# -*- coding: utf-8 -*-
"""Листы: нормализация заголовков, якорь, идемпотентность, ломаный лист."""
import os
import tempfile

import pandas as pd
from openpyxl import Workbook, load_workbook

import demo.progress as pr
from demo import sheet_store as ss


def _cfg_with_workbook(path):
    return {
        "sheets": {
            "workbook": str(path),
            "last_sheet": "Задание от 07.10.2026",
            "current_sheet": "Задание от 09.12.2026",
            "anchor_header": "Логин аудитора",
            "column_map": {
                "employee": "Логин аудитора",
                "call_id": "ID звонка",
                "Тип нарушения": "Категория нарушения",
            },
        }
    }


def _make_book(path, sheet="Задание от 09.12.2026", headers=None, rows=()):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(headers or ss.BOARD_HEADERS)
    for row in rows:
        ws.append(row)
    wb.save(path)
    return path


def _norm_headers_test():
    # перенос строки, «ё», лишние пробелы, регистр — всё схлопывается одинаково
    assert ss._norm("Логин  аудитора ") == ss._norm("логин аудитора")
    assert ss._norm("Триггер\nвыявлен") == ss._norm("триггер выявлен")
    assert ss._norm("Ёлка") == ss._norm("елка")


def test_append_after_anchor_end_and_ragged_rows(tmp_path):
    """Дозапись после последней занятой строки якоря, в т.ч. при рваных строках."""
    path = str(tmp_path / "board.xlsx")
    headers = ["№", "Дата", "Логин аудитора", "ID звонка", "Категория нарушения"]
    rows = [
        [1, "", "PetrovaIM", 100, "Грубая интонация"],
        [2, "", "SidorovPK", 101],                     # рваная строка (нет категории)
    ]
    _make_book(path, headers=headers, rows=rows)
    cfg = _cfg_with_workbook(path)
    result = pd.DataFrame({"employee": ["SidorovPK"], "call_id": [102],
                           "Тип нарушения": ["Не названа компания"]})
    assert ss.append_task(cfg, result, pr) is True
    wb = load_workbook(path)
    ws = wb.active
    # запись в строку 4 — после последней занятой строки якоря (C3)
    assert ws["C4"].value == "SidorovPK"
    assert ws["D4"].value == "102"
    assert ws["E4"].value == "Не названа компания"


def test_already_present_skip(tmp_path):
    """Хвост листа совпал с записываемым блоком -> пропуск, файл не тронут."""
    path = str(tmp_path / "board.xlsx")
    headers = ["№", "Дата", "Логин аудитора", "ID звонка", "Категория нарушения"]
    rows = [
        [1, "", "PetrovaIM", 100, "Грубая интонация"],
        [2, "", "SidorovPK", 101, "Не названа компания"],
    ]
    _make_book(path, headers=headers, rows=rows)
    before = open(path, "rb").read()
    cfg = _cfg_with_workbook(path)
    result = pd.DataFrame({"employee": ["PetrovaIM", "SidorovPK"],
                           "call_id": [100, 101],
                           "Тип нарушения": ["Грубая интонация", "Не названа компания"]})
    assert ss.append_task(cfg, result, pr) is False
    assert open(path, "rb").read() == before


def test_missing_headers_cancel(tmp_path):
    """Нет колонки -> «Таблица СЛОМАНА», запись отменена, файл не изменён."""
    path = str(tmp_path / "board.xlsx")
    headers = ["№", "Дата", "Аудитор", "ID звонка", "Категория нарушения"]   # якорь переименован
    _make_book(path, headers=headers, rows=[[1, "", "PetrovaIM", 100, "X"]])
    before = open(path, "rb").read()
    cfg = _cfg_with_workbook(path)
    result = pd.DataFrame({"employee": ["SidorovPK"], "call_id": [102],
                           "Тип нарушения": ["Не названа компания"]})
    assert ss.append_task(cfg, result, pr) is False
    assert open(path, "rb").read() == before


def test_quirk_headers_match(tmp_path):
    """Заголовки с другим регистром и лишними пробелами находятся нормализацией."""
    path = str(tmp_path / "board.xlsx")
    headers = ["№", "дата", "логин  аудитора ", "id  звонка", "категория нарушения"]
    rows = [[1, "", "PetrovaIM", 100, "Грубая интонация"]]
    _make_book(path, headers=headers, rows=rows)
    cfg = _cfg_with_workbook(path)
    result = pd.DataFrame({"employee": ["SidorovPK"], "call_id": [102],
                           "Тип нарушения": ["Не названа компания"]})
    assert ss.append_task(cfg, result, pr) is True
    wb = load_workbook(path)
    ws = wb.active
    assert ws["C3"].value == "SidorovPK"
    assert str(ws["D3"].value) == "102"


def test_plan_append_pure_function():
    values = [
        ["№", "Дата", "Логин Аудитора", "ID Звонка", "Категория нарушения"],
        [1, "", "PetrovaIM", "100", "X"],
        [2, "", "", "", ""],                       # пустая строка в якоре не мешает
        [3, "", "SidorovPK", "101", "Y"],
    ]
    targets = {"employee": "Логин аудитора", "call_id": "ID звонка",
               "Тип нарушения": "Категория нарушения"}
    new_rows = [["KuznetsovaAV", "102", "Z"]]
    plan = ss.plan_append(values, targets, new_rows)
    assert plan["ok"]
    assert plan["last_filled"] == 4
    assert plan["start_row"] == 5 and plan["end_row"] == 5
    assert plan["ranges"][0]["range"] == "C5:C5"


def test_empty_task_nothing_to_write(tmp_path):
    path = str(tmp_path / "board.xlsx")
    _make_book(path)
    cfg = _cfg_with_workbook(path)
    result = pd.DataFrame({"employee": [], "call_id": [], "Тип нарушения": []})
    assert ss.append_task(cfg, result, pr) is False


def test_ensure_sheet_creates_headers(tmp_path):
    path = str(tmp_path / "board.xlsx")
    _make_book(path)
    cfg = _cfg_with_workbook(path)
    ss.XlsxBackend(cfg).ensure_sheet("Задание от 07.12.2026")
    wb = load_workbook(path)
    assert "Задание от 07.12.2026" in wb.sheetnames
    ws = wb["Задание от 07.12.2026"]
    assert ws["A1"].value == "№"
    assert ws["C1"].value == "Логин аудитора"
