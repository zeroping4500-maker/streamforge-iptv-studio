"""The probe must only say online when a segment really is playable media."""

import net

VIDEO_SEGMENT = b"\x47" + (b"\x00" * 1500)


def test_master_playlist_with_real_segment_is_online(http_source):
    http_source["set"]("/live/master.m3u8",
        "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\nmedia.m3u8\n")
    http_source["set"]("/live/media.m3u8",
        "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nseg.ts\n")
    http_source["set"]("/live/seg.ts", VIDEO_SEGMENT, content_type="video/mp2t")
    result = net.probe_stream(http_source["url"]("/live/master.m3u8"), timeout=4)
    assert result["status"] == "online"
    assert result["latency_ms"] >= 0


def test_html_answer_is_not_a_stream(http_source):
    http_source["set"]("/page.m3u8", "<!doctype html><html><body>Blocked</body></html>",
                       content_type="text/html")
    result = net.probe_stream(http_source["url"]("/page.m3u8"), timeout=4)
    assert result["status"] == "offline"
    assert "web page" in result["error"]


def test_http_error_is_offline(http_source):
    http_source["set"]("/gone.m3u8", "not found", status=404, content_type="text/plain")
    result = net.probe_stream(http_source["url"]("/gone.m3u8"), timeout=4)
    assert result["status"] == "offline"
    assert "404" in result["error"]


def test_manifest_with_missing_segment_is_offline(http_source):
    http_source["set"]("/broken.m3u8",
        "#EXTM3U\n#EXTINF:6,\nmissing.ts\n")
    result = net.probe_stream(http_source["url"]("/broken.m3u8"), timeout=4)
    assert result["status"] == "offline"
    assert result["error"]


def test_playlist_without_segments_is_offline(http_source):
    http_source["set"]("/empty.m3u8", "#EXTM3U\n#EXT-X-VERSION:3\n")
    result = net.probe_stream(http_source["url"]("/empty.m3u8"), timeout=4)
    assert result["status"] == "offline"


def test_blocked_private_url_is_offline(monkeypatch):
    monkeypatch.delenv("ZEMY_ALLOW_PRIVATE_NET", raising=False)
    result = net.probe_stream("http://127.0.0.1:9/live.m3u8", timeout=2)
    assert result["status"] == "offline"
    assert "Blocked" in result["error"]


def test_direct_media_response_is_online(http_source):
    http_source["set"]("/stream.ts", VIDEO_SEGMENT, content_type="video/mp2t")
    result = net.probe_stream(http_source["url"]("/stream.ts"), timeout=4)
    assert result["status"] == "online"
