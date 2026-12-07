# -*- coding: utf-8 -*-
"""
stable_io.py — детерминированная запись файлов.

Зачем: обычная запись xlsx/zip подмешивает в файл текущее время (в метаданных
и в заголовках zip-записей), поэтому байты двух логически одинаковых файлов
не совпадают. Здесь контейнеры перепаковываются с фиксированной датой
1980-01-01, без сжатия и с фиксированными атрибутами — байты становятся
воспроизводимыми на любой платформе.

Правила для остального кода:
    - xlsx пишется только через save_workbook (никаких wb.save(путь));
    - csv — только через write_csv (LF-концы строк, атомарная замена);
    - zip — только через write_zip;
    - любые прочие байты — через atomic_write_bytes.
"""

import io
import os
import re
import zipfile

import pandas as pd

_FIXED_TIME = (1980, 1, 1, 0, 0, 0)

# подмена дат создания/изменения в docProps/core.xml
_CORE_RE = re.compile(
    rb"(<(?:dcterms:created|dcterms:modified)[^>]*>)[^<]*(</(?:dcterms:created|dcterms:modified)>)"
)


def stabilize_xlsx_bytes(data: bytes) -> bytes:
    """Перепаковывает zip-контейнер в исходном порядке записей с фиксированными метаданными."""
    src = zipfile.ZipFile(io.BytesIO(data), "r")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as dst:
        for info in src.infolist():
            raw = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                raw = _CORE_RE.sub(rb"\g<1>1980-01-01T00:00:00Z\g<2>", raw)
            zi = zipfile.ZipInfo(info.filename, date_time=_FIXED_TIME)
            zi.create_system = 3
            zi.external_attr = 0o600 << 16
            zi.compress_type = zipfile.ZIP_STORED
            dst.writestr(zi, raw)
    src.close()
    return buf.getvalue()


def _replace_if_changed(path, data: bytes):
    """Атомарная замена; если байты совпадают с текущим файлом — не трогаем его
    (mtime остаётся прежним, что видно в git)."""
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except FileNotFoundError:
        pass
    tmp = str(path) + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return True


def atomic_write_bytes(path, data: bytes) -> bool:
    """Пишет байты атомарно (.tmp -> os.replace). Возвращает True, если файл изменён."""
    return _replace_if_changed(path, data)


def save_workbook(wb, path) -> bool:
    """Сохраняет openpyxl-книгу детерминированно. Возвращает True, если файл изменён."""
    buf = io.BytesIO()
    wb.save(buf)
    return atomic_write_bytes(path, stabilize_xlsx_bytes(buf.getvalue()))


def write_csv(df: pd.DataFrame, path) -> bool:
    """CSV с LF-концами строк, атомарно. Возвращает True, если файл изменён."""
    text = df.to_csv(index=False, lineterminator="\n")
    return atomic_write_bytes(path, text.encode("utf-8"))


def write_zip(path, entries) -> bool:
    """
    Пишет zip-архив детерминированно: entries — список пар (имя_в_архиве, байты).
    Используется для архивов заданий и резервных копий.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as dst:
        for name, raw in entries:
            zi = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
            zi.create_system = 3
            zi.external_attr = 0o600 << 16
            zi.compress_type = zipfile.ZIP_STORED
            dst.writestr(zi, raw)
    return atomic_write_bytes(path, buf.getvalue())


def read_zip_entries(path):
    """Читает архив, возвращает список пар (имя, байты) в исходном порядке."""
    out = []
    with zipfile.ZipFile(path, "r") as z:
        for name in z.namelist():
            out.append((name, z.read(name)))
    return out


def zip_contains(path, name) -> bool:
    """Проверяет наличие записи в архиве."""
    with zipfile.ZipFile(path, "r") as z:
        return name in z.namelist()
