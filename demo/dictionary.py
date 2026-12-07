# -*- coding: utf-8 -*-
"""Сопоставление филиалов склада с отчётными названиями и типами.

Новые и незаполненные записи блокируют выдачу заданий. Нечёткие
совпадения используются только как подсказки для ручного заполнения."""

import os

import pandas as pd

import demo.progress as pr
from demo.config_default import resolve_path
from demo.stable_io import save_workbook


DICT_KEY = "branch"
DICT_FIELDS = ["branch", "branch_report", "branch_type"]


def load_dictionary(cfg) -> pd.DataFrame:
    """Загружает настроенный лист справочника филиалов."""
    path = resolve_path(cfg["paths"]["dictionary_path"])
    sheet = cfg["paths"].get("dictionary_sheet", "branches")
    return pd.read_excel(path, sheet_name=sheet)


def merge_dictionary(data_df: pd.DataFrame, directory: pd.DataFrame) -> pd.DataFrame:
    """Дополняет звонки отчётными названиями и типами по ключу филиала."""
    data_df = data_df.copy()
    data_df[DICT_KEY] = data_df[DICT_KEY]
    merged = pd.merge(
        data_df,
        directory[[DICT_KEY, "branch_report", "branch_type"]],
        how="left", on=DICT_KEY,
    )
    return merged


def _fuzzy_suggest(values, choices, choice_to_report):
    """Подбирает подсказки отчётных значений и оценки похожести ключей."""
    try:
        from rapidfuzz import process, fuzz
    except ImportError:
        return [""] * len(values), [None] * len(values)
    sugg, scores = [], []
    choices = list(choices)
    for v in values:
        if not choices or not isinstance(v, str):
            sugg.append(""); scores.append(None); continue
        best = process.extractOne(v, choices, scorer=fuzz.WRatio)
        if best:
            match, score, _ = best
            sugg.append(choice_to_report.get(match, "")); scores.append(round(score))
        else:
            sugg.append(""); scores.append(None)
    return sugg, scores


def build_missing_report(merged: pd.DataFrame, directory: pd.DataFrame, fuzzy: bool = True):
    """Возвращает new_pairs с пустыми полями, incomplete и флаг готовности ok."""

    absent = merged[merged["branch_report"].isnull()]
    new_pairs_src = (absent[[DICT_KEY]]
                     .drop_duplicates()
                     .sort_values(DICT_KEY)
                     .reset_index(drop=True))

    new_pairs = pd.DataFrame({
        "branch": new_pairs_src["branch"],
        "branch_report": "",
        "branch_type": "",
    })

    if fuzzy and len(new_pairs_src):
        branch_map = (directory.dropna(subset=["branch_report"])
                      .drop_duplicates("branch").set_index("branch")["branch_report"].to_dict())
        type_map = (directory.dropna(subset=["branch_type"])
                    .drop_duplicates("branch").set_index("branch")["branch_type"].to_dict())
        s, sc = _fuzzy_suggest(new_pairs_src["branch"], branch_map.keys(), branch_map)
        new_pairs["подсказка_branch_report"] = s
        s2, _ = _fuzzy_suggest(new_pairs_src["branch"], type_map.keys(), type_map)
        new_pairs["подсказка_branch_type"] = s2


    report_blank = merged["branch_report"].astype(str).str.strip() == ""
    type_blank = merged["branch_type"].isnull() | (merged["branch_type"].astype(str).str.strip() == "")
    present_incomplete = merged[merged["branch_report"].notnull() & (report_blank | type_blank)]
    incomplete = (present_incomplete[["branch", "branch_report", "branch_type"]]
                  .drop_duplicates()
                  .sort_values("branch")
                  .reset_index(drop=True))

    ok = (len(new_pairs) == 0) and (len(incomplete) == 0)
    return {"new_pairs": new_pairs, "incomplete": incomplete, "ok": ok}


def _print_df(df: pd.DataFrame, max_rows: int = 40):
    with pd.option_context("display.max_rows", max_rows,
                           "display.max_colwidth", 45,
                           "display.width", 200):
        print(df.to_string(index=False))


def print_report(report: dict, cfg: dict):
    dict_path = cfg["paths"]["dictionary_path"]
    new_pairs = report["new_pairs"]
    incomplete = report["incomplete"]

    pr.rule("СПРАВОЧНИК: ТРЕБУЕТСЯ ОБНОВЛЕНИЕ")

    if len(new_pairs):
        pr.warn(f"Новых филиалов, которых нет в справочнике: {len(new_pairs)}")
        print("   Формат — как в справочнике. Заполни ПУСТЫЕ branch_report / branch_type руками.")
        if "подсказка_branch_report" in new_pairs.columns:
            print("   (колонки 'подсказка_*' — ближайшее совпадение, НЕ применяется, только помощь)")
        print()
        _print_df(new_pairs)
        print()

    if len(incomplete):
        pr.warn(f"Филиалов, которые в справочнике есть, но с пустым branch_report/branch_type: {len(incomplete)}")
        print("   Здесь править надо СУЩЕСТВУЮЩИЕ строки справочника, а не добавлять новые.")
        print()
        _print_df(incomplete)
        print()

    pr.info("Справочник для правки: " + dict_path)


def write_report_xlsx(report: dict, cfg: dict, period_tag: str) -> str:
    """Сохраняет новые и незаполненные записи в книгу для ручной правки."""
    new_pairs = report["new_pairs"]
    if not len(new_pairs):
        return ""
    out_dir = resolve_path(cfg["paths"].get("dictionary_work_dir", "output/dictionary"))
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"новые_записи_справочника_{period_tag}.xlsx")
    wb = _pairs_to_workbook(new_pairs)
    try:
        save_workbook(wb, out_path)
        return out_path
    except Exception as e:
        pr.warn(f"Не удалось записать xlsx с новыми записями: {e}")
        return ""


def _pairs_to_workbook(new_pairs: pd.DataFrame):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "branches"
    ws.append(list(new_pairs.columns))
    for _, row in new_pairs.iterrows():
        ws.append([str(row[c]) if row[c] != "" else "" for c in new_pairs.columns])
    return wb
