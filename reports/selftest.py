# -*- coding: utf-8 -*-
"""
selftest.py — самопроверка мер до сборки отчётов.

Золотой якорь: 5 эталонных чисел за закрытую неделю 16.11–20.11.2026
(строк проверок, уникальных звонков, подтверждено, на стороне оператора,
в контексте). Числа получены из данных склада и зашиты константами.
Плюс инварианты согласованности мер. Расхождение -> FAIL и отчёты не пишутся.
"""

import pandas as pd

from reports.build_reports import measures, slice_period, load_ledger, CATEGORIES

GOLD_WEEK = ("2026-11-16", "2026-11-20")

# эталон по данным склада (накопительная история, лист «ledger»)
GOLDEN = {
    "строк": 100,
    "звонков": 98,
    "подтверждено": 51,
    "сторона оператора": 39,
    "в контексте": 23,
}


def seed_measures(seed_path):
    """Меры по seed-истории накопительной таблицы (без записи)."""
    from reports.ledger import read_ledger
    df = load_ledger(read_ledger(seed_path))
    return measures(slice_period(df, "Дата аудита", *GOLD_WEEK))


def selftest(ledger_df, seed_path=None, month=None, excluded_triggers=()):
    """Проверяет живую историю и согласованность мер выбранного месяца.

    seed_path принимается для совместимости; эталонный файл не подменяет ledger.
    Месячный срез определяется датой заказа, недельный якорь — датой аудита.
    """
    problems = []

    def check(condition, message):
        if not condition:
            problems.append(message)

    anchor = measures(slice_period(ledger_df, "Дата аудита", *GOLD_WEEK))
    for key, expected in GOLDEN.items():
        check(anchor[key] == expected,
              f"неделя {GOLD_WEEK[0]}–{GOLD_WEEK[1]}: мера «{key}» = {anchor[key]}, эталон {expected}")

    start = pd.Timestamp((month or GOLD_WEEK[0][:7]) + "-01")
    end = start + pd.offsets.MonthEnd(0)
    current = slice_period(ledger_df, "Дата заказа", start, end)
    r = measures(current, excluded_triggers)
    from reports.ledger import row_keys
    check(not row_keys(current).duplicated().any(), "повтор ключа ID звонка + категория")
    check(current["ID звонка"].notna().all(), "проверка без ID звонка")
    check(r["в контексте"] + r["вне контекста"] <= r["сторона оператора"],
          "контекст Да + Нет > сторона оператора")
    check(sum(r["категория|" + c] for c in CATEGORIES) <= r["в контексте"],
          "сумма категорий > в контексте")
    check(sum(r["категория нет|" + c] for c in CATEGORIES) <= r["вне контекста"],
          "сумма категорий Нет > вне контекста")
    check(all(value >= 0 for value in r.values()), "отрицательные значения мер")
    check(r["подтверждено"] <= r["строк"] - r["не выявлен"],
          "подтверждено > строк с выявленным триггером")
    check(r["сторона оператора"] <= r["подтверждено"], "сторона оператора > подтверждено")
    check(r["звонков"] <= r["строк"], "уникальных звонков > строк проверок")
    from reports.build_reports import shares
    check(all(0 <= value <= 1 for value in shares(r).values()), "доля вне [0, 1]")

    if problems:
        print("FAIL — нарушены эталоны/инварианты:")
        for problem in problems:
            print("   -", problem)
        print("Логика мер под подозрением, отчёты не собираются.")
        return False
    print(f"OK — инварианты выполнены (месяц {start:%Y-%m}: "
          f"строк {r['строк']}, подтверждено {r['подтверждено']}, "
          f"оператор {r['сторона оператора']})")
    print(f"OK — золотой якорь {GOLD_WEEK[0]}–{GOLD_WEEK[1]} совпал ({len(GOLDEN)}/{len(GOLDEN)})")
    return True
