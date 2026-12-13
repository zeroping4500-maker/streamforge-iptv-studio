import m3u


def test_parse_playlist_keeps_metadata_and_headers(sample_m3u):
    parsed = m3u.parse_playlist(sample_m3u)
    assert parsed["epg_url"] == "https://example.test/epg.xml"
    assert len(parsed["channels"]) == 3
    first = parsed["channels"][0]
    assert first["name"] == "News One"
    assert first["tvg_id"] == "News.One"
    assert first["logo"] == "https://example.test/one.png"
    assert first["category"] == "News"
    assert first["user_agent"] == "ExampleAgent/1.0"
    assert first["referrer"] == "https://example.test/"


def test_parse_extgrp_and_missing_name():
    text = "#EXTM3U\n#EXTINF:-1,Alpha\n#EXTGRP:Docs\nhttps://example.test/a.m3u8\nhttps://example.test/b.m3u8\n"
    parsed = m3u.parse_playlist(text)
    assert parsed["channels"][0]["category"] == "Docs"
    assert parsed["channels"][1]["name"] == "b"


def test_parse_skips_bad_lines_and_counts_them():
    text = "#EXTM3U\n#EXTINF:-1,Bad\nftp://example.test/x\nnot a url\n#EXTINF:-1,Good\nhttps://example.test/g.m3u8\n"
    parsed = m3u.parse_playlist(text)
    assert [c["name"] for c in parsed["channels"]] == ["Good"]
    assert parsed["skipped"] >= 2


def test_parse_malformed_input_does_not_raise():
    for value in ("", None, "#EXTM3U", "\x00\x01", "#EXTINF:-1"):
        parsed = m3u.parse_playlist(value)
        assert isinstance(parsed["channels"], list)


def test_export_round_trip(sample_m3u):
    parsed = m3u.parse_playlist(sample_m3u)
    playlist = {"name": "Test", "epg_url": parsed["epg_url"]}
    exported = m3u.export_playlist(playlist, parsed["channels"])
    assert exported.startswith("#EXTM3U")
    assert 'url-tvg="https://example.test/epg.xml"' in exported
    assert "#EXTVLCOPT:http-user-agent=ExampleAgent/1.0" in exported
    assert 'group-title="Sports"' in exported
    assert "https://cdn.example.test/news-one/index.m3u8" in exported
    reparsed = m3u.parse_playlist(exported)
    assert len(reparsed["channels"]) == 3
    assert reparsed["channels"][0]["user_agent"] == "ExampleAgent/1.0"


def test_export_escapes_quotes_in_attributes():
    channels = [{"name": 'Name, with "quote"', "url": "https://example.test/x.m3u8",
                 "category": 'Group "A"', "logo": "", "tvg_id": "", "tvg_name": "", "chno": ""}]
    exported = m3u.export_playlist({"name": "x", "epg_url": ""}, channels)
    assert 'group-title="Group \'A\'"' in exported
    assert '#EXTINF:-1  ,Name, with "quote"' not in exported
    assert "Name, with \"quote\"" in exported


def test_dedupe_is_case_insensitive_on_scheme_and_host():
    candidates = [
        {"name": "A", "url": "https://CDN.example.test/a.m3u8"},
        {"name": "B", "url": "https://cdn.example.test/a.m3u8"},
        {"name": "C", "url": "https://cdn.example.test/b.m3u8#fragment"},
    ]
    new, duplicates = m3u.unique_channels(candidates, ["https://cdn.example.test/B.m3u8"])
    assert [c["name"] for c in new] == ["A", "C"]
    assert len(duplicates) == 1


def test_filename_for():
    assert m3u.filename_for("My playlist / 2026!") == "My_playlist_2026"
    assert m3u.filename_for("   ") == "playlist"


def test_is_stream_url():
    assert m3u.is_stream_url("https://example.test/live.m3u8")
    assert m3u.is_stream_url("rtsp://example.test/live")
    assert not m3u.is_stream_url("file:///etc/passwd")
    assert not m3u.is_stream_url("javascript:alert(1)")
    assert not m3u.is_stream_url("https://example.test/a b.m3u8")
