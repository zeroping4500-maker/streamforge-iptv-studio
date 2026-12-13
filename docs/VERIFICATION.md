# Verification

Run date: 12 December 2026. Local Linux VM, Python 3.12, PostgreSQL started by
`pgserver`, Chromium via Playwright, app served by the real `app.py` handler.

```
$ pytest
56 passed
```

Test inventory: `test_api.py` 16, `test_liveness.py` 9, `test_m3u.py` 9,
`test_probe.py` 7, `test_net.py` 4, `test_permissions.py` 4, `test_session.py` 2,
`test_schema.py` 1, `test_bulk.py` 3, `test_e2e.py` 1.

The API tests start a temporary PostgreSQL server, create the real schema, sign a
session into the real `admin_sessions` table and call the actual HTTP handler. No
database mocks are used for storage. The external Neon Auth service is not called.

## Feature matrix

| Feature | Expected | Method | Result |
| --- | --- | --- | --- |
| Email-code sign-in | Request and verify a code through Neon Auth | Not executed (no credentials) | **Unverified** |
| Session cookie | Admin API works with a valid session | API test | Pass |
| Expired / unknown session | 401 | API test (expiry written to DB) | Pass |
| Signed-out API access | 401 for all admin routes | API test | Pass |
| CSRF marker / origin | Cross-origin write refused | API test | Pass |
| Owner vs admin rights | Admin reads; only owner grants, revokes, rotates all | API test | Pass |
| Self-revoke guard | Refused | API test | Pass |
| Create / list / rename / duplicate / delete playlist | Persisted in Postgres | API test + browser | Pass |
| Playlist EPG URL | Stored and returned | API + import preview test | Pass |
| Import from pasted M3U | Preview counts, category selection, dedupe | API + browser | Pass |
| Import from URL | Fetch, preview, apply | API test | Pass |
| Import from local file | File read in browser into the same text path | Not automated | **Unverified** (shares parser) |
| Duplicate detection | URL-normalized, case-insensitive | Unit + API test | Pass |
| Malformed / empty M3U | No crash, bad lines skipped | Unit test | Pass |
| M3U export / download | Valid `#EXTM3U`, metadata, attachment header | API test | Pass |
| M3U8 export and share | `.m3u8` and `.m3u8?key=` return a playlist | API test | Pass |
| Share link + revocation | Public read; wrong key 403; rotate invalidates | API test | Pass |
| Create / edit / delete channel | All metadata and headers persisted | API + browser | Pass |
| Invalid channel URL | 400, no row created | API test | Pass |
| Category list / rename / delete | Counts and rows updated | API + browser | Pass |
| Search / filter / sort | `q`, `category`, `status`, `sort`; pagination | API + browser | Pass |
| Bulk channel actions | Check, enable, disable and delete selected rows | API test + browser | Pass |
| Large playlist | 3,000 channel import, then first page | Manual benchmark | Pass (0.40 s / 0.21 s) |
| Truthful stream probing | Online only with manifest + segment | Unit tests (offline, HTML, 403, empty, timeout) | Pass |
| Bulk check | Progress, toast, refresh, status persisted | Browser | Pass |
| Offline / unknown display | Distinct labels and reasons | Browser | Pass |
| HLS preview playback | Video advances in the browser | Browser + local proxy; readyState 4, 11 s played | Pass |
| Source create / sync / refresh URL | Adds new, updates URL, keeps channel | API test | Pass |
| Failed source sync | 502 and old URL preserved | API test | Pass |
| Scheduled source refresh | Runs on interval under advisory lock | Not executed (`RUN_SCHEDULER=0`) | **Unverified** |
| Settings / base URL / version | Returned to the panel | API test + browser | Pass |
| Admin overview and audit | Numeric counts, audit rows | API test + browser | Pass |
| Migration on existing rows | Adds columns, keeps data | API test (columns dropped, rows kept) | Pass |
| SSRF guards | Private, reserved, bad scheme, credentials refused | Unit test | Pass |
| Fresh install | New venv, `requirements.txt`, real DB, port 3002 | Manual: install OK, `/` 200, `/api/health` 200 | Pass |
| Static horizontal overflow | 6 routes at 5 widths | Browser: 30 combinations | Pass |
| Console errors | No frontend console errors | Browser (final pass) | Pass |
| Redesigned shell | Sidebar collapse persists; mobile drawer nav and scrim | Browser at 1440 / 768 / 375 | Pass |
| Playlist tabs | Channels, Categories and Playlist settings render real data | Browser + end-to-end test | Pass |
| Side panel editor | Edit and save a channel from the drawer | Browser + end-to-end test | Pass |
| Selection bar | Appears only with rows selected; bulk clear resets | Browser | Pass |
| Empty and error pages | Empty playlist table and unreachable playlist message | Browser | Pass |

## Browser checks

The end-to-end test (`tests/test_e2e.py`) starts the real app, opens Chromium, and
creates a playlist, imports a channel, checks it against a local HLS fixture,
edits the channel in the side panel, uses the categories and settings tabs, selects
rows and deletes the playlist. It confirms the login screen appears for a new
visitor and asserts that no page errors occur.

The redesign was reviewed page by page at 1440, 768 and 375 px: sidebar collapse
and persistence, mobile navigation with scrim, all three playlist tabs, the
selection bar, the side panel, dialogs, popover menu, toasts, empty playlist and
error page. `document.scrollWidth` never exceeded the viewport on any route. The
HLS player was verified against `test-streams.mux.dev`: `readyState=4`,
`currentTime=3.4`, `paused=false`.

Screenshots (dark redesign):

- [Playlists, 1440](../screenshots/redesign/playlists-1440.png)
- [Playlist channels, 1440](../screenshots/redesign/detail-1440.png)
- [Selected rows, 1440](../screenshots/redesign/detail-selected-1440.png)
- [Categories tab, 1440](../screenshots/redesign/categories-1440.png)
- [Playlist settings tab, 1440](../screenshots/redesign/settings-tab-1440.png)
- [Channel side panel, 1440](../screenshots/redesign/channel-panel-1440.png)
- [Row menu, 1440](../screenshots/redesign/channel-menu-1440.png)
- [Confirmation dialog, 1440](../screenshots/redesign/confirm-1440.png)
- [Import dialog, 1440](../screenshots/redesign/import-1440.png)
- [Stream monitoring, 1440](../screenshots/redesign/monitor-1440.png)
- [Sources, 1440](../screenshots/redesign/sources-1440.png)
- [Settings, 1440](../screenshots/redesign/settings-1440.png)
- [Administration, 1440](../screenshots/redesign/admin-1440.png)
- [Player, 1440](../screenshots/redesign/player-1440.png)
- [Sign in, 1440](../screenshots/redesign/login-1440.png)
- [Collapsed sidebar, 1440](../screenshots/redesign/collapsed-1440.png)
- [Empty playlist, 1440](../screenshots/redesign/empty-playlist-1440.png),
  [error page, 1440](../screenshots/redesign/error-1440.png)
- [Playlists, 768](../screenshots/redesign/playlists-768.png),
  [administration, 768](../screenshots/redesign/admin-768.png)
- [Playlists, 375](../screenshots/redesign/playlists-375.png),
  [navigation, 375](../screenshots/redesign/nav-375.png),
  [channels, 375](../screenshots/redesign/detail-375.png),
  [side panel, 375](../screenshots/redesign/channel-panel-375.png)

## Not verified

These require real credentials or infrastructure that was not available:

1. **Live Neon Auth email delivery and OTP verification.** The client code,
   rate limits and session layer are tested, but no code was sent to a real
   mailbox and no Neon Auth endpoint was called.
2. **Production Neon database.** Migration was tested on a fresh PostgreSQL
   server with legacy-shaped data, not on a copy of the production database.
3. **Scheduled jobs.** The scheduler is disabled in tests. Its interval logic,
   advisory lock and source refresh are code-reviewed but were not observed
   running on a schedule.
4. **Docker / Fly.io / Render deployment.** No Docker daemon was available. The
   Dockerfile was validated by installing `requirements.txt` in a clean venv and
   starting the app, but the image was not built.
5. **External providers.** No provider subscription credentials were available.
   One public HLS test stream played; the seeded channels that return 403/404 are
   correctly reported offline.
6. **Browsers other than Chromium.** Firefox and Safari were not run.
