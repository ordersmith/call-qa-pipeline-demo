# -*- coding: utf-8 -*-
"""Конфиг: ростер и отсутствия, слияние, атомарное сохранение, сверка с коммитом."""
import json
import datetime as dt
import os

from demo import config_default as cmod
from demo.config_default import (
    DEFAULT_CONFIG, _deep_merge, _strip_comments, active_roster,
    prune_expired_absences, validate_config,
)


def _cfg_with_absences():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # глубокая копия
    return cfg


def test_absence_boundaries_inclusive():
    cfg = _cfg_with_absences()
    # OrlovDN 07..18.12: в отпуске ровно в интервале, активен 06.12 и 19.12
    for d, absent in [(dt.date(2026, 12, 6), False), (dt.date(2026, 12, 7), True),
                      (dt.date(2026, 12, 18), True), (dt.date(2026, 12, 19), False)]:
        active, out = active_roster(cfg, d)
        assert ("OrlovDN" in active) != absent
        assert ([a["login"] for a in out] == ["OrlovDN"]) == absent


def test_empty_roster():
    cfg = _cfg_with_absences()
    cfg["task_generation"]["roster"] = []
    active, out = active_roster(cfg, dt.date(2026, 12, 7))
    assert active == []
    assert [a["login"] for a in out] == ["OrlovDN"]


def test_prune_expired_absences():
    cfg = _cfg_with_absences()
    removed = prune_expired_absences(cfg, dt.date(2026, 12, 1))
    logins = [a["login"] for a in cfg["task_generation"]["absences"]]
    assert removed == 1
    assert logins == ["OrlovDN"]


def test_deep_merge_and_comments():
    base = {"a": {"b": 1, "c": 2}, "_note": "x", "d": [1, 2]}
    merged = _deep_merge(base, {"a": {"b": 10}, "e": 5})
    assert merged["a"] == {"b": 10, "c": 2}
    assert merged["e"] == 5
    stripped = _strip_comments(merged)
    assert "_note" not in stripped
    assert stripped["d"] == [1, 2]


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cmod.CONFIG_PATH = str(path)
    try:
        assert not cmod.config_exists()
        cfg = cmod.load_config()          # создаст файл
        assert cmod.config_exists()
        cfg["task_generation"]["rows_per_group"] = 15
        cmod.save_config(cfg)
        again = cmod.load_config()
        assert again["task_generation"]["rows_per_group"] == 15
        assert again["paths"]["bi_dir"] == DEFAULT_CONFIG["paths"]["bi_dir"]
    finally:
        cmod.CONFIG_PATH = os.path.join(cmod.ROOT, "config.json")


def test_committed_config_matches_default():
    """Коммитированный config.json совпадает с дампом DEFAULT_CONFIG."""
    path = os.path.join(cmod.ROOT, "config.json")
    with open(path, "r", encoding="utf-8") as f:
        committed = json.load(f)
    assert committed == DEFAULT_CONFIG


def test_validate_config(tmp_path, monkeypatch):
    # собираем "валидный" мир во временной папке и подменяем ROOT
    for sub in ["datagen/assets", "output/bi", "output/tasks", "output/tasks_archive"]:
        (tmp_path / sub).mkdir(parents=True)
    (tmp_path / "datagen/assets/dictionary_branches.xlsx").write_bytes(b"x")
    (tmp_path / "datagen/assets/completed_audits.xlsx").write_bytes(b"x")
    (tmp_path / "datagen/warehouse.db").write_bytes(b"x")
    monkeypatch.setattr(cmod, "ROOT", str(tmp_path))
    cfg = cmod.load_config()
    errs, warns = validate_config(cfg)
    assert errs == []

    cfg["task_generation"]["roster"] = []
    errs, _ = validate_config(cfg)
    assert any("Ростер" in e for e in errs)

