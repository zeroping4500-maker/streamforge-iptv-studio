"""Neon Auth sign-in, server-side sessions and admin permissions.

The browser never talks to Neon Auth directly. It posts the email and the code
to this server, which exchanges them for a Neon Auth token, verifies the token
(JWKS signature and expiry for a JWT, or the ``neon_auth.session`` row for an
opaque token), checks the account's admin permission, and sets an HttpOnly
same-site session cookie.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import db

COOKIE_NAME = "zemy_admin"
ADMIN_ROLES = ("owner", "admin")
JWKS_TTL = 600
CLOCK_LEEWAY = 60


class AuthError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _env(name, default=""):
    db.load_env()
    return (os.environ.get(name) or default).strip()


def base_url() -> str:
    return _env("NEON_AUTH_BASE_URL").rstrip("/")


def jwks_url() -> str:
    explicit = _env("NEON_AUTH_JWKS_URL")
    return explicit or (base_url() + "/.well-known/jwks.json" if base_url() else "")


def app_name() -> str:
    return _env("NEON_AUTH_APP_NAME", "ZEMYIPTV")


def session_ttl() -> int:
    try:
        return max(900, int(_env("ZEMY_ADMIN_SESSION_TTL", "43200")))
    except ValueError:
        return 43200


def enabled() -> bool:
    return bool(base_url())


def public_config() -> dict:
    return {"enabled": enabled(), "appName": app_name(), "method": "email_otp"}


# ---------------------------------------------------------------------------
# Neon Auth server-side proxy
# ---------------------------------------------------------------------------

def neon_request(path, payload=None, method="POST", timeout=10):
    """Call the Neon Auth API. Returns (status, parsed body, set-cookie list)."""
    if not base_url():
        raise AuthError(503, "auth_not_configured", "NEON_AUTH_BASE_URL is not set")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "zemyiptv-admin/1.0",
        "Accept": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(base_url() + path, headers=headers, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
            cookies = resp.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
        cookies = (exc.headers.get_all("Set-Cookie") or []) if exc.headers else []
    except Exception as exc:
        raise AuthError(503, "auth_service_unreachable", f"Authentication service unreachable: {exc}")
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        body = None
    return status, body, [c for c in cookies if c]


def _session_token(payload):
    if not isinstance(payload, dict):
        return ""
    session = payload.get("session") if isinstance(payload.get("session"), dict) else {}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    return payload.get("token") or session.get("token") or data.get("token") or ""


def _neon_error(status, body, fallback):
    message, code = fallback, "auth_failed"
    if isinstance(body, dict):
        message = body.get("message") or body.get("error") or message
        code = body.get("code") or code
    if status in (400, 401):
        return AuthError(401, code, message)
    if status == 429:
        return AuthError(429, "rate_limited", "Too many attempts, wait a few minutes")
    return AuthError(502, code, f"{fallback} (authentication service returned {status})")


def send_otp(email):
    status, body, _ = neon_request(
        "/email-otp/send-verification-otp", {"email": email, "type": "sign-in"}
    )
    if status != 200:
        raise _neon_error(status, body, "The code could not be sent")
    return True


def verify_otp(email, otp):
    """Exchange an emailed code for a Neon Auth token (server-side only)."""
    status, body, _cookies = neon_request("/sign-in/email-otp", {"email": email, "otp": otp})
    token = _session_token(body)
    if status != 200 or not token:
        raise _neon_error(status, body, "That code was not accepted")
    return token


# ---------------------------------------------------------------------------
# Share links for IPTV players (no browser cookie)
# ---------------------------------------------------------------------------

def _share_secret():
    raw = _env("ZEMY_ADMIN_SECRET") or _env("DATABASE_URL") or "zemyiptv"
    return hashlib.sha256(("zemy-share:" + raw).encode("utf-8")).digest()


def share_token(scope, version=0) -> str:
    """Stable key for one playlist. Bumping the version revokes old links."""
    message = f"{scope}:{int(version or 0)}".encode("utf-8")
    return hmac.new(_share_secret(), message, hashlib.sha256).hexdigest()[:24]


def share_token_valid(scope, token, version=0) -> bool:
    candidate = (token or "").strip()
    return bool(candidate) and hmac.compare_digest(share_token(scope, version), candidate)


# ---------------------------------------------------------------------------
# Token verification
# ---------------------------------------------------------------------------

_JWKS_LOCK = threading.Lock()
_JWKS_CACHE = {"keys": {}, "fetched_at": 0.0}


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _fetch_jwks(force: bool = False) -> dict:
    with _JWKS_LOCK:
        fresh = (time.time() - _JWKS_CACHE["fetched_at"]) < JWKS_TTL
        if _JWKS_CACHE["keys"] and fresh and not force:
            return dict(_JWKS_CACHE["keys"])
        url = jwks_url()
        if not url:
            raise AuthError(503, "auth_not_configured", "Neon Auth is not configured")
        req = urllib.request.Request(url, headers={"User-Agent": "zemyiptv-admin/1.0", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if _JWKS_CACHE["keys"]:
                return dict(_JWKS_CACHE["keys"])
            raise AuthError(503, "jwks_unavailable", f"Cannot reach the Neon Auth key set: {exc}")
        keys = {}
        for jwk in payload.get("keys") or []:
            if jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519":
                continue
            try:
                keys[jwk.get("kid") or ""] = Ed25519PublicKey.from_public_bytes(
                    _b64url_decode(jwk["x"])
                )
            except Exception:
                continue
        _JWKS_CACHE["keys"] = keys
        _JWKS_CACHE["fetched_at"] = time.time()
        return dict(keys)


def _allowed_issuers() -> set:
    base = base_url()
    issuers = {base, base.rsplit("/auth", 1)[0] if base.endswith("/auth") else base}
    parsed = urllib.parse.urlparse(base)
    if parsed.scheme and parsed.netloc:
        issuers.add(f"{parsed.scheme}://{parsed.netloc}")
    extra = _env("NEON_AUTH_ISSUER")
    if extra:
        issuers.update(part.strip().rstrip("/") for part in extra.split(",") if part.strip())
    return {i for i in issuers if i}


def verify_jwt(token: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError:
        raise AuthError(401, "invalid_token", "Malformed token")
    if header.get("alg") != "EdDSA":
        raise AuthError(401, "invalid_token", "Unsupported token algorithm")
    kid = header.get("kid") or ""
    keys = _fetch_jwks()
    key = keys.get(kid)
    if key is None:
        key = _fetch_jwks(force=True).get(kid)
    if key is None:
        raise AuthError(401, "invalid_token", "Token was not signed by this project")
    try:
        claims = jwt.decode(
            token,
            key=key,
            algorithms=["EdDSA"],
            leeway=CLOCK_LEEWAY,
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthError(401, "token_expired", "Sign-in token expired, please sign in again")
    except jwt.InvalidTokenError as exc:
        raise AuthError(401, "invalid_token", f"Token rejected: {exc}")
    issuer = (claims.get("iss") or "").rstrip("/")
    if issuer and issuer not in _allowed_issuers():
        raise AuthError(401, "invalid_token", "Token issuer is not this Neon Auth project")
    return claims


def looks_like_jwt(token: str) -> bool:
    return token.count(".") == 2 and len(token) > 40


def _neon_user(user_id: str):
    with db.get_db() as conn:
        return conn.execute(
            'SELECT email, name, role AS neon_role, banned FROM neon_auth."user" WHERE id = %s',
            (user_id,),
        ).fetchone()


def _user_from_opaque_token(token: str) -> dict:
    with db.get_db() as conn:
        row = conn.execute(
            """
            SELECT s."userId" AS user_id, u.email, u.name, u.role AS neon_role, u.banned
              FROM neon_auth.session s
              JOIN neon_auth."user" u ON u.id = s."userId"
             WHERE s.token = %s AND s."expiresAt" > now()
             LIMIT 1
            """,
            (token,),
        ).fetchone()
    if not row:
        raise AuthError(401, "invalid_token", "Session token is unknown or expired")
    if row["banned"]:
        raise AuthError(403, "account_suspended", "This account is suspended")
    return {
        "user_id": str(row["user_id"]),
        "email": row["email"],
        "name": row["name"] or "",
        "neon_role": row["neon_role"] or "",
    }


def identity_from_token(token: str) -> dict:
    token = (token or "").strip()
    if not token:
        raise AuthError(401, "missing_token", "No sign-in token supplied")
    if looks_like_jwt(token):
        claims = verify_jwt(token)
        user_id = str(claims.get("sub") or "")
        if not user_id:
            raise AuthError(401, "invalid_token", "Token has no subject")
        row = _neon_user(user_id)
        if not row:
            raise AuthError(403, "no_account", "No Neon Auth account matches this token")
        if row["banned"]:
            raise AuthError(403, "account_suspended", "This account is suspended")
        return {
            "user_id": user_id,
            "email": row["email"],
            "name": row["name"] or "",
            "neon_role": row["neon_role"] or "",
        }
    return _user_from_opaque_token(token)


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------

def admin_permission(user_id: str, email: str, neon_role: str):
    with db.get_db() as conn:
        row = conn.execute(
            "SELECT role FROM admin_users WHERE user_id = %s OR lower(email) = lower(%s) ORDER BY created_at LIMIT 1",
            (user_id, email or ""),
        ).fetchone()
    if row and row["role"] in ADMIN_ROLES:
        return row["role"]
    if (neon_role or "").lower() in ADMIN_ROLES:
        return (neon_role or "").lower()
    return None


def authorize(identity: dict) -> dict:
    role = admin_permission(
        identity["user_id"], identity.get("email", ""), identity.get("neon_role", "")
    )
    if not role:
        raise AuthError(403, "not_admin", "This account does not have admin access to ZEMYIPTV")
    identity = dict(identity)
    identity["role"] = role
    return identity


# ---------------------------------------------------------------------------
# Server-side sessions
# ---------------------------------------------------------------------------

def _hash(sid: str) -> str:
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def create_session(identity: dict, ip: str = "", user_agent: str = ""):
    sid = secrets.token_urlsafe(32)
    now = int(time.time())
    expires = now + session_ttl()
    with db.get_db() as conn:
        conn.execute(
            """
            INSERT INTO admin_sessions (id, user_id, email, created_at, expires_at, last_seen_at, ip, user_agent)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (_hash(sid), identity["user_id"], identity.get("email", ""), now, expires, now,
             ip[:64], (user_agent or "")[:300]),
        )
        conn.execute(
            "UPDATE admin_users SET last_seen_at = %s WHERE user_id = %s OR lower(email) = lower(%s)",
            (now, identity["user_id"], identity.get("email", "")),
        )
        conn.execute("DELETE FROM admin_sessions WHERE expires_at < %s", (now,))
    return sid, expires


def load_session(sid: str):
    if not sid:
        return None
    now = int(time.time())
    with db.get_db() as conn:
        row = conn.execute(
            "SELECT id, user_id, email, expires_at, last_seen_at FROM admin_sessions WHERE id = %s",
            (_hash(sid),),
        ).fetchone()
        if not row or int(row["expires_at"]) <= now:
            return None
        if now - int(row["last_seen_at"]) > 300:
            conn.execute(
                "UPDATE admin_sessions SET last_seen_at = %s WHERE id = %s", (now, row["id"])
            )
        user = conn.execute(
            'SELECT email, name, role AS neon_role, banned FROM neon_auth."user" WHERE id = %s',
            (row["user_id"],),
        ).fetchone()
    if not user or user["banned"]:
        return None
    identity = {
        "user_id": str(row["user_id"]),
        "email": user["email"] or row["email"],
        "name": user["name"] or "",
        "neon_role": user["neon_role"] or "",
        "session_expires_at": int(row["expires_at"]),
    }
    role = admin_permission(identity["user_id"], identity["email"], identity["neon_role"])
    if not role:
        return None
    identity["role"] = role
    return identity


def delete_session(sid: str) -> None:
    if not sid:
        return
    with db.get_db() as conn:
        conn.execute("DELETE FROM admin_sessions WHERE id = %s", (_hash(sid),))


# ---------------------------------------------------------------------------
# Audit trail and admin allowlist
# ---------------------------------------------------------------------------

def audit(action: str, detail: str = "", actor: dict = None, ip: str = "") -> None:
    actor = actor or {}
    try:
        with db.get_db() as conn:
            conn.execute(
                "INSERT INTO admin_audit (at, actor_user_id, actor_email, action, detail, ip) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (int(time.time()), actor.get("user_id", ""), actor.get("email", ""),
                 action[:60], detail[:400], ip[:64]),
            )
    except Exception:
        pass


def recent_audit(limit: int = 50) -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT at, actor_email, action, detail, ip FROM admin_audit ORDER BY id DESC LIMIT %s",
            (int(limit),),
        ).fetchall()
    return [dict(r) for r in rows]


def list_admins() -> list:
    with db.get_db() as conn:
        rows = conn.execute(
            """
            SELECT a.user_id, a.email, a.role, a.created_at, a.last_seen_at, u.name, u.role AS neon_role
              FROM admin_users a
              LEFT JOIN neon_auth."user" u ON u.id::text = a.user_id
             ORDER BY lower(a.email)
            """
        ).fetchall()
    return [dict(r) for r in rows]


def neon_users(query: str = "", limit: int = 25) -> list:
    term = (query or "").strip()
    sql = """
        SELECT u.id, u.email, u.name, u.role, u."emailVerified" AS verified, u.banned,
               (a.user_id IS NOT NULL) AS is_admin
          FROM neon_auth."user" u
          LEFT JOIN admin_users a ON a.user_id = u.id::text
    """
    params = []
    if term:
        sql += " WHERE lower(u.email) LIKE lower(%s) OR lower(u.name) LIKE lower(%s)"
        params = [f"%{term}%", f"%{term}%"]
    sql += ' ORDER BY u."createdAt" DESC LIMIT %s'
    params.append(int(limit))
    with db.get_db() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]


def grant_admin(email: str, role: str = "admin", actor: dict = None, ip: str = "") -> dict:
    email = (email or "").strip().lower()
    role = (role or "admin").strip().lower()
    if "@" not in email or len(email) > 254:
        raise AuthError(400, "invalid_email", "Enter the email address of an existing Neon Auth account")
    if role not in ADMIN_ROLES:
        raise AuthError(400, "invalid_role", "Role must be owner or admin")
    with db.get_db() as conn:
        user = conn.execute('SELECT id, email FROM neon_auth."user" WHERE lower(email) = %s', (email,)).fetchone()
        if not user:
            raise AuthError(404, "unknown_account", "No Neon Auth account uses that email. Sign up first, then grant access.")
        existing = conn.execute("SELECT user_id FROM admin_users WHERE user_id = %s", (str(user["id"]),)).fetchone()
        if existing:
            conn.execute("UPDATE admin_users SET role = %s WHERE user_id = %s", (role, str(user["id"])))
        else:
            conn.execute(
                "INSERT INTO admin_users (user_id, email, role, granted_by, created_at, last_seen_at) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (str(user["id"]), user["email"], role, (actor or {}).get("email", ""), int(time.time()), 0),
            )
    audit("admin.grant", f"{email} -> {role}", actor, ip)
    return {"user_id": str(user["id"]), "email": user["email"], "role": role}


def revoke_admin(user_id: str, actor: dict = None, ip: str = "") -> bool:
    user_id = (user_id or "").strip()
    if not user_id:
        raise AuthError(400, "invalid_user", "Missing account id")
    if actor and actor.get("user_id") == user_id:
        raise AuthError(400, "self_revoke", "You cannot revoke your own admin access")
    with db.get_db() as conn:
        row = conn.execute("SELECT email FROM admin_users WHERE user_id = %s", (user_id,)).fetchone()
        conn.execute("DELETE FROM admin_sessions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM admin_users WHERE user_id = %s", (user_id,))
        neon = conn.execute('SELECT role FROM neon_auth."user" WHERE id = %s', (user_id,)).fetchone()
    if not row and not (neon and (neon["role"] or "") in ADMIN_ROLES):
        return False
    audit("admin.revoke", (row["email"] if row else user_id), actor, ip)
    return True
