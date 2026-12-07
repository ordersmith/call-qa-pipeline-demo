# -*- coding: utf-8 -*-
"""Ядро распределения: стекинг, чистка, ключ, исключения, head, round-robin, дедуп, фильтры."""
import datetime as dt
import os

import pandas as pd

from demo import task_builder as tb
from demo.dates import resolve_period
from demo.config_default import load_config, resolve_path

ASSET_BOARD = resolve_path("datagen/assets/qa_board.xlsx")


def _cfg_asset_board(cfg):
    import copy
    cfg = copy.deepcopy(cfg)
    cfg["sheets"] = dict(cfg["sheets"], workbook=ASSET_BOARD)
    return cfg


def _merged_loc():
    """Merged-фрейм из мира данных (ноябрь) с branch_type."""
    from datagen.generate import BRANCHES
    from demo import warehouse
    cfg = load_config()
    period = resolve_period(dt.date(2026, 12, 1))
    df = warehouse.fetch_dataset(cfg, period)
    types = {b[0]: b[2] for b in BRANCHES}
    df["branch_type"] = df["branch"].map(types)
    return cfg, df


def _candidates():
    cfg, df = _merged_loc()
    period = resolve_period(dt.date(2026, 12, 1))
    stacked = tb.stack_categories(df)
    return cfg, period, tb.prepare_candidates(stacked, period)




def test_stack_ten_slots():
    _, df = _merged_loc()
    stacked = tb.stack_categories(df)
    assert len(stacked) == len(df) * 10
    for col in tb.BASE_COLS + ["Тип нарушения", "Триггер нарушения"]:
        assert col in stacked.columns
    assert list(stacked.columns[:len(tb.BASE_COLS)]) == tb.BASE_COLS


def test_cleanup_removes_not_found_and_blank():
    _, period, cand = _candidates()
    import sqlite3
    _, df = _merged_loc()
    stacked = tb.stack_categories(df)
    assert (stacked["Тип нарушения"] == tb.NOT_FOUND).sum() > 0   # в данных такие есть
    assert cand["Тип нарушения"].ne(tb.NOT_FOUND).all()
    assert cand["Тип нарушения"].notna().all()
    # закладка W-4 срезана
    world_w4 = 200040
    assert world_w4 not in set(cand["call_id"])


def test_key_format_and_period_filter():
    _, period, cand = _candidates()
    sample = cand.iloc[0]
    assert sample["key"] == str(int(sample["call_id"])) + sample["Тип нарушения"]
    assert (cand["call_datetime"] >= pd.Timestamp(period.month_start)).all()


def test_exclusions_completed_file_and_sheets():
    """Закладки W-5 (файл выполненных) и W-6 (лист в работе) исключаются."""
    from demo import sheet_store
    cfg, period, cand = _candidates()
    completed_keys = tb.completed_keys_from_xlsx(resolve_path(cfg["paths"]["completed_audits_path"]))
    cfg = _cfg_asset_board(cfg)
    last_df = sheet_store.read_sheet(cfg, "Задание от 07.10.2026")
    cur_df = sheet_store.read_sheet(cfg, "Задание от 09.12.2026")
    id_header = cfg["sheets"]["column_map"]["call_id"]
    cat_header = cfg["sheets"]["column_map"]["Тип нарушения"]
    last_keys = tb.sheet_keys_from_df(last_df, id_header, cat_header)
    current_keys = tb.sheet_keys_from_df(cur_df, id_header, cat_header)
    exclusion = tb.build_exclusion_keys(completed_keys, last_keys, current_keys)

    # закладки: W-5 в файле выполненных, W-6 в ноябрьском листе (номера из datagen)
    from datagen.generate import build_world
    world = build_world()
    w5_id, w5_cat = world["w5_key"]
    w6_id, w6_cat = world["w6_key"]
    assert str(w5_id) + w5_cat in exclusion
    assert str(w6_id) + w6_cat in exclusion
    # обе закладки — реальные кандидаты до исключения
    assert str(w5_id) + w5_cat in set(cand["key"])
    assert str(w6_id) + w6_cat in set(cand["key"])


def test_distribute_full_pipeline():
    """Полный прогон ядра: исключения, head(20), round-robin, дедуп, фильтр профиля."""
    from demo import sheet_store
    cfg, period, cand = _candidates()
    world = build_world_simple()
    w2_id, w3_id, w1_id = world["W-2"], world["W-3"], world["W-1"]

    cfg = _cfg_asset_board(cfg)
    completed_keys = tb.completed_keys_from_xlsx(resolve_path(cfg["paths"]["completed_audits_path"]))
    last_df = sheet_store.read_sheet(cfg, "Задание от 07.10.2026")
    cur_df = sheet_store.read_sheet(cfg, "Задание от 09.12.2026")
    id_header = cfg["sheets"]["column_map"]["call_id"]
    cat_header = cfg["sheets"]["column_map"]["Тип нарушения"]
    exclusion = tb.build_exclusion_keys(
        completed_keys,
        tb.sheet_keys_from_df(last_df, id_header, cat_header),
        tb.sheet_keys_from_df(cur_df, id_header, cat_header))

    roster = cfg["task_generation"]["roster"]
    result = tb.distribute(cand, exclusion, roster, cfg["task_generation"]["rows_per_group"])

    assert list(result.columns) == ["employee", "call_id", "Тип нарушения"]
    # сортировка: стабильная пересортировка уже отсортированного не меняет порядок
    assert (result.sort_values(["employee", "Тип нарушения"], ascending=[True, True],
                               kind="mergesort").reset_index(drop=True).equals(result.reset_index(drop=True)))
    # W-1 дал 3 строки
    assert (result["call_id"] == w1_id).sum() == 3
    # W-2 дедуп: 1 строка
    assert (result["call_id"] == w2_id).sum() == 1
    # W-3 стажёр отсутствует
    assert w3_id not in set(result["call_id"])
    # ростер round-robin: все активные получили строки
    assert set(result["employee"]) == set(roster)
    # head(20): не более 20 строк на (филиал, категория)... в результате филиала нет;
    # проверяем по полной группе кандидатов: их больше 20, в задание ушло не больше 20
    grouped = cand[~cand["key"].isin(exclusion)].groupby(["branch", "Тип нарушения"]).size()
    assert grouped.max() > 20


def build_world_simple():
    from datagen.generate import build_world
    return build_world()["bookmarks"]


def test_head_limit_per_group():
    """Проверка W-7: горячая группа даёт ровно 20 строк на филиал x категорию."""
    from demo import sheet_store
    cfg, period, cand = _candidates()
    cfg = _cfg_asset_board(cfg)
    completed_keys = tb.completed_keys_from_xlsx(resolve_path(cfg["paths"]["completed_audits_path"]))
    last_df = sheet_store.read_sheet(cfg, "Задание от 07.10.2026")
    cur_df = sheet_store.read_sheet(cfg, "Задание от 09.12.2026")
    id_header = cfg["sheets"]["column_map"]["call_id"]
    cat_header = cfg["sheets"]["column_map"]["Тип нарушения"]
    exclusion = tb.build_exclusion_keys(
        completed_keys,
        tb.sheet_keys_from_df(last_df, id_header, cat_header),
        tb.sheet_keys_from_df(cur_df, id_header, cat_header))
    roster = cfg["task_generation"]["roster"]
    result = tb.distribute(cand, exclusion, roster, 20)
    # вернём филиал к строкам результата через кандидатов
    merged = result.merge(cand[["call_id", "Тип нарушения", "branch"]].drop_duplicates(),
                          on=["call_id", "Тип нарушения"], how="left")
    counts = merged.groupby(["branch", "Тип нарушения"]).size()
    assert (counts <= 20).all()
    # горячая группа (Тула, удержание): кандидатов после исключений > 20, в задании <= 20
    hot_cands = cand[~cand["key"].isin(exclusion)]
    hot_in_cands = int(hot_cands.groupby(["branch", "Тип нарушения"]).size()[
        ("Тула", "Некорректное удержание (hold)")])
    hot_in_task = int(counts.get(("Тула", "Некорректное удержание (hold)"), 0))
    assert hot_in_cands > 20
    assert 0 < hot_in_task <= 20


def test_empty_roster_raises():
    _, period, cand = _candidates()
    import pytest
    with pytest.raises(ValueError):
        tb.distribute(cand.head(10), set(), [], 20)
