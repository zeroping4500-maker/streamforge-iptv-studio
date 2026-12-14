"""Renew expiring signed stream links from the owner's M3U sources.

A provider hands out links that stop working after a while (an ``exp=`` or
``hdnts=`` value, or a JWT). The only safe way to get a new link is to ask the
same provider again through the subscription URL the owner already added as a
``provider_sources`` row. This module does exactly that:

1. pick the channels whose signed link is expiring, expired or has gone stale;
2. re-fetch only the sources those channels belong to;
3. match each channel by ``tvg-id`` or name and take the provider's new URL;
4. probe the new URL and keep it only when it really plays;
5. write the proven URLs back and export the playlists.

It reuses ``net`` for fetching and probing, ``m3u`` for parsing and export and
``services.playlist_export`` for reading a playlist. A run that finds nothing to
do makes no network calls and no database writes.
"""

import concurrent.futures
import os
import time

import db
import liveness
import m3u
import net
import services

LOCK_NAME = "zemy:renew"
DEFAULT_SKEW_MINUTES = 45
DEFAULT_STALE_MINUTES = 90
DEFAULT_MAX_PROBES = 400
DEFAULT_PROBE_WORKERS = 8
# Read the channel table a page at a time, so a 512 MB container never holds
# every channel at once.
DEFAULT_CANDIDATE_BATCH = 200


# ---------------------------------------------------------------------------
# Choosing what to renew
# ---------------------------------------------------------------------------

def _number_env(name: str, default) -> float:
    try:
        return max(0.0, float(os.environ.get(name, "") or default))
    except (TypeError, ValueError):
        return float(default)


def renewal_reason(channel, now=None, skew_minutes=None, stale_minutes=None) -> str:
    """Why this channel needs a new link, or "" when the stored one is fresh.

    ``expiring`` means the link's own expiry is inside the skew window (an
    already expired link counts too). ``stale`` means the link is signed but its
    expiry cannot be read, and the last check is older than the stale window.
    Unsigned links never need a token renewal.
    """
    now = int(now or time.time())
    if skew_minutes is None:
        skew_minutes = _number_env("RENEW_SKEW_MINUTES", DEFAULT_SKEW_MINUTES)
    if stale_minutes is None:
        stale_minutes = _number_env("RENEW_STALE_MINUTES", DEFAULT_STALE_MINUTES)
    url = (channel.get("url") or "").strip()
    if not url or not liveness.is_signed(url):
        return ""
    expiry = liveness.token_expiry(url)
    if expiry:
        if expiry - now <= skew_minutes * 60:
            return "expiring"
        return ""
    checked_at = int(channel.get("last_checked_at") or 0)
    if not checked_at or now - checked_at >= stale_minutes * 60:
        return "stale"
    return ""


def select_expiring(channels, now=None, skew_minutes=None, stale_minutes=None) -> list:
    """Return only the channels whose signed link needs to be renewed."""
    return [
        channel for channel in channels
        if renewal_reason(channel, now, skew_minutes, stale_minutes)
    ]


# ---------------------------------------------------------------------------
# Matching the provider's fresh links
# ---------------------------------------------------------------------------

def _key(item) -> str:
    return (item.get("tvg_id") or "").strip().lower() or (item.get("name") or "").strip().lower()


def match_source_urls(channels, parsed_channels) -> dict:
    """Map channel id to the provider's new URL, only when it really changed.

    The new URL must look like a stream URL. Anything else keeps the old link.
    """
    by_key = {}
    for item in parsed_channels or []:
        key = _key(item)
        if key:
            by_key.setdefault(key, item)
    changes = {}
    for channel in channels:
        match = by_key.get(_key(channel))
        if not match:
            continue
        new_url = (match.get("url") or "").strip()
        old_url = (channel.get("url") or "").strip()
        if not new_url or new_url == old_url or not m3u.is_stream_url(new_url):
            continue
        changes[channel["id"]] = new_url
    return changes


def apply_replacements(channels, replacements: dict) -> list:
    """Return copies of ``channels`` with the renewed URLs in place."""
    out = []
    for channel in channels:
        copy = dict(channel)
        new_url = (replacements or {}).get(channel.get("id"))
        if new_url:
            copy["url"] = new_url
        out.append(copy)
    return out


# ---------------------------------------------------------------------------
# Fetching the source playlist
# ---------------------------------------------------------------------------

def _browser_text(url: str, timeout_ms: int = 30000) -> str:
    """Fetch the owner's own subscription URL through a real browser.

    Some providers only answer their playlist endpoint after a browser has run
    their JavaScript. Playwright is optional: when it is not installed this
    returns "" and the caller falls back to a plain fetch error.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return ""
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page(user_agent=net.USER_AGENT)
                response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                if response is not None:
                    try:
                        return response.text() or ""
                    except Exception:
                        pass
                return page.content() or ""
            finally:
                browser.close()
    except Exception:
        return ""


def fetch_source_text(source_url: str, timeout: float = 15.0) -> str:
    """Fetch the source playlist, with a browser fallback when enabled."""
    error = None
    try:
        text, _final = net.fetch_playlist_text(source_url, timeout=timeout)
        return text
    except (net.UnsafeURL, OSError) as exc:
        error = exc
    if os.environ.get("RENEW_BROWSER_FALLBACK", "1").strip() == "0":
        raise OSError(str(error))
    text = _browser_text(source_url)
    if "#EXTM3U" not in text[:4096].upper():
        raise OSError("the source did not return an M3U playlist%s" % (
            f": {error}" if error else ""
        ))
    return text


# ---------------------------------------------------------------------------
# Proving a new link works
# ---------------------------------------------------------------------------

def prove_urls(changes: dict, channels_by_id: dict, probe=None, workers=None) -> dict:
    """Keep only the new URLs that a real probe reports as online."""
    if not changes:
        return {}
    probe = probe or (lambda url, user_agent, referrer: net.probe_stream(
        url, user_agent, referrer, 8.0))
    if workers is None:
        workers = int(_number_env("RENEW_PROBE_WORKERS", DEFAULT_PROBE_WORKERS)) or 1

    def check(item):
        channel_id, url = item
        channel = channels_by_id.get(channel_id) or {}
        try:
            result = probe(url, channel.get("user_agent") or "", channel.get("referrer") or "")
        except Exception:
            return channel_id, ""
        if (result or {}).get("status") == "online":
            return channel_id, url
        return channel_id, ""

    proven = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 32))) as pool:
        for channel_id, url in pool.map(check, list(changes.items())):
            if url:
                proven[channel_id] = url
    return proven


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def candidate_batch_size() -> int:
    """How many channel rows to read per query (``RENEW_CANDIDATE_BATCH``)."""
    size = int(_number_env("RENEW_CANDIDATE_BATCH", DEFAULT_CANDIDATE_BATCH))
    return max(1, min(size or DEFAULT_CANDIDATE_BATCH, 1000))


def iter_candidates(batch_size=None):
    """Yield enabled channels of enabled M3U sources, one page at a time.

    Uses keyset paging on ``(source_id, channel id)``, so only one page of rows
    is in memory. Nothing is held open between pages, and the caller can stop
    early without leaving a cursor or transaction behind.
    """
    size = int(batch_size or candidate_batch_size())
    size = max(1, min(size, 1000))
    last_source, last_id = "", ""
    while True:
        with db.get_db() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.name, c.url, c.tvg_id, c.user_agent, c.referrer,
                       c.last_checked_at, c.source_id, s.url AS source_url,
                       s.name AS source_name
                  FROM channels c
                  JOIN provider_sources s ON s.id = c.source_id
                 WHERE c.enabled = 1 AND s.enabled = 1 AND s.provider_type = 'm3u'
                   AND (s.id, c.id) > (%s::text, %s::text)
                 ORDER BY s.id, c.id
                 LIMIT %s
                """,
                (last_source, last_id, size),
            ).fetchall()
        if not rows:
            return
        for row in rows:
            yield dict(row)
        if len(rows) < size:
            return
        last_source, last_id = str(rows[-1]["source_id"]), str(rows[-1]["id"])


def load_candidates() -> list:
    """Enabled channels that belong to an enabled M3U subscription source."""
    return list(iter_candidates())


def export_enabled() -> bool:
    """Whether to write ``output/*.m3u`` (off with ``RENEW_EXPORT=0``).

    A short-lived cron container has no use for the files: the panel serves
    playlists from the database. The GitHub workflow keeps the export on so the
    playlists stay in the repository.
    """
    return os.environ.get("RENEW_EXPORT", "1").strip() != "0"


def store_renewed(renewed: dict, channels_by_id: dict) -> int:
    """Write proven URLs back. The old URL is part of the WHERE guard."""
    if not renewed:
        return 0
    stored = 0
    now = int(time.time())
    touched = set()
    with db.get_db() as conn:
        for channel_id, new_url in renewed.items():
            channel = channels_by_id.get(channel_id) or {}
            old_url = (channel.get("url") or "").strip()
            if not old_url:
                continue
            cur = conn.execute(
                "UPDATE channels SET url = %s, status = 'online', latency_ms = 0, "
                "last_checked_at = %s, fail_count = 0, last_error = '' "
                "WHERE id = %s AND url = %s",
                (new_url, now, channel_id, old_url),
            )
            if cur.rowcount:
                stored += 1
                if channel.get("source_id"):
                    touched.add(channel["source_id"])
        for source_id in touched:
            conn.execute(
                "UPDATE provider_sources SET last_synced_at = %s, last_error = '' WHERE id = %s",
                (now, source_id),
            )
        for playlist_id in [row["playlist_id"] for row in conn.execute(
            "SELECT DISTINCT playlist_id FROM channels WHERE id = ANY(%s)",
            (list(renewed.keys()),),
        ).fetchall()]:
            services.touch_playlist(conn, playlist_id)
    return stored


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def _write_if_changed(path: str, text: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            if fh.read() == text:
                return False
    except OSError:
        pass
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return True


def export_playlists(base_dir: str) -> list:
    """Write every playlist to output/, plus the master channels.m3u."""
    output_dir = os.path.join(base_dir, "output")
    os.makedirs(output_dir, exist_ok=True)
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT id FROM playlists ORDER BY updated_at DESC"
        ).fetchall()
    exported = []
    master_text = None
    master_count = -1
    for row in rows:
        playlist, channels = services.playlist_export(row["id"])
        text = m3u.export_playlist(playlist, channels)
        base_name = m3u.filename_for(playlist["name"])
        for filename in (f"{base_name}.m3u", f"{playlist['id']}.m3u"):
            _write_if_changed(os.path.join(output_dir, filename), text)
        exported.append({"id": playlist["id"], "name": playlist["name"],
                         "channels": len(channels)})
        if len(channels) > master_count:
            master_text = text
            master_count = len(channels)
    if master_text is not None:
        _write_if_changed(os.path.join(output_dir, "channels.m3u"), master_text)
        _write_if_changed(os.path.join(base_dir, "channels.m3u"), master_text)
    return exported


# ---------------------------------------------------------------------------
# One renewal run
# ---------------------------------------------------------------------------

def run(base_dir=None, now=None, probe=None) -> dict:
    """Renew the expiring links, then export. Safe to call twice."""
    base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
    now = int(now or time.time())
    candidates = 0
    expiring = []
    for channel in iter_candidates():
        candidates += 1
        if renewal_reason(channel, now):
            expiring.append(channel)
    channels_by_id = {channel["id"]: channel for channel in expiring}
    summary = {
        "sources": 0, "candidates": candidates, "expiring": len(expiring),
        "matched": 0, "renewed": 0, "skipped": 0, "failed_sources": [],
        "exported": [],
    }

    by_source = {}
    for channel in expiring:
        by_source.setdefault(channel["source_id"], []).append(channel)

    limit = int(_number_env("RENEW_MAX_PROBES", DEFAULT_MAX_PROBES))
    changes = {}
    for source_id, channels in by_source.items():
        summary["sources"] += 1
        source_url = channels[0].get("source_url") or ""
        try:
            text = fetch_source_text(source_url)
        except (OSError, ValueError) as exc:
            summary["failed_sources"].append(
                {"source": channels[0].get("source_name") or source_id,
                 "error": str(exc)[:200]})
            continue
        parsed = m3u.parse_playlist(text)
        found = match_source_urls(channels, parsed["channels"])
        summary["matched"] += len(found)
        for channel_id, url in found.items():
            if len(changes) >= limit:
                break
            changes[channel_id] = url

    proven = prove_urls(changes, channels_by_id, probe=probe)
    summary["renewed"] = store_renewed(proven, channels_by_id)
    summary["skipped"] = len(expiring) - summary["renewed"]
    summary["exported"] = export_playlists(base_dir) if export_enabled() else []
    return summary
