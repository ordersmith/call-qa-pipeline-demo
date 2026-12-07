# -*- coding: utf-8 -*-
"""Накопительная таблица: гейты, резерв, дозапись, нумерация."""
import os
import glob
import shutil
import datetime as dt

import pandas as pd

from reports.ledger import (
    LEDGER_COLUMNS, row_keys, norm_id, read_ledger, make_backup,
    append_to_ledger,
)


def _ledger_file(tmp):
    path = str(tmp / "audit_ledger.xlsx")
    df = pd.DataFrame(columns=LEDGER_COLUMNS)
    df["№"] = range(1, 4)
    df.loc[0] = [1, "2026-11-18", "PetrovaIM", 300001, "Грубая интонация",
                 "Да", "Полный", "слушайте", "Да", "", "верно", "", "05:00",
                 "оператор", "2026-11-16"]
    df.loc[1] = [2, "2026-11-18", "SidorovPK", 300002, "Не названа компания",
                 "Нет", "Полный", "", "Нет", "", "верно", "", "",
                 "оператор", "2026-11-16"]
    df.loc[2] = [3, "2026-10-29", "PetrovaIM", 100005, "Сотрудник не представился",
                 "Да", "Частичный", "меня зовут", "Нет", "", "неверно", "", "",
                 "клиент", "2026-10-27"]
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "ledger"
    ws.append(LEDGER_COLUMNS)
    for _, rec in df.iterrows():
        ws.append(list(rec))
    wb.save(path)
    return path


def _zad_week(ids=(300003, 300004)):
    return pd.DataFrame({
        "№": [None, None],
        "Дата аудита": ["2026-11-18", "2026-11-19"],
        "Логин аудитора": ["KuznetsovaAV", "BelyaevaES"],
        "ID звонка": list(ids),
        "Категория нарушения": ["Не названа компания", "Грубая интонация"],
        "Триггер выявлен": ["Да", "Да"],
        "Вид присутствия": ["Полный", "Полный"],
        "Триггер": ["компания", "слушайте"],
        "Контекст триггера": ["Да", "Да"],
        "Комментарий": ["", ""],
        "Техническое срабатывание": ["верно", "верно"],
        "Слово, созвучное с триггером": ["", ""],
        "Тайм-код триггера": ["03:10", "07:22"],
        "Сторона триггера": ["оператор", "оператор"],
        "Дата заказа": ["2026-11-15", "2026-11-16"],
    })


def test_row_keys_id_normalization():
    df = pd.DataFrame({"ID звонка": ["1001", 1001.0, 1001], "Категория нарушения": ["A", "A", "A"]})
    keys = set(row_keys(df))
    assert len(keys) == 1          # «1001.0» == «1001»


def test_week_already_present_nothing_written(tmp_path):
    path = _ledger_file(tmp_path)
    before = open(path, "rb").read()
    zad = pd.DataFrame({
        "Дата аудита": ["2026-11-18"], "Логин аудитора": ["PetrovaIM"],
        "ID звонка": [300001], "Категория нарушения": ["Грубая интонация"],
        "Триггер выявлен": ["Да"], "Вид присутствия": ["Полный"], "Триггер": ["слушайте"],
        "Контекст триггера": ["Да"], "Комментарий": [""], "Техническое срабатывание": ["верно"],
        "Слово, созвучное с триггером": [""], "Тайм-код триггера": ["05:00"],
        "Сторона триггера": ["оператор"], "Дата заказа": ["2026-11-16"], "№": [None],
    })
    combined, info = append_to_ledger(zad, path, "2026-11-16", "2026-11-20",
                                      str(tmp_path / "backup"), dry=True)
    assert info["новых"] == 0
    assert open(path, "rb").read() == before
    assert not os.path.exists(tmp_path / "backup")   # резерв не создаётся


def test_new_keys_append_and_backup(tmp_path):
    path = _ledger_file(tmp_path)
    zad = _zad_week()
    combined, info = append_to_ledger(zad, path, "2026-11-23", "2026-11-27",
                                      str(tmp_path / "backup"), today=dt.date(2026, 12, 7))
    assert info["новых"] == 2
    # резерв создан до дозаписи
    backups = glob.glob(str(tmp_path / "backup" / "*резерв_от_07_12_26.zip"))
    assert len(backups) == 1
    import zipfile
    assert zipfile.ZipFile(backups[0]).namelist()[0].endswith(".csv")
    # дозапись: нумерация продолжена
    cur = read_ledger(path)
    assert len(cur) == 5
    assert list(pd.to_numeric(cur["№"])) == [1, 2, 3, 4, 5]
    assert len(combined) == 5


def test_partial_match_only_new(tmp_path):
    path = _ledger_file(tmp_path)
    zad = _zad_week(ids=(300003, 300001))   # второй ключ уже в файле
    combined, info = append_to_ledger(zad, path, "2026-11-23", "2026-11-27",
                                      str(tmp_path / "backup"), today=dt.date(2026, 12, 7))
    assert info["новых"] == 1
    assert info["уже есть"] == 1
    # резерв создан до дозаписи
    backups = glob.glob(str(tmp_path / "backup" / "*резерв_от_07_12_26.zip"))
    assert len(backups) == 1
    import zipfile
    assert zipfile.ZipFile(backups[0]).namelist()[0].endswith(".csv")
    # дозапись: нумерация продолжена
    cur = read_ledger(path)
    assert len(cur) == 4
    assert list(pd.to_numeric(cur["№"])) == [1, 2, 3, 4]
    assert len(combined) == 4


def test_safety_guard_runtime_error(tmp_path):
    """Неделя есть в файле, но ни один ключ не совпал -> RuntimeError, файл не тронут."""
    path = _ledger_file(tmp_path)
    before = open(path, "rb").read()
    zad = pd.DataFrame({
        "Дата аудита": ["2026-11-18"], "Логин аудитора": ["OrlovDN"],
        "ID звонка": [999999], "Категория нарушения": ["Совершенно другая категория"],
        "Триггер выявлен": ["Да"], "Вид присутствия": ["Полный"], "Триггер": ["x"],
        "Контекст триггера": ["Да"], "Комментарий": [""], "Техническое срабатывание": ["верно"],
        "Слово, созвучное с триггером": [""], "Тайм-код триггера": [""],
        "Сторона триггера": ["оператор"], "Дата заказа": [""], "№": [None],
    })
    import pytest
    with pytest.raises(RuntimeError):
        append_to_ledger(zad, path, "2026-11-16", "2026-11-20",
                         str(tmp_path / "backup"), dry=True)
    assert open(path, "rb").read() == before


def test_backup_rotation(tmp_path):
    path = _ledger_file(tmp_path)
    bdir = str(tmp_path / "backup")
    cur = read_ledger(path)
    for i, day in enumerate(["01_12_26", "02_12_26", "03_12_26"]):
        make_backup(cur, path, bdir, keep=2, stamp=day)
    stamps = sorted(os.path.basename(p) for p in glob.glob(os.path.join(bdir, "*.zip")))
    assert len(stamps) == 2
    assert "от_01_12_26" not in " ".join(stamps)
