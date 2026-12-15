"""Source finder: Televizio, GitHub, web search, deep and bulk search."""

import json


def _candidate(query, name, url, source, **extra):
    item = {
        "id": "c1",
        "query_name": query,
        "name": name,
        "url": url,
        "referrer": "",
        "user_agent": "",
        "quality": "HD",
        "source": source,
        "logo": "",
        "category": "Live TV",
        "tvg_id": "",
        "confidence": 90,
        "status": "online",
        "latency_ms": 120,
        "error": "",
    }
    item.update(extra)
    return item


def test_channel_name_matching_prefers_exact_names():
    import source_finder

    assert source_finder.match_score("News One", "News One HD") >= 0.8
    assert source_finder.match_score("News One", "News One") == 1.0
    assert source_finder.match_score("News One", "Sport Two") < 0.45
    assert source_finder.clean_channel_name("RU: News One [HD]") == "news one"


def test_televizo_catalog_finds_a_known_channel():
    import source_finder

    info = source_finder.find_televizo_channel_info("Первый канал")
    assert info.get("page", "").startswith("https://televizo.live/")
    assert source_finder.find_televizo_channel_info("no such channel xyz") == {}


def test_televizo_page_resolves_player_iframe_without_a_browser(http_source, monkeypatch):
    import source_finder

    page = '<html><iframe src="/player.html"></iframe></html>'
    player = (
        '<script>var ad = "https://bl.rutube.ru/route/ad.m3u8";'
        'var file = "https://cdn.example.test/live/index.m3u8";</script>'
    )
    http_source["set"]("/channel.html", page, content_type="text/html")
    http_source["set"]("/player.html", player, content_type="text/html")

    result = source_finder.resolve_televizo_page(http_source["url"]("/channel.html"))
    assert result["ok"] is True
    assert result["streams"] == ["https://cdn.example.test/live/index.m3u8"]
    assert result["player"] == http_source["url"]("/player.html")

    parsed = source_finder.parse_televizo_streams(
        '{"file": "https://a.test/app.m3u8?wmsAuthSign=1", "x": "https://rtbcdn.ru/ad.m3u8"}'
    )
    assert parsed == ["https://a.test/app.m3u8?wmsAuthSign=1"]


def test_televizo_extract_endpoint_uses_a_page_url(api, http_source):
    http_source["set"](
        "/tv.html",
        '<iframe src="/tv-player.html"></iframe>',
        content_type="text/html",
    )
    http_source["set"](
        "/tv-player.html",
        'var file = "https://cdn.example.test/tv/index.m3u8";',
        content_type="text/html",
    )
    response = api.post("/api/televizo/extract", {"url": http_source["url"]("/tv.html"), "probe": False})
    assert response.status == 200, response.text
    assert response.json["found"] is True
    assert response.json["url"] == "https://cdn.example.test/tv/index.m3u8"
    assert api.post("/api/televizo/extract", {}).status == 400


def test_deep_search_endpoint_combines_all_engines(api, monkeypatch):
    import source_finder

    monkeypatch.setattr(
        source_finder, "search_televizo",
        lambda q, check_live=True: [_candidate(q, "News One (Televizo)", "https://tv.example/1.m3u8", "Televizo live")],
    )
    monkeypatch.setattr(
        source_finder, "search_web",
        lambda q, limit=6, check_live=True, strict=False: [
            _candidate(q, "News One", "https://web.example/1.m3u8", "Web search", status="offline", latency_ms=0),
        ],
    )
    monkeypatch.setattr(source_finder, "search_github_code", lambda q, limit=4, strict=False: [])

    response = api.get("/api/sources/search?q=News%20One&probe=0")
    assert response.status == 200, response.text
    urls = [item["url"] for item in response.json["sources"]]
    assert urls == ["https://tv.example/1.m3u8", "https://web.example/1.m3u8"]

    called = {}
    def fake_web(q, limit=6, check_live=True, strict=False):
        called.update(q=q, check_live=check_live, strict=strict)
        return []
    monkeypatch.setattr(source_finder, "search_web", fake_web)
    response = api.get("/api/sources/search?q=News%20One&probe=0&include_web=1&strict=0&include_televizo=0")
    assert response.status == 200
    assert called == {"q": "News One", "check_live": False, "strict": False}

    assert api.get("/api/sources/search?q=").status == 400


def test_bulk_search_endpoint_returns_found_and_missing(api, monkeypatch):
    import source_finder

    def fake_find(query, **kwargs):
        if query == "News One":
            return [_candidate(query, "News One", "https://cdn.example/news.m3u8", "Televizo live")]
        return []

    monkeypatch.setattr(source_finder, "find_sources", fake_find)
    response = api.post("/api/sources/bulk-search", {"names": ["News One", "Missing TV"], "probe_live": False})
    assert response.status == 200, response.text
    data = response.json
    assert data["total_requested"] == 2
    assert data["found_count"] == 1
    assert data["online_count"] == 1
    results = {item["requested_name"]: item for item in data["results"]}
    assert results["News One"]["found"] is True
    assert results["News One"]["options_count"] == 1
    assert results["Missing TV"]["found"] is False
    assert results["Missing TV"]["status"] == "not_found"

    assert api.post("/api/sources/bulk-search", {"names": []}).status == 400


def test_bulk_search_reads_names_from_raw_text_and_channel_ids(api, monkeypatch):
    import source_finder

    captured = []

    def fake_find(query, **kwargs):
        captured.append(query)
        return []

    monkeypatch.setattr(source_finder, "find_sources", fake_find)
    playlist = api.post("/api/playlists", {"name": "Bulk source playlist"}).json["playlist"]
    channel = api.post("/api/playlists/" + playlist["id"] + "/channels",
                       {"name": "Channel From DB", "url": "https://cdn.example/db.m3u8"}).json["channel"]
    response = api.post("/api/sources/bulk-search", {"channel_ids": [channel["id"]], "raw_text": "Alpha\nBeta\n"})
    assert response.status == 200, response.text
    assert captured == ["Channel From DB", "Alpha", "Beta"]
    assert response.json["total_requested"] == 3


def test_web_search_matches_playlist_channels_and_direct_links(monkeypatch):
    import source_finder

    monkeypatch.setattr(
        source_finder, "_ddg_html",
        lambda q: (
            '<a class="result__url" href="https://raw.githubusercontent.com/x/y/main/list.m3u">list</a>'
            '<code>https://cdn.example.test/news-one/index.m3u8</code>'
        ),
    )
    monkeypatch.setattr(
        source_finder, "_fetch_playlist_channels",
        lambda url, max_bytes=source_finder.ACCEPT_PLAYLIST: [{
            "name": "News One HD", "url": "https://github.example/news.m3u8",
            "logo": "", "category": "News", "tvg_id": "News.One",
            "user_agent": "", "referrer": "",
        }],
    )
    monkeypatch.setattr(source_finder, "_github_code_files", lambda q, limit=3: [])
    results = source_finder.search_web("News One", limit=5, check_live=False, strict=True)
    urls = [item["url"] for item in results]
    assert "https://github.example/news.m3u8" in urls
    assert "https://cdn.example.test/news-one/index.m3u8" in urls
    assert all(item["status"] == "unknown" for item in results)


def test_github_repo_search_lists_playlist_files(monkeypatch):
    import source_finder

    def fake_fetch(url, headers=None, timeout=8.0, max_bytes=0, **kwargs):
        if "search/repositories" in url:
            body = json.dumps({"items": [{
                "full_name": "owner/iptv", "stargazers_count": 12, "description": "IPTV list",
                "html_url": "https://github.com/owner/iptv", "default_branch": "main",
            }]}).encode()
        else:
            body = json.dumps([
                {"name": "playlist.m3u", "download_url": "https://raw.githubusercontent.com/owner/iptv/main/playlist.m3u", "size": 10},
                {"name": "README.md", "download_url": "https://raw.githubusercontent.com/owner/iptv/main/README.md", "size": 5},
            ]).encode()
        return {"status": 200, "url": url, "headers": {}, "body": body}

    monkeypatch.setattr(source_finder.net, "fetch", fake_fetch)
    repos = source_finder.github_repositories("albania", limit=3)
    assert repos[0]["full_name"] == "owner/iptv"
    assert [f["name"] for f in repos[0]["files"]] == ["playlist.m3u"]


def test_github_preview_endpoint_reads_a_playlist(api, http_source, sample_m3u):
    http_source["set"]("/public.m3u", sample_m3u)
    response = api.post("/api/github/preview-playlist", {"url": http_source["url"]("/public.m3u")})
    assert response.status == 200, response.text
    names = [channel["name"] for channel in response.json["channels"]]
    assert names == ["News One", "Sport One", "News Two"]
    assert response.json["total_channels"] == 3

    filtered = api.post("/api/github/preview-playlist",
                        {"url": http_source["url"]("/public.m3u"), "filter_query": "Sport"})
    assert [c["name"] for c in filtered.json["channels"]] == ["Sport One"]

    bad = api.post("/api/github/preview-playlist", {"url": "file:///etc/passwd"})
    assert bad.status == 400


def test_finder_endpoints_require_sign_in(anon):
    assert anon.get("/api/sources/search?q=news").status == 401
    assert anon.get("/api/sources/web-search?q=news").status == 401
    assert anon.get("/api/github/search-repos?q=news").status == 401
