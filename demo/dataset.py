# -*- coding: utf-8 -*-
"""BI-выгрузка звонков с русскими заголовками и десятью слотами категорий.

CSV записывается атомарно с переводами строк LF; названия полей
согласованы с подсчётом месячной статистики и обратной сборкой Parquet."""

from demo.stable_io import write_csv


BI_COLUMNS = [
    "call_datetime", "call_id", "branch_type", "branch", "branch_report",
    "operator_name", "operator_profile",
    "type_1", "trigger_1", "type_2", "trigger_2",
    "type_3", "trigger_3", "type_4", "trigger_4",
    "type_5", "trigger_5", "type_6", "trigger_6",
    "type_7", "trigger_7", "type_8", "trigger_8",
    "type_9", "trigger_9", "type_10", "trigger_10",
]


BI_RENAME = {
    "call_datetime": "Дата/время звонка",
    "call_id": "ID звонка",
    "branch_type": "Тип филиала",
    "branch": "Филиал",
    "branch_report": "Филиал_Отчёт",
    "operator_name": "ФИО оператора",
    "operator_profile": "Должность оператора",
    "type_1": "Тип нарушения",           "trigger_1": "Триггер нарушения",
    "type_2": "Тип нарушения 1",          "trigger_2": "Триггер нарушения 1",
    "type_3": "Тип нарушения 2",          "trigger_3": "Триггер нарушения 2",
    "type_4": "Тип нарушения 3",          "trigger_4": "Триггер нарушения 3",
    "type_5": "Тип нарушения 4",          "trigger_5": "Триггер нарушения 4",
    "type_6": "Тип нарушения 5",          "trigger_6": "Триггер нарушения 5",
    "type_7": "Тип нарушения 6",          "trigger_7": "Триггер нарушения 6",
    "type_8": "Тип нарушения 7",          "trigger_8": "Триггер нарушения 7",
    "type_9": "Тип нарушения 8",          "trigger_9": "Триггер нарушения 8",
    "type_10": "Тип нарушения 9",         "trigger_10": "Триггер нарушения 9",
}


def write_bi_dataset(merged_loc, out_path: str):
    """Формирует поля BI и сохраняет CSV; результат содержит число строк и путь."""
    bi = merged_loc[BI_COLUMNS].copy()
    bi.rename(columns=BI_RENAME, inplace=True)
    write_csv(bi, out_path)
    return len(bi), out_path
