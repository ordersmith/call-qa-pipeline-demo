# -*- coding: utf-8 -*-
"""Склад звонков: подстановка дат, границы периода, только чтение."""
import sqlite3

import pytest

from demo import warehouse
from demo.dates import resolve_period


def test_build_query_substitution():
    q = warehouse.build_query("2026-11-01", "2026-12-01")
    assert "'2026-11-01' AND '2026-12-01'" in q
    assert "<<DATE_FROM>>" not in q and "<<DATE_TO>>" not in q
    assert "BETWEEN" in q


def test_fetch_november_only():
    from demo.config_default import load_config
    cfg = load_config()
    period = resolve_period(__import__("datetime").date(2026, 12, 1))
    df = warehouse.fetch_dataset(cfg, period)
    assert len(df) > 0
    d = df["call_datetime"].astype(str)
    assert (d >= "2026-11-01").all()
    assert (d < "2026-12-02").all()
    expected_cols = (["call_datetime", "call_id", "call_status", "branch",
                      "operator_name", "operator_login", "operator_profile"])
    for i in range(1, 11):
        expected_cols += [f"type_{i}", f"trigger_{i}"]
    assert list(df.columns) == expected_cols


def test_read_only():
    from demo.config_default import load_config
    cfg = load_config()
    conn = warehouse.connect(cfg)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("INSERT INTO calls (call_id) VALUES (1)")
    conn.close()


def test_missing_warehouse(tmp_path, monkeypatch):
    from demo import config_default
    cfg = config_default.load_config()
    monkeypatch.setattr(config_default, "ROOT", str(tmp_path))
    with pytest.raises(warehouse.WarehouseUnavailable):
        warehouse.connect(cfg)
