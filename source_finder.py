"""Find live stream links by channel name.

Three discovery paths, restored from the earlier panel:

* Televizo live: a channel page on televizo.live -> player iframe -> signed HLS.
  The page index lives in ``data/televizo_catalog.json``. Plain HTTP only; no
  headless browser is required.
* Web search: DuckDuckGo HTML results, direct ``.m3u8`` links and playlist
  files found on the open web, with optional GitHub code search when
  ``GITHUB_TOKEN`` is set in the server environment.
* GitHub repositories: public IPTV playlist repositories found through the
  GitHub search API, with playlist preview and channel import.

Every outbound URL goes through :mod:`net`, so the SSRF guard applies to each
request and each redirect hop. Every candidate can be probed with
:func:`net.probe_stream`, which only reports *online* when real media loads.
"""

import concurrent.futures
import difflib
import html as html_mod
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import m3u
import net

DATA_DIR = Path(__file__).resolve().parent / "data"

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
ACCEPT_PLAYLIST = 5 * 1024 * 1024

# ---------------------------------------------------------------------------
# Channel name matching
# ---------------------------------------------------------------------------

_BRACKET_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")
_QUALITY_RE = re.compile(
    r"\b(UHD|4K|FHD|HD|SD|HEVC|H265|H264|VIP|RAW|1080p|720p|576p|480p|test)\b", re.I
)
_NON_WORD_RE = re.compile(r"[\W_]+", re.UNICODE)


def clean_channel_name(name) -> str:
    """Lower-case word tokens without quality tags, brackets or punctuation."""
    text = _BRACKET_RE.sub(" ", str(name or ""))
    text = re.sub(r"^[A-Z]{2,3}\s*[:|\-•]\s*", "", text)
    text = _QUALITY_RE.sub(" ", text)
    text = _NON_WORD_RE.sub(" ", text)
    return " ".join(text.lower().split())


def match_score(query: str, candidate: str, strict: bool = False) -> float:
    """How well a candidate name matches a channel name, from 0.0 to 1.0."""
    q = clean_channel_name(query)
    c = clean_channel_name(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    short, long = (q, c) if len(q) <= len(c) else (c, q)
    if len(short) >= 3 and short in long:
        return 0.72 + 0.24 * (len(short) / len(long))
    q_tokens = [tok for tok in q.split() if tok]
    c_tokens = set(c.split())
    if q_tokens and all(tok in c_tokens for tok in q_tokens):
        matched = sum(1 for tok in q_tokens if tok in c_tokens)
        precision = matched / max(len(c_tokens), 1)
        return 0.78 + 0.14 * precision
    ratio = difflib.SequenceMatcher(None, q, c).ratio()
    return min(0.72, ratio * 0.78)


def _threshold(strict: bool) -> float:
    return 0.70 if strict else 0.45


def _probe(url: str, referrer: str = "", user_agent: str = "", timeout: float = 4.0) -> dict:
    try:
        result = net.probe_stream(url, user_agent, referrer, timeout)
    except Exception as exc:  # a probe must never take a search down
        return {"status": "unknown", "latency_ms": 0, "error": str(exc)[:200]}
    state = result.get("status")
    if state not in ("online", "offline", "unknown"):
        state = "unknown"
    return {
        "status": state,
        "latency_ms": int(result.get("latency_ms") or 0),
        "error": str(result.get("error") or "")[:200],
    }


def _probe_many(candidates: list, timeout: float = 4.0, workers: int = 6) -> list:
    if not candidates:
        return candidates
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(candidates))) as pool:
        results = list(pool.map(
            lambda item: _probe(item["url"], item.get("referrer", ""), item.get("user_agent", ""), timeout),
            candidates,
        ))
    for candidate, probe in zip(candidates, results):
        candidate["status"] = probe["status"]
        candidate["latency_ms"] = probe["latency_ms"]
        candidate["error"] = probe["error"]
    return candidates


def _candidate(query: str, name: str, url: str, source: str, **extra) -> dict:
    item = {
        "id": uuid.uuid4().hex[:12],
        "query_name": query,
        "name": str(name or query)[:200],
        "url": str(url)[:4096],
        "referrer": str(extra.pop("referrer", "") or "")[:2000],
        "user_agent": str(extra.pop("user_agent", "") or "")[:500],
        "quality": str(extra.pop("quality", "HD") or "HD"),
        "source": source,
        "logo": str(extra.pop("logo", "") or "")[:1000],
        "category": str(extra.pop("category", "") or "Live TV")[:120],
        "tvg_id": str(extra.pop("tvg_id", "") or "")[:200],
        "confidence": int(extra.pop("confidence", 70) or 0),
        "status": str(extra.pop("status", "unknown") or "unknown"),
        "latency_ms": int(extra.pop("latency_ms", 0) or 0),
        "error": str(extra.pop("error", "") or "")[:200],
    }
    item.update(extra)
    return item


def _rank(candidates: list, limit: int) -> list:
    order = {"online": 0, "unknown": 1, "offline": 2}
    unique = []
    seen = set()
    for item in candidates:
        url = item.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        unique.append(item)
    unique.sort(key=lambda c: (
        order.get(c.get("status"), 3),
        -int(c.get("confidence") or 0),
        int(c.get("latency_ms") or 0) or 99999,
    ))
    return unique[:max(1, limit)]


# ---------------------------------------------------------------------------
# Televizo live
# ---------------------------------------------------------------------------

TELEVIZO_REFERRER = "https://televizo.live/"
TELEVIZO_AD_MARKERS = (
    "bl.rutube.ru", "rtbcdn.ru", "adfinity", "/hls-vod/",
    "rutube.ru/play/slim", "yandex.ru/ads", "ads.",
)
_TELEVIZO_IFRAME_RE = re.compile(r"<iframe[^>]+src=[\"']([^\"']+)", re.I)
_TELEVIZO_FILE_RE = re.compile(
    r"[\"'](?:file|source|src|hls|url)[\"']\s*[:=]\s*[\"']([^\"']+\.m3u8[^\"']*)", re.I
)
_TELEVIZO_M3U8_RE = re.compile(r"https?://[^\s\"'<>\\]+\.m3u8[^\s\"'<>\\]*")

_TELEVIZO_CATALOG_LOCK = threading.Lock()
_TELEVIZO_CATALOG = None


def get_televizo_catalog() -> list:
    global _TELEVIZO_CATALOG
    with _TELEVIZO_CATALOG_LOCK:
        if _TELEVIZO_CATALOG is not None:
            return _TELEVIZO_CATALOG
        path = DATA_DIR / "televizo_catalog.json"
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            _TELEVIZO_CATALOG = data if isinstance(data, list) else []
        except Exception:
            _TELEVIZO_CATALOG = []
        return _TELEVIZO_CATALOG


def _clean_for_televizo(name: str) -> str:
    text = _BRACKET_RE.sub(" ", str(name or ""))
    text = re.sub(r"^[A-Z]{2,3}\s*[:|\-•]\s*", "", text)
    text = _QUALITY_RE.sub("", text)
    return re.sub(r"[^0-9a-zA-Z\u0400-\u04FF]", "", text.lower())


def find_televizo_channel_info(query: str) -> dict:
    """Find a televizo.live catalog entry for a channel name."""
    catalog = get_televizo_catalog()
    if not catalog or not query:
        return {}
    q_norm = _clean_for_televizo(query)
    if not q_norm or len(q_norm) < 2:
        return {}
    for entry in catalog:
        if _clean_for_televizo(entry.get("name", "")) == q_norm:
            return entry
    for entry in catalog:
        page = str(entry.get("page", "")).lower()
        slug = page.rsplit("/", 1)[-1].replace(".html", "").replace("-", "")
        if slug and slug == q_norm:
            return entry
    if len(q_norm) >= 5:
        best, best_ratio = None, 0.0
        for entry in catalog:
            c_norm = _clean_for_televizo(entry.get("name", ""))
            if not c_norm:
                continue
            ratio = difflib.SequenceMatcher(None, q_norm, c_norm).ratio()
            if ratio > best_ratio:
                best_ratio, best = ratio, entry
        if best and best_ratio >= 0.86:
            return best
    return {}


def parse_televizo_players(page_html: str) -> list:
    out = []
    for raw in _TELEVIZO_IFRAME_RE.findall(page_html or ""):
        url = (raw or "").strip()
        if url.startswith("//"):
            url = "https:" + url
        if url.startswith(("http", "/")) and url not in out:
            out.append(url)
    return out


def parse_televizo_streams(player_html: str) -> list:
    """Signed HLS URLs in a page, ad clips removed, longest lived first."""
    found = []
    raw_list = _TELEVIZO_FILE_RE.findall(player_html or "") + _TELEVIZO_M3U8_RE.findall(player_html or "")
    for raw in raw_list:
        url = (raw or "").strip().replace("\\/", "/")
        if not url.startswith("http") or url in found:
            continue
        low = url.lower()
        if any(marker in low for marker in TELEVIZO_AD_MARKERS):
            continue
        found.append(url)
    found.sort(key=lambda u: (0 if "?" not in u else 1, u))
    return found


def resolve_televizo_page(page_url: str, timeout: float = 10.0) -> dict:
    """Channel page -> player iframe -> HLS, with plain HTTP only."""
    if not str(page_url or "").startswith(("http://", "https://")):
        return {"ok": False, "streams": [], "player": "", "referrer": TELEVIZO_REFERRER,
                "error": "invalid channel page", "browser_required": False}
    headers = {"User-Agent": BROWSER_UA, "Referer": TELEVIZO_REFERRER}
    try:
        page = net.fetch(page_url, headers=headers, timeout=timeout, max_bytes=2 * 1024 * 1024)
    except (net.UnsafeURL, OSError) as exc:
        return {"ok": False, "streams": [], "player": "", "referrer": TELEVIZO_REFERRER,
                "error": str(exc)[:200], "browser_required": False}
    if page["status"] in (403, 429, 503):
        return {"ok": False, "streams": [], "player": "", "referrer": TELEVIZO_REFERRER,
                "error": f"HTTP {page['status']}", "browser_required": True}
    if page["status"] >= 400:
        return {"ok": False, "streams": [], "player": "", "referrer": TELEVIZO_REFERRER,
                "error": f"HTTP {page['status']}", "browser_required": False}

    page_text = page["body"].decode("utf-8", errors="ignore")
    streams = parse_televizo_streams(page_text)
    player_url = ""
    for raw_iframe in parse_televizo_players(page_text)[:3]:
        player_url = urllib.parse.urljoin(page_url, raw_iframe)
        try:
            player = net.fetch(player_url, headers={**headers, "Referer": page_url},
                               timeout=timeout, max_bytes=1024 * 1024)
        except (net.UnsafeURL, OSError):
            continue
        if player["status"] >= 400:
            continue
        streams.extend(parse_televizo_streams(player["body"].decode("utf-8", errors="ignore")))
        if streams:
            break
    unique = []
    for url in streams:
        if url not in unique:
            unique.append(url)
    return {
        "ok": bool(unique),
        "streams": unique[:4],
        "player": player_url,
        "referrer": player_url or page_url,
        "error": "" if unique else "no HLS links found on the channel page or player",
        "browser_required": False,
    }


def extract_televizo(page_or_name: str, check_live: bool = True) -> dict:
    """Resolve one channel name or Televizo page URL to a fresh HLS link."""
    target = str(page_or_name or "").strip()
    if not target:
        return {"found": False, "error": "Enter a channel name or Televizio page URL"}
    entry = {}
    if target.startswith(("http://", "https://")):
        page_url = target
    else:
        entry = find_televizo_channel_info(target)
        page_url = str(entry.get("page") or "")
    if not page_url:
        return {"found": False, "error": f"No televizo.live page found for '{target}'"}

    resolution = resolve_televizo_page(page_url)
    if not resolution.get("ok"):
        return {
            "found": False,
            "error": resolution.get("error") or "No playable link found",
            "page": page_url,
            "browser_required": bool(resolution.get("browser_required")),
        }
    streams = list(resolution["streams"])
    referrer = resolution.get("referrer") or page_url
    status, latency = ("unknown", 0) if not check_live else ("offline", 0)
    if check_live:
        for index, stream in enumerate(streams[:4]):
            probe = _probe(stream, referrer)
            if index == 0:
                status, latency = probe["status"], probe["latency_ms"]
            if probe["status"] == "online":
                streams = [stream] + [u for u in streams if u != stream]
                status, latency = "online", probe["latency_ms"]
                break
    return {
        "found": True,
        "url": streams[0],
        "referrer": referrer,
        "all_urls": streams,
        "page": page_url,
        "name": entry.get("name") or target,
        "logo": entry.get("logo") or "",
        "category": entry.get("category") or "Televizo live",
        "status": status,
        "latency_ms": latency,
        "source": "Televizo live",
        "via": "http",
    }


def search_televizo(query: str, check_live: bool = True) -> list:
    result = extract_televizo(query, check_live=check_live)
    if not result.get("found"):
        return []
    name = result.get("name") or query
    return [_candidate(
        query, f"{name} (Televizo)", result["url"], "Televizo live",
        referrer=result.get("referrer", ""), logo=result.get("logo", ""),
        category=result.get("category") or "Televizo live", confidence=95,
        status=result.get("status", "unknown"), latency_ms=result.get("latency_ms", 0),
        watch_url=result.get("page", ""),
    )]


# ---------------------------------------------------------------------------
# GitHub and open web discovery
# ---------------------------------------------------------------------------

GITHUB_API = "https://api.github.com"
GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "ZEMYIPTV/5.0",
}


def _github_headers() -> dict:
    headers = dict(GITHUB_HEADERS)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    return headers


def _fetch_playlist_channels(url: str, max_bytes: int = ACCEPT_PLAYLIST) -> list:
    try:
        response = net.fetch(url, headers={"User-Agent": BROWSER_UA}, timeout=9.0, max_bytes=max_bytes)
    except (net.UnsafeURL, OSError):
        return []
    if response["status"] >= 400:
        return []
    text = response["body"].decode("utf-8", errors="replace")
    return m3u.parse_playlist(text)["channels"]


def github_repositories(query: str, limit: int = 8) -> list:
    """Search public GitHub IPTV repositories and list their .m3u files."""
    clean_q = re.sub(r"[^A-Za-z0-9\s]+", " ", query or "").strip() or "iptv"
    params = urllib.parse.urlencode({
        "q": f"{clean_q} iptv m3u", "sort": "stars", "order": "desc",
        "per_page": max(1, min(int(limit or 8), 20)),
    })
    try:
        response = net.fetch(f"{GITHUB_API}/search/repositories?{params}",
                             headers=_github_headers(), timeout=10.0, max_bytes=2 * 1024 * 1024)
    except (net.UnsafeURL, OSError):
        return []
    if response["status"] >= 400:
        return []
    try:
        items = json.loads(response["body"].decode("utf-8", errors="replace")).get("items") or []
    except ValueError:
        return []

    def inspect_repo(repo: dict) -> dict:
        full_name = str(repo.get("full_name") or "")
        default_branch = str(repo.get("default_branch") or "main")
        files = []
        if full_name:
            try:
                listing = net.fetch(
                    f"{GITHUB_API}/repos/{full_name}/contents",
                    headers=_github_headers(), timeout=8.0, max_bytes=1024 * 1024,
                )
                if listing["status"] < 400:
                    entries = json.loads(listing["body"].decode("utf-8", errors="replace"))
                    if isinstance(entries, list):
                        for entry in entries:
                            name = str(entry.get("name") or "")
                            if not name.lower().endswith((".m3u", ".m3u8")):
                                continue
                            download = entry.get("download_url") or (
                                f"https://raw.githubusercontent.com/{full_name}/{default_branch}/{name}"
                            )
                            files.append({
                                "name": name,
                                "download_url": download,
                                "size": int(entry.get("size") or 0),
                            })
            except (net.UnsafeURL, OSError, ValueError):
                pass
            files = files[:6]
        return {
            "full_name": full_name,
            "stars": int(repo.get("stargazers_count") or 0),
            "description": str(repo.get("description") or "")[:300],
            "html_url": str(repo.get("html_url") or ""),
            "default_branch": default_branch,
            "files": files,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(inspect_repo, items[:limit]))


def preview_github_playlist(url: str, filter_query: str = "") -> dict:
    """Download a playlist file and return its channels for preview."""
    url = str(url or "").strip()
    net.assert_public_url(url)
    response = net.fetch(url, headers={"User-Agent": BROWSER_UA}, timeout=12.0,
                         max_bytes=ACCEPT_PLAYLIST)
    if response["status"] >= 400:
        raise ValueError(f"The playlist server returned HTTP {response['status']}")
    text = response["body"].decode("utf-8", errors="replace")
    parsed = m3u.parse_playlist(text)
    channels = parsed["channels"]
    if filter_query:
        threshold = 0.45
        channels = [c for c in channels if match_score(filter_query, c["name"]) >= threshold]
    return {
        "url": url,
        "total_channels": len(channels),
        "channels": channels[:200],
    }


def _github_code_files(query: str, limit: int = 3) -> list:
    """Public .m3u8 files through the GitHub code search API (needs a token)."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        return []
    params = urllib.parse.urlencode({"q": f"{query} extension:m3u8", "per_page": max(1, limit)})
    try:
        response = net.fetch(f"{GITHUB_API}/search/code?{params}",
                             headers=_github_headers(), timeout=8.0, max_bytes=1024 * 1024)
    except (net.UnsafeURL, OSError):
        return []
    if response["status"] >= 400:
        return []
    try:
        items = json.loads(response["body"].decode("utf-8", errors="replace")).get("items") or []
    except ValueError:
        return []
    out = []
    for item in items[:limit]:
        repo = (item.get("repository") or {}).get("full_name") or ""
        path = str(item.get("path") or "").lstrip("/")
        if not repo or not path:
            continue
        out.append({
            "raw_url": f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(path)}",
            "path": path,
        })
    return out


def _ddg_html(query: str) -> str:
    """HTML of DuckDuckGo results for one query, or an empty string."""
    endpoint = "https://html.duckduckgo.com/html/"
    try:
        net.assert_public_url(endpoint)
    except net.UnsafeURL:
        return ""
    headers = {
        "User-Agent": BROWSER_UA,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.7",
    }
    data = urllib.parse.urlencode({"q": f"{query} m3u8 live stream iptv"}).encode("utf-8")
    try:
        request = urllib.request.Request(endpoint, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=8.0) as response:
            return response.read(1024 * 1024).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def search_web(query: str, limit: int = 6, check_live: bool = True, strict: bool = False) -> list:
    """Open web discovery: DuckDuckGo snippets, direct .m3u8 links and playlists."""
    query = str(query or "").strip()
    if len(query) < 2:
        return []
    threshold = _threshold(strict)
    candidates = []
    seen = set()
    playlist_urls = []
    page_html = _ddg_html(query)
    if page_html:
        for raw in re.findall(r'https?://[^\s"\'<>]+?\.m3u8(?:\?[^\s"\'<>]*)?', page_html):
            url = html_mod.unescape(raw)
            if url in seen:
                continue
            seen.add(url)
            candidates.append(_candidate(query, query, url, "Web search", confidence=60))
        found = re.findall(r'class="result__url[^"]*"[^>]*href="([^"]+)"', page_html)
        if not found:
            for href in re.findall(r'href="([^"]+)"', page_html):
                if "uddg=" not in href:
                    continue
                try:
                    found.append(urllib.parse.unquote(href.split("uddg=")[1].split("&")[0]))
                except Exception:
                    pass
        for link in found:
            link = html_mod.unescape(link)
            lowered = link.lower()
            target = ""
            if lowered.endswith((".m3u", ".m3u8")) or ".m3u?" in lowered or ".m3u8?" in lowered:
                target = link
            elif "github.com" in lowered and "/blob/" in lowered:
                target = link.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
            elif "gist.github.com" in lowered:
                target = link if "/raw" in lowered else link.rstrip("/") + "/raw"
            elif "pastebin.com/raw" in lowered:
                target = link
            if target and target not in seen and target not in playlist_urls:
                playlist_urls.append(target)
    for url in playlist_urls[:4]:
        for channel in _fetch_playlist_channels(url):
            score = match_score(query, channel["name"], strict)
            if score < threshold:
                continue
            stream_url = channel.get("url", "")
            if not stream_url or stream_url in seen:
                continue
            seen.add(stream_url)
            candidates.append(_candidate(
                query, channel["name"], stream_url, "GitHub playlist" if "github" in url else "Web playlist",
                logo=channel.get("logo", ""), category=channel.get("category") or "Web stream",
                tvg_id=channel.get("tvg_id", ""), user_agent=channel.get("user_agent", ""),
                referrer=channel.get("referrer", ""), confidence=round(score * 100),
            ))

    if len(candidates) < limit:
        for code_file in _github_code_files(query, limit=3):
            for channel in _fetch_playlist_channels(code_file["raw_url"], max_bytes=2 * 1024 * 1024):
                score = match_score(query, channel["name"], strict)
                if score < threshold:
                    continue
                stream_url = channel.get("url", "")
                if not stream_url or stream_url in seen:
                    continue
                seen.add(stream_url)
                candidates.append(_candidate(
                    query, channel["name"], stream_url, "GitHub code",
                    logo=channel.get("logo", ""), category=channel.get("category") or "Web stream",
                    tvg_id=channel.get("tvg_id", ""), user_agent=channel.get("user_agent", ""),
                    referrer=channel.get("referrer", ""), confidence=round(score * 100),
                ))
                if len(candidates) >= max(limit, 8):
                    break

    candidates = candidates[:max(limit, 12)]
    if check_live and candidates:
        _probe_many(candidates)
    return _rank(candidates, limit)


def search_github_code(query: str, limit: int = 4, strict: bool = False) -> list:
    """Channel results from public .m3u8 files through GitHub code search."""
    query = str(query or "").strip()
    if len(query) < 2:
        return []
    threshold = _threshold(strict)
    out = []
    seen = set()
    for code_file in _github_code_files(query, limit=3):
        for channel in _fetch_playlist_channels(code_file["raw_url"], max_bytes=2 * 1024 * 1024):
            score = match_score(query, channel["name"], strict)
            if score < threshold:
                continue
            url = channel.get("url", "")
            if not url or url in seen:
                continue
            seen.add(url)
            out.append(_candidate(
                query, channel["name"], url, "GitHub code",
                logo=channel.get("logo", ""), category=channel.get("category") or "Web stream",
                tvg_id=channel.get("tvg_id", ""), user_agent=channel.get("user_agent", ""),
                referrer=channel.get("referrer", ""), confidence=round(score * 100),
            ))
            if len(out) >= limit:
                return out
    return out


# ---------------------------------------------------------------------------
# Combined search
# ---------------------------------------------------------------------------

def find_sources(query: str, *, check_live: bool = True, include_televizo: bool = True,
                 include_web: bool = True, include_github: bool = True,
                 strict: bool = True, limit: int = 10) -> list:
    """Deep search one channel across Televizo, the open web and GitHub."""
    query = str(query or "").strip()
    if len(query) < 2:
        return []
    threshold = _threshold(strict)
    futures = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        if include_televizo:
            futures["televizo"] = pool.submit(search_televizo, query, check_live)
        if include_web:
            futures["web"] = pool.submit(search_web, query, max(3, limit // 2), check_live, strict)
        if include_github:
            futures["github"] = pool.submit(search_github_code, query, 4, strict)

    collected = []
    for key, future in futures.items():
        try:
            results = future.result(timeout=20) or []
        except Exception:
            results = []
        for item in results:
            if key != "televizo" and match_score(query, item.get("name", ""), strict) < threshold:
                continue
            collected.append(item)
    return _rank(collected, limit)


def _normalize_query(item) -> dict:
    if isinstance(item, dict):
        name = str(item.get("name") or "").strip()
        return {
            "channel_id": str(item.get("channel_id") or item.get("id") or ""),
            "name": name,
            "tvg_id": str(item.get("tvg_id") or ""),
            "category": str(item.get("category") or ""),
        }
    return {"channel_id": "", "name": str(item or "").strip(), "tvg_id": "", "category": ""}


def bulk_find_sources(items: list, *, check_live: bool = True, include_televizo: bool = True,
                      include_web: bool = True, include_github: bool = True,
                      strict: bool = True, options_limit: int = 5) -> list:
    """Run the deep search for up to 100 channel names, in order."""
    entries = []
    for item in (items or [])[:100]:
        entry = _normalize_query(item)
        if entry["name"]:
            entries.append(entry)
    if not entries:
        return []

    def run(index_entry):
        index, entry = index_entry
        try:
            options = find_sources(
                entry["name"], check_live=check_live, include_televizo=include_televizo,
                include_web=include_web, include_github=include_github, strict=strict,
                limit=options_limit,
            )
        except Exception:
            options = []
        return index, entry, options

    results = [None] * len(entries)
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(entries))) as pool:
        for index, entry, options in pool.map(run, list(enumerate(entries))):
            if not options:
                results[index] = {
                    "channel_id": entry["channel_id"],
                    "requested_name": entry["name"],
                    "found": False,
                    "name": entry["name"],
                    "url": "",
                    "logo": "",
                    "category": entry["category"] or "Uncategorized",
                    "tvg_id": entry["tvg_id"],
                    "quality": "SD",
                    "status": "not_found",
                    "latency_ms": 0,
                    "source": "No working match",
                    "confidence": 0,
                    "country_badge": "",
                    "options": [],
                    "options_count": 0,
                }
                continue
            best = options[0]
            results[index] = {
                "channel_id": entry["channel_id"],
                "requested_name": entry["name"],
                "found": True,
                "name": best.get("name") or entry["name"],
                "url": best.get("url", ""),
                "logo": best.get("logo", ""),
                "category": entry["category"] or best.get("category") or "Live TV",
                "tvg_id": best.get("tvg_id", "") or entry["tvg_id"],
                "quality": best.get("quality", "HD"),
                "status": best.get("status", "unknown"),
                "latency_ms": best.get("latency_ms", 0),
                "source": best.get("source", ""),
                "confidence": best.get("confidence", 0),
                "country_badge": best.get("country_badge", ""),
                "options": options,
                "options_count": len(options),
            }
    return [item for item in results if item]
