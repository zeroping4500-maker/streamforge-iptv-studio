"""One real browser flow against the running app.

Skipped when Playwright or its browser binary is unavailable. Install with
``pip install playwright && playwright install --with-deps chromium``.
"""

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SAMPLE = """#EXTM3U
#EXTINF:-1 tvg-id="E2E.One" group-title="E2E",E2E One
{url}
"""


def test_browser_flow(app_server, session_id, clean_db, http_source):
    http_source["set"]("/live/master.m3u8", "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=800000\nmedia.m3u8\n")
    http_source["set"]("/live/media.m3u8", "#EXTM3U\n#EXTINF:6,\nseg.ts\n")
    http_source["set"]("/live/seg.ts", b"\x47" + b"\x00" * 1500, content_type="video/mp2t")

    playwright = sync_api.sync_playwright().start()
    try:
        browser = playwright.chromium.launch()
    except Exception as exc:
        playwright.stop()
        pytest.skip(f"Playwright browser is not available: {exc}")

    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.add_cookies([{
        "name": "zemy_admin", "value": session_id, "domain": "127.0.0.1",
        "path": "/", "httpOnly": True, "sameSite": "Strict",
    }])
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(app_server["base"] + "/#/playlists", wait_until="domcontentloaded")
    page.wait_for_selector("#page h1")
    assert page.inner_text("#page h1") == "Playlists"

    # Create a playlist
    page.click('[data-act="new-playlist"]')
    page.fill("#pl-name", "Browser playlist")
    page.click('#modal button[type="submit"]')
    page.wait_for_selector("#channel-body td")
    assert page.inner_text("#page h1") == "Browser playlist"

    # Import one channel through the paste flow
    page.click('[data-act="import"]')
    page.click('.tab[data-mode="paste"]')
    page.fill("#import-text", SAMPLE.format(url=http_source["url"]("/live/master.m3u8")))
    page.click("#import-submit")
    page.wait_for_selector("#import-step-2", state="visible")
    assert "1" in page.inner_text("#import-step-2")
    page.click("#import-submit")
    page.wait_for_selector("#modal[open]", state="detached")
    page.wait_for_selector("#channel-body tr .channel-name")
    assert page.locator("#channel-body tr").count() == 1

    # Check the stream through the UI; it must become Online
    page.click('[data-act="check-playlist"]')
    page.wait_for_selector("#channel-body .status-online", timeout=30000)
    page.wait_for_timeout(300)
    assert "Online" in page.inner_text("#channel-body")

    # Edit the channel in the side panel
    page.click("#channel-body .channel-name")
    page.wait_for_selector("#side-panel[open]")
    page.fill("#ch-name", "Browser channel")
    page.click('#side-panel button[type="submit"]')
    page.wait_for_selector("#side-panel[open]", state="detached")
    page.wait_for_timeout(500)
    assert "Browser channel" in page.inner_text("#channel-body")

    # Bulk select and check the channel from the toolbar
    page.check("#check-all")
    assert page.is_visible("#bulkbar")
    page.click('[data-act="bulk-clear"]')
    assert page.is_hidden("#bulkbar")

    # Categories tab lists the imported category
    page.click('[data-act="tab"][data-tab="categories"]')
    page.wait_for_selector('#page .panel tbody td.cell-strong')
    assert "E2E" in page.inner_text("#page .panel tbody")
    page.click('[data-act="tab"][data-tab="settings"]')
    page.wait_for_selector("#playlist-settings")
    assert page.input_value("#set-name") == "Browser playlist"
    page.click('[data-act="tab"][data-tab="channels"]')
    page.wait_for_selector("#channel-body .channel-name")

    # Delete the playlist through its menu
    page.click('[data-act="playlist-menu"]')
    page.click('#popover button:has-text("Delete playlist")')
    page.wait_for_selector('#modal[open]')
    page.click('#modal button[type="submit"]')
    page.wait_for_selector(".empty, .panel tbody tr", timeout=10000)
    page.wait_for_timeout(500)
    assert "Browser playlist" not in page.inner_text("#page")

    # The public login page is shown without a session
    anon = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
    anon.goto(app_server["base"] + "/", wait_until="domcontentloaded")
    anon.wait_for_selector("#login-view:not([hidden])")
    assert "Sign in" in anon.inner_text("#login-view")

    assert errors == []
    browser.close()
    playwright.stop()
