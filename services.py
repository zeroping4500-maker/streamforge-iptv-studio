"""Playlist, channel, source and stream-monitoring logic.

The HTTP layer only parses requests and renders responses. Everything that
touches the database or the network lives here, so the same rules apply to
the panel, the scheduler and the tests.
"""

import concurrent.futures
import os
import re
import threading
import time
import uuid

import db
import liveness
import m3u
import net

MAX_SCAN = 10000
DEFAULT_CHECK_WORKERS = 3
MAX_CHECK_WORKERS = 32
DEFAULT_CATEGORY = "Uncategorized"


def check_workers() -> int:
    """How many streams one check probes at the same time.

    Read from ``CHECK_WORKERS`` on every run, so a small host can lower it
    without a code change. The default is 3 because a 0.2 vCPU instance must
    still answer web requests while a check runs.
    """
    try:
        value = int(os.environ.get("CHECK_WORKERS", "") or DEFAULT_CHECK_WORKERS)
    except ValueError:
        return DEFAULT_CHECK_WORKERS
    return max(1, min(value, MAX_CHECK_WORKERS))


CHECK_WORKERS = check_workers()


class ValidationError(ValueError):
    def __init__(self, message, field="", status=400):
        super().__init__(message)
        self.message = message
        self.field = field
        self.status = status


class NotFound(ValidationError):
    def __init__(self, message="Not found"):
        super().__init__(message, status=404)


def _now() -> int:
    return int(time.time())


def _new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:16]


def _text(value, field, max_len=4000, required=False, default=""):
    value = default if value is None else str(value)
    value = value.strip()
    if required and not value:
        raise ValidationError(f"{field} is required", field)
    if len(value) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters", field)
    return value


def _opt_http_url(value, field, max_len=2000):
    value = _text(value, field, max_len)
    if not value:
        return ""
    if not value.lower().startswith(("http://", "https://")):
        raise ValidationError(f"{field} must start with http:// or https://", field)
    if " " in value:
        raise ValidationError(f"{field} must be a single URL", field)
    return value


def _channel_fields(data: dict, partial: bool) -> dict:
    fields = {}
    specs = {
        "name": ("Name", 300, True),
        "url": ("Stream URL", 4096, True),
        "category": ("Category", 120, False),
        "logo": ("Logo URL", 2000, False),
        "tvg_id": ("EPG ID", 200, False),
        "tvg_name": ("EPG name", 200, False),
        "chno": ("Channel number", 40, False),
        "user_agent": ("User agent", 500, False),
        "referrer": ("Referrer", 2000, False),
    }
    for key, (label, limit, required) in specs.items():
        if key not in data:
            if partial:
                continue
            fields[key] = ""
            continue
        if key == "url":
            value = _text(data.get(key), label, limit, required=not partial)
            if value and not m3u.is_stream_url(value):
                raise ValidationError("Stream URL must be http://, https://, rtmp:// or rtsp://", "url")
            fields[key] = value
        elif key == "logo":
            fields[key] = _opt_http_url(data.get(key), label, limit)
        elif key == "referrer":
            fields[key] = _opt_http_url(data.get(key), label, limit)
        else:
            fields[key] = _text(data.get(key), label, limit, required)
    if "enabled" in data:
        fields["enabled"] = 1 if bool(data.get("enabled")) else 0
    if not partial and not fields.get("name"):
        raise ValidationError("Name is required", "name")
    if not partial and not fields.get("url"):
        raise ValidationError("Stream URL is required", "url")
    return fields


# ---------------------------------------------------------------------------
# Playlists
# ---------------------------------------------------------------------------

def list_playlists() -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.description, p.epg_url, p.created_at, p.updated_at, p.share_version,
                   (SELECT COUNT(*) FROM channels c WHERE c.playlist_id = p.id) AS channel_count,
                   (SELECT COUNT(*) FROM channels c WHERE c.playlist_id = p.id AND c.enabled = 1) AS enabled_count
              FROM playlists p
             ORDER BY lower(p.name)
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_playlist(playlist_id: str) -> dict:
    with db.get_db() as conn:
        row = conn.execute(
            """
            SELECT p.*, (SELECT COUNT(*) FROM channels c WHERE c.playlist_id = p.id) AS channel_count,
                   (SELECT COUNT(*) FROM channels c WHERE c.playlist_id = p.id AND c.enabled = 1) AS enabled_count
              FROM playlists p WHERE p.id = %s
            """,
            (playlist_id,),
        ).fetchone()
    if not row:
        raise NotFound("Playlist not found")
    return dict(row)


def create_playlist(name, description="", epg_url="") -> dict:
    name = _text(name, "Name", 120, required=True)
    description = _text(description, "Description", 500)
    epg_url = _opt_http_url(epg_url, "EPG URL")
    pid = _new_id("pl_")
    now = _now()
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO playlists (id, name, description, epg_url, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (pid, name, description, epg_url, now, now),
        )
    return get_playlist(pid)


def update_playlist(playlist_id, data: dict) -> dict:
    current = get_playlist(playlist_id)
    fields = {}
    if "name" in data:
        fields["name"] = _text(data.get("name"), "Name", 120, required=True)
    if "description" in data:
        fields["description"] = _text(data.get("description"), "Description", 500)
    if "epg_url" in data:
        fields["epg_url"] = _opt_http_url(data.get("epg_url"), "EPG URL")
    if not fields:
        return current
    fields["updated_at"] = _now()
    assignments = ", ".join(f"{key} = %s" for key in fields)
    with db.get_db() as conn:
        conn.execute(
            f"UPDATE playlists SET {assignments} WHERE id = %s",
            tuple(fields.values()) + (playlist_id,),
        )
    return get_playlist(playlist_id)


def delete_playlist(playlist_id) -> None:
    with db.get_db() as conn:
        cur = conn.execute("DELETE FROM playlists WHERE id = %s", (playlist_id,))
    if cur.rowcount == 0:
        raise NotFound("Playlist not found")


def _copy_rows(rows, playlist_id):
    out = []
    for row in rows:
        out.append((
            _new_id("ch_"), playlist_id, row["name"], row["url"], row["logo"] or "",
            row["category"] or DEFAULT_CATEGORY, row["tvg_id"] or "", row["tvg_name"] or "",
            row["chno"] or "", row["user_agent"] or "", row["referrer"] or "",
            row["status"] or "unknown", int(row["latency_ms"] or 0),
            int(row["last_checked_at"] or 0), int(row["fail_count"] or 0),
            row["last_error"] or "", 1 if row["enabled"] else 0, int(row["position"] or 0),
            row["source_id"] or "",
        ))
    return out


CHANNEL_INSERT_SQL = """
INSERT INTO channels (id, playlist_id, name, url, logo, category, tvg_id, tvg_name, chno,
                      user_agent, referrer, status, latency_ms, last_checked_at, fail_count,
                      last_error, enabled, position, source_id)
VALUES %s
"""


def duplicate_playlist(playlist_id, name=None) -> dict:
    source = get_playlist(playlist_id)
    new_name = _text(name, "Name", 120) or f"{source['name']} copy"
    new_id = _new_id("pl_")
    now = _now()
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO playlists (id, name, description, epg_url, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (new_id, new_name, source["description"] or "", source["epg_url"] or "", now, now),
        )
        rows = conn.execute("SELECT * FROM channels WHERE playlist_id = %s", (playlist_id,)).fetchall()
        conn.execute_values(CHANNEL_INSERT_SQL, _copy_rows(rows, new_id))
    return get_playlist(new_id)


def rotate_share(playlist_id) -> dict:
    with db.get_db() as conn:
        row = conn.execute(
            "UPDATE playlists SET share_version = share_version + 1 WHERE id = %s RETURNING share_version",
            (playlist_id,),
        ).fetchone()
    if not row:
        raise NotFound("Playlist not found")
    return {"share_version": row["share_version"], "key": share_key(playlist_id, row["share_version"])}


def share_key(playlist_id, version=0) -> str:
    import auth
    return auth.share_token(playlist_id, version)


def share_path(playlist: dict, extension=".m3u") -> str:
    key = share_key(playlist["id"], playlist.get("share_version") or 0)
    return f"/m3u/{playlist['id']}{extension}?key={key}"


# ---------------------------------------------------------------------------
# Channels
# ---------------------------------------------------------------------------

def _effective(item: dict) -> dict:
    now = _now()
    state, note = liveness.effective_status(
        item.get("status"), item.get("url") or "", item.get("last_checked_at") or 0, now
    )
    item["status"] = state
    item["status_note"] = note
    item["expires_at"] = liveness.token_expiry(item.get("url") or "")
    return item


def _channel_query(playlist_id=None, query="", category="", include_playlist_name=False):
    where, params = [], []
    if playlist_id:
        where.append("c.playlist_id = %s")
        params.append(playlist_id)
    if query:
        where.append("(lower(c.name) LIKE lower(%s) OR lower(c.category) LIKE lower(%s))")
        params.extend([f"%{query}%", f"%{query}%"])
    if category:
        where.append("c.category = %s")
        params.append(category)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    select = "c.*" + (", p.name AS playlist_name" if include_playlist_name else "")
    join = " LEFT JOIN playlists p ON p.id = c.playlist_id" if include_playlist_name else ""
    with db.get_db() as conn:
        rows = conn.execute(
            f"SELECT {select} FROM channels c{join}{clause} ORDER BY lower(c.name) LIMIT %s",
            tuple(params) + (MAX_SCAN,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_channels(playlist_id, query="", category="", status="", sort="name",
                  limit=50, offset=0) -> dict:
    items = [_effective(row) for row in _channel_query(playlist_id, query, category)]
    if status:
        items = [i for i in items if i.get("status") == status]
    if sort == "category":
        items.sort(key=lambda i: ((i.get("category") or "").lower(), (i.get("name") or "").lower()))
    elif sort == "updated":
        items.sort(key=lambda i: int(i.get("last_checked_at") or 0), reverse=True)
    elif sort == "latency":
        items.sort(key=lambda i: int(i.get("latency_ms") or 0))
    elif sort == "status":
        order = {"offline": 0, "warning": 1, "unknown": 2, "online": 3}
        items.sort(key=lambda i: (order.get(i.get("status"), 4), (i.get("name") or "").lower()))
    else:
        items.sort(key=lambda i: (i.get("position") or 0, (i.get("name") or "").lower()))
    total = len(items)
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    return {"total": total, "items": items[offset:offset + limit], "truncated": total >= MAX_SCAN}


def get_channel(channel_id) -> dict:
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM channels WHERE id = %s", (channel_id,)).fetchone()
    if not row:
        raise NotFound("Channel not found")
    return _effective(dict(row))


def create_channel(playlist_id, data) -> dict:
    get_playlist(playlist_id)
    fields = _channel_fields(data, partial=False)
    fields["category"] = fields.get("category") or DEFAULT_CATEGORY
    channel_id = _new_id("ch_")
    with db.get_db() as conn:
        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 AS pos FROM channels WHERE playlist_id = %s",
            (playlist_id,),
        ).fetchone()["pos"]
        conn.execute(
            """
            INSERT INTO channels (id, playlist_id, name, url, logo, category, tvg_id, tvg_name, chno,
                                  user_agent, referrer, status, enabled, position)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'unknown', %s, %s)
            """,
            (channel_id, playlist_id, fields["name"], fields["url"], fields["logo"],
             fields["category"], fields["tvg_id"], fields["tvg_name"], fields["chno"],
             fields["user_agent"], fields["referrer"], fields.get("enabled", 1), position),
        )
        touch_playlist(conn, playlist_id)
    return get_channel(channel_id)


def update_channel(channel_id, data) -> dict:
    current = get_channel(channel_id)
    fields = _channel_fields(data, partial=True)
    if "category" in fields and not fields["category"]:
        fields["category"] = DEFAULT_CATEGORY
    if not fields:
        return current
    assignments = ", ".join(f"{key} = %s" for key in fields)
    with db.get_db() as conn:
        conn.execute(
            f"UPDATE channels SET {assignments} WHERE id = %s",
            tuple(fields.values()) + (channel_id,),
        )
        if "url" in fields and fields["url"] != current["url"]:
            conn.execute(
                "UPDATE channels SET status = 'unknown', latency_ms = 0, last_checked_at = 0, "
                "fail_count = 0, last_error = '' WHERE id = %s",
                (channel_id,),
            )
        touch_playlist(conn, current["playlist_id"])
    return get_channel(channel_id)


def delete_channel(channel_id) -> None:
    with db.get_db() as conn:
        row = conn.execute("SELECT playlist_id FROM channels WHERE id = %s", (channel_id,)).fetchone()
        if not row:
            raise NotFound("Channel not found")
        conn.execute("DELETE FROM channels WHERE id = %s", (channel_id,))
        touch_playlist(conn, row["playlist_id"])


def toggle_channel(channel_id, enabled) -> dict:
    return update_channel(channel_id, {"enabled": bool(enabled)})


def bulk_channels(ids, action) -> dict:
    """Apply one action to many channels. Only ids and known actions are accepted."""
    if not isinstance(ids, list):
        raise ValidationError("Select at least one channel.", "ids")
    clean = []
    for value in ids:
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value) and value not in clean:
            clean.append(value)
        if len(clean) >= 5000:
            break
    if not clean:
        raise ValidationError("Select at least one channel.", "ids")
    if action not in ("delete", "enable", "disable", "check"):
        raise ValidationError("Unknown bulk action.", "action")
    if action == "check":
        return {"job_id": start_check(channel_ids=clean, trigger="manual_bulk")}
    marks = ", ".join(["%s"] * len(clean))
    with db.get_db() as conn:
        playlists = [row["playlist_id"] for row in conn.execute(
            f"SELECT DISTINCT playlist_id FROM channels WHERE id IN ({marks})", tuple(clean)
        ).fetchall()]
        if action == "delete":
            cur = conn.execute(f"DELETE FROM channels WHERE id IN ({marks})", tuple(clean))
        else:
            cur = conn.execute(
                f"UPDATE channels SET enabled = %s WHERE id IN ({marks})",
                (1 if action == "enable" else 0,) + tuple(clean),
            )
        affected = cur.rowcount
        for playlist_id in playlists:
            touch_playlist(conn, playlist_id)
    return {"ok": True, "affected": affected}


def touch_playlist(conn, playlist_id) -> None:
    conn.execute("UPDATE playlists SET updated_at = %s WHERE id = %s", (_now(), playlist_id))


def categories(playlist_id) -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT COALESCE(NULLIF(category, ''), %s) AS name, COUNT(*) AS count "
            "FROM channels WHERE playlist_id = %s GROUP BY 1 ORDER BY lower(COALESCE(NULLIF(category, ''), %s))",
            (DEFAULT_CATEGORY, playlist_id, DEFAULT_CATEGORY),
        ).fetchall()
    return [{"name": r["name"], "count": r["count"]} for r in rows]


def rename_category(playlist_id, old_name, new_name) -> int:
    old_name = _text(old_name, "Category", 120, required=True)
    new_name = _text(new_name, "Category", 120, required=True)
    with db.get_db() as conn:
        cur = conn.execute(
            "UPDATE channels SET category = %s WHERE playlist_id = %s AND COALESCE(NULLIF(category, ''), %s) = %s",
            (new_name, playlist_id, DEFAULT_CATEGORY, old_name),
        )
        touch_playlist(conn, playlist_id)
    return cur.rowcount


def delete_category(playlist_id, name) -> int:
    name = _text(name, "Category", 120, required=True)
    with db.get_db() as conn:
        cur = conn.execute(
            "DELETE FROM channels WHERE playlist_id = %s AND COALESCE(NULLIF(category, ''), %s) = %s",
            (playlist_id, DEFAULT_CATEGORY, name),
        )
        touch_playlist(conn, playlist_id)
    return cur.rowcount


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

def _existing_urls(playlist_id) -> set:
    with db.get_db() as conn:
        rows = conn.execute("SELECT url FROM channels WHERE playlist_id = %s", (playlist_id,)).fetchall()
    return {r["url"] for r in rows if r["url"]}


def import_preview(playlist_id, text, source_name="") -> dict:
    get_playlist(playlist_id)
    parsed = m3u.parse_playlist(text or "")
    if not parsed["channels"]:
        raise ValidationError("No channels were found in this playlist")
    new, duplicates = m3u.unique_channels(parsed["channels"], _existing_urls(playlist_id))
    counts = {}
    for channel in new:
        counts[channel["category"]] = counts.get(channel["category"], 0) + 1
    category_rows = sorted(
        ({"name": k, "count": v} for k, v in counts.items()), key=lambda r: (-r["count"], r["name"].lower())
    )
    return {
        "total": len(parsed["channels"]),
        "new": len(new),
        "duplicates": len(duplicates),
        "skipped": parsed["skipped"],
        "epg_url": parsed["epg_url"],
        "source_name": source_name,
        "categories": category_rows,
        "sample": [
            {"name": c["name"], "category": c["category"], "url": c["url"][:160], "duplicate": False}
            for c in new[:12]
        ],
    }


def import_apply(playlist_id, text, categories_selected=None, source_id="", epg_url="") -> dict:
    get_playlist(playlist_id)
    parsed = m3u.parse_playlist(text or "")
    if not parsed["channels"]:
        raise ValidationError("No channels were found in this playlist")
    selected = {str(c) for c in (categories_selected or [])}
    candidates = parsed["channels"]
    if selected:
        candidates = [c for c in candidates if c["category"] in selected]
    new, duplicates = m3u.unique_channels(candidates, _existing_urls(playlist_id))
    if not new:
        return {"imported": 0, "duplicates": len(duplicates), "skipped": parsed["skipped"]}
    rows = []
    with db.get_db() as conn:
        start = conn.execute(
            "SELECT COALESCE(MAX(position), 0) AS pos FROM channels WHERE playlist_id = %s",
            (playlist_id,),
        ).fetchone()["pos"]
        for index, channel in enumerate(new, start=1):
            rows.append((
                _new_id("ch_"), playlist_id, channel["name"], channel["url"], channel["logo"],
                channel["category"] or DEFAULT_CATEGORY, channel["tvg_id"], channel["tvg_name"],
                channel["chno"], channel["user_agent"], channel["referrer"], 1, start + index,
                source_id,
            ))
        conn.execute_values(
            """
            INSERT INTO channels (id, playlist_id, name, url, logo, category, tvg_id, tvg_name, chno,
                                  user_agent, referrer, enabled, position, source_id)
            VALUES %s
            """,
            rows,
        )
        if epg_url and not _playlist_epg(conn, playlist_id):
            conn.execute("UPDATE playlists SET epg_url = %s WHERE id = %s", (epg_url, playlist_id))
        touch_playlist(conn, playlist_id)
        if source_id:
            conn.execute(
                "UPDATE provider_sources SET channel_count = %s, last_synced_at = %s, last_error = '' WHERE id = %s",
                (len(rows), _now(), source_id),
            )
    return {"imported": len(rows), "duplicates": len(duplicates), "skipped": parsed["skipped"]}


def _playlist_epg(conn, playlist_id):
    row = conn.execute("SELECT epg_url FROM playlists WHERE id = %s", (playlist_id,)).fetchone()
    return (row["epg_url"] if row else "") or ""


# ---------------------------------------------------------------------------
# Sources (subscription M3U URLs that can be re-synced)
# ---------------------------------------------------------------------------

def list_sources() -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            """
            SELECT s.*,
                   (SELECT COUNT(*) FROM channels c WHERE c.source_id = s.id) AS linked_channels
              FROM provider_sources s
             WHERE s.provider_type = 'm3u'
             ORDER BY s.position, lower(s.name)
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_source(source_id) -> dict:
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM provider_sources WHERE id = %s", (source_id,)).fetchone()
    if not row:
        raise NotFound("Source not found")
    return dict(row)


def create_source(name, url) -> dict:
    name = _text(name, "Name", 120, required=True)
    url = _opt_http_url(url, "Playlist URL")
    if not url:
        raise ValidationError("Playlist URL is required", "url")
    source_id = _new_id("src_")
    with db.get_db() as conn:
        position = conn.execute(
            "SELECT COALESCE(MAX(position), 0) + 1 AS pos FROM provider_sources"
        ).fetchone()["pos"]
        conn.execute(
            "INSERT INTO provider_sources (id, name, url, badge, provider_type, position) "
            "VALUES (%s, %s, %s, 'M3U', 'm3u', %s)",
            (source_id, name, url, position),
        )
    return get_source(source_id)


def update_source(source_id, data) -> dict:
    get_source(source_id)
    fields = {}
    if "name" in data:
        fields["name"] = _text(data.get("name"), "Name", 120, required=True)
    if "url" in data:
        fields["url"] = _opt_http_url(data.get("url"), "Playlist URL")
    if "enabled" in data:
        fields["enabled"] = 1 if data.get("enabled") else 0
    if fields:
        assignments = ", ".join(f"{key} = %s" for key in fields)
        with db.get_db() as conn:
            conn.execute(
                f"UPDATE provider_sources SET {assignments} WHERE id = %s",
                tuple(fields.values()) + (source_id,),
            )
    return get_source(source_id)


def delete_source(source_id) -> None:
    with db.get_db() as conn:
        conn.execute("UPDATE channels SET source_id = '' WHERE source_id = %s", (source_id,))
        cur = conn.execute("DELETE FROM provider_sources WHERE id = %s", (source_id,))
    if cur.rowcount == 0:
        raise NotFound("Source not found")


def sync_source(source_id, playlist_id, user_agent="", referrer="") -> dict:
    source = get_source(source_id)
    if (source.get("provider_type") or "") != "m3u":
        raise ValidationError("Only M3U subscription sources can be synced")
    if not source["enabled"]:
        raise ValidationError("This source is disabled")
    playlist = get_playlist(playlist_id)
    try:
        text, _final = net.fetch_playlist_text(source["url"], user_agent, referrer)
    except net.UnsafeURL as exc:
        _mark_source_error(source_id, f"Blocked URL: {exc}")
        raise ValidationError(f"Blocked URL: {exc}", status=400)
    except OSError as exc:
        _mark_source_error(source_id, str(exc))
        raise ValidationError(f"The source could not be fetched: {exc}", status=502)
    parsed = m3u.parse_playlist(text)
    channels = parsed["channels"]
    if not channels:
        _mark_source_error(source_id, "The source returned no channels")
        raise ValidationError("The source returned no channels", status=502)

    added = updated = 0
    with db.get_db() as conn:
        existing = conn.execute(
            "SELECT id, name, tvg_id, url, source_id FROM channels WHERE playlist_id = %s",
            (playlist_id,),
        ).fetchall()
        by_key = {}
        for row in existing:
            key = (row["tvg_id"] or "").strip().lower() or (row["name"] or "").strip().lower()
            if key:
                by_key.setdefault(key, row)
        start = conn.execute(
            "SELECT COALESCE(MAX(position), 0) AS pos FROM channels WHERE playlist_id = %s",
            (playlist_id,),
        ).fetchone()["pos"]
        rows = []
        index = 0
        for channel in channels:
            key = (channel.get("tvg_id") or "").strip().lower() or (channel.get("name") or "").strip().lower()
            match = by_key.get(key)
            if match and channel["url"] and channel["url"] != match["url"] and m3u.is_stream_url(channel["url"]):
                # Refresh only the signed URL. The last working URL is replaced
                # solely by a URL that came back from the provider itself.
                conn.execute(
                    "UPDATE channels SET url = %s, source_id = %s, status = 'unknown', "
                    "last_checked_at = 0, last_error = '' WHERE id = %s",
                    (channel["url"], source_id, match["id"]),
                )
                updated += 1
                continue
            if match:
                # Link a matching channel that no source owns yet, so the
                # source shows its channels and re-syncs keep it up to date.
                if not match["source_id"]:
                    conn.execute(
                        "UPDATE channels SET source_id = %s WHERE id = %s",
                        (source_id, match["id"]),
                    )
                    updated += 1
                continue
            index += 1
            rows.append((
                _new_id("ch_"), playlist_id, channel["name"], channel["url"], channel["logo"],
                channel["category"] or DEFAULT_CATEGORY, channel["tvg_id"], channel["tvg_name"],
                channel["chno"], channel["user_agent"], channel["referrer"], 1, start + index,
                source_id,
            ))
        conn.execute_values(
            """
            INSERT INTO channels (id, playlist_id, name, url, logo, category, tvg_id, tvg_name, chno,
                                  user_agent, referrer, enabled, position, source_id)
            VALUES %s
            """,
            rows,
        )
        added = len(rows)
        if parsed["epg_url"] and not _playlist_epg(conn, playlist_id):
            conn.execute("UPDATE playlists SET epg_url = %s WHERE id = %s", (parsed["epg_url"], playlist_id))
        conn.execute(
            "UPDATE provider_sources SET channel_count = %s, last_synced_at = %s, last_error = '' WHERE id = %s",
            (len(channels), _now(), source_id),
        )
        touch_playlist(conn, playlist_id)
    return {
        "source": source["name"],
        "playlist": playlist["name"],
        "added": added,
        "updated": updated,
        "unchanged": len(channels) - added - updated,
        "skipped": parsed["skipped"],
    }


def _mark_source_error(source_id, message):
    try:
        with db.get_db() as conn:
            conn.execute(
                "UPDATE provider_sources SET last_error = %s WHERE id = %s",
                (str(message)[:300], source_id),
            )
    except Exception:
        pass


def refresh_due_sources(max_age_hours: float) -> list:
    """Re-sync enabled sources for every playlist that uses them."""
    cutoff = _now() - int(max_age_hours * 3600)
    results = []
    with db.get_db() as conn:
        sources = conn.execute(
            "SELECT id, name FROM provider_sources WHERE enabled = 1 AND provider_type = 'm3u' "
            "AND (last_synced_at = 0 OR last_synced_at < %s)",
            (cutoff,),
        ).fetchall()
        links = conn.execute(
            "SELECT DISTINCT source_id, playlist_id FROM channels WHERE source_id <> ''"
        ).fetchall()
    targets = {}
    for link in links:
        targets.setdefault(link["source_id"], []).append(link["playlist_id"])
    for source in sources:
        for playlist_id in targets.get(source["id"], []):
            try:
                results.append(sync_source(source["id"], playlist_id))
            except Exception as exc:
                results.append({"source": source["name"], "error": str(exc)[:200]})
    return results


# ---------------------------------------------------------------------------
# Stream monitoring
# ---------------------------------------------------------------------------

_JOBS = {}
_JOBS_LOCK = threading.Lock()
_JOB_ORDER = []


def _job_update(job_id, **fields):
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job:
            job.update(fields)


def get_job(job_id):
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def _new_job(kind, total) -> str:
    job_id = _new_id("job_")
    with _JOBS_LOCK:
        _JOBS[job_id] = {
            "id": job_id, "kind": kind, "status": "running", "total": total, "done": 0,
            "online": 0, "offline": 0, "unknown": 0, "started_at": _now(),
            "finished_at": 0, "error": "",
        }
        _JOB_ORDER.append(job_id)
        while len(_JOB_ORDER) > 30:
            _JOBS.pop(_JOB_ORDER.pop(0), None)
    return job_id


def _channels_for_check(playlist_id=None, channel_ids=None) -> list:
    if channel_ids:
        marks = ",".join(["%s"] * len(channel_ids))
        with db.get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM channels WHERE id IN ({marks})", tuple(channel_ids)
            ).fetchall()
        return [dict(r) for r in rows]
    where = " WHERE enabled = 1"
    params = ()
    if playlist_id:
        where += " AND playlist_id = %s"
        params = (playlist_id,)
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM channels" + where + " ORDER BY lower(name) LIMIT %s",
            params + (MAX_SCAN,),
        ).fetchall()
    return [dict(r) for r in rows]


def start_check(playlist_id=None, channel_ids=None, trigger="manual") -> str:
    channels = _channels_for_check(playlist_id, channel_ids)
    job_id = _new_job("check", len(channels))
    thread = threading.Thread(
        target=_run_check_job, args=(job_id, channels, trigger), daemon=True,
        name=f"check-{job_id[-6:]}",
    )
    thread.start()
    return job_id


def _run_check_job(job_id, channels, trigger):
    try:
        _check_many(job_id, channels, trigger)
        _job_update(job_id, status="done", finished_at=_now())
    except Exception as exc:
        _job_update(job_id, status="error", error=str(exc)[:300], finished_at=_now())


def _check_many(job_id, channels, trigger="manual"):
    if not channels:
        return {"total": 0, "online": 0, "offline": 0}
    online = offline = unknown = 0
    started = _now()
    with concurrent.futures.ThreadPoolExecutor(max_workers=check_workers()) as pool:
        futures = {
            pool.submit(net.probe_stream, ch["url"], ch.get("user_agent") or "",
                        ch.get("referrer") or "", 8.0): ch
            for ch in channels
        }
        for future in concurrent.futures.as_completed(futures):
            channel = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {"status": "unknown", "latency_ms": 0, "error": str(exc)[:200],
                          "checked_at": _now()}
            _store_check_result(channel, result)
            state = result.get("status")
            if state == "online":
                online += 1
            elif state == "offline":
                offline += 1
            else:
                unknown += 1
            _job_update(job_id, done=online + offline + unknown, online=online,
                        offline=offline, unknown=unknown)
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO health_logs (id, ran_at, trigger_type, total_checked, online_count, "
            "offline_count, failovers_count) VALUES (%s, %s, %s, %s, %s, %s, 0)",
            (_new_id("hl_"), started, trigger[:60], len(channels), online, offline),
        )
    return {"total": len(channels), "online": online, "offline": offline, "unknown": unknown}


def _store_check_result(channel, result):
    state = result.get("status") if result.get("status") in ("online", "offline", "unknown") else "unknown"
    fail_count = 0 if state == "online" else int(channel.get("fail_count") or 0) + 1
    with db.get_db() as conn:
        conn.execute(
            "UPDATE channels SET status = %s, latency_ms = %s, last_checked_at = %s, "
            "fail_count = %s, last_error = %s WHERE id = %s",
            (state, int(result.get("latency_ms") or 0), int(result.get("checked_at") or _now()),
             fail_count, str(result.get("error") or "")[:300], channel["id"]),
        )


def run_check_sync(playlist_id=None, channel_ids=None, trigger="scheduled") -> dict:
    """Blocking check used by the scheduler and the CLI (job lock held by caller)."""
    channels = _channels_for_check(playlist_id, channel_ids)
    job_id = _new_job("check", len(channels))
    try:
        summary = _check_many(job_id, channels, trigger)
        _job_update(job_id, status="done", finished_at=_now())
        return summary
    except Exception as exc:
        _job_update(job_id, status="error", error=str(exc)[:300], finished_at=_now())
        raise


def monitor_channels(query="", status="", playlist_id="", sort="status", limit=50, offset=0) -> dict:
    rows = _channel_query(playlist_id or None, query, include_playlist_name=True)
    items = [_effective(row) for row in rows]
    if status:
        if status == "attention":
            items = [i for i in items if i.get("status") in ("offline", "unknown", "warning")]
        else:
            items = [i for i in items if i.get("status") == status]
    order = {"offline": 0, "unknown": 1, "warning": 2, "online": 3}
    if sort == "name":
        items.sort(key=lambda i: (i.get("name") or "").lower())
    elif sort == "latency":
        items.sort(key=lambda i: (-int(i.get("latency_ms") or 0), (i.get("name") or "").lower()))
    else:
        items.sort(key=lambda i: (order.get(i.get("status"), 4), -int(i.get("last_checked_at") or 0)))
    total = len(items)
    limit = max(1, min(int(limit or 50), 200))
    offset = max(0, int(offset or 0))
    return {"total": total, "items": items[offset:offset + limit]}


# ---------------------------------------------------------------------------
# Operational summary
# ---------------------------------------------------------------------------

def overview() -> dict:
    with db.get_db() as conn:
        counts = conn.execute(
            """
            SELECT (SELECT COUNT(*) FROM playlists) AS playlists,
                   (SELECT COUNT(*) FROM channels) AS channels,
                   (SELECT COUNT(*) FROM channels WHERE enabled = 1) AS channels_enabled,
                   (SELECT COUNT(*) FROM provider_sources WHERE provider_type = 'm3u') AS sources,
                   (SELECT COUNT(*) FROM provider_sources
                     WHERE enabled = 1 AND provider_type = 'm3u') AS sources_enabled,
                   (SELECT COUNT(*) FROM admin_sessions WHERE expires_at > %s) AS sessions
            """,
            (_now(),),
        ).fetchone()
        last_health = conn.execute(
            "SELECT ran_at, trigger_type, total_checked, online_count, offline_count "
            "FROM health_logs ORDER BY ran_at DESC LIMIT 1"
        ).fetchone()
        status_rows = conn.execute(
            "SELECT status, COUNT(*) AS n FROM channels WHERE enabled = 1 GROUP BY status"
        ).fetchall()
        playlists = conn.execute(
            """
            SELECT p.id, p.name, COUNT(c.id) AS channel_count
              FROM playlists p LEFT JOIN channels c ON c.playlist_id = p.id
             GROUP BY p.id, p.name ORDER BY lower(p.name)
            """
        ).fetchall()
    statuses = {row["status"] or "unknown": row["n"] for row in status_rows}
    data = dict(counts)
    data["status_counts"] = {
        "online": statuses.get("online", 0),
        "offline": statuses.get("offline", 0),
        "unknown": statuses.get("unknown", 0),
    }
    data["last_health"] = dict(last_health) if last_health else None
    data["playlist_summary"] = [dict(row) for row in playlists]
    data["storage"] = db.health()
    return data


def health_logs(limit=30) -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT ran_at, trigger_type, total_checked, online_count, offline_count "
            "FROM health_logs ORDER BY ran_at DESC LIMIT %s",
            (max(1, min(int(limit or 30), 100)),),
        ).fetchall()
    return [dict(r) for r in rows]


def playlist_export(playlist_id, include_disabled=False):
    playlist = get_playlist(playlist_id)
    with db.get_db() as conn:
        where = " WHERE playlist_id = %s" + ("" if include_disabled else " AND enabled = 1")
        rows = conn.execute(
            "SELECT * FROM channels" + where + " ORDER BY position, lower(name)",
            (playlist_id,),
        ).fetchall()
    return playlist, [dict(r) for r in rows]


def public_playlist(playlist_id):
    """Payload for a share link: no admin fields, no signed stream secrets added."""
    playlist, channels = playlist_export(playlist_id)
    return playlist, channels
