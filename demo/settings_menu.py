# -*- coding: utf-8 -*-
"""Настройка параметров конвейера через консоль.

Меню управляет файлами, листами, ростером, отсутствиями и периодом.
Сохранение подтверждается чтением JSON; закрытый stdin завершает меню."""

import sys
import datetime as dt

import demo.progress as pr
from demo import config_default as C


def ask(prompt: str, default: str = None) -> str:
    """Читает ответ, принимая пустой ввод или EOF как значение по умолчанию."""
    hint = f" [{default}]" if default not in (None, "") else ""
    try:
        val = input(f"{prompt}{hint}: ").strip()
    except EOFError:
        return default if default is not None else ""
    return val if val else (default if default is not None else "")


def ask_date(prompt: str, default: str = None) -> str:
    """Повторяет ввод до корректной ISO-даты либо пустого ответа."""
    while True:
        val = ask(prompt + " (ГГГГ-ММ-ДД)", default)
        if not val:
            return ""
        try:
            dt.date.fromisoformat(val)
            return val
        except ValueError:
            print("   ! неверная дата, пример: 2026-08-14")


def pause():
    try:
        input("\n   [Enter] — назад ")
    except EOFError:
        pass


def _save_and_report(cfg) -> bool:
    """Сообщает об успехе только после проверенного сохранения настроек."""
    try:
        path = C.save_config(cfg)
    except Exception as e:
        pr.err(f"НЕ УДАЛОСЬ записать файл: {type(e).__name__}: {e}")
        pr.info("Причины: файл открыт в другой программе (Excel/Блокнот) или нет прав на запись.")
        return False
    pr.ok("Сохранено: " + path)
    return True


def _show_paths(cfg):
    pr.rule("Пути")
    for key, val in cfg["paths"].items():
        pr.kv(key + ":", val)
    pause()


def _edit_sheets(cfg):
    g = cfg["sheets"]
    pr.rule("Листы")
    g["last_sheet"] = ask("Предыдущий лист", g["last_sheet"])
    g["current_sheet"] = ask("Текущий лист (запись)", g["current_sheet"])
    g["anchor_header"] = ask("Столбец-якорь", g["anchor_header"])


def _edit_roster(cfg):
    tg = cfg["task_generation"]
    pr.rule("Ростер аудиторов")
    print("   Текущий: " + ", ".join(tg["roster"]))
    raw = ask("Новый ростер (логины через запятую, пусто — не менять)")
    if raw:
        tg["roster"] = [x.strip() for x in raw.split(",") if x.strip()]


def _edit_absences(cfg):
    tg = cfg["task_generation"]
    while True:
        pr.rule("Отсутствия")
        if not tg["absences"]:
            print("   (пусто)")
        for i, a in enumerate(tg["absences"], 1):
            print(f"   {i}. {a['login']}: {a['from']} .. {a['to']}  ({a.get('reason','')})")
        print("   1) добавить   2) удалить по номеру   3) очистить истёкшие   [Enter] — назад")
        try:
            choice = input("Выбор: ").strip()
        except EOFError:
            return
        if choice == "1":
            login = ask("Логин")
            d_from = ask_date("С")
            d_to = ask_date("По")
            reason = ask("Причина", "отпуск")
            if login and d_from and d_to:
                tg["absences"].append({"login": login, "from": d_from, "to": d_to, "reason": reason})
        elif choice == "2":
            n = ask("Номер")
            if n.isdigit() and 1 <= int(n) <= len(tg["absences"]):
                tg["absences"].pop(int(n) - 1)
        elif choice == "3":
            removed = C.prune_expired_absences(cfg, dt.date.today())
            print(f"   удалено истёкших: {removed}")
        else:
            return


def _edit_task_size(cfg):
    tg = cfg["task_generation"]
    raw = ask("Строк на группу (филиал x категория)", str(tg["rows_per_group"]))
    if raw.isdigit():
        tg["rows_per_group"] = int(raw)


def _edit_housekeeping(cfg):
    hk = cfg["housekeeping"]
    pr.rule("Хранение")
    hk["dataset_keep_months"] = int(ask("Датасеты свежими (мес.)", str(hk["dataset_keep_months"])) or hk["dataset_keep_months"])
    hk["task_archive_after_months"] = int(ask("Задания в архив после (мес.)", str(hk["task_archive_after_months"])) or hk["task_archive_after_months"])
    hk["task_archive_retention_months"] = int(ask("Хранить архивы (мес.)", str(hk["task_archive_retention_months"])) or hk["task_archive_retention_months"])
    pause()


def _edit_override(cfg):
    dl = cfg["date_logic"]
    raw = ask("Оверрайд месяца ГГГГ-ММ (пусто — авто)", dl["month_override"] or "")
    dl["month_override"] = raw or None


def _run_check(cfg):
    errors, warnings = C.validate_config(cfg)
    pr.rule("Проверка настроек")
    for w in warnings:
        pr.warn(w)
    for e in errors:
        pr.err(e)
    if not errors and not warnings:
        pr.ok("Ошибок и предупреждений нет.")
    pause()


MENU = [
    ("Пути (просмотр)", lambda cfg: _show_paths(cfg)),
    ("Листы", _edit_sheets),
    ("Ростер аудиторов", _edit_roster),
    ("Отсутствия", _edit_absences),
    ("Размер задания", _edit_task_size),
    ("Хранение (архивы/parquet)", _edit_housekeeping),
    ("Оверрайд месяца", _edit_override),
    ("Проверка настроек", _run_check),
]


def main():
    cfg = C.load_config_raw()
    dirty = False
    while True:
        print()
        pr.banner("НАСТРОЙКИ")
        for i, (name, _fn) in enumerate(MENU, 1):
            print(f"   {i}. {name}")
        print("   0. Выход БЕЗ сохранения")
        print("   9. Сохранить и выйти")
        try:
            choice = input("Выбор: ").strip()
        except EOFError:
            print("   ввод закрыт — выход без сохранения")
            return
        if choice == "0":
            return
        if choice == "9":
            if _save_and_report(cfg):
                return
            continue
        if choice.isdigit() and 1 <= int(choice) <= len(MENU):
            name, fn = MENU[int(choice) - 1]
            try:
                fn(cfg)
            except (EOFError, ValueError) as e:
                print(f"   ! {e}")
                continue
            dirty = True


if __name__ == "__main__":
    main()
