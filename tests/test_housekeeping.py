# -*- coding: utf-8 -*-
"""Хозяйство: побайтовый гейт (2 исхода), архив заданий, retention, разбор имён."""
import os
import shutil
import datetime as dt

import pandas as pd

from demo import housekeeping as hk


def _cfg_for(tmp, keep=2, after=2, retention=6):
    return {
        "paths": {
            "bi_dir": str(tmp / "bi"),
            "tasks_dir": str(tmp / "tasks"),
            "tasks_archive_dir": str(tmp / "tasks_archive"),
        },
        "housekeeping": {
            "dataset_keep_months": keep,
            "task_archive_after_months": after,
            "task_archive_retention_months": retention,
        },
    }


def _make_csv(path, rows=50):
    df = pd.DataFrame({
        "Дата/время звонка": [f"2026-05-{1 + i % 27:02d} 10:00:00" for i in range(rows)],
        "ID звонка": list(range(700000, 700000 + rows)),
        "Филиал": ["Тула"] * rows,
        "Тип нарушения": ["Грубая интонация" if i % 7 == 0 else "" for i in range(rows)],
        "Триггер нарушения": ["слушайте" if i % 7 == 0 else "" for i in range(rows)],
    })
    os.makedirs(os.path.dirname(path), exist_ok=True)
    from demo.stable_io import write_csv
    write_csv(df, path)
    return path


# ---------------------------------------------------------------- разбор имён
def test_parse_dataset_name():
    assert hk.parse_dataset_name("dataset_11_2026.csv") == (2026, 11)
    assert hk.parse_dataset_name("dataset_05_2026.csv") == (2026, 5)
    assert hk.parse_dataset_name("other_05_2026.csv") is None
    assert hk.parse_dataset_name("dataset_05_2026.parquet") is None


def test_parse_task_name():
    assert hk.parse_task_name("qa_task_01_12_2026.xlsx") == dt.date(2026, 12, 1)
    assert hk.parse_task_name("qa_task_15_06_2026.xlsx") == dt.date(2026, 6, 15)
    assert hk.parse_task_name("task_15_06_2026.xlsx") is None


def test_parse_archive_zip_name():
    assert hk.parse_archive_zip_name("tasks_2026-06.zip") == (2026, 6)
    assert hk.parse_archive_zip_name("backup_2026-06.zip") is None


def test_months_between():
    assert hk.months_between(2026, 12, 2026, 5) == 7
    assert hk.months_between(2026, 12, 2026, 6) == 6
    assert hk.months_between(2026, 12, 2027, 1) == -1


# ---------------------------------------------------------------- побайтовый гейт
def test_gate_ok_csv_removed_parquet_alive(tmp_path):
    """Round-trip совпал -> CSV удалён, Parquet жив."""
    csv_path = _make_csv(str(tmp_path / "bi" / "dataset_05_2026.csv"))
    cfg = _cfg_for(tmp_path)
    hk.repack_old_datasets(cfg, 2026, 11)
    assert not os.path.exists(csv_path)
    pq = csv_path.replace(".csv", ".parquet")
    assert os.path.exists(pq)
    # проверим содержимое: parquet читается, все колонки как текст
    df = pd.read_parquet(pq)
    assert len(df) == 50
    assert all(pd.api.types.is_string_dtype(t) for t in df.dtypes)


def test_gate_fail_parquet_removed_csv_alive(tmp_path, monkeypatch):
    """Сверка не прошла -> Parquet удалён, CSV жив (данные не теряются)."""
    csv_path = _make_csv(str(tmp_path / "bi" / "dataset_05_2026.csv"))
    monkeypatch.setattr(hk, "verify_parquet_matches_csv", lambda *a, **k: False)
    cfg = _cfg_for(tmp_path)
    hk.repack_old_datasets(cfg, 2026, 11)
    assert os.path.exists(csv_path)                    # CSV жив
    assert not os.path.exists(csv_path.replace(".csv", ".parquet"))  # parquet удалён


# ---------------------------------------------------------------- архив заданий
def _make_task(path):
    from openpyxl import Workbook
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.append(["Логин аудитора", "ID звонка", "Категория нарушения"])
    ws.append(["PetrovaIM", 90001, "Грубая интонация"])
    wb.save(path)


def test_archive_task_and_retention(tmp_path):
    tasks = tmp_path / "tasks"
    archives = tmp_path / "tasks_archive"
    _make_task(str(tasks / "qa_task_15_06_2026.xlsx"))          # возраст 5 мес -> архив
    _make_task(str(tasks / "qa_task_01_11_2026.xlsx"))          # возраст 1 мес -> свежее
    os.makedirs(archives, exist_ok=True)
    # старый архив 2025-05 (возраст 19 мес > retention 6) -> удалить
    from demo.stable_io import write_zip
    write_zip(str(archives / "tasks_2025-05.zip"), [("old", b"x")])

    cfg = _cfg_for(tmp_path)
    hk.archive_old_tasks(cfg, dt.date(2026, 12, 1))

    assert not os.path.exists(tasks / "qa_task_15_06_2026.xlsx")
    assert os.path.exists(tasks / "qa_task_01_11_2026.xlsx")
    assert os.path.exists(archives / "tasks_2026-06.zip")
    from demo.stable_io import zip_contains
    assert zip_contains(str(archives / "tasks_2026-06.zip"), "qa_task_15_06_2026.xlsx")
    assert not os.path.exists(archives / "tasks_2025-05.zip")   # retention
