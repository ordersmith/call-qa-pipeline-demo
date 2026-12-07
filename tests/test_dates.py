# -*- coding: utf-8 -*-
"""Правило переключения периода: 4 кейса и границы."""
import datetime as dt

from demo.dates import (
    SWITCH_WORKING_DAY, nth_working_day, switch_working_day, resolve_period,
)



def test_switch_constant():
    assert SWITCH_WORKING_DAY == 2


def test_first_on_weekday():
    # 1-е = будни -> переключение на 2-е
    assert dt.date(2026, 6, 1).weekday() == 0  # понедельник
    assert switch_working_day(2026, 6) == dt.date(2026, 6, 2)


def test_first_on_friday():
    # 1-е = пятница -> понедельник 4-е
    assert dt.date(2026, 5, 1).weekday() == 4
    assert switch_working_day(2026, 5) == dt.date(2026, 5, 4)


def test_first_on_saturday():
    # 1-е = суббота -> вторник 4-е
    assert dt.date(2026, 8, 1).weekday() == 5
    assert switch_working_day(2026, 8) == dt.date(2026, 8, 4)


def test_first_on_sunday():
    # 1-е = воскресенье (ноябрь 2026) -> вторник 3-е
    assert dt.date(2026, 11, 1).weekday() == 6
    assert switch_working_day(2026, 11) == dt.date(2026, 11, 3)


def test_boundary_december():
    p = resolve_period(dt.date(2026, 12, 1))
    assert (p.year, p.month) == (2026, 11)
    assert not p.from_override
    # дата переключения активного (ноябрьского) периода — 3-е, а декабрьское переключение — 2-е
    assert p.switch_day == dt.date(2026, 11, 3)
    assert switch_working_day(2026, 12) == dt.date(2026, 12, 2)

    p = resolve_period(dt.date(2026, 12, 2))
    assert (p.year, p.month) == (2026, 12)


def test_boundary_january():
    # 1-е января 2027 = пятница -> переключение 4-е
    assert resolve_period(dt.date(2027, 1, 3)).month == 12
    assert resolve_period(dt.date(2027, 1, 3)).year == 2026
    p = resolve_period(dt.date(2027, 1, 4))
    assert (p.year, p.month) == (2027, 1)


def test_override():
    p = resolve_period(dt.date(2026, 12, 7), "2026-11")
    assert (p.year, p.month) == (2026, 11)
    assert p.from_override
    assert p.between_from == "2026-11-01"
    assert p.between_to == "2026-12-01"
    assert p.dataset_filename == "dataset_11_2026.csv"
    # без оверрайда на эту дату был бы декабрь
    assert resolve_period(dt.date(2026, 12, 7)).month == 12


def test_period_fields():
    p = resolve_period(dt.date(2026, 12, 1))
    assert p.month_start == dt.date(2026, 11, 1)
    assert p.month_end == dt.date(2026, 12, 1)
    assert p.date_filter == "2026-11-01"
    assert p.month_ru == "ноябрь"


def test_nth_working_day():
    assert nth_working_day(2026, 11, 1) == dt.date(2026, 11, 2)
    assert nth_working_day(2026, 11, 3) == dt.date(2026, 11, 4)
