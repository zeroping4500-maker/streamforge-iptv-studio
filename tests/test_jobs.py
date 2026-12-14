"""Scheduler and job-runner settings that come from the environment."""

import app
import services


def test_check_workers_defaults_to_three(monkeypatch):
    monkeypatch.delenv("CHECK_WORKERS", raising=False)
    assert services.check_workers() == 3


def test_check_workers_reads_env(monkeypatch):
    monkeypatch.setenv("CHECK_WORKERS", "1")
    assert services.check_workers() == 1


def test_check_workers_ignores_bad_values(monkeypatch):
    monkeypatch.setenv("CHECK_WORKERS", "many")
    assert services.check_workers() == services.DEFAULT_CHECK_WORKERS
    monkeypatch.setenv("CHECK_WORKERS", "0")
    assert services.check_workers() == 1
    monkeypatch.setenv("CHECK_WORKERS", "9999")
    assert services.check_workers() == services.MAX_CHECK_WORKERS


def test_scheduler_hours_default_and_disable(monkeypatch):
    monkeypatch.delenv("STREAM_CHECK_HOURS", raising=False)
    assert app._scheduler_hours("STREAM_CHECK_HOURS") == 6.0
    monkeypatch.setenv("STREAM_CHECK_HOURS", "2.5")
    assert app._scheduler_hours("STREAM_CHECK_HOURS") == 2.5
    monkeypatch.setenv("STREAM_CHECK_HOURS", "0")
    assert app._scheduler_hours("STREAM_CHECK_HOURS") == 0.0


def test_run_scheduler_flag_still_switches_loops_off(monkeypatch):
    monkeypatch.setenv("RUN_SCHEDULER", "0")
    assert app._flag("RUN_SCHEDULER", True) is False
    app.SCHEDULER_STATE.update({"enabled": True, "health": "idle", "sources": "idle"})
    app.start_scheduler()
    assert app.SCHEDULER_STATE == {
        "enabled": False, "health": "disabled", "sources": "disabled",
    }
