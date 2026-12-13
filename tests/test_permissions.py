def test_admin_can_read_but_not_manage_access(admin_api):
    assert admin_api.get("/api/admin/overview").status == 200
    assert admin_api.get("/api/playlists").status == 200
    denied = admin_api.post("/api/admin/admins/grant", {"email": "candidate@example.test"})
    assert denied.status == 403
    assert denied.json["code"] == "forbidden"
    assert admin_api.post("/api/admin/share/rotate-all", {}).status == 403
    assert admin_api.post("/api/admin/admins/revoke", {"user_id": "user_test_candidate"}).status == 403


def test_owner_grants_and_revokes_admin(api):
    granted = api.post("/api/admin/admins/grant", {"email": "candidate@example.test", "role": "admin"})
    assert granted.status == 200, granted.text
    assert granted.json["admin"]["role"] == "admin"
    emails = [row["email"] for row in api.get("/api/admin/admins").json["items"]]
    assert "candidate@example.test" in emails

    unknown = api.post("/api/admin/admins/grant", {"email": "nobody@example.test"})
    assert unknown.status == 404

    revoked = api.post("/api/admin/admins/revoke", {"user_id": "user_test_candidate"})
    assert revoked.json["ok"] is True
    emails = [row["email"] for row in api.get("/api/admin/admins").json["items"]]
    assert "candidate@example.test" not in emails


def test_owner_cannot_revoke_self(api):
    response = api.post("/api/admin/admins/revoke", {"user_id": "user_test_admin"})
    assert response.status == 400
    assert response.json["code"] == "self_revoke"


def test_audit_records_actions(api):
    api.post("/api/playlists", {"name": "Audited playlist"})
    events = api.get("/api/admin/audit").json["items"]
    assert any(event["action"] == "playlist.create" for event in events)
