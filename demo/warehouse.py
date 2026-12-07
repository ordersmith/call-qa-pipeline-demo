# -*- coding: utf-8 -*-
"""Чтение звонков из SQLite-склада для месячных заданий.

SQL разворачивает десять слотов и заменяет пустые значения на NULL.
Границы периода передаются явно; URI mode=ro защищает склад от записи."""

import os
import sqlite3

import pandas as pd


class WarehouseUnavailable(RuntimeError):
    """Ошибка доступа к файлу склада или соединению SQLite."""


SQL_TEMPLATE = """
SELECT
    call_datetime,
    call_id,
    call_status,
    branch,
    operator_name,
    operator_login,
    operator_profile,
    nullIf(check_type_1, '')   AS type_1,  nullIf(check_trigger_1, '') AS trigger_1,
    nullIf(check_type_2, '')   AS type_2,  nullIf(check_trigger_2, '') AS trigger_2,
    nullIf(check_type_3, '')   AS type_3,  nullIf(check_trigger_3, '') AS trigger_3,
    nullIf(check_type_4, '')   AS type_4,  nullIf(check_trigger_4, '') AS trigger_4,
    nullIf(check_type_5, '')   AS type_5,  nullIf(check_trigger_5, '') AS trigger_5,
    nullIf(check_type_6, '')   AS type_6,  nullIf(check_trigger_6, '') AS trigger_6,
    nullIf(check_type_7, '')   AS type_7,  nullIf(check_trigger_7, '') AS trigger_7,
    nullIf(check_type_8, '')   AS type_8,  nullIf(check_trigger_8, '') AS trigger_8,
    nullIf(check_type_9, '')   AS type_9,  nullIf(check_trigger_9, '') AS trigger_9,
    nullIf(check_type_10, '')  AS type_10,  nullIf(check_trigger_10, '') AS trigger_10
FROM calls
WHERE call_datetime BETWEEN '<<DATE_FROM>>' AND '<<DATE_TO>>'
ORDER BY call_id
"""


def build_query(date_from: str, date_to: str) -> str:
    """Формирует запрос звонков с заданными границами периода."""
    return (SQL_TEMPLATE
            .replace("<<DATE_FROM>>", date_from)
            .replace("<<DATE_TO>>", date_to))


def connect(cfg):
    """Проверяет файл склада и открывает соединение с запретом записи."""
    path = os.path.abspath(os.path.join(_root(), cfg["warehouse"]["db_path"]))
    if not os.path.exists(path):
        raise WarehouseUnavailable(
            "Нет связи со складом звонков: файл не найден -> "
            f"{os.path.relpath(path, _root())}\n"
            "        Склад открывается только на чтение; подготовь данные и повтори запуск."
        )
    uri = "file:" + path.replace("\\", "/") + "?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.execute("SELECT 1")
    except sqlite3.Error as e:
        raise WarehouseUnavailable(
            "Нет связи со складом звонков.\n"
            "        Техническая деталь: " + type(e).__name__ + ": " + str(e)
        ) from e
    return conn


def _root() -> str:
    from demo.config_default import repo_root
    return repo_root()


def fetch_dataset(cfg, period, conn=None) -> pd.DataFrame:
    """Читает звонки периода, предоставляя десять пар type_i и trigger_i."""
    own_conn = conn is None
    if own_conn:
        conn = connect(cfg)
    try:
        sql = build_query(period.between_from, period.between_to)
        df = pd.read_sql_query(sql, conn)
    finally:
        if own_conn:
            conn.close()

    return df


if __name__ == "__main__":

    q = build_query("2026-11-01", "2026-12-01")
    line = [l for l in q.splitlines() if "BETWEEN" in l][0].strip()
    print("Подстановка дат ->", line)
    assert "'2026-11-01' AND '2026-12-01'" in q
    print("OK")
