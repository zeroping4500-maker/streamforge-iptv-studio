import time


def _session(user_id, email, role):
    import auth

    identity = {"user_id": user_id, "email": email, "name": "Test", "neon_role": "owner", "role": role}
    sid, _ = auth.create_session(identity, "127.0.0.1", "pytest")
    return sid


def test_expired_session_is_rejected(app_server, prepared_db, clean_db):
    import auth
    import db
    from conftest import ADMIN_EMAIL, ADMIN_ID, Client

    sid = _session(ADMIN_ID, ADMIN_EMAIL, "owner")
    with db.get_db() as conn:
        conn.execute("UPDATE admin_sessions SET expires_at = %s WHERE id = %s",
                     (int(time.time()) - 10, auth._hash(sid)))
    client = Client(app_server, sid)
    assert client.get("/api/playlists").status == 401


def test_unknown_session_is_rejected(app_server, prepared_db, clean_db):
    from conftest import Client

    client = Client(app_server, "not-a-real-session")
    assert client.get("/api/playlists").status == 401
