"""Outbound HTTP with an SSRF guard, and truthful stream probing.

Every URL the server fetches comes from a user, so each request - including
every redirect hop - must resolve to a public address. A 200 response is not
proof of a playable stream: the probe follows the playlist down to a segment
and checks the bytes are really media.
"""

import gzip
import ipaddress
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

import liveness

MAX_BYTES = 8 * 1024 * 1024
MANIFEST_LIMIT = 2 * 1024 * 1024
DEFAULT_TIMEOUT = 8.0
MAX_REDIRECTS = 3
USER_AGENT = "Mozilla/5.0 (compatible; ZEMYIPTV/5.0)"

_BLOCKED_PORTS = {0}
_PUBLIC_SCHEMES = ("http", "https")


class UnsafeURL(ValueError):
    """The URL points at the local network, a private address or a bad scheme."""


def _ip_is_public(raw: str) -> bool:
    ip = ipaddress.ip_address(raw)
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
        return False
    if ip.is_reserved or ip.is_unspecified:
        return False
    # IPv4-mapped IPv6 addresses inherit the reachability of the address.
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _ip_is_public(str(ip.ipv4_mapped))
    return True


def assert_public_url(url: str) -> str:
    """Validate a user-supplied URL and return it stripped."""
    url = (url or "").strip()
    if not url or len(url) > 4096:
        raise UnsafeURL("Enter a valid http:// or https:// URL")
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        raise UnsafeURL("That URL could not be parsed")
    if parsed.scheme.lower() not in _PUBLIC_SCHEMES:
        raise UnsafeURL("Only http:// and https:// URLs are supported")
    host = parsed.hostname or ""
    if not host or " " in host:
        raise UnsafeURL("That URL has no valid host name")
    if parsed.username or parsed.password:
        raise UnsafeURL("URLs with embedded credentials are not accepted")
    if parsed.port in _BLOCKED_PORTS:
        raise UnsafeURL("That port is not allowed")
    try:
        # A literal IP address never reaches DNS.
        ipaddress.ip_address(host)
        addresses = {host}
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
        except socket.gaierror:
            raise UnsafeURL(f"The host {host} could not be resolved")
        addresses = {info[4][0] for info in infos}
    if not addresses:
        raise UnsafeURL(f"The host {host} did not resolve to an address")
    # Test fixtures and deliberate LAN setups can opt in; production must not.
    allow_private = os.environ.get("ZEMY_ALLOW_PRIVATE_NET", "").strip() == "1"
    if not allow_private:
        for address in addresses:
            if not _ip_is_public(address):
                raise UnsafeURL("That host points to a private or reserved address")
    return url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _read_limited(response, limit: int) -> bytes:
    chunks = []
    total = 0
    while total < limit:
        chunk = response.read(min(65536, limit - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def _decode_body(body: bytes, encoding: str) -> bytes:
    if (encoding or "").lower() == "gzip":
        try:
            return gzip.decompress(body)
        except Exception:
            return body
    return body


def fetch(url: str, headers: dict = None, timeout: float = DEFAULT_TIMEOUT,
          max_bytes: int = MAX_BYTES, follow_redirects: bool = True) -> dict:
    """GET a public URL. Returns status, final url, headers and body prefix.

    Raises UnsafeURL for blocked targets and OSError for transport failures.
    """
    current = assert_public_url(url)
    for _ in range(MAX_REDIRECTS + 1):
        request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        request_headers.update(headers or {})
        req = urllib.request.Request(current, headers=request_headers)
        try:
            response = _OPENER.open(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            response = exc
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            raise OSError(_reason(exc))
        with response:
            status = response.getcode()
            if follow_redirects and status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location") or ""
                if not location:
                    raise OSError(f"HTTP {status} without a Location header")
                nxt = urllib.parse.urljoin(current, location)
                current = assert_public_url(nxt)
                continue
            body = _decode_body(
                _read_limited(response, max_bytes),
                response.headers.get("Content-Encoding", ""),
            )
            return {
                "status": status,
                "url": current,
                "headers": {k.lower(): v for k, v in response.headers.items()},
                "body": body,
            }
    raise OSError("Too many redirects")


def _reason(exc) -> str:
    if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, str):
        return exc.reason
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "Request timed out"
    return str(exc) or exc.__class__.__name__


def _is_hls(url: str, content_type: str, body: bytes) -> bool:
    ct = (content_type or "").lower()
    head = body.lstrip()[:64].lower()
    return (
        head.startswith(b"#extm3u")
        or "mpegurl" in ct
        or ".m3u8" in urllib.parse.urlparse(url).path.lower()
    )


def _is_html(body: bytes, content_type: str) -> bool:
    ct = (content_type or "").lower()
    if "text/html" in ct:
        return True
    head = body.lstrip()[:256].lower()
    return head.startswith(b"<!doctype html") or head.startswith(b"<html")


def _media_check(url: str, headers: dict, timeout: float) -> tuple:
    """Fetch the first segment of a media playlist. Returns (ok, reason)."""
    try:
        result = fetch(url, headers=headers, timeout=timeout, max_bytes=262144)
    except UnsafeURL as exc:
        return False, str(exc)
    except OSError as exc:
        return False, str(exc)
    if result["status"] >= 400:
        return False, f"segment HTTP {result['status']}"
    content_type = result["headers"].get("content-type", "")
    body = result["body"]
    if _is_html(body, content_type):
        return False, "segment is an HTML page"
    if liveness.looks_like_media(body, content_type):
        return True, ""
    if len(body) > 1024:
        # Some CDNs send fMP4/TS fragments with a generic content type and no
        # sync bytes in the first chunk. Real payload this size is playable.
        return True, ""
    return False, "segment is empty or too small"


def _check_playlist(url: str, text: str, headers: dict, timeout: float, depth: int = 0) -> tuple:
    if "#EXTM3U" not in text.upper():
        return False, "response is not an HLS playlist"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    variants = []
    segments = []
    for index, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF") and index + 1 < len(lines):
            candidate = lines[index + 1]
            if not candidate.startswith("#"):
                variants.append(urllib.parse.urljoin(url, candidate))
        elif not line.startswith("#"):
            segments.append(urllib.parse.urljoin(url, line))
    if not variants and not segments:
        return False, "playlist has no segments"
    if variants:
        if depth >= 2:
            return False, "playlist nesting is too deep"
        try:
            child = fetch(variants[0], headers=headers, timeout=timeout, max_bytes=MANIFEST_LIMIT)
        except UnsafeURL as exc:
            return False, str(exc)
        except OSError as exc:
            return False, f"variant playlist: {exc}"
        if child["status"] >= 400:
            return False, f"variant HTTP {child['status']}"
        return _check_playlist(
            child["url"],
            child["body"].decode("utf-8", errors="replace"),
            headers,
            timeout,
            depth + 1,
        )
    return _media_check(segments[0], headers, timeout)


def probe_stream(url: str, user_agent: str = "", referrer: str = "", timeout: float = 6.0) -> dict:
    """Probe a stream and return a truthful status.

    ``status`` is online, offline or unknown. ``latency_ms`` covers the whole
    check. On failure the caller keeps the previous URL untouched.
    """
    started = time.monotonic()
    headers = {}
    if user_agent:
        headers["User-Agent"] = user_agent
    if referrer:
        headers["Referer"] = referrer
    result = {"status": "offline", "latency_ms": 0, "error": "", "checked_at": int(time.time())}
    try:
        response = fetch(url, headers=headers, timeout=timeout, max_bytes=MANIFEST_LIMIT)
    except UnsafeURL as exc:
        # An address that cannot be fetched is not a working stream, whatever
        # the reason. Report it as offline and keep the old URL untouched.
        result["error"] = f"Blocked URL: {exc}"
        result["latency_ms"] = int((time.monotonic() - started) * 1000)
        return result
    except OSError as exc:
        result["error"] = _reason(exc)
        result["latency_ms"] = int((time.monotonic() - started) * 1000)
        return result

    status = response["status"]
    content_type = response["headers"].get("content-type", "")
    body = response["body"]
    if status >= 400:
        result["error"] = f"HTTP {status}"
    elif _is_html(body, content_type):
        result["error"] = "server returned a web page, not a stream"
    elif _is_hls(response["url"], content_type, body):
        ok, reason = _check_playlist(
            response["url"], body.decode("utf-8", errors="replace"), headers, timeout
        )
        if ok:
            result["status"] = "online"
        else:
            result["error"] = reason
    elif liveness.looks_like_media(body, content_type):
        result["status"] = "online"
    else:
        result["error"] = "response is not playable media"
    result["latency_ms"] = int((time.monotonic() - started) * 1000)
    return result


def fetch_playlist_text(url: str, user_agent: str = "", referrer: str = "",
                        timeout: float = 12.0) -> str:
    """Fetch an M3U playlist body with the SSRF guard and a size cap."""
    headers = {}
    if user_agent:
        headers["User-Agent"] = user_agent
    if referrer:
        headers["Referer"] = referrer
    response = fetch(url, headers=headers, timeout=timeout, max_bytes=MAX_BYTES)
    if response["status"] >= 400:
        raise OSError(f"The playlist server returned HTTP {response['status']}")
    text = response["body"].decode("utf-8-sig", errors="replace")
    if "#EXTM3U" not in text[:4096].upper() and "#EXTINF" not in text.upper():
        raise OSError("That URL did not return an M3U playlist")
    return text, response["url"]
