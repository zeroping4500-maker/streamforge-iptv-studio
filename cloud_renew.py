#!/usr/bin/env python3
"""Renew expiring ZEMYIPTV stream links, then export the playlists.

Run hourly by ``.github/workflows/renew_streams.yml``, or by hand:

    DATABASE_URL='postgres://...' python cloud_renew.py

Only the channels whose signed link is expiring, expired or stale are touched,
so a run where nothing needs renewal makes no network calls. The run takes the
``zemy:renew`` Postgres advisory lock, so two runners never renew at the same
time, and it exits 0 when there was nothing to do.
"""

import sys
import time

import db
import renew


def main(argv=None) -> int:
    started = time.time()
    db.load_env()
    if not db.configured():
        print(
            "cloud_renew.py: DATABASE_URL is not set. Add the Postgres connection "
            "string to the environment (GitHub: Settings > Secrets and variables > "
            "Actions).",
            file=sys.stderr,
        )
        return 2
    try:
        db.init_schema()
    except Exception as exc:
        print("cloud_renew.py: the database schema could not be prepared: %s" % exc,
              file=sys.stderr)
        return 2

    lock = db.acquire_job_lock(renew.LOCK_NAME)
    if not lock:
        print("cloud_renew: skipped, another run holds the lock %s" % renew.LOCK_NAME,
              flush=True)
        return 0
    try:
        summary = renew.run()
    except Exception as exc:
        print("cloud_renew: failed: %s" % exc, file=sys.stderr, flush=True)
        return 1
    finally:
        db.release_job_lock(lock)

    for failed in summary["failed_sources"]:
        print("  source failed: %s: %s" % (failed["source"], failed["error"]),
              file=sys.stderr, flush=True)
    print(
        "cloud_renew: sources=%d candidates=%d expiring=%d matched=%d renewed=%d "
        "skipped=%d exported=%d duration=%.1fs"
        % (summary["sources"], summary["candidates"], summary["expiring"],
           summary["matched"], summary["renewed"], summary["skipped"],
           len(summary["exported"]), time.time() - started),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
