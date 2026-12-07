"""Границы месячных этапов и код выхода самопроверки CLI."""
import datetime as dt

import pytest

from demo import config_default, monthly_run


@pytest.mark.parametrize("stop, expected", [("A", "A"), ("B", "AB"), ("C", "ABC"),
                                            ("D", "ABCD"), ("E", "ABCDE"), (None, "ABCDE")])
def test_stop_after_honors_stage_boundary(monkeypatch, stop, expected):
    seen = []
    from demo.dates import resolve_period
    day = dt.date(2026, 12, 1)

    def stage_a(*args, **kwargs):
        seen.append("A")
        return resolve_period(day), [], []

    def stage_b(*args, **kwargs):
        seen.append("B")
        return []

    def stage_c(*args, **kwargs):
        seen.append("C")
        return [], "task.xlsx"

    def stage_d(*args, **kwargs):
        seen.append("D")

    def stage_e(*args, **kwargs):
        seen.append("E")
        return "written"

    for name, function in zip("ABCDE", [stage_a, stage_b, stage_c, stage_d, stage_e]):
        monkeypatch.setattr(monthly_run, "stage_" + name, function)
    monkeypatch.setattr(monthly_run, "print_plan", lambda *args: None)
    monthly_run.run_monthly(config_default.load_config(), day, stop_after=stop)
    assert "".join(seen) == expected


def test_monthly_rejects_unknown_stage():
    with pytest.raises(ValueError):
        monthly_run.run_monthly({}, dt.date(2026, 12, 1), stop_after="unknown")


@pytest.mark.parametrize("passed, exit_code", [(False, 1), (True, 0)])
def test_summary_cli_propagates_check_result(monkeypatch, passed, exit_code):
    import sys
    import run_demo

    def summary(sc):
        sc.check("Контроль результата", passed)
        return passed

    monkeypatch.setattr(run_demo, "STAGES", [("summary", summary)])
    monkeypatch.setattr(sys, "argv", ["run_demo.py", "--stage", "summary"])
    assert run_demo.main() == exit_code
