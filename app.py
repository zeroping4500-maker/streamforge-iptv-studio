#!/usr/bin/env python3
"""ZEMYIPTV - a small, reliable IPTV playlist manager.

Single process, standard library HTTP server, Neon Postgres storage. The panel
is a static single-page app in ``static/``. IPTV players fetch share links at
``/m3u/<playlist>.m3u?key=...`` without a browser session.
"""

import json
import os
import re
import socket
import threading
import time
import traceback
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import admin
import auth
import db
import m3u
import net
import services
import source_finder

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
VERSION = "5.0.0"
PORT = int(os.environ.get("PORT", "8765"))

CSP = (
    "default-src 'self'; "
    "script-src 'self' blob: https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' https: data:; "
    "media-src 'self' https: blob:; "
    "connect-src 'self' https:; "
    "font-src 'self' data:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)

RATE_LOCK = threading.Lock()
RATE = {}
MAX_BODY = 25 * 1024 * 1024
SCHEDULER_STATE = {"health": "idle", "sources": "idle", "enabled": True}


def _log(*args):
    print(*args, flush=True)


def _flag(name, default=True):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _hours(name, default_hours):
    """Read a positive number of hours from the environment, or use the default."""
    try:
        return max(0.0, float(os.environ.get(name, "") or default_hours))
    except ValueError:
        return default_hours


def _scheduler_hours(name):
    """Job interval in hours. 0 switches that job off."""
    return _hours(name, 6.0)


def rate_ok(key, limit, window=600):
    now = time.time()
    with RATE_LOCK:
        hits = [t for t in RATE.get(key, []) if now - t < window]
        if len(hits) >= limit:
            RATE[key] = hits
            return False
        hits.append(now)
        RATE[key] = hits
        if len(RATE) > 5000:  # keep the bucket map small
            for stale in [k for k, v in RATE.items() if not v or now - v[-1] > window]:
                RATE.pop(stale, None)
    return True


class Handler(SimpleHTTPRequestHandler):
    server_version = "ZEMYIPTV/" + VERSION
    sys_version = ""
    timeout = 30

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    # -- plumbing -----------------------------------------------------------

    def log_message(self, fmt, *args):
        if os.environ.get("DEBUG"):
            _log("%s - %s" % (self.address_string(), fmt % args))

    def end_headers(self):
        try:
            sent = {line.split(b":", 1)[0].strip().lower() for line in
                    (getattr(self, "_headers_buffer", None) or []) if b":" in line}
            extra = []
            if b"x-content-type-options" not in sent:
                extra.append(("X-Content-Type-Options", "nosniff"))
            if b"referrer-policy" not in sent:
                extra.append(("Referrer-Policy", "same-origin"))
            if b"x-frame-options" not in sent:
                extra.append(("X-Frame-Options", "DENY"))
            if b"content-security-policy" not in sent and self._content_type().startswith("text/html"):
                extra.append(("Content-Security-Policy", CSP))
            if b"permissions-policy" not in sent:
                extra.append(("Permissions-Policy", "camera=(), microphone=(), geolocation=()"))
            if self.headers.get("X-Forwarded-Proto", "").lower() == "https" and b"strict-transport-security" not in sent:
                extra.append(("Strict-Transport-Security", "max-age=31536000"))
            for key, value in extra:
                self.send_header(key, value)
        except Exception:
            pass
        super().end_headers()

    def _content_type(self):
        for line in self._headers_buffer or []:
            low = line.decode("latin-1", "replace").lower()
            if low.startswith("content-type:"):
                return low.split(":", 1)[1].strip()
        return ""

    @staticmethod
    def client_ip(handler):
        forwarded = handler.headers.get("X-Forwarded-For") or ""
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
        return (handler.client_address[0] if handler.client_address else "")[:64]

    def send_json(self, payload, status=200, cookies=None):
        raw = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            for cookie in cookies or []:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            raise services.ValidationError("Invalid Content-Length")
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise services.ValidationError("Request body is too large", status=413)
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise services.ValidationError("Request body must be valid JSON")
        if not isinstance(body, dict):
            raise services.ValidationError("Request body must be a JSON object")
        return body

    def _cookie(self, name):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            if "=" in part:
                key, value = part.split("=", 1)
                if key.strip() == name:
                    return value.strip()
        return ""

    def _identity(self):
        if not hasattr(self, "_cached_identity"):
            self._cached_identity = auth.load_session(self._cookie(auth.COOKIE_NAME))
        return self._cached_identity

    def _session_cookie(self, sid, expires):
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        parts = [
            f"{auth.COOKIE_NAME}={sid}", "Path=/", "HttpOnly", "SameSite=Strict",
            f"Max-Age={max(0, int(expires - time.time()))}",
        ]
        if proto == "https":
            parts.append("Secure")
        return "; ".join(parts)

    def _clear_cookie(self):
        return f"{auth.COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"

    def _base_url(self):
        explicit = (os.environ.get("PUBLIC_BASE_URL") or "").strip().rstrip("/")
        if explicit:
            return explicit
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
        host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").strip()
        return f"{proto}://{host}" if host else ""

    @staticmethod
    def _is_write(method):
        return method in ("POST", "PATCH", "PUT", "DELETE")

    def _same_origin(self):
        origin = (self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").strip()
        try:
            parsed = urllib.parse.urlparse(origin)
        except ValueError:
            return False
        return bool(parsed.netloc) and parsed.netloc == host

    def _require_admin(self):
        identity = self._identity()
        if not identity:
            self.send_json({"error": "Sign in to continue", "code": "not_authenticated"}, 401)
            return None
        return identity

    def _check_write_guard(self):
        if not self._same_origin():
            self.send_json({"error": "Cross-origin request refused", "code": "cross_origin"}, 403)
            return False
        if (self.headers.get("X-Requested-With") or "") != "zemy-admin":
            self.send_json({"error": "Missing X-Requested-With header", "code": "missing_marker"}, 403)
            return False
        if not rate_ok("write:" + self.client_ip(self), 300):
            self.send_json({"error": "Too many requests, slow down", "code": "rate_limited"}, 429)
            return False
        return True

    # -- HTTP methods -------------------------------------------------------

    def do_HEAD(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self.send_response(405)
            self.send_header("Allow", "GET, POST, PATCH, DELETE")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path.startswith("/m3u/"):
            return self._public_playlist(parsed.path)
        return self._static(parsed.path, True)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PATCH(self):
        self._dispatch("PATCH")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, HEAD, POST, PATCH, DELETE, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _dispatch(self, method, head=False):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            if not path.startswith("/api/") and path not in ("/m3u",):
                if path.startswith("/m3u/"):
                    return self._public_playlist(path)
                return self._static(path, head)
            return self._api(method, path, query)
        except (BrokenPipeError, ConnectionResetError):
            return
        except services.NotFound as exc:
            self.send_json({"error": exc.message, "code": "not_found"}, 404)
        except services.ValidationError as exc:
            payload = {"error": exc.message, "code": "invalid_request"}
            if exc.field:
                payload["field"] = exc.field
            self.send_json(payload, exc.status)
        except auth.AuthError as exc:
            self.send_json({"error": exc.message, "code": exc.code}, exc.status)
        except db.DatabaseUnavailable as exc:
            self.send_json({"error": str(exc), "code": "database_unavailable"}, 503)
        except Exception:
            traceback.print_exc()
            self.send_json({"error": "The server could not complete this request", "code": "server_error"}, 500)

    def _static(self, path, head):
        if path in ("/", "/login"):
            self.path = "/index.html"
        elif Path(path).suffix == "":
            self.path = "/index.html"
        return super().do_GET() if not head else super().do_HEAD()

    # -- public playlist ----------------------------------------------------

    def _public_playlist(self, path):
        match = re.fullmatch(r"/m3u/([A-Za-z0-9_-]+?)(?:\.(m3u8|m3u))?", path)
        if not match:
            return self.send_json({"error": "Playlist not found"}, 404)
        playlist_id, extension = match.group(1), match.group(2) or "m3u"
        playlist = services.get_playlist(playlist_id)
        version = int(playlist.get("share_version") or 0)
        key = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("key") or [""])[0]
        if not auth.share_token_valid(playlist_id, key, version):
            return self.send_json({"error": "This playlist link is invalid or has been revoked", "code": "bad_share_key"}, 403)
        playlist, channels = services.playlist_export(playlist_id)
        body = m3u.export_playlist(playlist, channels).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "audio/x-mpegurl; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    # -- API ----------------------------------------------------------------

    def _api(self, method, path, query):
        # Public endpoints
        if path == "/api/health" and method == "GET":
            storage = db.health()
            status = "ok" if storage.get("storage") == "postgres" else "degraded"
            return self.send_json({
                "status": status, "version": VERSION, "storage": storage.get("storage"),
                "scheduler": SCHEDULER_STATE,
            }, 200 if status == "ok" else 503)
        if path == "/api/auth/config" and method == "GET":
            return self.send_json(auth.public_config())
        if path == "/api/auth/otp/send" and method == "POST":
            return self._otp_send()
        if path == "/api/auth/otp/verify" and method == "POST":
            return self._otp_verify()
        if path == "/api/session":
            if method == "GET":
                return self._session_get()
            if method == "POST":
                return self._sign_in()

        if method in ("POST", "PATCH", "DELETE") and not self._check_write_guard():
            return

        if path == "/api/logout" and method == "POST":
            identity = self._identity()
            auth.delete_session(self._cookie(auth.COOKIE_NAME))
            if identity:
                auth.audit("admin.signout", identity.get("email", ""), identity, self.client_ip(self))
            return self.send_json({"ok": True}, cookies=[self._clear_cookie()])

        identity = self._require_admin()
        if not identity:
            return

        owner_only = {"/api/admin/admins/grant", "/api/admin/admins/revoke", "/api/admin/share/rotate-all"}
        if path in owner_only and identity.get("role") != "owner":
            return self.send_json({"error": "Only the owner can change administrators or revoke every link", "code": "forbidden"}, 403)

        # Session / settings
        if path == "/api/settings" and method == "GET":
            return self.send_json({
                "user": admin.public_identity(identity),
                "expires_at": identity.get("session_expires_at", 0),
                "base_url": self._base_url(),
                "version": VERSION,
                "auth_enabled": auth.enabled(),
                "scheduler": SCHEDULER_STATE,
                "storage": db.health(),
            })

        # Playlists
        if path == "/api/playlists":
            if method == "GET":
                items = services.list_playlists()
                base = self._base_url()
                for item in items:
                    item["share_url"] = base + services.share_path(item)
                return self.send_json({"items": items})
            if method == "POST":
                body = self.read_json()
                playlist = services.create_playlist(body.get("name"), body.get("description"), body.get("epg_url"))
                auth.audit("playlist.create", playlist["name"], identity, self.client_ip(self))
                return self.send_json(self._playlist_payload(playlist), 201)

        match = re.fullmatch(r"/api/playlists/([A-Za-z0-9_-]+)", path)
        if match:
            playlist_id = match.group(1)
            if method == "GET":
                return self.send_json(self._playlist_payload(services.get_playlist(playlist_id)))
            if method == "PATCH":
                body = self.read_json()
                playlist = services.update_playlist(playlist_id, body)
                auth.audit("playlist.update", playlist["name"], identity, self.client_ip(self))
                return self.send_json(self._playlist_payload(playlist))
            if method == "DELETE":
                playlist = services.get_playlist(playlist_id)
                services.delete_playlist(playlist_id)
                auth.audit("playlist.delete", playlist["name"], identity, self.client_ip(self))
                return self.send_json({"ok": True})

        match = re.fullmatch(r"/api/playlists/([A-Za-z0-9_-]+)/(duplicate|share/rotate|check|import/preview|import|categories|categories/rename|categories/delete|export\.m3u8?|channels)", path)
        if match and method in ("GET", "POST"):
            playlist_id, action = match.group(1), match.group(2)
            return self._playlist_action(method, playlist_id, action, query, identity)
        # Channels
        if path == "/api/channels/bulk" and method == "POST":
            body = self.read_json()
            result = services.bulk_channels(body.get("ids"), body.get("action"))
            count = len(body.get("ids") or []) if isinstance(body.get("ids"), list) else 0
            auth.audit("channel.bulk", f"{body.get('action')} -> {count} channels", identity, self.client_ip(self))
            return self.send_json(result, 202 if "job_id" in result else 200)
        match = re.fullmatch(r"/api/channels/([A-Za-z0-9_-]+)", path)
        if match:
            channel_id = match.group(1)
            if method == "GET":
                return self.send_json({"channel": services.get_channel(channel_id)})
            if method == "PATCH":
                body = self.read_json()
                channel = services.update_channel(channel_id, body)
                auth.audit("channel.update", channel["name"], identity, self.client_ip(self))
                return self.send_json({"channel": channel})
            if method == "DELETE":
                services.delete_channel(channel_id)
                auth.audit("channel.delete", channel_id, identity, self.client_ip(self))
                return self.send_json({"ok": True})
        match = re.fullmatch(r"/api/channels/([A-Za-z0-9_-]+)/(check|toggle)", path)
        if match and method == "POST":
            channel_id, action = match.group(1), match.group(2)
            services.get_channel(channel_id)
            if action == "check":
                job_id = services.start_check(channel_ids=[channel_id], trigger="manual_single")
                return self.send_json({"job_id": job_id}, 202)
            body = self.read_json()
            channel = services.toggle_channel(channel_id, bool(body.get("enabled")))
            auth.audit("channel.toggle", f"{channel['name']} -> {bool(body.get('enabled'))}", identity, self.client_ip(self))
            return self.send_json({"channel": channel})

        # Monitoring
        if path == "/api/monitor" and method == "GET":
            def one(name, default=""):
                return (query.get(name) or [default])[0]
            try:
                limit = int(one("limit", "50"))
                offset = int(one("offset", "0"))
            except ValueError:
                limit, offset = 50, 0
            return self.send_json(services.monitor_channels(
                query=one("q")[:100], status=one("status"), playlist_id=one("playlist"),
                sort=one("sort", "status"), limit=limit, offset=offset,
            ))
        match = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]+)", path)
        if match and method == "GET":
            job = services.get_job(match.group(1))
            if not job:
                raise services.NotFound("Job not found")
            return self.send_json({"job": job})

        # Sources
        if path == "/api/sources":
            if method == "GET":
                return self.send_json({"items": services.list_sources()})
            if method == "POST":
                body = self.read_json()
                source = services.create_source(body.get("name"), body.get("url"))
                auth.audit("source.create", source["name"], identity, self.client_ip(self))
                return self.send_json({"source": source}, 201)
        # Source finder: deep search, bulk search, GitHub and Televizo discovery
        def flag(name, default="1"):
            return (query.get(name) or [default])[0] == "1"

        if path == "/api/sources/search" and method == "GET":
            q = (query.get("q") or [""])[0].strip()[:120]
            if len(q) < 2:
                raise services.ValidationError("Enter a channel name", "q")
            sources = source_finder.find_sources(
                q, check_live=flag("probe"), include_televizo=flag("include_televizo"),
                include_web=flag("include_web"), include_github=flag("include_github"),
                strict=flag("strict"), limit=12,
            )
            return self.send_json({"sources": sources, "query": q})

        if path == "/api/sources/web-search" and method == "GET":
            q = (query.get("q") or [""])[0].strip()[:120]
            if len(q) < 2:
                raise services.ValidationError("Enter a channel name or keyword", "q")
            sources = source_finder.search_web(
                q, limit=8, check_live=flag("probe"), strict=flag("strict", "0"),
            )
            return self.send_json({"sources": sources, "query": q})

        if path == "/api/sources/bulk-search" and method == "POST":
            body = self.read_json()
            names = body.get("names") or []
            raw_text = str(body.get("raw_text") or "")
            channel_ids = body.get("channel_ids") or []
            items = []
            if isinstance(channel_ids, list) and channel_ids:
                clean_ids = [str(c) for c in channel_ids[:100]
                             if re.fullmatch(r"[A-Za-z0-9_-]+", str(c))]
                if clean_ids:
                    marks = ",".join(["%s"] * len(clean_ids))
                    with db.get_db() as conn:
                        rows = conn.execute(
                            f"SELECT id AS channel_id, name, tvg_id, category FROM channels WHERE id IN ({marks})",
                            tuple(clean_ids),
                        ).fetchall()
                    items.extend(dict(row) for row in rows)
            if raw_text and not (isinstance(names, list) and names):
                names = [line.strip() for line in raw_text.splitlines() if line.strip()]
            if not isinstance(names, list):
                names = []
            for item in names:
                if len(items) >= 100:
                    break
                if isinstance(item, dict):
                    items.append(item)
                elif isinstance(item, str) and item.strip():
                    items.append(item.strip())
            if not items:
                raise services.ValidationError("Add at least one channel name", "names")
            results = source_finder.bulk_find_sources(
                items[:100], check_live=bool(body.get("probe_live", True)),
                include_televizo=bool(body.get("include_televizo", True)),
                include_web=bool(body.get("include_web", True)),
                include_github=bool(body.get("include_github", True)),
                strict=bool(body.get("strict", True)),
            )
            found_count = sum(1 for r in results if r.get("found"))
            online_count = sum(1 for r in results if r.get("status") == "online")
            auth.audit("sources.bulk_search", f"{len(items[:100])} names -> {found_count} found",
                       identity, self.client_ip(self))
            return self.send_json({
                "total_requested": len(items[:100]),
                "found_count": found_count,
                "online_count": online_count,
                "results": results,
            })

        if path == "/api/github/search-repos" and method == "GET":
            q = (query.get("q") or [""])[0].strip()[:80]
            return self.send_json({
                "repositories": source_finder.github_repositories(q, limit=8),
                "query": q,
            })

        if path == "/api/github/preview-playlist" and method == "POST":
            body = self.read_json()
            try:
                data = source_finder.preview_github_playlist(
                    body.get("url"), str(body.get("filter_query") or ""),
                )
            except ValueError as exc:
                raise services.ValidationError(str(exc), "url")
            except OSError as exc:
                raise services.ValidationError(f"The playlist could not be fetched: {exc}", "url", 502)
            return self.send_json(data)

        if path == "/api/televizo/extract" and method == "POST":
            body = self.read_json()
            target = str(body.get("query") or body.get("url") or "").strip()[:300]
            if not target:
                raise services.ValidationError("Enter a channel name or Televizio page URL", "query")
            result = source_finder.extract_televizo(target, check_live=bool(body.get("probe", True)))
            return self.send_json(result)

        match = re.fullmatch(r"/api/sources/([A-Za-z0-9_-]+)", path)
        if match:
            source_id = match.group(1)
            if method == "PATCH":
                body = self.read_json()
                source = services.update_source(source_id, body)
                return self.send_json({"source": source})
            if method == "DELETE":
                services.delete_source(source_id)
                auth.audit("source.delete", source_id, identity, self.client_ip(self))
                return self.send_json({"ok": True})
        match = re.fullmatch(r"/api/sources/([A-Za-z0-9_-]+)/sync", path)
        if match and method == "POST":
            body = self.read_json()
            playlist_id = str(body.get("playlist_id") or "").strip()
            if not playlist_id:
                raise services.ValidationError("Choose a playlist to sync into", "playlist_id")
            summary = services.sync_source(match.group(1), playlist_id)
            auth.audit("source.sync", f"{summary['source']} -> {summary['playlist']}", identity, self.client_ip(self))
            return self.send_json({"ok": True, "summary": summary})

        # Administration
        if path == "/api/admin/overview" and method == "GET":
            return self.send_json(services.overview())
        if path == "/api/admin/admins" and method == "GET":
            return self.send_json({"items": auth.list_admins()})
        if path == "/api/admin/users" and method == "GET":
            term = (query.get("q") or [""])[0][:80]
            return self.send_json({"items": auth.neon_users(term)})
        if path == "/api/admin/audit" and method == "GET":
            return self.send_json({"items": auth.recent_audit(60)})
        if path == "/api/admin/health-logs" and method == "GET":
            return self.send_json({"items": services.health_logs(30)})
        if path == "/api/admin/admins/grant" and method == "POST":
            body = self.read_json()
            result = auth.grant_admin(body.get("email"), body.get("role", "admin"), identity, self.client_ip(self))
            return self.send_json({"ok": True, "admin": result})
        if path == "/api/admin/admins/revoke" and method == "POST":
            body = self.read_json()
            removed = auth.revoke_admin(body.get("user_id"), identity, self.client_ip(self))
            return self.send_json({"ok": removed})
        if path == "/api/admin/share/rotate-all" and method == "POST":
            with db.get_db() as conn:
                cur = conn.execute("UPDATE playlists SET share_version = share_version + 1")
            auth.audit("share.rotate_all", f"{cur.rowcount} playlists", identity, self.client_ip(self))
            return self.send_json({"ok": True, "rotated": cur.rowcount})
        if path == "/api/admin/check-all" and method == "POST":
            job_id = services.start_check(trigger="manual_all")
            return self.send_json({"job_id": job_id}, 202)

        if path == "/api/proxy" and method == "GET":
            return self._proxy(query)

        self.send_json({"error": "Unknown endpoint", "code": "not_found"}, 404)

    def _playlist_payload(self, playlist):
        payload = dict(playlist)
        payload["share_path"] = services.share_path(playlist)
        payload["share_url"] = self._base_url() + payload["share_path"]
        payload["share_path_m3u8"] = services.share_path(playlist, ".m3u8")
        return {"playlist": payload}

    def _playlist_action(self, method, playlist_id, action, query, identity):
        write_only = {"duplicate", "share/rotate", "check", "import/preview", "import",
                      "categories/rename", "categories/delete"}
        if action in write_only and method != "POST":
            return self.send_json({"error": "Method not allowed", "code": "method_not_allowed"}, 405)
        if action.startswith("export.") and method != "GET":
            return self.send_json({"error": "Method not allowed", "code": "method_not_allowed"}, 405)
        if action == "channels":
            if method == "GET":
                def one(name, default=""):
                    return (query.get(name) or [default])[0]
                try:
                    limit = int(one("limit", "50"))
                    offset = int(one("offset", "0"))
                except ValueError:
                    limit, offset = 50, 0
                return self.send_json(services.list_channels(
                    playlist_id, one("q")[:100], one("category"), one("status"),
                    one("sort", "name"), limit, offset,
                ))
            body = self.read_json()
            channel = services.create_channel(playlist_id, body)
            auth.audit("channel.create", channel["name"], identity, self.client_ip(self))
            return self.send_json({"channel": channel}, 201)
        if action == "export.m3u" or action == "export.m3u8":
            playlist, channels = services.playlist_export(playlist_id)
            body = m3u.export_playlist(playlist, channels).encode("utf-8")
            filename = m3u.filename_for(playlist["name"]) + (".m3u8" if action.endswith("8") else ".m3u")
            self.send_response(200)
            self.send_header("Content-Type", "audio/x-mpegurl; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if action == "duplicate":
            playlist = services.duplicate_playlist(playlist_id, None)
            auth.audit("playlist.duplicate", playlist["name"], identity, self.client_ip(self))
            return self.send_json(self._playlist_payload(playlist), 201)
        if action == "share/rotate":
            result = services.rotate_share(playlist_id)
            playlist = services.get_playlist(playlist_id)
            auth.audit("playlist.share_rotate", playlist["name"], identity, self.client_ip(self))
            payload = self._playlist_payload(playlist)
            payload["key"] = result["key"]
            return self.send_json(payload)
        if action == "check":
            job_id = services.start_check(playlist_id=playlist_id, trigger="manual_playlist")
            return self.send_json({"job_id": job_id}, 202)
        if action == "import/preview":
            body = self.read_json()
            text, source_name = self._import_text(body)
            preview = services.import_preview(playlist_id, text, source_name)
            preview["epg_url"] = preview.get("epg_url") or ""
            return self.send_json(preview)
        if action == "import":
            body = self.read_json()
            text, source_name = self._import_text(body)
            summary = services.import_apply(
                playlist_id, text, body.get("categories") or [],
                epg_url=(m3u.parse_playlist(text).get("epg_url") or ""),
            )
            auth.audit("playlist.import", f"{summary['imported']} from {source_name or 'text'}",
                       identity, self.client_ip(self))
            return self.send_json({"ok": True, "summary": summary})
        if action == "categories":
            if method != "GET":
                return self.send_json({"error": "Method not allowed", "code": "method_not_allowed"}, 405)
            return self.send_json({"items": services.categories(playlist_id)})
        if action == "categories/rename":
            body = self.read_json()
            changed = services.rename_category(playlist_id, body.get("from"), body.get("to"))
            return self.send_json({"ok": True, "changed": changed})
        if action == "categories/delete":
            body = self.read_json()
            changed = services.delete_category(playlist_id, body.get("name"))
            return self.send_json({"ok": True, "changed": changed})
        raise services.NotFound("Unknown playlist action")

    def _import_text(self, body):
        source_url = str(body.get("url") or "").strip()
        text = body.get("text") or ""
        if source_url:
            try:
                text, _final = net.fetch_playlist_text(source_url)
            except net.UnsafeURL as exc:
                raise services.ValidationError(f"Blocked URL: {exc}", "url")
            except OSError as exc:
                raise services.ValidationError(f"The playlist could not be fetched: {exc}", "url", 502)
            return text, source_url
        if not text.strip():
            raise services.ValidationError("Provide a playlist URL, file or pasted text", "text")
        if not isinstance(text, str):
            raise services.ValidationError("Playlist text is invalid", "text")
        return text[:MAX_BODY], "pasted text"

    # -- auth flows ---------------------------------------------------------

    def _session_get(self):
        identity = self._identity()
        if not identity:
            return self.send_json({"authenticated": False, "auth": auth.public_config()})
        return self.send_json({
            "authenticated": True,
            "user": admin.public_identity(identity),
            "expires_at": identity.get("session_expires_at", 0),
        })

    def _sign_in(self):
        ip = self.client_ip(self)
        if not rate_ok("signin:" + ip, 15):
            return self.send_json({"error": "Too many sign-in attempts, wait a few minutes", "code": "rate_limited"}, 429)
        body = self.read_json()
        token = str(body.get("token") or "").strip()
        try:
            identity = auth.authorize(auth.identity_from_token(token))
        except auth.AuthError as exc:
            auth.audit("admin.signin_denied", f"{exc.code}: {exc.message}", None, ip)
            raise
        sid, expires = auth.create_session(identity, ip, self.headers.get("User-Agent", ""))
        auth.audit("admin.signin", identity.get("email", ""), identity, ip)
        return self.send_json(
            {"authenticated": True, "user": admin.public_identity(identity), "expires_at": expires},
            cookies=[self._session_cookie(sid, expires)],
        )

    def _otp_send(self):
        ip = self.client_ip(self)
        if not rate_ok("otp-send:" + ip, 5):
            return self.send_json({"error": "Too many requests, wait a few minutes", "code": "rate_limited"}, 429)
        body = self.read_json()
        email = str(body.get("email") or "").strip().lower()[:200]
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email):
            raise services.ValidationError("Enter a valid email address", "email")
        auth.send_otp(email)
        return self.send_json({"ok": True})

    def _otp_verify(self):
        ip = self.client_ip(self)
        if not rate_ok("otp-verify:" + ip, 10):
            return self.send_json({"error": "Too many requests, wait a few minutes", "code": "rate_limited"}, 429)
        body = self.read_json()
        email = str(body.get("email") or "").strip().lower()[:200]
        otp = str(body.get("otp") or "").strip()[:12]
        if not email or not otp:
            raise services.ValidationError("Email and code are required")
        token = auth.verify_otp(email, otp)
        return self.send_json({"token": token})

    # -- stream proxy for the browser preview -------------------------------

    def _proxy(self, query):
        """Rewrite an HLS manifest so hls.js can play it without CORS problems."""
        target = (query.get("url") or [""])[0]
        ua = (query.get("ua") or [""])[0][:500]
        ref = (query.get("ref") or [""])[0][:1000]
        if not target:
            raise services.ValidationError("A stream URL is required", "url")
        headers = {}
        if ua:
            headers["User-Agent"] = ua
        if ref:
            headers["Referer"] = ref
        try:
            response = net.fetch(target, headers=headers, timeout=10, max_bytes=net.MAX_BYTES)
        except net.UnsafeURL as exc:
            return self.send_json({"error": f"Blocked URL: {exc}"}, 400)
        except OSError as exc:
            return self.send_json({"error": f"The stream server did not respond: {exc}"}, 502)
        status = response["status"]
        if status >= 400:
            return self.send_json({"error": f"The stream server returned HTTP {status}"}, 502)
        content_type = response["headers"].get("content-type", "")
        body = response["body"]
        is_hls = (
            body.lstrip()[:7].upper() == b"#EXTM3U" or "mpegurl" in content_type.lower()
            or "m3u8" in urllib.parse.urlparse(response["url"]).path.lower()
        )
        if is_hls:
            text = body.decode("utf-8", errors="replace")
            out_lines = []
            suffix = ""
            if ref:
                suffix += "&ref=" + urllib.parse.quote(ref, safe="")
            if ua:
                suffix += "&ua=" + urllib.parse.quote(ua, safe="")
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    out_lines.append(line)
                    continue
                if stripped.startswith("#"):
                    if 'URI="' in stripped:
                        stripped = re.sub(
                            r'URI="([^"]+)"',
                            lambda m: 'URI="' + self._proxy_link(response["url"], m.group(1), suffix) + '"',
                            stripped,
                        )
                    out_lines.append(stripped)
                else:
                    out_lines.append(self._proxy_link(response["url"], stripped, suffix))
            raw = "\n".join(out_lines).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)
            return
        if "text/html" in content_type.lower() or body.lstrip()[:15].lower() == b"<!doctype html>":
            return self.send_json({"error": "The URL returned a web page, not a video stream"}, 502)
        self.send_response(200)
        self.send_header("Content-Type", content_type or "video/mp2t")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def _proxy_link(base, link, suffix):
        absolute = urllib.parse.urljoin(base, link)
        return "/api/proxy?url=" + urllib.parse.quote(absolute, safe="") + suffix


def _health_loop(stop):
    hours = _scheduler_hours("STREAM_CHECK_HOURS")
    if hours <= 0:
        SCHEDULER_STATE["health"] = "disabled"
        return
    while not stop.wait(30):
        try:
            raw = db.acquire_job_lock("zemy:health")
            if raw:
                try:
                    age = _scheduler_hours("STREAM_CHECK_HOURS")
                    due = True
                    with db.get_db() as conn:
                        row = conn.execute("SELECT MAX(ran_at) AS at FROM health_logs").fetchone()
                    if row and row["at"] and time.time() - int(row["at"]) < age * 3600:
                        due = False
                    if due:
                        SCHEDULER_STATE["health"] = "running"
                        count = 0
                        with db.get_db() as conn:
                            count = conn.execute(
                                "SELECT COUNT(*) AS n FROM channels WHERE enabled = 1"
                            ).fetchone()["n"]
                        if count:
                            services.run_check_sync(trigger="scheduled")
                finally:
                    db.release_job_lock(raw)
            SCHEDULER_STATE["health"] = "idle"
        except Exception as exc:
            SCHEDULER_STATE["health"] = f"error: {str(exc)[:80]}"
        stop.wait(300)


def _source_loop(stop):
    hours = _scheduler_hours("SOURCE_REFRESH_HOURS")
    if hours <= 0:
        SCHEDULER_STATE["sources"] = "disabled"
        return
    while not stop.wait(45):
        try:
            raw = db.acquire_job_lock("zemy:sources")
            if raw:
                try:
                    SCHEDULER_STATE["sources"] = "running"
                    services.refresh_due_sources(hours)
                finally:
                    db.release_job_lock(raw)
            SCHEDULER_STATE["sources"] = "idle"
        except Exception as exc:
            SCHEDULER_STATE["sources"] = f"error: {str(exc)[:80]}"
        stop.wait(300)


def start_scheduler():
    if not _flag("RUN_SCHEDULER", True):
        SCHEDULER_STATE.update({"enabled": False, "health": "disabled", "sources": "disabled"})
        return
    stop = threading.Event()
    threading.Thread(target=_health_loop, args=(stop,), daemon=True, name="health-scheduler").start()
    threading.Thread(target=_source_loop, args=(stop,), daemon=True, name="source-scheduler").start()


def main():
    db.load_env()
    if not db.configured():
        _log("WARNING: DATABASE_URL is not set. The panel cannot load data until it is.")
    else:
        try:
            db.init_schema()
        except Exception as exc:
            _log(f"WARNING: database schema could not be prepared: {exc}")
    if not auth.enabled():
        _log("WARNING: NEON_AUTH_BASE_URL is not set. Sign-in is unavailable.")
    start_scheduler()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    server.daemon_threads = True
    _log(f"ZEMYIPTV {VERSION} listening on http://0.0.0.0:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _log("Shutting down")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
