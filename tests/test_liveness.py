import base64
import json
import time

import liveness


def _jwt(exp):
    header = base64.urlsafe_b64encode(b'{"alg":"none"}').decode().rstrip("=")
    claims = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    return f"{header}.{claims}.sig"


def test_token_expiry_from_query():
    assert liveness.token_expiry("https://x.test/a.m3u8?exp=1767225600") == 1767225600
    assert liveness.token_expiry("https://x.test/a.m3u8?expires=1767225600&x=1") == 1767225600
    assert liveness.token_expiry("https://x.test/a.m3u8") == 0


def test_token_expiry_from_hdnts_and_path_and_jwt():
    assert liveness.token_expiry("https://x.test/a.m3u8?hdnts=exp=1767225600~acl=/*~hmac=abc") == 1767225600
    assert liveness.token_expiry("https://x.test/nonce/channel/1767225600/index.m3u8") == 1767225600
    assert liveness.token_expiry("https://x.test/a.m3u8?token=" + _jwt(1767225600)) == 1767225600
    assert liveness.token_expiry("https://x.test/a.m3u8?token=garbage") == 0


def test_expired_link_is_offline_now():
    now = 1767225700
    status, note = liveness.effective_status("online", "https://x.test/a.m3u8?exp=1767225600", now - 10, now)
    assert status == "offline"
    assert "expired" in note


def test_fresh_probe_stays_online():
    now = 1_800_000_000
    status, note = liveness.effective_status("online", "https://x.test/plain.m3u8", now - 60, now)
    assert status == "online"
    assert note == ""


def test_stale_probe_becomes_unknown():
    now = 1_800_000_000
    status, note = liveness.effective_status("online", "https://x.test/plain.m3u8", now - 7 * 3600, now)
    assert status == "unknown"
    assert "last checked" in note


def test_stale_signed_probe_never_claims_online():
    now = 1_800_000_000
    url = "https://x.test/a.m3u8?exp=" + str(now + 3600)
    status, note = liveness.effective_status("online", url, now - 30 * 60, now)
    assert status in ("unknown", "warning")
    assert status != "online"


def test_never_checked_online_is_unknown():
    status, _ = liveness.effective_status("online", "https://x.test/a.m3u8", 0, 1_800_000_000)
    assert status == "unknown"


def test_offline_stays_offline():
    status, _ = liveness.effective_status("offline", "https://x.test/a.m3u8", 1, 1_800_000_000)
    assert status == "offline"


def test_looks_like_media():
    assert liveness.looks_like_media(b"\x47" + b"\x00" * 187, "video/mp2t")
    assert liveness.looks_like_media(b"\x00\x00\x00\x18ftypmp42", "")
    assert liveness.looks_like_media(b"anything", "application/vnd.apple.mpegurl")
    assert not liveness.looks_like_media(b"<!doctype html><html>", "text/html")
    assert not liveness.looks_like_media(b"", "")
