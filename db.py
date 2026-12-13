"""PostgreSQL storage for ZEMYIPTV.

The application talks to Neon Postgres through a small connection pool. Every
statement is parameterised. The schema matches the tables the application has
always used, so existing playlists, channels and accounts are preserved;
``init_schema()`` only adds tables, indexes and columns.
"""

import os
import threading
import time

import psycopg2
import psycopg2.extras
from psycopg2 import pool as pg_pool

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

_ENV_LOCK = threading.Lock()
_ENV_LOADED = False


def load_env(path: str = None) -> None:
    """Load key=value pairs from .env without overriding real environment vars."""
    global _ENV_LOADED
    with _ENV_LOCK:
        if _ENV_LOADED:
            return
        _ENV_LOADED = True
        path = path or os.path.join(BASE_DIR, ".env")
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = value
        except OSError:
            pass


class DatabaseUnavailable(RuntimeError):
    """Raised when no database is configured or reachable."""


def database_url() -> str:
    load_env()
    return (os.environ.get("DATABASE_URL") or "").strip()


def configured() -> bool:
    return bool(database_url())


def _dsn() -> str:
    url = database_url()
    if not url:
        raise DatabaseUnavailable(
            "DATABASE_URL is not set. Add your Postgres connection string to the "
            "environment (see .env.example)."
        )
    return url


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


class Connection:
    """One pooled connection. Commits on success, rolls back on error."""

    def __init__(self, raw, releaser):
        self._raw = raw
        self._releaser = releaser
        self._done = False

    def execute(self, sql: str, params=()):
        cur = self._raw.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        try:
            cur.execute(sql, tuple(params) if params else None)
        except Exception:
            cur.close()
            raise
        return cur

    def executemany(self, sql: str, rows, page_size: int = 200):
        cur = self._raw.cursor()
        try:
            psycopg2.extras.execute_batch(cur, sql, [tuple(r) for r in rows], page_size=page_size)
        except Exception:
            cur.close()
            raise
        return cur

    def execute_values(self, sql: str, rows, page_size: int = 500):
        """Bulk insert with ``VALUES %s`` in the statement template."""
        rows = [tuple(r) for r in rows]
        if not rows:
            return None
        cur = self._raw.cursor()
        try:
            psycopg2.extras.execute_values(cur, sql, rows, page_size=page_size)
        except Exception:
            cur.close()
            raise
        return cur

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        self._release()

    def _release(self):
        if self._done:
            return
        self._done = True
        if self._releaser is not None:
            try:
                self._releaser(self._raw)
            except Exception:
                try:
                    self._raw.close()
                except Exception:
                    pass
            self._releaser = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self._raw.commit()
            else:
                self._raw.rollback()
        except Exception:
            try:
                self._raw.rollback()
            except Exception:
                pass
        finally:
            self._release()
        return False


_POOL = None
_POOL_LOCK = threading.Lock()


def _get_pool():
    global _POOL
    if _POOL is not None:
        return _POOL
    with _POOL_LOCK:
        if _POOL is None:
            try:
                _POOL = pg_pool.ThreadedConnectionPool(
                    _int_env("PG_POOL_MIN", 1),
                    _int_env("PG_POOL_MAX", 8),
                    dsn=_dsn(),
                    connect_timeout=15,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=3,
                    application_name="zemyiptv",
                )
            except psycopg2.Error as exc:
                raise DatabaseUnavailable(f"Cannot reach the database: {exc}") from exc
    return _POOL


def _put_back(raw):
    try:
        raw.rollback()
        _POOL.putconn(raw)
    except Exception:
        try:
            _POOL.putconn(raw, close=True)
        except Exception:
            try:
                raw.close()
            except Exception:
                pass


def get_db() -> Connection:
    """Return a pooled connection as a context manager."""
    pool = _get_pool()
    raw = None
    for attempt in (1, 2):
        try:
            raw = pool.getconn()
            break
        except pg_pool.PoolError:
            if attempt == 2:
                raise DatabaseUnavailable("The database connection pool is exhausted.")
            time.sleep(0.2)
    return Connection(raw, releaser=_put_back)


def connect():
    """Direct connection for scripts, jobs and advisory locks (not pooled)."""
    try:
        return psycopg2.connect(_dsn(), connect_timeout=20, application_name="zemyiptv-job")
    except psycopg2.Error as exc:
        raise DatabaseUnavailable(f"Cannot reach the database: {exc}") from exc


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS playlists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    epg_url TEXT DEFAULT '',
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    playlist_id TEXT NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    logo TEXT DEFAULT '',
    category TEXT DEFAULT 'Uncategorized',
    tvg_id TEXT DEFAULT '',
    tvg_name TEXT DEFAULT '',
    chno TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',
    referrer TEXT DEFAULT '',
    status TEXT DEFAULT 'unknown',
    latency_ms INTEGER DEFAULT 0,
    last_checked_at BIGINT DEFAULT 0,
    fail_count INTEGER DEFAULT 0,
    last_error TEXT DEFAULT '',
    enabled INTEGER DEFAULT 1,
    position INTEGER DEFAULT 0,
    source_id TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_channels_playlist ON channels(playlist_id, position);

CREATE TABLE IF NOT EXISTS health_logs (
    id TEXT PRIMARY KEY,
    ran_at BIGINT NOT NULL,
    trigger_type TEXT NOT NULL,
    total_checked INTEGER DEFAULT 0,
    online_count INTEGER DEFAULT 0,
    offline_count INTEGER DEFAULT 0,
    failovers_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS provider_sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    badge TEXT NOT NULL,
    provider_type TEXT NOT NULL DEFAULT 'm3u',
    channel_count INTEGER DEFAULT 0,
    last_synced_at BIGINT DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    is_system INTEGER DEFAULT 0,
    position INTEGER DEFAULT 0,
    last_error TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS channel_sources (
    id TEXT PRIMARY KEY,
    channel_id TEXT NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    source_name TEXT DEFAULT 'Backup Stream',
    quality TEXT DEFAULT 'HD',
    priority INTEGER DEFAULT 1,
    status TEXT DEFAULT 'unknown',
    latency_ms INTEGER DEFAULT 0,
    last_checked_at BIGINT DEFAULT 0,
    confidence INTEGER DEFAULT 90,
    last_error TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_channel_sources_channel ON channel_sources(channel_id, priority);

CREATE TABLE IF NOT EXISTS admin_users (
    user_id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('owner', 'admin', 'viewer')),
    granted_by TEXT DEFAULT '',
    created_at BIGINT NOT NULL,
    last_seen_at BIGINT DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_users_email ON admin_users(lower(email));

CREATE TABLE IF NOT EXISTS admin_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    email TEXT NOT NULL,
    created_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    last_seen_at BIGINT NOT NULL,
    ip TEXT DEFAULT '',
    user_agent TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_admin_sessions_expiry ON admin_sessions(expires_at);

CREATE TABLE IF NOT EXISTS admin_audit (
    id BIGSERIAL PRIMARY KEY,
    at BIGINT NOT NULL,
    actor_user_id TEXT DEFAULT '',
    actor_email TEXT DEFAULT '',
    action TEXT NOT NULL,
    detail TEXT DEFAULT '',
    ip TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_admin_audit_at ON admin_audit(at DESC);
"""

# Additive migrations only: existing rows and columns are never dropped.
MIGRATIONS = (
    "ALTER TABLE playlists ADD COLUMN IF NOT EXISTS share_version INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE channels ADD COLUMN IF NOT EXISTS source_id TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE provider_sources ADD COLUMN IF NOT EXISTS last_error TEXT NOT NULL DEFAULT ''",
    "CREATE INDEX IF NOT EXISTS idx_channels_playlist_position ON channels(playlist_id, position, id)",
    "CREATE INDEX IF NOT EXISTS idx_channels_source ON channels(source_id)",
)


def init_schema() -> None:
    with get_db() as conn:
        conn.execute(SCHEMA_SQL)
        for statement in MIGRATIONS:
            conn.execute(statement)


def health() -> dict:
    try:
        with get_db() as conn:
            row = conn.execute("SELECT current_database() AS db, version() AS v").fetchone()
        return {
            "storage": "postgres",
            "database": row["db"],
            "version": (row["v"] or "").split(" ")[1] if row["v"] else "",
        }
    except Exception as exc:  # reported by the health endpoint, never raised
        return {"storage": "unavailable", "error": str(exc)[:200]}


# ---------------------------------------------------------------------------
# Advisory lock for scheduled jobs (one run at a time across processes)
# ---------------------------------------------------------------------------

def acquire_job_lock(name: str):
    """Return a dedicated connection holding a session advisory lock, or None."""
    try:
        raw = connect()
        cur = raw.cursor()
        cur.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (name,))
        got = cur.fetchone()[0]
        cur.close()
        if got:
            return raw
        raw.close()
    except Exception:
        return None
    return None


def release_job_lock(raw) -> None:
    if raw is None:
        return
    try:
        cur = raw.cursor()
        cur.execute("SELECT pg_advisory_unlock_all()")
        cur.close()
        raw.close()
    except Exception:
        pass
