# -*- coding: utf-8 -*-
"""Календарь месячных заданий контакт-центра.

До второго буднего дня используется предыдущий месяц, затем текущий.
Учитываются понедельник–пятница, без праздничного календаря. Оверрайд
задаёт месяц явно; верхняя граница выгрузки — начало следующего месяца."""

import datetime as dt
from dataclasses import dataclass


SWITCH_WORKING_DAY = 2


RU_MONTHS = [
    "", "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
]


WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def nth_working_day(year: int, month: int, n: int = SWITCH_WORKING_DAY) -> dt.date:
    """Находит порядковый будний день от начала заданного месяца."""
    d = dt.date(year, month, 1)
    count = 0
    while True:
        if d.weekday() < 5:
            count += 1
            if count == n:
                return d
        d += dt.timedelta(days=1)


def switch_working_day(year: int, month: int) -> dt.date:
    """Вычисляет дату смены активного месяца по SWITCH_WORKING_DAY."""
    return nth_working_day(year, month, SWITCH_WORKING_DAY)


def _first_of_next_month(year: int, month: int) -> dt.date:
    return dt.date(year + 1, 1, 1) if month == 12 else dt.date(year, month + 1, 1)


def _prev_month(year: int, month: int):
    return (year - 1, 12) if month == 1 else (year, month - 1)


@dataclass
class Period:
    year: int
    month: int
    month_start: dt.date
    month_end: dt.date
    switch_day: dt.date
    from_override: bool

    @property
    def date_filter(self) -> str:
        return self.month_start.isoformat()

    @property
    def between_from(self) -> str:
        return self.month_start.isoformat()

    @property
    def between_to(self) -> str:
        return self.month_end.isoformat()

    @property
    def dataset_filename(self) -> str:
        return f"dataset_{self.month:02d}_{self.year}.csv"

    @property
    def month_ru(self) -> str:
        return RU_MONTHS[self.month]



def _period_for(year: int, month: int, from_override: bool) -> Period:
    return Period(
        year=year, month=month,
        month_start=dt.date(year, month, 1),
        month_end=_first_of_next_month(year, month),
        switch_day=switch_working_day(year, month),
        from_override=from_override,
    )


def resolve_period(today: dt.date = None, override: str = None) -> Period:
    """Выбирает месяц оверрайда либо вычисляет его по дате запуска."""
    if today is None:
        today = dt.date.today()

    if override:
        override = str(override).strip()
        if override:
            y, m = override.split("-")
            return _period_for(int(y), int(m), from_override=True)

    swd = switch_working_day(today.year, today.month)
    if today >= swd:
        return _period_for(today.year, today.month, from_override=False)
    else:
        py, pm = _prev_month(today.year, today.month)
        return _period_for(py, pm, from_override=False)


if __name__ == "__main__":
    print("Правило: 2-й рабочий день месяца (выходные сб/вс, праздники не считаем)\n")
    print("1-е попадает на | дата переключения")
    print("-" * 40)

    samples = [(2026, 6), (2026, 9), (2026, 4), (2026, 10), (2026, 5), (2026, 8), (2026, 11)]
    for (y, m) in sorted(samples, key=lambda ym: dt.date(*ym, 1).weekday()):
        fw = dt.date(y, m, 1).weekday()
        s = switch_working_day(y, m)
        print(f"   {WEEKDAYS_RU[fw]}          | {s.strftime('%d.%m.%Y')} ({WEEKDAYS_RU[s.weekday()]})")

    print("\nАктивный период при запуске в разные дни:")
    for probe, ov in [(dt.date(2026, 12, 1), None), (dt.date(2026, 12, 2), None),
                      (dt.date(2026, 12, 7), "2026-11"), (dt.date(2027, 1, 3), None),
                      (dt.date(2027, 1, 4), None)]:
        p = resolve_period(probe, ov)
        mark = " [оверрайд]" if p.from_override else ""
        print(f"  запуск {probe.strftime('%d.%m.%Y')}: "
              f"активный месяц = {p.month_ru} {p.year}{mark}, "
              f"BETWEEN {p.between_from}..{p.between_to}, файл {p.dataset_filename}")
