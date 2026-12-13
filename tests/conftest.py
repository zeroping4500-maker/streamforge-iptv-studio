"""Test fixtures: a temporary PostgreSQL server and the real app process.

The tests exercise the actual HTTP handler, the actual SQL and the real Neon
session table, so a passing run means the code paths work, not that a mock
agreed with itself. A private test database is used; no real data is touched.
"""

import http.client
import json
import os
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

os.environ["RUN_SCHEDULER"] = "0"
os.environ["ZEMY_ALLOW_PRIVATE_NET"] = "1"
os.environ["ZEMY_ADMIN_SECRET"] = "test-share-secret"
os.environ["NEON_AUTH_BASE_URL"] = "http://auth.test.invalid"

ADMIN_EMAIL = "admin@example.test"
ADMIN_ID = "user_test_admin"
LIMITED_EMAIL = "limited@example.test"
LIMITED_ID = "user_test_limited"
CANDIDATE_EMAIL = "candidate@example.test"
CANDIDATE_ID = "user_test_candidate"


@pytest.fixture(scope="session")
def pg_server():
    pgserver = pytest.importorskip("pgserver")
    data = tempfile.mkdtemp(prefix="zemy-pg-")
    server = pgserver.get_server(data, cleanup_mode="stop")
    yield server
    try:
        server.cleanup()
    except Exception:
        pass


@pytest.fixture(scope="session")
def prepared_db(pg_server):
    os.environ["DATABASE_URL"] = pg_server.get_uri()
    import psycopg2

    raw = psycopg2.connect(os.environ["DATABASE_URL"])
    raw.autocommit = True
    with raw.cursor() as cur:
        cur.execute('CREATE SCHEMA IF NOT EXISTS neon_auth')
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS neon_auth."user" (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                name TEXT DEFAULT '',
                role TEXT DEFAULT 'user',
                banned BOOLEAN DEFAULT FALSE,
                "emailVerified" BOOLEAN DEFAULT TRUE,
                "createdAt" TIMESTAMPTZ DEFAULT now()
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS neon_auth.session (
                id TEXT PRIMARY KEY,
                "userId" TEXT NOT NULL,
                token TEXT NOT NULL,
                "expiresAt" TIMESTAMPTZ NOT NULL,
                "createdAt" TIMESTAMPTZ DEFAULT now()
            )
            """
        )
        cur.execute(
            'INSERT INTO neon_auth."user" (id, email, name, role) VALUES (%s, %s, %s, %s) '
            "ON CONFLICT (id) DO NOTHING",
            (ADMIN_ID, ADMIN_EMAIL, "Test Admin", "owner"),
        )
        cur.execute(
            'INSERT INTO neon_auth."user" (id, email, name, role) VALUES (%s, %s, %s, %s) '
            "ON CONFLICT (id) DO NOTHING",
            (LIMITED_ID, LIMITED_EMAIL, "Limited Admin", "user"),
        )
        cur.execute(
            'INSERT INTO neon_auth."user" (id, email, name, role) VALUES (%s, %s, %s, %s) '
            "ON CONFLICT (id) DO NOTHING",
            (CANDIDATE_ID, CANDIDATE_EMAIL, "Candidate", "user"),
        )
    raw.close()

    import db

    db.init_schema()
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO admin_users (user_id, email, role, created_at) VALUES (%s, %s, 'owner', %s) "
            "ON CONFLICT (user_id) DO NOTHING",
            (ADMIN_ID, ADMIN_EMAIL, int(time.time())),
        )
        conn.execute(
            "INSERT INTO admin_users (user_id, email, role, created_at) VALUES (%s, %s, 'admin', %s) "
            "ON CONFLICT (user_id) DO NOTHING",
            (LIMITED_ID, LIMITED_EMAIL, int(time.time())),
        )
    return True


@pytest.fixture(scope="session")
def app_server(prepared_db):
    import app

    server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    server.daemon_threads = True
    port = server.server_address[1]
    os.environ["PUBLIC_BASE_URL"] = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield {"base": f"http://127.0.0.1:{port}", "port": port}
    server.shutdown()
    server.server_close()


@pytest.fixture()
def clean_db(prepared_db):
    import db

    with db.get_db() as conn:
        conn.execute("TRUNCATE channels, playlists, provider_sources, health_logs, admin_audit CASCADE")
    yield


@pytest.fixture()
def session_id(prepared_db):
    import auth

    identity = {
        "user_id": ADMIN_ID, "email": ADMIN_EMAIL, "name": "Test Admin",
        "neon_role": "owner", "role": "owner",
    }
    sid, _expires = auth.create_session(identity, "127.0.0.1", "pytest")
    return sid


def _make_session(user_id, email, role):
    import auth

    identity = {
        "user_id": user_id, "email": email, "name": "Test Admin",
        "neon_role": "user", "role": role,
    }
    sid, _expires = auth.create_session(identity, "127.0.0.1", "pytest")
    return sid


@pytest.fixture()
def limited_session(prepared_db):
    return _make_session(LIMITED_ID, LIMITED_EMAIL, "admin")


@pytest.fixture()
def admin_api(app_server, limited_session, clean_db):
    return Client(app_server, limited_session)


class Response:
    def __init__(self, status, headers, raw):
        self.status = status
        self.headers = headers
        self.raw = raw
        try:
            self.json = json.loads(raw.decode("utf-8")) if raw else None
        except ValueError:
            self.json = None

    @property
    def text(self):
        return self.raw.decode("utf-8", errors="replace")


class Client:
    def __init__(self, server, session_id=None):
        self.port = server["port"]
        self.base = server["base"]
        self.session_id = session_id
        self.extra_headers = {}

    def request(self, method, path, body=None, headers=None, marked=True, origin=True):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        send_headers = {"Accept": "application/json"}
        if self.session_id:
            send_headers["Cookie"] = "zemy_admin=" + self.session_id
        if method != "GET":
            if marked:
                send_headers["X-Requested-With"] = "zemy-admin"
            if origin:
                send_headers["Origin"] = self.base
        send_headers.update(self.extra_headers)
        send_headers.update(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            send_headers["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=send_headers)
        raw = connection.getresponse()
        data = raw.read()
        connection.close()
        return Response(raw.status, dict(raw.getheaders()), data)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, body=None, **kwargs):
        return self.request("POST", path, body or {}, **kwargs)

    def patch(self, path, body=None, **kwargs):
        return self.request("PATCH", path, body or {}, **kwargs)

    def delete(self, path, **kwargs):
        return self.request("DELETE", path, **kwargs)


@pytest.fixture()
def api(app_server, session_id, clean_db):
    return Client(app_server, session_id)


@pytest.fixture()
def anon(app_server, clean_db):
    return Client(app_server, None)


@pytest.fixture()
def app_url(app_server):
    return app_server["base"]


class M3UEndpoint(BaseHTTPRequestHandler):
    routes = {}
    hits = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        M3UEndpoint.hits.append(path)
        entry = M3UEndpoint.routes.get(path)
        if entry is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status, content_type, body = entry
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture()
def http_source():
    M3UEndpoint.routes = {}
    M3UEndpoint.hits = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), M3UEndpoint)
    server.daemon_threads = True
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def set_route(path, body, status=200, content_type="audio/x-mpegurl"):
        M3UEndpoint.routes[path] = (status, content_type, body)

    def url(path):
        return f"http://127.0.0.1:{port}{path}"

    yield {"set": set_route, "url": url, "hits": M3UEndpoint.hits}
    server.shutdown()
    server.server_close()


@pytest.fixture()
def sample_m3u():
    return """#EXTM3U url-tvg="https://example.test/epg.xml"
#EXTINF:-1 tvg-id="News.One" tvg-logo="https://example.test/one.png" group-title="News",News One
#EXTVLCOPT:http-user-agent=ExampleAgent/1.0
#EXTVLCOPT:http-referrer=https://example.test/
https://cdn.example.test/news-one/index.m3u8
#EXTINF:-1 tvg-id="Sport.One" group-title="Sports",Sport One
https://cdn.example.test/sport-one/index.m3u8
#EXTINF:-1 group-title="News",News Two
https://cdn.example.test/news-two/index.m3u8
"""
