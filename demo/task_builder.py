# -*- coding: utf-8 -*-
"""Отбор звонков и выдача категорий аудиторам.

Слоты разворачиваются до строк категорий, затем применяются чистка,
исключения и лимит группы. Раздача по кругу предшествует удалению дублей
и фильтру стажёров; порядок влияет на итоговую нагрузку аудиторов."""

from itertools import cycle, islice
import pandas as pd


BASE_COLS = ["call_id", "operator_name", "operator_login", "operator_profile",
             "branch", "call_datetime", "branch_type", "call_status"]

N_SLOTS = 10

NOT_FOUND = "Триггеры в записи не найдены"


COMPLETED_ID_COL = "ID звонка"
COMPLETED_CAT_COL = "Категория нарушения"


def stack_categories(merged_loc: pd.DataFrame) -> pd.DataFrame:
    """Собирает десять слотов звонка в общую таблицу категорий и триггеров."""
    parts = []
    for i in range(1, N_SLOTS + 1):
        cols = BASE_COLS + [f"type_{i}", f"trigger_{i}"]
        part = merged_loc[cols].rename(columns={
            f"type_{i}": "Тип нарушения",
            f"trigger_{i}": "Триггер нарушения",
        })
        parts.append(part)
    return pd.concat(parts)


def _norm_id(x) -> str:
    """Убирает дробную запись числового ID перед построением ключа."""
    if pd.isna(x):
        return ""
    try:
        return str(int(float(x)))
    except (ValueError, TypeError):
        return str(x).strip()


def prepare_candidates(cat_all: pd.DataFrame, period) -> pd.DataFrame:
    """Отбрасывает пустые категории и ранние звонки, добавляя ключ отбора."""
    df = cat_all[cat_all["Тип нарушения"] != NOT_FOUND]
    df = df[~df["Тип нарушения"].isna()].copy()
    df["key"] = df["call_id"].map(_norm_id) + df["Тип нарушения"].astype(str)
    df["call_datetime"] = pd.to_datetime(df["call_datetime"])
    df = df[df["call_datetime"] >= pd.Timestamp(period.month_start)]
    return df


def _find_col(df: pd.DataFrame, name: str):
    """Сопоставляет название поля с шапкой без регистра и лишних пробелов."""
    norm = " ".join(str(name).replace("\n", " ").split()).strip().lower().replace("ё", "е")
    for col in df.columns:
        if " ".join(str(col).replace("\n", " ").split()).strip().lower().replace("ё", "е") == norm:
            return col
    return None


def keys_from_frame(df: pd.DataFrame, id_header: str, cat_header: str):
    """Получает ключи звонок–категория из таблицы с вариативной шапкой."""
    if df is None or df.empty:
        return pd.Series([], dtype="object")
    id_col = _find_col(df, id_header)
    cat_col = _find_col(df, cat_header)
    if id_col is None or cat_col is None:
        return pd.Series([], dtype="object")
    ids = df[id_col].map(_norm_id)
    cats = df[cat_col].astype(str).str.strip()
    return ids + cats


def completed_keys_from_xlsx(path: str):
    """Читает ключи завершённых проверок из файла истории."""
    completed = pd.read_excel(path)
    completed[COMPLETED_ID_COL] = completed[COMPLETED_ID_COL].map(_norm_id)
    return completed[COMPLETED_ID_COL] + completed[COMPLETED_CAT_COL].astype(str).str.strip()


def sheet_keys_from_df(df: pd.DataFrame, id_header: str, cat_header: str):
    """Извлекает ключи уже выданных строк листа."""
    return keys_from_frame(df, id_header, cat_header)


def build_exclusion_keys(completed_keys, last_keys, current_keys) -> set:
    """Собирает единое множество ключей истории и двух рабочих листов."""
    all_keys = pd.concat([
        pd.Series(list(completed_keys), dtype="object"),
        pd.Series(list(last_keys), dtype="object"),
        pd.Series(list(current_keys), dtype="object"),
    ], ignore_index=True)
    return set(all_keys.dropna().drop_duplicates())


def distribute(candidates: pd.DataFrame, exclusion_keys: set,
               roster: list, rows_per_group: int,
               excluded_profile_substr: str = "стажёр") -> pd.DataFrame:
    """Исключения → лимит филиал–категория → раздача → дедуп → фильтр профиля → сортировка."""
    if not roster:
        raise ValueError("Пустой ростер: некому выдавать задание.")


    mask = candidates["key"].isin(exclusion_keys)
    filtered = candidates[~mask].copy()


    grouped = filtered.groupby(["branch", "Тип нарушения"], sort=False).head(rows_per_group).copy()
    grouped["employee"] = list(islice(cycle(roster), len(grouped)))


    result = grouped.drop_duplicates(subset=["key"])

    result = result[~result["operator_profile"].str.contains(excluded_profile_substr, na=False)]

    result = result[["employee", "call_id", "Тип нарушения"]]
    result = result.sort_values(by=["employee", "Тип нарушения"], ascending=[True, True])
    return result
