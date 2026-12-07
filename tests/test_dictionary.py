# -*- coding: utf-8 -*-
"""Справочник филиалов: новые записи, подсказки, ничего не применяется, xlsx для копипаста."""
import os
import datetime as dt

import pandas as pd

from demo import dictionary as dm
from demo.config_default import load_config, resolve_path


def _merged_with_new_branch():
    cfg = load_config()
    directory = dm.load_dictionary(cfg)
    data = pd.DataFrame({
        "call_id": [200001, 200002, 200003],
        "branch": ["Тула", "Сургут", "Тула"],
        "call_status": ["Завершен"] * 3,
    })
    merged = dm.merge_dictionary(data, directory)
    return cfg, directory, merged


def test_new_branch_report():
    cfg, directory, merged = _merged_with_new_branch()
    report = dm.build_missing_report(merged, directory, fuzzy=True)
    assert not report["ok"]
    np = report["new_pairs"]
    assert list(np["branch"]) == ["Сургут"]
    # report/type пустые — заполняет оператор
    assert (np["branch_report"] == "").all()
    assert (np["branch_type"] == "").all()
    # подсказки не пустые
    assert len(np["подсказка_branch_report"]) == 1
    assert list(np.columns[:3]) == ["branch", "branch_report", "branch_type"]


def test_nothing_applied_automatically():
    cfg, directory, merged = _merged_with_new_branch()
    before = directory.copy()
    dm.build_missing_report(merged, directory, fuzzy=True)
    assert directory.equals(before)          # справочник не изменился
    # в merged у нового филиала по-прежнему нет отчётного имени
    assert merged.loc[merged["branch"] == "Сургут", "branch_report"].isna().all()


def test_full_dictionary_ok():
    cfg = load_config()
    directory = dm.load_dictionary(cfg)
    data = pd.DataFrame({"call_id": [1], "branch": ["Тула"], "call_status": ["Завершен"]})
    merged = dm.merge_dictionary(data, directory)
    report = dm.build_missing_report(merged, directory, fuzzy=True)
    assert report["ok"]
    assert len(report["new_pairs"]) == 0
    assert len(report["incomplete"]) == 0


def test_copy_paste_xlsx(tmp_path):
    cfg, directory, merged = _merged_with_new_branch()
    cfg["paths"]["dictionary_work_dir"] = str(tmp_path)
    report = dm.build_missing_report(merged, directory, fuzzy=True)
    out = dm.write_report_xlsx(report, cfg, "2026-11")
    assert out and os.path.exists(out)
    back = pd.read_excel(out)
    assert list(back.columns[:3]) == ["branch", "branch_report", "branch_type"]
    assert list(back["branch"]) == ["Сургут"]


def test_print_report(capsys):
    cfg, directory, merged = _merged_with_new_branch()
    report = dm.build_missing_report(merged, directory, fuzzy=True)
    dm.print_report(report, cfg)
    out = capsys.readouterr().out
    assert "ТРЕБУЕТСЯ ОБНОВЛЕНИЕ" in out
    assert "Сургут" in out
