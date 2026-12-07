# -*- coding: utf-8 -*-
"""Консольные сообщения месячного и недельного циклов.

Этапы показывают длительность и результат. В файл попадают завершённые
сообщения; обновление счётчика на месте доступно только в терминале."""

import sys
import time


def _enable_utf8_console():
    """Настраивает UTF-8 у потоков, поддерживающих reconfigure."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


_enable_utf8_console()

_W = 64


def _is_terminal():
    """Проверяет, можно ли обновлять счётчик без новых строк."""
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


def banner(title: str):
    line = "═" * _W
    print(line)
    print(title.center(_W))
    print(line)


def rule(title: str = ""):
    if title:
        pad = _W - len(title) - 2
        print(f"── {title} " + "─" * max(0, pad - 1))
    else:
        print("─" * _W)


def info(msg: str):
    print(f"   {msg}")


def ok(msg: str):
    print(f"  [OK]  {msg}")


def warn(msg: str):
    print(f"  [ ! ] {msg}")


def err(msg: str):
    print(f"  [ X ] {msg}")


def kv(key: str, value: str, width: int = 22):
    print(f"   {key:<{width}} {value}")


class Stage:
    """Контекст этапа: старт, пояснения и длительность до завершения или ошибки."""

    def __init__(self, index: int, total: int, name: str):
        self.index = index
        self.total = total
        self.name = name
        self.t0 = None

    def __enter__(self):
        self.t0 = time.time()
        print()
        print(f"[{self.index}/{self.total}] {self.name} ...")
        return self

    def note(self, msg: str):
        print(f"        {msg}")

    def __exit__(self, exc_type, exc, tb):
        dtsec = time.time() - self.t0
        if exc_type is None:
            print(f"        готово за {dtsec:.1f} c")
        else:
            print(f"        ПРЕРВАНО на {dtsec:.1f} c: {exc}")
        return False


def counter(done: int, total=None, t0: float = None, suffix: str = "строк"):
    """Отображает число обработанных строк в текущей строке терминала."""
    s = f"        {done:>12,}".replace(",", " ") + f" {suffix}"
    if total:
        s += f" из {total:,}".replace(",", " ")
    if t0 is not None:
        s += f"   {time.time() - t0:6.1f} c"
    if _is_terminal():
        print("\r" + s, end="", flush=True)


def counter_done():
    if _is_terminal():
        print()


class Stages:
    """Выдаёт последовательные номера контекстам Stage."""

    def __init__(self, total: int):
        self.total = total
        self.i = 0

    def stage(self, name: str) -> Stage:
        self.i += 1
        return Stage(self.i, self.total, name)


def num(n) -> str:
    """Форматирует группы тысяч с пробелами для консольных счётчиков."""
    return f"{n:,}".replace(",", " ")


if __name__ == "__main__":
    banner("ПРОВЕРКА ВЫВОДА")
    with Stage(1, 2, "Проверка настроек") as st:
        st.note("всё на месте")
    with Stage(2, 2, "Пример счётчика") as st:
        for i in range(0, 1001, 500):
            counter(i, 1000)
        counter_done()
    ok("проверка завершена")
    warn("пример предупреждения")
    err("пример ошибки")
