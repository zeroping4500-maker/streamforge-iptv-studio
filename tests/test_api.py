import json
import urllib.parse


def _create_playlist(api, name="Test playlist"):
    response = api.post("/api/playlists", {"name": name, "epg_url": "https://example.test/epg.xml"})
    assert response.status == 201, response.text
    return response.json["playlist"]


def test_health_is_public(anon):
    response = anon.get("/api/health")
    assert response.status == 200
    assert response.json["status"] == "ok"


def test_api_requires_session(anon):
    response = anon.get("/api/playlists")
    assert response.status == 401
    session = anon.get("/api/session")
    assert session.json["authenticated"] is False


def test_session_cookie_identifies_admin(api):
    response = api.get("/api/session")
    assert response.json["authenticated"] is True
    assert response.json["user"]["email"] == "admin@example.test"
    assert response.json["user"]["role"] == "owner"


def test_writes_need_marker_and_same_origin(api):
    response = api.post("/api/playlists", {"name": "No marker"}, marked=False)
    assert response.status == 403
    response = api.post("/api/playlists", {"name": "Cross origin"}, origin=False, headers={"Origin": "https://evil.test"})
    # Origin header was overwritten by the explicit header, so this must be refused.
    assert response.status == 403


def test_playlist_crud(api):
    playlist = _create_playlist(api)
    listed = api.get("/api/playlists").json["items"]
    assert [p["name"] for p in listed] == ["Test playlist"]

    renamed = api.patch("/api/playlists/" + playlist["id"], {"name": "Renamed"})
    assert renamed.status == 200
    assert renamed.json["playlist"]["name"] == "Renamed"

    duplicated = api.post("/api/playlists/" + playlist["id"] + "/duplicate", {})
    assert duplicated.status == 201
    assert duplicated.json["playlist"]["name"] == "Renamed copy"

    deleted = api.delete("/api/playlists/" + playlist["id"])
    assert deleted.status == 200
    assert api.get("/api/playlists/" + playlist["id"]).status == 404


def test_import_preview_and_apply(api, sample_m3u):
    playlist = _create_playlist(api)
    preview = api.post("/api/playlists/" + playlist["id"] + "/import/preview", {"text": sample_m3u})
    assert preview.status == 200, preview.text
    body = preview.json
    assert body["total"] == 3
    assert body["new"] == 3
    assert body["duplicates"] == 0
    assert body["epg_url"] == "https://example.test/epg.xml"
    assert {c["name"]: c["count"] for c in body["categories"]} == {"News": 2, "Sports": 1}

    imported = api.post("/api/playlists/" + playlist["id"] + "/import",
                        {"text": sample_m3u, "categories": ["News"]})
    assert imported.status == 200
    assert imported.json["summary"]["imported"] == 2

    channels = api.get("/api/playlists/" + playlist["id"] + "/channels?limit=50").json
    assert channels["total"] == 2
    detail = api.get("/api/playlists/" + playlist["id"]).json["playlist"]
    assert detail["channel_count"] == 2
    assert detail["epg_url"] == "https://example.test/epg.xml"

    again = api.post("/api/playlists/" + playlist["id"] + "/import", {"text": sample_m3u})
    assert again.json["summary"]["imported"] == 1
    assert again.json["summary"]["duplicates"] == 2


def test_import_from_url_and_channel_filters(api, http_source, sample_m3u):
    playlist = _create_playlist(api)
    http_source["set"]("/list.m3u", sample_m3u)
    preview = api.post("/api/playlists/" + playlist["id"] + "/import/preview",
                       {"url": http_source["url"]("/list.m3u")})
    assert preview.status == 200, preview.text
    assert preview.json["total"] == 3
    applied = api.post("/api/playlists/" + playlist["id"] + "/import",
                       {"url": http_source["url"]("/list.m3u")})
    assert applied.json["summary"]["imported"] == 3

    filtered = api.get("/api/playlists/" + playlist["id"] + "/channels?q=News&category=News&status=unknown&sort=name")
    assert filtered.status == 200
    assert filtered.json["total"] == 2
    names = [item["name"] for item in filtered.json["items"]]
    assert names == sorted(names)


def test_channel_edit_and_categories(api, sample_m3u):
    playlist = _create_playlist(api)
    api.post("/api/playlists/" + playlist["id"] + "/import", {"text": sample_m3u})
    channels = api.get("/api/playlists/" + playlist["id"] + "/channels").json["items"]
    channel = channels[0]

    updated = api.patch("/api/channels/" + channel["id"], {"name": "Edited", "category": "Renamed group"})
    assert updated.status == 200
    assert updated.json["channel"]["name"] == "Edited"

    categories = api.get("/api/playlists/" + playlist["id"] + "/categories").json["items"]
    names = {c["name"] for c in categories}
    assert "Renamed group" in names

    changed = api.post("/api/playlists/" + playlist["id"] + "/categories/rename",
                       {"from": "Renamed group", "to": "Final group"})
    assert changed.json["changed"] == 1
    categories = api.get("/api/playlists/" + playlist["id"] + "/categories").json["items"]
    assert "Final group" in {c["name"] for c in categories}

    deleted = api.post("/api/playlists/" + playlist["id"] + "/categories/delete", {"name": "Final group"})
    assert deleted.json["changed"] == 1


def test_channel_create_and_validation(api):
    playlist = _create_playlist(api)
    bad = api.post("/api/playlists/" + playlist["id"] + "/channels",
                   {"name": "Bad", "url": "javascript:alert(1)"})
    assert bad.status == 400
    missing = api.post("/api/playlists/" + playlist["id"] + "/channels", {"name": "No URL"})
    assert missing.status == 400
    good = api.post("/api/playlists/" + playlist["id"] + "/channels",
                    {"name": "Good", "url": "https://example.test/live.m3u8"})
    assert good.status == 201
    channel_id = good.json["channel"]["id"]

    toggled = api.post("/api/channels/" + channel_id + "/toggle", {"enabled": False})
    assert toggled.json["channel"]["enabled"] == 0
    deleted = api.delete("/api/channels/" + channel_id)
    assert deleted.status == 200


def test_export_download_and_share_links(api, anon, sample_m3u):
    playlist = _create_playlist(api)
    api.post("/api/playlists/" + playlist["id"] + "/import", {"text": sample_m3u})
    detail = api.get("/api/playlists/" + playlist["id"]).json["playlist"]
    export = api.get("/api/playlists/" + playlist["id"] + "/export.m3u")
    assert export.status == 200
    assert "#EXTM3U" in export.text
    assert "News One" in export.text
    assert "attachment" in export.headers.get("Content-Disposition", "")
    export8 = api.get("/api/playlists/" + playlist["id"] + "/export.m3u8")
    assert export8.status == 200 and "#EXTM3U" in export8.text
    assert ".m3u8" in export8.headers.get("Content-Disposition", "")

    share = urllib.parse.urlparse(detail["share_url"])
    path = share.path + "?" + share.query
    public = anon.get(path)
    assert public.status == 200
    assert "News One" in public.text

    share8 = urllib.parse.urlparse(detail["share_path_m3u8"])
    # share_path_m3u8 is a path without the query; build the signed URL from the key.
    key = urllib.parse.parse_qs(share.query)["key"][0]
    public8 = anon.get(share8.path + "?key=" + key)
    assert public8.status == 200 and public8.text.startswith("#EXTM3U")

    wrong = anon.get(share.path + "?key=wrong")
    assert wrong.status == 403

    rotated = api.post("/api/playlists/" + playlist["id"] + "/share/rotate", {})
    assert rotated.status == 200
    assert anon.get(path).status == 403
    new_path = urllib.parse.urlparse(rotated.json["playlist"]["share_url"])
    assert anon.get(new_path.path + "?" + new_path.query).status == 200


def test_source_sync_and_failure_keeps_urls(api, http_source):
    playlist = _create_playlist(api)
    http_source["set"]("/sub.m3u", "#EXTM3U\n#EXTINF:-1 tvg-id=\"A\",Alpha\nhttps://cdn.example.test/a-old.m3u8\n")
    source = api.post("/api/sources", {"name": "Provider", "url": http_source["url"]("/sub.m3u")})
    assert source.status == 201, source.text
    source_id = source.json["source"]["id"]

    synced = api.post("/api/sources/" + source_id + "/sync", {"playlist_id": playlist["id"]})
    assert synced.status == 200, synced.text
    assert synced.json["summary"]["added"] == 1

    channels = api.get("/api/playlists/" + playlist["id"] + "/channels").json["items"]
    assert channels[0]["url"] == "https://cdn.example.test/a-old.m3u8"
    assert channels[0]["source_id"] == source_id

    http_source["set"]("/sub.m3u", "#EXTM3U\n#EXTINF:-1 tvg-id=\"A\",Alpha\nhttps://cdn.example.test/a-new.m3u8\n")
    synced = api.post("/api/sources/" + source_id + "/sync", {"playlist_id": playlist["id"]})
    assert synced.json["summary"]["updated"] == 1
    channels = api.get("/api/playlists/" + playlist["id"] + "/channels").json["items"]
    assert channels[0]["url"] == "https://cdn.example.test/a-new.m3u8"

    http_source["set"]("/sub.m3u", "server error", status=500, content_type="text/plain")
    failed = api.post("/api/sources/" + source_id + "/sync", {"playlist_id": playlist["id"]})
    assert failed.status == 502
    channels = api.get("/api/playlists/" + playlist["id"] + "/channels").json["items"]
    assert channels[0]["url"] == "https://cdn.example.test/a-new.m3u8"


def test_monitor_and_jobs(api, sample_m3u):
    playlist = _create_playlist(api)
    api.post("/api/playlists/" + playlist["id"] + "/import", {"text": sample_m3u})
    monitor = api.get("/api/monitor?status=&limit=50&offset=0")
    assert monitor.status == 200
    assert monitor.json["total"] == 3
    assert all(item["playlist_name"] == "Test playlist" for item in monitor.json["items"])

    channel = monitor.json["items"][0]
    job = api.post("/api/channels/" + channel["id"] + "/check", {})
    assert job.status == 202
    polled = api.get("/api/jobs/" + job.json["job_id"])
    assert polled.status == 200
    assert polled.json["job"]["kind"] == "check"


def test_playlist_delete_cascades(api, sample_m3u):
    playlist = _create_playlist(api)
    api.post("/api/playlists/" + playlist["id"] + "/import", {"text": sample_m3u})
    api.delete("/api/playlists/" + playlist["id"])
    monitor = api.get("/api/monitor?status=")
    assert monitor.json["total"] == 0


def test_admin_overview_and_audit(api):
    overview = api.get("/api/admin/overview")
    assert overview.status == 200
    assert isinstance(overview.json["playlists"], int)
    assert "channels" in overview.json
    admins = api.get("/api/admin/admins").json["items"]
    assert admins[0]["email"] == "admin@example.test"
    audit = api.get("/api/admin/audit").json["items"]
    assert isinstance(audit, list)


def test_unknown_endpoint_returns_404(api):
    assert api.get("/api/nope").status == 404
    assert api.post("/api/playlists/does-not-exist/duplicate", {}).status == 404


def test_settings(api):
    response = api.get("/api/settings")
    assert response.status == 200
    assert response.json["user"]["role"] == "owner"
    assert response.json["version"]
