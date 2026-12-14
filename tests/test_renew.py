"""Expiring-link renewal: selection, matching, proof and refusal to run."""

import time

import db
import m3u
import renew
import services

NOW = 1_800_000_000


def _channel(**overrides):
    channel = {
        "id": "ch_1", "name": "News One", "url": "", "tvg_id": "News.One",
        "last_checked_at": NOW, "user_agent": "", "referrer": "", "source_id": "src_1",
    }
    channel.update(overrides)
    return channel


def test_fresh_signed_link_is_skipped():
    channel = _channel(url="https://cdn.test/a.m3u8?exp=%d" % (NOW + 3600))
    assert renew.renewal_reason(channel, NOW) == ""
    assert renew.select_expiring([channel], NOW) == []


def test_link_expiring_soon_is_selected():
    channel = _channel(url="https://cdn.test/a.m3u8?exp=%d" % (NOW + 600))
    assert renew.renewal_reason(channel, NOW) == "expiring"


def test_expired_link_is_selected():
    channel = _channel(url="https://cdn.test/a.m3u8?exp=%d" % (NOW - 60))
    assert renew.renewal_reason(channel, NOW) == "expiring"


def test_signed_link_without_readable_expiry_goes_stale():
    fresh = _channel(url="https://cdn.test/a.m3u8?sig=abc", last_checked_at=NOW - 60)
    stale = _channel(url="https://cdn.test/a.m3u8?sig=abc", last_checked_at=NOW - 5 * 3600)
    never = _channel(url="https://cdn.test/a.m3u8?sig=abc", last_checked_at=0)
    assert renew.renewal_reason(fresh, NOW) == ""
    assert renew.renewal_reason(stale, NOW) == "stale"
    assert renew.renewal_reason(never, NOW) == "stale"


def test_unsigned_link_never_needs_a_token_renewal():
    channel = _channel(url="https://cdn.test/plain/index.m3u8", last_checked_at=0)
    assert renew.renewal_reason(channel, NOW) == ""


def test_select_expiring_keeps_only_the_due_channels():
    due = _channel(id="due", url="https://cdn.test/a.m3u8?exp=%d" % (NOW - 1))
    fresh = _channel(id="fresh", url="https://cdn.test/b.m3u8?exp=%d" % (NOW + 7200))
    assert [c["id"] for c in renew.select_expiring([due, fresh], NOW)] == ["due"]


def test_match_source_urls_returns_only_changed_valid_urls():
    channels = [
        _channel(id="ch_1", tvg_id="News.One", url="https://cdn.test/old1.m3u8?exp=1"),
        _channel(id="ch_2", name="Sport One", tvg_id="", url="https://cdn.test/old2.m3u8?exp=1"),
        _channel(id="ch_3", tvg_id="Movie.One", url="https://cdn.test/old3.m3u8?exp=1"),
    ]
    parsed = [
        {"name": "Anything", "tvg_id": "News.One", "url": "https://cdn.test/new1.m3u8?exp=2"},
        {"name": "Sport One", "tvg_id": "", "url": "https://cdn.test/old2.m3u8?exp=1"},
        {"name": "Movie One", "tvg_id": "Movie.One", "url": "not a url"},
    ]
    assert renew.match_source_urls(channels, parsed) == {
        "ch_1": "https://cdn.test/new1.m3u8?exp=2",
    }


def test_prove_urls_keeps_only_online_links():
    channels = {
        "ch_1": _channel(id="ch_1"),
        "ch_2": _channel(id="ch_2"),
        "ch_3": _channel(id="ch_3"),
    }

    def probe(url, _user_agent, _referrer):
        return {"status": "online" if "good" in url else "offline"}

    proven = renew.prove_urls(
        {"ch_1": "https://cdn.test/good.m3u8", "ch_2": "https://cdn.test/bad.m3u8",
         "ch_3": "https://cdn.test/good2.m3u8"},
        channels,
        probe=probe,
    )
    assert proven == {"ch_1": "https://cdn.test/good.m3u8",
                      "ch_3": "https://cdn.test/good2.m3u8"}


def test_probe_exception_keeps_the_old_url():
    def probe(*_args):
        raise OSError("network down")

    assert renew.prove_urls({"ch_1": "https://cdn.test/new.m3u8"},
                            {"ch_1": _channel()}, probe=probe) == {}


def test_renewed_url_replaces_old_one_in_playlist_export():
    channels = [_channel(url="https://cdn.test/old.m3u8?exp=1")]
    replacements = {"ch_1": "https://cdn.test/new.m3u8?exp=2"}
    text = m3u.export_playlist({"name": "Test", "epg_url": ""},
                               renew.apply_replacements(channels, replacements))
    assert "https://cdn.test/new.m3u8?exp=2" in text
    assert "https://cdn.test/old.m3u8" not in text


def test_main_refuses_to_run_without_database_url(monkeypatch, capsys):
    import cloud_renew

    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cloud_renew.main([]) == 2
    assert "DATABASE_URL" in capsys.readouterr().err


def test_run_with_nothing_to_renew_is_a_clean_no_op(prepared_db, clean_db, tmp_path):
    summary = renew.run(base_dir=str(tmp_path), probe=lambda *a: {"status": "online"})
    assert summary["renewed"] == 0
    assert summary["candidates"] == 0
    assert summary["exported"] == []
    assert not (tmp_path / "channels.m3u").exists()


def test_iter_candidates_pages_through_the_channel_table(monkeypatch):
    """A 512 MB container must never hold every channel at once."""
    rows = [{"id": "ch_%02d" % i, "source_id": "src_1"} for i in range(5)]
    pages = []

    class FakeCursor:
        def __init__(self, items):
            self.items = items

        def fetchall(self):
            return self.items

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, _sql, params=()):
            last_source, last_id, size = params
            pages.append(size)
            page = [r for r in rows
                    if (r["source_id"], r["id"]) > (last_source, last_id)][:size]
            return FakeCursor(page)

    monkeypatch.setattr(renew.db, "get_db", lambda: FakeConn())
    assert [r["id"] for r in renew.iter_candidates(batch_size=2)] == [r["id"] for r in rows]
    assert pages == [2, 2, 2]


def test_run_exports_the_playlists_by_default(prepared_db, clean_db, tmp_path, monkeypatch):
    monkeypatch.delenv("RENEW_EXPORT", raising=False)
    playlist = services.create_playlist("Daily")
    services.create_channel(playlist["id"],
                            {"name": "One", "url": "https://cdn.test/one.m3u8"})
    summary = renew.run(base_dir=str(tmp_path), probe=lambda *a: {"status": "online"})
    assert [item["name"] for item in summary["exported"]] == ["Daily"]
    assert summary["exported"][0]["channels"] == 1
    assert (tmp_path / "channels.m3u").exists()
    assert (tmp_path / "output" / "channels.m3u").exists()


def test_run_can_skip_the_export_on_a_short_lived_container(prepared_db, clean_db, tmp_path,
                                                          monkeypatch):
    playlist = services.create_playlist("Daily")
    services.create_channel(playlist["id"],
                            {"name": "One", "url": "https://cdn.test/one.m3u8"})
    monkeypatch.setenv("RENEW_EXPORT", "0")
    summary = renew.run(base_dir=str(tmp_path), probe=lambda *a: {"status": "online"})
    assert summary["exported"] == []
    assert not (tmp_path / "output").exists()
    assert not (tmp_path / "channels.m3u").exists()


def test_run_keeps_the_old_link_when_the_source_fetch_fails(prepared_db, clean_db, tmp_path,
                                                           monkeypatch):
    expired = int(time.time()) - 60
    playlist = services.create_playlist("Daily")
    channel = services.create_channel(
        playlist["id"],
        {"name": "News One", "tvg_id": "News.One",
         "url": "https://cdn.test/a.m3u8?exp=%d" % expired},
    )
    source = services.create_source("Owner list", "https://provider.test/list.m3u")
    with db.get_db() as conn:
        conn.execute("UPDATE channels SET source_id = %s WHERE id = %s",
                     (source["id"], channel["id"]))

    def refuse(_url, timeout=15.0):
        raise OSError("source unreachable")

    monkeypatch.setattr(renew, "fetch_source_text", refuse)
    summary = renew.run(base_dir=str(tmp_path), probe=lambda *a: {"status": "online"})
    assert summary["candidates"] == 1
    assert summary["expiring"] == 1
    assert summary["renewed"] == 0
    assert summary["failed_sources"][0]["source"] == "Owner list"
    stored = services.get_channel(channel["id"])
    assert stored["url"].endswith("?exp=%d" % expired)
