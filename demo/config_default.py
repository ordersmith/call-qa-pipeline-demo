# -*- coding: utf-8 -*-
"""Параметры склада, заданий и отчётности контакт-центра.

config.json дополняет DEFAULT_CONFIG. Служебные ключи с подчёркиванием
нужны для пояснений в меню и не попадают в рабочие настройки."""

import os
import json
import copy
import datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
CONFIG_PATH = os.path.join(ROOT, "config.json")


def repo_root() -> str:
    """Возвращает базовый каталог для файлов конвейера."""
    return ROOT


def resolve_path(rel: str) -> str:
    """Привязывает путь настройки к каталогу проекта, сохраняя абсолютные пути."""
    if os.path.isabs(rel):
        return rel
    return os.path.join(ROOT, rel)


DEFAULT_CONFIG = {
    "_readme": "Настройки конвейера аудита звонков. Правь через меню настроек или руками. "
               "Ключи с '_' в начале — комментарии, они игнорируются. Пути — от корня репозитория.",

    "paths": {
        "dictionary_path":       "datagen/assets/dictionary_branches.xlsx",
        "dictionary_sheet":      "branches",
        "bi_dir":                "output/bi",
        "tasks_dir":             "output/tasks",
        "tasks_archive_dir":     "output/tasks_archive",
        "completed_audits_path": "datagen/assets/completed_audits.xlsx",
        "backup_dir":            "output/backup",
        "reports_dir":           "output/reports",
        "dictionary_work_dir":   "output/dictionary",
    },

    "warehouse": {
        "_note": "Склад звонков — SQLite, открывается только на чтение.",
        "kind": "sqlite",
        "db_path": "datagen/warehouse.db",
        "table": "calls",
        "orders_table": "orders",
        "completed_status": "Завершен",
        "excluded_branch_type": None,
    },

    "sheets": {
        "workbook":      "sheets/qa_board.xlsx",
        "last_sheet":    "Задание от 07.10.2026",
        "current_sheet": "Задание от 09.12.2026",
        "_note_sheets": "Имена листов по циклу выпуска, меняются при создании нового листа.",
        "anchor_header": "Логин аудитора",
        "data_start_row": 2,
        "column_map": {
            "_note": "какой столбец таблицы соответствует какому служебному полю",
            "employee":   "Логин аудитора",
            "call_id":    "ID звонка",
            "Тип нарушения": "Категория нарушения",
        },
        "sheet_pattern": r"^Задание от \d{2}\.\d{2}\.\d{4}$",
    },

    "task_generation": {
        "roster": ["PetrovaIM", "SidorovPK", "KuznetsovaAV", "OrlovDN", "BelyaevaES"],
        "rows_per_group": 20,
        "excluded_profile_substr": "стажёр",
        "absences": [
            {"login": "OrlovDN",   "from": "2026-12-07", "to": "2026-12-18", "reason": "отпуск"},
            {"login": "SidorovPK", "from": "2026-11-20", "to": "2026-11-24", "reason": "больничный"},
        ],
    },

    "date_logic": {
        "month_override": None,
        "run_date": "2026-12-01",
    },

    "housekeeping": {
        "_note": "Свежие датасеты остаются CSV; старше — в parquet. Задания старше N месяцев "
                 "-> в zip-архив; в архиве храним M месяцев, старше — удаляем.",
        "dataset_keep_months": 2,
        "task_archive_after_months": 2,
        "task_archive_retention_months": 6,
    },

    "reports": {
        "dyn_month": "2026-11",
        "backup_keep": 30,
        "excluded_triggers": ["автоинформатор", "голосовое меню"],
        "_note_triggers": "Служебные фразы: срабатывания по ним не считаются нарушениями.",
        "auditors": {
            "PetrovaIM":     "Петрова И. М.",
            "SidorovPK":     "Сидоров П. К.",
            "KuznetsovaAV":  "Кузнецова А. В.",
            "OrlovDN":       "Орлов Д. Н.",
            "BelyaevaES":    "Беляева Е. С.",
        },
    },

    "datagen": {
        "seed": 2026,
        "calls_per_month": 9000,
    },

    "demo": {
        "_note": "Параметры сценария run_demo.py; оверрайды в config.json не записываются.",
        "first_run": "2026-12-01",
        "second_run": {
            "today": "2026-12-07",
            "month_override": "2026-11",
            "last_sheet": "Задание от 09.12.2026",
            "current_sheet": "Задание от 07.12.2026",
        },
        "reports_today": {
            "week1": "2026-12-07",
            "week2": "2026-12-14",
        },
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Дополняет вложенные параметры, оставляя пользовательские значения приоритетными."""
    out = copy.deepcopy(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _strip_comments(obj):
    """Рекурсивно исключает пояснительные поля с префиксом подчёркивания."""
    if isinstance(obj, dict):
        return {k: _strip_comments(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [_strip_comments(x) for x in obj]
    return obj


def config_exists() -> bool:
    return os.path.exists(CONFIG_PATH)


def create_default_config() -> None:
    """Записывает начальные параметры в config.json."""
    with open(CONFIG_PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)


def load_config(create_if_missing: bool = True) -> dict:
    """Загружает рабочие параметры с недостающими значениями из DEFAULT_CONFIG."""
    if not config_exists():
        if create_if_missing:
            create_default_config()
        raw = copy.deepcopy(DEFAULT_CONFIG)
    else:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)

        raw = _deep_merge(DEFAULT_CONFIG, raw)
    return _strip_comments(raw)


def load_config_raw() -> dict:
    """Читает параметры для меню вместе с пояснительными полями."""
    if not config_exists():
        create_default_config()
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return _deep_merge(DEFAULT_CONFIG, raw)


def save_config(cfg: dict) -> str:
    """Сохраняет JSON через временный файл, fsync и замену; подтверждает чтением."""
    tmp = CONFIG_PATH + ".tmp"
    data = json.dumps(cfg, ensure_ascii=False, indent=2)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, CONFIG_PATH)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        if json.load(f) != json.loads(data):
            raise IOError("Сохранение конфига не подтвердилось при перечитывании")
    return CONFIG_PATH


def active_roster(cfg: dict, today: dt.date = None):
    """Выбирает доступных аудиторов; обе даты отсутствия входят в интервал."""
    if today is None:
        today = dt.date.today()
    roster = list(cfg.get("task_generation", {}).get("roster", []))
    absences = cfg.get("task_generation", {}).get("absences", [])

    out_today = []
    for a in absences:
        try:
            d_from = dt.date.fromisoformat(a["from"])
            d_to = dt.date.fromisoformat(a["to"])
        except (KeyError, ValueError):
            continue
        if d_from <= today <= d_to:
            out_today.append(a)

    out_logins = {a["login"] for a in out_today}
    active = [x for x in roster if x not in out_logins]
    return active, out_today


def prune_expired_absences(cfg: dict, today: dt.date = None) -> int:
    """Убирает закончившиеся отсутствия из настроек и сообщает их число."""
    if today is None:
        today = dt.date.today()
    absences = cfg.get("task_generation", {}).get("absences", [])
    kept = []
    removed = 0
    for a in absences:
        try:
            d_to = dt.date.fromisoformat(a["to"])
        except (KeyError, ValueError):
            kept.append(a)
            continue
        if d_to < today:
            removed += 1
        else:
            kept.append(a)
    cfg["task_generation"]["absences"] = kept
    return removed


def validate_config(cfg: dict):
    """Разделяет проблемы настроек на блокирующие ошибки и уведомления."""
    errors, warnings = [], []
    p = cfg.get("paths", {})


    for key, label in [
        ("dictionary_path", "справочник филиалов"),
        ("completed_audits_path", "файл выполненных аудитов"),
    ]:
        path = p.get(key, "")
        if not path:
            errors.append(f"Не задан путь: {label}")
        elif not os.path.exists(resolve_path(path)):
            errors.append(f"Файл не найден: {label} -> {path}")


    for key, label in [
        ("bi_dir", "папка датасетов для BI"),
        ("tasks_dir", "папка заданий"),
        ("tasks_archive_dir", "папка архива заданий"),
    ]:
        path = p.get(key, "")
        if not path:
            errors.append(f"Не задан путь: {label}")
        elif not os.path.isdir(resolve_path(path)):
            warnings.append(f"Папки нет (будет создана): {label} -> {path}")


    wh = cfg.get("warehouse", {})
    if not wh.get("db_path"):
        errors.append("Склад: не задан db_path")
    elif not os.path.exists(resolve_path(wh["db_path"])):
        errors.append(f"Склад: файл базы не найден -> {wh['db_path']}")


    sh = cfg.get("sheets", {})
    for key, label in [("workbook", "файл листов"),
                       ("current_sheet", "текущий лист"),
                       ("anchor_header", "столбец-ориентир")]:
        if not sh.get(key):
            errors.append(f"Листы: не задан {label}")


    if not cfg.get("task_generation", {}).get("roster"):
        errors.append("Ростер аудиторов пуст")

    return errors, warnings


if __name__ == "__main__":
    cfg = load_config()
    print("Загружен конфиг, ростер:", cfg["task_generation"]["roster"])
    act, out = active_roster(cfg, dt.date(2026, 12, 7))
    print("07.12.2026 -> активны:", act, "| в отсутствии:", [a["login"] for a in out])
    errs, warns = validate_config(cfg)
    print("Ошибок:", len(errs), "| Предупреждений:", len(warns))
    for e in errs:
        print("  [ошибка]", e)
