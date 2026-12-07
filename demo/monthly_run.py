# -*- coding: utf-8 -*-
"""
monthly_run.py — оркестратор месячного прогона.

Последовательность месячной выдачи заданий (A → E):
    A. Определение периода + проверка настроек
    B. Выгрузка из склада -> проверка справочника -> датасет CSV
    C. Формирование задания -> локальный xlsx
    D. Хозчасть: архив заданий (zip) + перепаковка датасетов (parquet)
    E. Запись задания в текущий лист (xlsx-«листы»)

CLI:
    python -m demo.monthly_run [--today ГГГГ-ММ-ДД] [--month ГГГГ-ММ] [--keep-state]
По умолчанию рабочее состояние сбрасывается к эталонному, дата берётся из
конфига (date_logic.run_date).
"""

import os
import sys
import shutil
import argparse
import datetime as dt

import demo.progress as pr
from demo import config_default
from demo import dates
from demo import warehouse
from demo import dictionary as dict_mod
from demo import dataset
from demo import task_builder
from demo import sheet_store
from demo import housekeeping
from demo.stable_io import atomic_write_bytes

TOTAL_STAGES = 10  # A:1 | B:3 | C:3 | D:2 | E:1

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))


class DictionaryIncomplete(RuntimeError):
    """Прерывание с отчётом о филиалах, требующих заполнения."""

    def __init__(self, report):
        super().__init__("Справочник филиалов требует обновления")
        self.report = report


# ---------------------------------------------------------------- сброс состояния
def reset_working_state(cfg) -> None:
    """
    Приводит рабочее состояние к эталонному (для повторного воспроизводимого прогона):
      - sheets/qa_board.xlsx заменяется копией эталона;
      - output/audit_ledger.xlsx заменяется копией seed;
      - остальные файлы output/ удаляются.
    Эталонные активы (datagen/) не трогаются.
    """
    from demo.config_default import resolve_path
    board_asset = os.path.join(ROOT, "datagen", "assets", "qa_board.xlsx")
    ledger_seed = os.path.join(ROOT, "datagen", "assets", "audit_ledger_seed.xlsx")

    board = resolve_path(cfg["sheets"]["workbook"])
    os.makedirs(os.path.dirname(board), exist_ok=True)
    with open(board_asset, "rb") as f:
        atomic_write_bytes(board, f.read())

    ledger = os.path.join(ROOT, "output", "audit_ledger.xlsx")
    os.makedirs(os.path.dirname(ledger), exist_ok=True)
    with open(ledger_seed, "rb") as f:
        atomic_write_bytes(ledger, f.read())

    # чистим рабочие подпапки output/ (кроме самой audit_ledger.xlsx)
    out_root = os.path.join(ROOT, "output")
    for sub in ["bi", "tasks", "tasks_archive", "backup", "reports", "dictionary"]:
        path = os.path.join(out_root, sub)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)


# ---------------------------------------------------------------- план
def print_plan(cfg: dict, period: dates.Period, today: dt.date):
    pr.rule("ПЛАН")
    pr.kv("Сегодня:", today.strftime("%d.%m.%Y") + f" ({dates.WEEKDAYS_RU[today.weekday()]})")
    if period.from_override:
        pr.kv("Активный период:", f"{period.month_ru} {period.year}   [ЗАДАН ВРУЧНУЮ (оверрайд)]")
        pr.info("По правилу на эту дату активен "
                + ("текущий" if today >= dates.switch_working_day(today.year, today.month) else "предыдущий")
                + " календарный месяц — здесь период задан вручную (дозадание после переключения).")
    else:
        # дата переключения — N-й рабочий день ТЕКУЩЕГО (сегодняшнего) месяца
        swd_today = dates.switch_working_day(today.year, today.month)
        pr.kv(f"{dates.SWITCH_WORKING_DAY}-й раб. день месяца:", swd_today.strftime("%d.%m.%Y")
              + "  (в этот день период переключается на текущий месяц)")
        if today >= swd_today:
            pr.kv("Статус переключения:", "наступило — активен ТЕКУЩИЙ календарный месяц")
        else:
            pr.kv("Статус переключения:",
                  "ещё НЕ наступило — пока активен ПРЕДЫДУЩИЙ месяц, "
                  f"переключимся {swd_today.strftime('%d.%m.%Y')}")
        pr.kv("Активный период:", f"{period.month_ru} {period.year}   [автоопределение]")
    pr.kv("date_filter:", period.date_filter)
    pr.kv("BETWEEN:", f"{period.between_from}  ..  {period.between_to}")
    pr.kv("Датасет:", period.dataset_filename)

    active, out_today = config_default.active_roster(cfg, today)
    pr.kv("Ростер (в задании):", ", ".join(active) if active else "— ПУСТО —")
    if out_today:
        for a in out_today:
            pr.kv("  в отсутствии:", f"{a['login']}  ({a.get('reason','')}, "
                                     f"по {a.get('to','?')})")

    g = cfg.get("sheets", {})
    pr.kv("Лист (запись):", g.get("current_sheet", "?"))


# ---------------------------------------------------------------- этапы
def stage_A(cfg, today, steps, override=None):
    with steps.stage("Период и проверка настроек") as st:
        if override is None:
            override = cfg.get("date_logic", {}).get("month_override")
        period = dates.resolve_period(today, override)
        st.note(f"активный период: {period.month_ru} {period.year}"
                + (" (оверрайд)" if period.from_override else ""))

        errors, warnings = config_default.validate_config(cfg)
        for w in warnings:
            pr.warn(w)
        for e in errors:
            pr.err(e)
        if errors:
            st.note("есть блокирующие ошибки настроек — см. выше")
    return period, errors, warnings


def fetch_calls(cfg, period, steps):
    """Читает звонки периода и останавливается при пустой выгрузке."""
    # --- B1: выгрузка ---
    with steps.stage("Выгрузка звонков из склада") as st:
        st.note(f"период {period.between_from} .. {period.between_to}")
        df = warehouse.fetch_dataset(cfg, period)
        nonempty = int(df["type_1"].notna().sum()) if len(df) else 0
        st.note(f"получено {pr.num(len(df))} строк | непустых type_1: {pr.num(nonempty)}")

    if not len(df):
        pr.warn("Запрос вернул 0 строк. Проверь период и доступность данных.")
        raise RuntimeError("Выгрузка вернула 0 строк — конвейер остановлен.")

    return df


def check_dictionary(cfg, period, df, steps):
    """Сверяет филиалы и сохраняет незаполненные строки перед остановкой."""
    # Проверка предшествует любой сборке задания.
    with steps.stage("Проверка справочника филиалов") as st:
        directory = dict_mod.load_dictionary(cfg)
        merged = dict_mod.merge_dictionary(df, directory)
        report = dict_mod.build_missing_report(merged, directory, fuzzy=True)

    if not report["ok"]:
        print()
        dict_mod.print_report(report, cfg)
        period_tag = f"{period.year}-{period.month:02d}"
        xlsx = dict_mod.write_report_xlsx(report, cfg, period_tag)
        if xlsx:
            pr.info("Новые записи также сохранены для копипаста: " +
                    os.path.relpath(xlsx, ROOT))
        print()
        pr.err("Скрипт остановлен: сначала обнови справочник (заполни report/type), "
               "затем запусти снова.")
        raise DictionaryIncomplete(report)

    pr.ok("Справочник полный, пропусков нет.")

    return merged


def write_dataset(cfg, period, merged, steps):
    """Отбирает завершённые звонки разрешённых филиалов и пишет BI-таблицу."""
    with steps.stage("Формирование датасета для BI") as st:
        before = len(merged)
        wh = cfg["warehouse"]
        excluded_type = wh.get("excluded_branch_type")
        merged_loc = merged
        if excluded_type:
            merged_loc = merged_loc[merged_loc["branch_type"] != excluded_type]
        merged_loc = merged_loc[merged_loc["call_status"] == wh.get("completed_status", "Завершен")]
        # строки без отчётного имени филиала в датасет не попадают
        merged_loc = merged_loc[merged_loc["branch_report"].notna()]
        st.note("после фильтров: "
                f"{pr.num(len(merged_loc))} из {pr.num(before)}")

        bi_dir = config_default.resolve_path(cfg["paths"]["bi_dir"])
        os.makedirs(bi_dir, exist_ok=True)
        out_path = os.path.join(bi_dir, period.dataset_filename)
        rows, _ = dataset.write_bi_dataset(merged_loc, out_path)
        st.note(f"записано {pr.num(rows)} строк -> {period.dataset_filename}")

    return merged_loc


def stage_B(cfg, period, steps):
    """Склад, справочник и BI: общая последовательность для месячного запуска."""
    raw = fetch_calls(cfg, period, steps)
    merged = check_dictionary(cfg, period, raw, steps)
    return write_dataset(cfg, period, merged, steps)


def stage_C(cfg, period, merged_loc, today, steps, details=None):
    """Сборка задания -> локальный xlsx. Возвращает (result_df, путь_файла)."""
    g = cfg["sheets"]
    colmap = g["column_map"]
    id_header = colmap.get("call_id", "ID звонка")
    cat_header = colmap.get("Тип нарушения", "Категория нарушения")

    # активный ростер (с учётом отпусков/больничных)
    active, out_today = config_default.active_roster(cfg, today)
    if not active:
        pr.err("Все аудиторы в отсутствии — задание формировать не на кого.")
        raise RuntimeError("Пустой активный ростер — конвейер остановлен.")

    # --- C1: кандидаты ---
    with steps.stage("Формирование кандидатов из данных") as st:
        cat_all = task_builder.stack_categories(merged_loc)
        candidates = task_builder.prepare_candidates(cat_all, period)
        st.note(f"кандидатов после чистки и фильтра по дате: {pr.num(len(candidates))}")

    # --- C2: исключение выполненного и в работе ---
    with steps.stage("Исключение выполненного и в работе") as st:
        completed_path = config_default.resolve_path(cfg["paths"]["completed_audits_path"])
        completed_keys = task_builder.completed_keys_from_xlsx(completed_path)
        st.note(f"ключей из файла выполненных: {pr.num(len(completed_keys))}")

        last_df = sheet_store.read_sheet(cfg, g["last_sheet"])
        cur_df = sheet_store.read_sheet(cfg, g["current_sheet"])
        last_keys = task_builder.sheet_keys_from_df(last_df, id_header, cat_header)
        current_keys = task_builder.sheet_keys_from_df(cur_df, id_header, cat_header)
        st.note(f"ключей из листов «{g['last_sheet']}» и «{g['current_sheet']}»: "
                f"{pr.num(len(last_keys))} + {pr.num(len(current_keys))}")

        exclusion = task_builder.build_exclusion_keys(completed_keys, last_keys, current_keys)
        st.note(f"итого уникальных исключаемых ключей: {pr.num(len(exclusion))}")

    # --- C3: распределение + запись xlsx ---
    with steps.stage("Распределение по ростеру и запись задания") as st:
        st.note("ростер: " + ", ".join(active)
                + (f"  | в отсутствии: {', '.join(a['login'] for a in out_today)}" if out_today else ""))
        result = task_builder.distribute(
            candidates, exclusion, active,
            cfg["task_generation"]["rows_per_group"],
            cfg["task_generation"].get("excluded_profile_substr", "стажёр"))
        st.note(f"строк в задании: {pr.num(len(result))}")

        tasks_dir = config_default.resolve_path(cfg["paths"]["tasks_dir"])
        os.makedirs(tasks_dir, exist_ok=True)
        current_date = today.strftime("%d_%m_%Y")
        out_path = os.path.join(tasks_dir, f"qa_task_{current_date}.xlsx")
        _write_task_xlsx(result, out_path)
        st.note("файл задания: " + os.path.basename(out_path))

    if details is not None:
        details.update(candidates1=candidates, exclusion1=exclusion, roster1=active)
    return result, out_path


def _write_task_xlsx(result_df, out_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "задание"
    ws.append(list(result_df.columns))
    for _, row in result_df.iterrows():
        ws.append([str(row[c]) for c in result_df.columns])
    from demo.stable_io import save_workbook
    save_workbook(wb, out_path)


def stage_D(cfg, period, today, steps, hooks=None):
    """Хозчасть: архив старых заданий (zip) + перепаковка старых датасетов (parquet)."""
    if hooks and "before_housekeeping" in hooks and hooks["before_housekeeping"]:
        hooks["before_housekeeping"](cfg)

    with steps.stage("Архивация старых заданий (zip)"):
        housekeeping.archive_old_tasks(cfg, today)

    with steps.stage("Перепаковка старых датасетов (parquet)"):
        housekeeping.repack_old_datasets(cfg, period.year, period.month)


def stage_E(cfg, result, steps):
    """Запись задания в текущий лист с проверкой структуры и идемпотентностью."""
    with steps.stage("Запись задания в лист"):
        if result is None or len(result) == 0:
            pr.info("Задание пустое — в лист писать нечего.")
            return "empty"
        written = sheet_store.append_task(cfg, result, pr)
        return "written" if written else "not_written"


# ---------------------------------------------------------------- прогон
def run_monthly(cfg, today, stop_after=None, hooks=None, month_override=None) -> dict:
    """
    Полный месячный прогон. stop_after — остановиться после указанного этапа
    ('A' | 'B' | 'C' | 'D' | 'E'). Возвращает объект результата.
    """
    if stop_after not in (None, "A", "B", "C", "D", "E"):
        raise ValueError(f"Неизвестный этап месячного прогона: {stop_after}")
    steps = pr.Stages(TOTAL_STAGES)

    period, errors, warnings = stage_A(cfg, today, steps, override=month_override)
    print()
    print_plan(cfg, period, today)
    print()

    result = {"period": period, "today": today, "errors": errors, "warnings": warnings,
              "merged_rows": None, "dataset_written": None, "task": None,
              "task_path": None, "publish": "not_written", "counts": {}}

    if errors:
        pr.err("Запуск остановлен: сначала поправь настройки (см. ошибки выше).")
        result["stopped"] = "config"
        return result

    if stop_after == "A":
        return result

    # --- этап B ---
    merged_loc = stage_B(cfg, period, steps)
    result["merged_rows"] = int(len(merged_loc))
    bi_dir = config_default.resolve_path(cfg["paths"]["bi_dir"])
    result["dataset_written"] = os.path.join(bi_dir, period.dataset_filename)
    if stop_after == "B":
        return result

    # --- этап C ---
    task, task_path = stage_C(cfg, period, merged_loc, today, steps)
    result["task"] = task
    result["task_path"] = task_path
    result["counts"] = {"task_rows": int(len(task))}
    if stop_after == "C":
        return result

    # --- этап D ---
    stage_D(cfg, period, today, steps, hooks=hooks)
    if stop_after == "D":
        return result

    # --- этап E ---
    result["publish"] = stage_E(cfg, task, steps)
    return result


def main():
    parser = argparse.ArgumentParser(description="Месячный прогон конвейера аудита звонков")
    parser.add_argument("--today", default=None, help="дата прогона ГГГГ-ММ-ДД")
    parser.add_argument("--month", default=None, help="оверрайд периода ГГГГ-ММ")
    parser.add_argument("--keep-state", action="store_true",
                        help="не сбрасывать рабочее состояние перед прогоном")
    args = parser.parse_args()

    pr.banner("ФОРМИРОВАНИЕ ЗАДАНИЯ АУДИТОРАМ")

    first_run = not config_default.config_exists()
    cfg = config_default.load_config(create_if_missing=True)
    if first_run:
        pr.warn("Создан новый config.json с настройками по умолчанию.")
        pr.info(config_default.CONFIG_PATH)

    if not args.keep_state:
        pr.info("Рабочее состояние сброшено к эталонному (sheets/, output/).")
        reset_working_state(cfg)

    if args.today:
        today = dt.date.fromisoformat(args.today)
    else:
        run_date = cfg.get("date_logic", {}).get("run_date")
        today = dt.date.fromisoformat(run_date) if run_date else dt.date.today()

    result = run_monthly(cfg, today, month_override=args.month)

    print()
    if result.get("publish") == "written":
        pr.ok(f"Готово. Все этапы пройдены. Задание ({pr.num(len(result['task']))} строк) "
              "записано локально и выгружено в лист.")
    else:
        pr.ok(f"Готово. Задание ({pr.num(len(result['task']) if result['task'] is not None else 0)} строк) "
              "записано локально. Выгрузка в лист не выполнена — см. сообщение выше.")
    if result.get("task_path"):
        pr.info("Локальный файл задания: " + os.path.relpath(result["task_path"], ROOT))


if __name__ == "__main__":
    try:
        main()
    except DictionaryIncomplete as e:
        # понятная остановка: справочник требует заполнения
        sys.exit(1)
    except warehouse.WarehouseUnavailable as e:
        print()
        pr.err(str(e))
        sys.exit(1)
    except Exception as e:
        print()
        pr.err(f"Непредвиденная ошибка: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(2)
