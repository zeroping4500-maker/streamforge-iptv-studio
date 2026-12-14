#!/usr/bin/env python3
"""Renew expiring ZEMYIPTV stream links, then export the playlists.

Runs from three places, all with this one command and one advisory lock:

* the Northflank cron job in project "Enn" (every hour, main trigger);
* ``.github/workflows/renew_streams.yml`` (backup trigger);
* a shell, for a manual run:

      DATABASE_URL='postgres://...' python cloud_renew.py

Only the channels whose signed link is expiring, expired or stale are touched,
so a run where nothing needs renewal makes no network calls. The run takes the
``zemy:renew`` Postgres advisory lock, so two runners never renew at the same
time, and it exits 0 when there was nothing to do or another run holds the lock.

It is safe on a small container: the channel table is read a page at a time
(``RENEW_CANDIDATE_BATCH``, default 200 rows) and only the expiring channels
stay in memory. Playwright is not needed: it is the optional browser fallback
for a source that refuses a plain HTTP fetch, and without it the fetch error is
reported and the stored links are left alone. Set ``RENEW_EXPORT=0`` on a
short-lived container to skip writing ``output/*.m3u`` files that would be
thrown away.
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
    if summary["expiring"] == 0:
        print(
            "cloud_renew: nothing to renew, %d linked channel(s) have a fresh link, "
            "%d playlist(s) exported" % (summary["candidates"], len(summary["exported"])),
            flush=True,
        )
        return 0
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
