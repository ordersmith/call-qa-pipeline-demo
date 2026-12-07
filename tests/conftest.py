# -*- coding: utf-8 -*-
"""Общие фикстуры тестов: пути к корню репозитория и к эталонным активам."""
import os
import sys
import shutil
import tempfile
import datetime as dt

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from demo import config_default  # noqa: E402

ROOT = config_default.ROOT
ASSETS = os.path.join(ROOT, "datagen", "assets")


@pytest.fixture
def tmp_repo():
    """Временная копия корня репозитория (без .git): тесты не трогают файлы репозитория."""
    tmp = tempfile.mkdtemp(prefix="callqa_test_")
    for item in os.listdir(ROOT):
        if item in (".git", "__pycache__", ".pytest_cache"):
            continue
        src = os.path.join(ROOT, item)
        dst = os.path.join(tmp, item)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def today():
    return dt.date(2026, 12, 1)
