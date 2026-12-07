# -*- coding: utf-8 -*-
"""
simulate_auditors.py — имитация работы аудиторов: заполнение листов результатов.

Доля строк задания (по умолчанию 85%) получает результаты с датами аудита
внутри своей недели. Заполнение идёт через xlsx-бэкенд «листов» с нормализацией
заголовков; детерминировано (seed).
"""

import random
import datetime as dt

from demo.sheet_store import XlsxBackend, _norm, col_letter
from datagen.categories import trigger_for

RESULT_FIELDS = ["Дата", "Триггер выявлен", "Вид присутствия", "Триггер",
                 "Контекст триггера", "Комментарий", "Техническое срабатывание",
                 "Слово, созвучное с триггером", "Тайм-код триггера",
                 "Сторона триггера", "Наличие транскрипции"]


def _workdays(week_from: str, week_to: str) -> list:
    d = dt.date.fromisoformat(week_from)
    end = dt.date.fromisoformat(week_to)
    out = []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def _result_row(rng, category, days):
    """Случайный (детерминированный) результат аудита одной строки задания."""
    day = days[rng.randrange(len(days))]
    r = rng.random()
    if r < 0.05:
        vyv = "Проблема со звуком"
    elif r < 0.20:
        vyv = "Нет"
    else:
        vyv = "Да"
    trg = trigger_for(rng, category) if vyv != "Нет" else ""
    row = {
        "Дата": day.strftime("%d.%m.%Y"),
        "Триггер выявлен": vyv,
        "Вид присутствия": "Полный" if rng.random() < 0.7 else "Частичный",
        "Триггер": trg,
        "Контекст триггера": "Да" if rng.random() < 0.55 else "Нет",
        "Комментарий": "",
        "Техническое срабатывание": "верно" if rng.random() < 0.85 else "неверно",
        "Слово, созвучное с триггером": "",
        "Тайм-код триггера": f"{rng.randrange(0, 12):02d}:{rng.randrange(60):02d}",
        "Сторона триггера": "оператор" if rng.random() < 0.6 else "клиент",
        "Наличие транскрипции": "Да",
    }
    return row


def simulate_week(cfg, sheet_name: str, week_from: str, week_to: str,
                  share: float = 0.85, seed: int = 2026) -> int:
    """
    Заполняет share строк задания в листе результатами.
    Возвращает число заполненных строк.
    """
    backend = XlsxBackend(cfg)
    values = backend.read_all(sheet_name)
    if not values:
        return 0
    norm_header = [_norm(h) for h in values[0]]
    id_col = norm_header.index(_norm(cfg["sheets"]["column_map"]["call_id"]))
    cat_col = norm_header.index(_norm(cfg["sheets"]["column_map"]["Тип нарушения"]))

    rng = random.Random(f"{seed}-{sheet_name}-{week_from}")
    days = _workdays(week_from, week_to)

    # индексы строк задания (в листе; данные со 2-й строки)
    task_rows = []
    for i, row in enumerate(values[1:], start=2):
        cid = row[id_col] if id_col < len(row) else ""
        filled_result = any(_norm(row[c]) if c < len(row) else ""
                            for c in [norm_header.index(_norm(f)) for f in RESULT_FIELDS
                                      if _norm(f) in norm_header])
        if str(cid).strip() and not filled_result:
            task_rows.append(i)
    rng.shuffle(task_rows)
    to_fill = task_rows[:round(len(task_rows) * share)]

    ranges = []
    for sheet_row in to_fill:
        row = values[sheet_row - 1]
        category = row[cat_col] if cat_col < len(row) else ""
        res = _result_row(rng, category, days)
        for field, value in res.items():
            if _norm(field) in norm_header:
                col = norm_header.index(_norm(field))
                ranges.append({"range": f"{col_letter(col)}{sheet_row}:{col_letter(col)}{sheet_row}",
                               "values": [[str(value)]]})
    if ranges:
        backend.batch_write(sheet_name, ranges)
    print(f"   «{sheet_name}»: заполнено {len(to_fill)} из {len(task_rows)} строк задания "
          f"({round(len(task_rows) * share)} ожидалось)")
    return len(to_fill)
