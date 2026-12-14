#!/usr/bin/env python3
"""Run the ZEMYIPTV scheduled jobs from the command line.

A small host should not spend its CPU on background work. Set
``RUN_SCHEDULER=0`` on the web service and let a cron or a GitHub Actions
runner call this script instead. It uses the same ``services`` and ``db`` code
as ``app.py``, so a job does exactly what it does inside the server.

    python jobs.py check-channels
    python jobs.py refresh-sources

``DATABASE_URL`` must be in the environment (or in ``.env``). Both commands
take the same Postgres advisory lock as the in-process schedulers, so two runs
never overlap. The exit code is 0 on success and non-zero on a real failure.
"""

import argparse
import os
import sys
import time

import db
import services

DEFAULT_SOURCE_HOURS = 6.0


def _hours(name, default_hours):
    """Read an interval in hours from the environment, or use the default."""
    try:
        return max(0.0, float(os.environ.get(name, "") or default_hours))
    except ValueError:
        return default_hours


def run_check_channels() -> int:
    """Probe every enabled channel once and print the result."""
    started = time.time()
    summary = services.run_check_sync(trigger="scheduled")
    elapsed = time.time() - started
    total = int(summary.get("total") or 0)
    ok = int(summary.get("online") or 0)
    failed = int(summary.get("offline") or 0)
    unknown = int(summary.get("unknown") or 0)
    print(
        "check-channels: checked=%d ok=%d failed=%d unknown=%d workers=%d duration=%.1fs"
        % (total, ok, failed, unknown, services.check_workers(), elapsed),
        flush=True,
    )
    return 0


def run_refresh_sources(max_age_hours: float) -> int:
    """Re-sync enabled sources that are older than ``max_age_hours``."""
    started = time.time()
    results = services.refresh_due_sources(max_age_hours)
    elapsed = time.time() - started
    ok = [r for r in results if not r.get("error")]
    failed = [r for r in results if r.get("error")]
    added = sum(int(r.get("added") or 0) for r in ok)
    updated = sum(int(r.get("updated") or 0) for r in ok)
    print(
        "refresh-sources: synced=%d failed=%d added=%d updated=%d max_age=%.1fh duration=%.1fs"
        % (len(ok), len(failed), added, updated, max_age_hours, elapsed),
        flush=True,
    )
    for item in failed:
        print("  source failed: %s: %s" % (item.get("source", "?"), item.get("error", "")[:200]),
              file=sys.stderr, flush=True)
    if failed and not ok:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jobs.py",
        description="Run the ZEMYIPTV background jobs without the web server.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-channels", help="check every enabled channel once")
    refresh = sub.add_parser("refresh-sources", help="re-sync enabled M3U sources")
    refresh.add_argument(
        "--max-age-hours",
        type=float,
        default=None,
        help="only refresh sources last synced longer ago than this "
             "(default: SOURCE_REFRESH_HOURS or 6)",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    db.load_env()
    if not db.configured():
        print("jobs.py: DATABASE_URL is not set. Add the Postgres connection string "
              "to the environment.", file=sys.stderr)
        return 2
    try:
        db.init_schema()
    except Exception as exc:
        print("jobs.py: the database schema could not be prepared: %s" % exc, file=sys.stderr)
        return 2

    lock_name = "zemy:health" if args.command == "check-channels" else "zemy:sources"
    lock = db.acquire_job_lock(lock_name)
    if not lock:
        print("%s: skipped, another run holds the lock %s" % (args.command, lock_name), flush=True)
        return 0
    try:
        if args.command == "check-channels":
            return run_check_channels()
        max_age = args.max_age_hours
        if max_age is None:
            max_age = _hours("SOURCE_REFRESH_HOURS", DEFAULT_SOURCE_HOURS)
        return run_refresh_sources(max_age)
    except Exception as exc:
        print("%s: failed: %s" % (args.command, exc), file=sys.stderr, flush=True)
        return 1
    finally:
        db.release_job_lock(lock)


if __name__ == "__main__":
    sys.exit(main())
