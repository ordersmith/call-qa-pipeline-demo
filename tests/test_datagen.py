# -*- coding: utf-8 -*-
"""Мир данных: закладки W-1..W-8, объёмы, повторная сборка детерминирована."""
import os
import glob
import shutil
import hashlib
import sqlite3
import tempfile

import pandas as pd

from datagen.generate import build_world, generate, ROOT, ASSETS, LEDGER_COLUMNS
from datagen.categories import NOT_FOUND


def _world():
    return build_world()


def _stacked_candidates(world):
    """Кандидаты ноября: стекинг + чистка (до исключений)."""
    rows = []
    for c in world["calls"]:
        if not ("2026-11-01" <= c["call_datetime"] < "2026-12-01"):
            continue
        for cat, trg in c["slots"]:
            rows.append({**{k: c[k] for k in ("call_id", "branch", "operator_profile", "call_datetime")},
                         "Тип нарушения": cat, "Триггер нарушения": trg})
    st = pd.DataFrame(rows)
    st = st[(st["Тип нарушения"] != "") & (st["Тип нарушения"] != NOT_FOUND)]
    st = st[pd.to_datetime(st["call_datetime"]) >= pd.Timestamp("2026-11-01")]
    st["key"] = st["call_id"].astype(str) + st["Тип нарушения"]
    return st



def test_volumes():
    w = _world()
    branches = [b[0] for b in w["branches"]]
    assert len(branches) == 12
    assert len({b[0] for b in w["branches"]}) == 12
    assert len(w["operators"]) == 90
    assert len(w["roster"]) == 5
    nov = [c for c in w["calls"] if c["call_datetime"] >= "2026-11-01"]
    oct_ = [c for c in w["calls"] if c["call_datetime"] < "2026-11-01"]
    assert len(nov) >= 8900
    assert 1900 <= len(oct_) <= 2100


def test_w1_new_branch_three_detections():
    w = _world()
    calls = {c["call_id"]: c for c in w["calls"]}
    w1 = calls[w["bookmarks"]["W-1"]]
    assert w1["branch"] == "Сургут"
    assert w1["call_status"] == "Завершен"
    cats = {cat for cat, _ in w1["slots"]}
    assert len(cats) == 3
    # новый филиал отсутствует в справочнике
    dict_branches = {b[0] for b in w["branches"] if not b[3]}
    assert w1["branch"] not in dict_branches


def test_w2_duplicate_slots():
    w = _world()
    calls = {c["call_id"]: c for c in w["calls"]}
    slots = calls[w["bookmarks"]["W-2"]]["slots"]
    assert slots[0] == slots[1]          # одинаковый call_id + категория в двух слотах
    st = _stacked_candidates(w)
    keys = st[st["call_id"] == w["bookmarks"]["W-2"]]["key"]
    assert keys.nunique() == 1           # после дедупа — одна строка


def test_w3_trainee_excluded():
    w = _world()
    calls = {c["call_id"]: c for c in w["calls"]}
    w3 = calls[w["bookmarks"]["W-3"]]
    assert w3["operator_profile"] == "стажёр"
    assert len(w3["slots"]) >= 1


def test_w4_not_found_slot():
    w = _world()
    calls = {c["call_id"]: c for c in w["calls"]}
    w4 = calls[w["bookmarks"]["W-4"]]
    assert w4["slots"][0][0] == NOT_FOUND
    st = _stacked_candidates(w)
    assert w["bookmarks"]["W-4"] not in set(st["call_id"])   # срезается чисткой


def test_w5_in_completed_audits():
    w = _world()
    call_id, cat = w["w5_key"]
    rows = [(int(r["ID звонка"]), r["Категория нарушения"]) for _, r in pd.DataFrame(w["completed_rows"]).iterrows()]
    assert (call_id, cat) in rows


def test_w6_in_november_sheet():
    w = _world()
    call_id, cat = w["w6_key"]
    ids = [c["call_id"] for c in w["nov_sheet"]]
    assert call_id in ids


def test_w7_hot_group_big():
    st = _stacked_candidates(_world())
    g = st.groupby(["branch", "Тип нарушения"]).size()
    assert (g >= 30).sum() >= 6          # шесть горячих групп
    assert g.max() >= 150


def test_w5_w6_distinct_and_valid():
    w = _world()
    assert w["w5_key"][0] != w["w6_key"][0]
    for cid, _ in (w["w5_key"], w["w6_key"]):
        c = {c["call_id"]: c for c in w["calls"]}[cid]
        assert c["call_status"] == "Завершен"
        assert c["operator_profile"] != "стажёр"


def test_orders_before_calls():
    w = _world()
    calls = {c["call_id"]: c["call_datetime"] for c in w["calls"]}
    for o in w["orders"]:
        assert o["order_date"] <= calls[o["call_id"]][:10]


def test_ledger_seed_columns_and_weeks():
    w = _world()
    df = pd.DataFrame(w["seed_rows"])
    assert list(df.columns) == LEDGER_COLUMNS           # «№» первым — нумерация строк
    weeks = {"2026-10-26", "2026-11-02", "2026-11-16"}
    got = {d[:10] for d in df["Дата аудита"]
           if pd.Timestamp(d).day_of_week == 0}
    assert got <= weeks


def _digest_tree(path):
    """Хэш содержимого дерева (для склада — содержимое таблиц)."""
    out = []
    for p in sorted(glob.glob(os.path.join(path, "**", "*"), recursive=True)):
        if os.path.isdir(p):
            continue
        rel = os.path.relpath(p, path)
        if rel.endswith(".db"):
            h = hashlib.sha256()
            conn = sqlite3.connect(p)
            for t in ("calls", "orders"):
                for chunk in pd.read_sql(f"SELECT * FROM {t} ORDER BY rowid", conn).to_csv(index=False).splitlines():
                    h.update(chunk.encode("utf-8"))
            conn.close()
            out.append((rel, h.hexdigest()))
        else:
            out.append((rel, hashlib.sha256(open(p, "rb").read()).hexdigest()))
    return sorted(out)


def test_rebuild_deterministic():
    """Повторная сборка в temp даёт то же содержимое таблиц и активов."""
    tmp = tempfile.mkdtemp(prefix="callqa_rebuild_")
    try:
        os.makedirs(os.path.join(tmp, "datagen"))
        generate(root=tmp)
        select = lambda tree: [(name, digest) for name, digest in tree
                               if name.endswith((".db", ".xlsx", ".csv"))]
        expected = select(_digest_tree(os.path.join(ROOT, "datagen")))
        actual = select(_digest_tree(os.path.join(tmp, "datagen")))
        assert expected == actual

    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_w8_housekeeping_fixtures():
    dataset = os.path.join(ASSETS, "housekeeping", "dataset_05_2026.csv")
    task = os.path.join(ASSETS, "housekeeping", "qa_task_15_06_2026.xlsx")
    df = pd.read_csv(dataset)
    assert len(df) == 2000
    assert pd.to_datetime(df["Дата/время звонка"]).dt.month.eq(5).all()
    assert len(pd.read_excel(task)) > 0
