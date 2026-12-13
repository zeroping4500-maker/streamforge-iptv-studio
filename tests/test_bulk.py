"""Bulk channel actions used by the playlist table."""

import pytest


def _playlist_with_channels(api, count=3):
    response = api.post("/api/playlists", {"name": "Bulk playlist"})
    assert response.status == 201, response.text
    playlist = response.json["playlist"]
    for index in range(count):
        created = api.post(
            "/api/playlists/" + playlist["id"] + "/channels",
            {"name": "Channel " + str(index), "url": "https://cdn.example.test/c" + str(index) + ".m3u8"},
        )
        assert created.status == 201, created.text
    items = api.get("/api/playlists/" + playlist["id"] + "/channels?limit=50").json["items"]
    return playlist, [item["id"] for item in items]


def test_bulk_toggle_and_delete(api):
    playlist, ids = _playlist_with_channels(api, 3)
    assert len(ids) == 3

    response = api.post("/api/channels/bulk", {"ids": ids[:2], "action": "disable"})
    assert response.status == 200, response.text
    assert response.json["affected"] == 2
    items = api.get("/api/playlists/" + playlist["id"] + "/channels?limit=50").json["items"]
    assert not any(item["enabled"] for item in items if item["id"] in ids[:2])

    response = api.post("/api/channels/bulk", {"ids": ids[:2], "action": "enable"})
    assert response.status == 200
    items = api.get("/api/playlists/" + playlist["id"] + "/channels?limit=50").json["items"]
    assert all(item["enabled"] for item in items if item["id"] in ids[:2])

    response = api.post("/api/channels/bulk", {"ids": ids, "action": "delete"})
    assert response.status == 200
    assert response.json["affected"] == 3
    assert api.get("/api/playlists/" + playlist["id"] + "/channels").json["total"] == 0


def test_bulk_rejects_unknown_action_and_empty_selection(api):
    _playlist, ids = _playlist_with_channels(api, 1)
    assert api.post("/api/channels/bulk", {"ids": ids, "action": "nope"}).status == 400
    assert api.post("/api/channels/bulk", {"ids": [], "action": "delete"}).status == 400
    assert api.post("/api/channels/bulk", {"ids": "abc", "action": "delete"}).status == 400


def test_bulk_check_starts_one_job(api):
    _playlist, ids = _playlist_with_channels(api, 2)
    response = api.post("/api/channels/bulk", {"ids": ids, "action": "check"})
    assert response.status == 202, response.text
    job_id = response.json["job_id"]
    job = api.get("/api/jobs/" + job_id).json["job"]
    assert job["total"] == 2
