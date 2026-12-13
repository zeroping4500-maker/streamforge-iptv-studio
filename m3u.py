"""M3U / M3U8 parsing and generation.

The parser keeps the metadata players need: tvg-id, tvg-name, logo, group
title, channel number and per-channel HTTP headers. The exporter writes a
plain, widely compatible playlist.
"""

import re
import urllib.parse

_STREAM_SCHEMES = ("http://", "https://", "rtmp://", "rtsp://")
_ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)=("([^"]*)"|\'([^\']*)\'|([^\s,]+))')
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def parse_attrs(raw: str) -> dict:
    attrs = {}
    for match in _ATTR_RE.finditer(raw or ""):
        key = match.group(1).lower()
        value = match.group(3) if match.group(3) is not None else (
            match.group(4) if match.group(4) is not None else match.group(5)
        )
        attrs[key] = (value or "").strip()
    return attrs


def _epg_from_header(line: str) -> str:
    attrs = parse_attrs(line)
    return attrs.get("x-tvg-url") or attrs.get("url-tvg") or attrs.get("tvg-url") or ""


def parse_playlist(text: str, default_category: str = "Uncategorized") -> dict:
    """Parse M3U text into channel dicts. Never raises on malformed input."""
    text = (text or "").lstrip("\ufeff")
    pending = None
    epg_url = ""
    channels = []
    skipped = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTM3U"):
            epg_url = epg_url or _epg_from_header(line)
            continue
        if line.upper().startswith("#EXTINF:"):
            comma = line.find(",")
            meta = line[:comma] if comma != -1 else line
            title = line[comma + 1:].strip() if comma != -1 else ""
            attrs = parse_attrs(meta)
            pending = {
                "name": title or attrs.get("tvg-name", "") or attrs.get("tvg-id", ""),
                "tvg_id": attrs.get("tvg-id", ""),
                "tvg_name": attrs.get("tvg-name", ""),
                "logo": attrs.get("tvg-logo", ""),
                "category": attrs.get("group-title", ""),
                "chno": attrs.get("tvg-chno", "") or attrs.get("channel-number", ""),
                "user_agent": "",
                "referrer": "",
            }
            continue
        if line.upper().startswith("#EXTGRP:"):
            group = line.split(":", 1)[1].strip()
            if group and pending and not pending.get("category"):
                pending["category"] = group
            continue
        if line.upper().startswith("#EXTVLCOPT:"):
            option = line.split(":", 1)[1].strip()
            key, _, value = option.partition("=")
            key = key.strip().lower()
            if pending is not None:
                if key in ("http-user-agent", "user-agent"):
                    pending["user_agent"] = value.strip()
                elif key in ("http-referrer", "http-referer", "referrer"):
                    pending["referrer"] = value.strip()
            continue
        if line.startswith("#"):
            continue
        if not line.lower().startswith(_STREAM_SCHEMES):
            skipped += 1
            pending = None
            continue
        if not pending or not pending.get("name"):
            name = guess_name_from_url(line)
            pending = {
                "name": name,
                "tvg_id": "",
                "tvg_name": "",
                "logo": "",
                "category": default_category,
                "chno": "",
                "user_agent": "",
                "referrer": "",
            }
        if not is_stream_url(line):
            skipped += 1
            pending = None
            continue
        channel = dict(pending)
        channel["url"] = line
        channel["name"] = channel["name"].strip()[:300] or guess_name_from_url(line)
        channel["category"] = (channel.get("category") or default_category).strip()[:120] or default_category
        channel["tvg_id"] = (channel.get("tvg_id") or "")[:200]
        channel["logo"] = (channel.get("logo") or "")[:1000]
        channels.append(channel)
        pending = None
    return {"channels": channels, "epg_url": epg_url[:1000], "skipped": skipped}


def is_stream_url(url: str) -> bool:
    url = (url or "").strip()
    if len(url) > 4096 or " " in url:
        return False
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return parsed.scheme.lower() in ("http", "https", "rtmp", "rtsp") and bool(parsed.netloc)


def guess_name_from_url(url: str) -> str:
    path = urllib.parse.urlparse(url or "").path
    stem = path.rstrip("/").rsplit("/", 1)[-1]
    stem = re.sub(r"\.(m3u8?|mp4|ts|mpd)$", "", stem, flags=re.I)
    stem = re.sub(r"[_+]+", " ", stem).strip()
    return stem[:120] or "Channel"


def normalize_url_key(url: str) -> str:
    """Deduplication key: case-insensitive host and path, no fragment."""
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except ValueError:
        return (url or "").strip().lower()
    netloc = parsed.netloc.lower()
    return urllib.parse.urlunparse(
        (parsed.scheme.lower(), netloc, parsed.path, parsed.params, parsed.query, "")
    )


def unique_channels(candidates: list, existing_urls: set) -> tuple:
    """Split parsed channels into new and duplicate lists."""
    seen = {normalize_url_key(u) for u in existing_urls}
    new, duplicates = [], []
    for channel in candidates:
        key = normalize_url_key(channel.get("url", ""))
        if not key or key in seen:
            duplicates.append(channel)
            continue
        seen.add(key)
        new.append(channel)
    return new, duplicates


def _attr(name: str, value) -> str:
    value = ("" if value is None else str(value)).replace('"', "'").replace("\n", " ").strip()
    return f'{name}="{value}"' if value else ""


def export_playlist(playlist: dict, channels: list) -> str:
    """Render a playlist as M3U text (M3U8 is the same file with this name)."""
    lines = []
    epg = (playlist.get("epg_url") or "").strip()
    header = "#EXTM3U"
    if epg:
        header += f' url-tvg="{epg}" x-tvg-url="{epg}"'
    lines.append(header)
    for channel in channels:
        attrs = [
            _attr("tvg-id", channel.get("tvg_id")),
            _attr("tvg-name", channel.get("tvg_name") or channel.get("name")),
            _attr("tvg-logo", channel.get("logo")),
            _attr("tvg-chno", channel.get("chno")),
            _attr("group-title", channel.get("category")),
        ]
        meta = " ".join(part for part in attrs if part)
        name = (channel.get("name") or "Channel").replace("\n", " ").strip()
        lines.append(f"#EXTINF:-1 {meta},{name}".replace("  ", " ").replace(" ,", ","))
        if channel.get("user_agent"):
            lines.append(f"#EXTVLCOPT:http-user-agent={channel['user_agent']}")
        if channel.get("referrer"):
            lines.append(f"#EXTVLCOPT:http-referrer={channel['referrer']}")
        lines.append((channel.get("url") or "").strip())
    return "\n".join(lines) + "\n"


def filename_for(name: str, fallback: str = "playlist") -> str:
    safe = _SAFE_NAME_RE.sub("_", (name or "").strip()).strip("_.")[:60]
    return safe or fallback
