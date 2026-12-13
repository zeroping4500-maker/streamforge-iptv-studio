import pytest

import net


def test_blocks_private_and_reserved_addresses(monkeypatch):
    monkeypatch.delenv("ZEMY_ALLOW_PRIVATE_NET", raising=False)
    for url in (
        "http://127.0.0.1/x",
        "http://10.0.0.5/x",
        "http://192.168.1.1/x",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/x",
        "http://0.0.0.0/x",
    ):
        with pytest.raises(net.UnsafeURL):
            net.assert_public_url(url)


def test_blocks_bad_schemes_and_credentials(monkeypatch):
    monkeypatch.delenv("ZEMY_ALLOW_PRIVATE_NET", raising=False)
    for url in ("file:///etc/passwd", "ftp://example.com/x", "javascript:alert(1)", ""):
        with pytest.raises(net.UnsafeURL):
            net.assert_public_url(url)
    with pytest.raises(net.UnsafeURL):
        net.assert_public_url("https://user:pass@8.8.8.8/x")


def test_accepts_public_literal_address(monkeypatch):
    monkeypatch.delenv("ZEMY_ALLOW_PRIVATE_NET", raising=False)
    assert net.assert_public_url("https://8.8.8.8/x") == "https://8.8.8.8/x"


def test_private_fetch_requires_opt_in(monkeypatch):
    monkeypatch.delenv("ZEMY_ALLOW_PRIVATE_NET", raising=False)
    with pytest.raises(net.UnsafeURL):
        net.fetch("http://127.0.0.1:9/x", timeout=1)
    monkeypatch.setenv("ZEMY_ALLOW_PRIVATE_NET", "1")
    with pytest.raises(OSError):
        net.fetch("http://127.0.0.1:9/x", timeout=1)
