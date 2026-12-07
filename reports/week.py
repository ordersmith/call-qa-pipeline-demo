# -*- coding: utf-8 -*-
"""Календарь недельной отчётности и названия выпусков.

Автоматический интервал — завершённая рабочая неделя. В выходные
используется заканчивающаяся неделя; выпуск датируется следующим понедельником."""

import datetime as dt
import pandas as pd

MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]

WEEKDAYS_RU = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def months_in_week(week_from, week_to):
    """Перечисляет месяцы интервала от начала к концу, включая стык года."""
    start, end = pd.Timestamp(week_from), pd.Timestamp(week_to)
    if start > end:
        raise ValueError("Начало недели позже конца")
    return [str(month) for month in pd.period_range(start, end, freq="M")]


def resolve_week(week_from, week_to, today=None):
    """Принимает пару границ либо выбирает рабочую неделю относительно today."""
    if week_from and week_to:
        return week_from, week_to
    if week_from or week_to:
        raise ValueError("week_from и week_to задаются вместе либо оба None")
    today = today or dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    if today.weekday() < 5:
        monday -= dt.timedelta(days=7)
    return f"{monday:%Y-%m-%d}", f"{monday + dt.timedelta(days=4):%Y-%m-%d}"


def release_date(week_to: str) -> dt.date:
    """Находит следующий понедельник строго после конца отчётного интервала."""
    d = pd.Timestamp(week_to).date()
    return d + dt.timedelta(days=(7 - d.weekday()) % 7 or 7)


def out_names(week_from: str, week_to: str) -> dict:
    """Собирает имена четырёх книг с датой выпуска и границами отчёта."""
    a, b = pd.Timestamp(week_from), pd.Timestamp(week_to)
    p = release_date(week_to).strftime("%d_%m_%y")
    return {
        "throughput": f"{p}_Отчет_по_выработке_аудиторов_за_период_{a:%d_%m}-{b:%d_%m}_.xlsx",
        "check": (f"{p}_Проверка_аудита_за_период_с_{a.day}_{MONTHS_GEN[a.month-1]}_по_{b.day}_"
                  f"{MONTHS_GEN[b.month-1]}_{b.year}_года.xlsx"),
        "result": (f"{p}_Результат_аудита_по_нарушениям__аудит_за_период_"
                   f"{a:%d_%m_%Y}-{b:%d_%m_%Y}_.xlsx"),
        "dyn": f"{p}_Динамика_результатов_аудита.xlsx",
    }


def release_dir(reports_dir: str, week_to: str) -> str:
    """Возвращает каталог выпуска с датой в формате день.месяц.год."""
    d = release_date(week_to)
    import os
    return os.path.join(reports_dir, f"{d:%d.%m.%Y}")
