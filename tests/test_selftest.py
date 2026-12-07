# -*- coding: utf-8 -*-
"""Самопроверка мер: золотой якорь, инварианты, FAIL без записи отчётов."""
import os

from reports.selftest import selftest, seed_measures, GOLDEN, GOLD_WEEK
from reports.build_reports import load_ledger, measures, slice_period


def test_golden_matches_seed():
    """Эталонные числа совпадают с мерами по seed-истории."""
    m = seed_measures("datagen/assets/audit_ledger_seed.xlsx")
    for k, v in GOLDEN.items():
        assert m[k] == v, f"мера «{k}»: {m[k]} != эталон {v}"


def test_selftest_ok_on_seed():
    ok = selftest(_empty_like_seed(), seed_path="datagen/assets/audit_ledger_seed.xlsx")
    assert ok


def _empty_like_seed():
    from reports.ledger import read_ledger
    return load_ledger(read_ledger("datagen/assets/audit_ledger_seed.xlsx"))


def test_selftest_fails_on_wrong_golden(monkeypatch):
    import reports.selftest as st
    monkeypatch.setattr(st, "GOLDEN", {**GOLDEN, "строк": GOLDEN["строк"] + 5})
    ok = st.selftest(_empty_like_seed(), seed_path="datagen/assets/audit_ledger_seed.xlsx")
    assert not ok


def test_selftest_runs_on_ledger_df():
    """selftest на самой таблице (без seed-файла) возвращает bool и проходит на эталоне."""
    from reports.ledger import read_ledger
    df = read_ledger("datagen/assets/audit_ledger_seed.xlsx")
    ok = selftest(load_ledger(df), seed_path=None)
    assert ok is True


def test_seed_path_does_not_hide_corrupt_live_data():
    frame = _empty_like_seed().copy()
    import pandas as pd
    mask = frame["Дата аудита"].between(*map(pd.Timestamp, GOLD_WEEK))
    frame.loc[mask, "Триггер выявлен"] = "Нет"
    frame = load_ledger(frame)
    assert not selftest(frame, seed_path="datagen/assets/audit_ledger_seed.xlsx")


def test_invariants_cover_requested_order_month():
    import pandas as pd
    frame = _empty_like_seed().copy()
    extra = frame.iloc[:1].copy()
    extra["Дата заказа"] = pd.Timestamp("2026-12-10")
    # Повторный ключ вне якорной недели должен провалить декабрьский срез.
    invalid = pd.concat([frame, extra, extra], ignore_index=True)
    assert not selftest(invalid, month="2026-12")
