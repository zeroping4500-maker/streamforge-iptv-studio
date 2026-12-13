# Baseline audit

Measured against the public `main` branch of
`zeroping4500-maker/streamforge-iptv-studio` on 12 December 2026.

## Baseline numbers

| Metric | Before | After |
| --- | --- | --- |
| Source files (py/js/css/html) | 48 tracked | 22 |
| Lines in those files | 19,426 | 6,817 |
| Backend | `app.py` 6,817 lines plus 5 modules | 8 modules, largest 911 lines |
| Frontend | 4 different HTML pages, 4 JS files, 4 CSS files | 1 HTML, 1 JS, 1 CSS |
| Runtime dependencies | 5 (incl. `yt-dlp`, `playwright`) | 3 |
| Automated tests | none in CI; one 19 KB ad-hoc script | 53 pytest tests incl. browser flow |
| Generated data in repo | provider caches, `data/`, `output/*.m3u`, root playlists | none |

## Findings

### Critical

1. **Unauthorized scraping as a core feature.** Televizo, smotret.tv, tvnow.st,
   theDaddy and similar site scrapers ran through headless Chromium and yt-dlp,
   including embed players. Streams were sometimes stored as iframe embeds and
   marked online without a playable probe. This is a legal and reliability risk
   and cannot be maintained. **Removed.** Authorized M3U subscriptions replace it.
2. **Hourly GitHub Action wrote scraped playlists and a database back to the
   repository.** `.github/workflows/renew_streams.yml` ran `cloud_renew.py`,
   installed Playwright and committed output with `contents: write`. This could
   publish stream tokens and personal playlists. **Removed**; replaced by a test
   workflow with read-only permissions.
3. **No SSRF protection.** User-supplied URLs (imports, sources, previews) were
   fetched directly. A hostile URL could reach loopback, private networks or cloud
   metadata. **Fixed** in `net.py`: every URL and every redirect hop is resolved
   and rejected unless it is a public address.
4. **Deployment health check could never pass.** The Docker health check called
   `/api/playlists`, which requires a session. The orchestrator marked a healthy
   app as unhealthy. **Fixed** with public `/api/health`.

### High

5. **Health state could be false.** Provider search paths returned
   `{"status": "online"}` when live checking was skipped, and iframe embeds were
   counted as channels. **Fixed**: a stream is online only when a manifest and a
   media segment are actually fetched and look like video.
6. **Stale URLs were destroyed by failed renewal.** Renewal and backup promotion
   rewrote channel rows from scraped data. **Fixed**: source sync updates only the
   URL when a new one is present; a failed fetch leaves the last URL untouched
   (covered by `test_source_sync_and_failure_keeps_urls`).
7. **Public tunnel started automatically.** `localhost.run` SSH was started on
   boot and the URL accepted any origin. **Removed**; the app relies on the
   hosting platform's public origin and `PUBLIC_BASE_URL`.
8. **Duplicated admin surface.** `static/admin.html`, `admin.js`, `admin.css`,
   `static/admin/index.html` and `static/api/*` duplicated the main panel or
   served mock JSON. **Removed**; one panel and one JSON API remain.
9. **No revocation for shared playlists.** Sharing relied on generated files and
   no per-playlist key. **Added** HMAC share keys with a revocable
   `share_version`, plus owner-only rotation.
10. **Ad-hoc authentication test.** `scripts/test_auth_gate.py` required a local
    Postgres at a hard-coded DSN and was not run by CI. **Replaced** by pytest
    integration tests against a temporary PostgreSQL server.

### Medium

11. **Weak process boundaries.** All routing, SQL, jobs, scraping and HTML lived
    in `app.py`. **Split** into `app`, `services`, `db`, `auth`, `net`, `m3u`.
12. **Unbounded provider state in memory.** 25k-entry catalogs and caches were
    loaded per process. **Removed**.
13. **No channel pagination.** The old panel rendered whole playlists.
    **Fixed**: server-side search, filters, sorting and 50-row pages; imports are
    capped at 10,000 rows per playlist and report truncation.
14. **Session handling spread over two auth modes** (JWT and a fallback cookie).
    **Simplified** to Neon Auth OTP plus hashed server-side sessions.
15. **Style drift.** Multiple gradients, glass panels, oversized cards and
    duplicated CSS. **Replaced** with a neutral, compact admin layout.

## Feature disposition

| Area | Decision |
| --- | --- |
| Playlist CRUD, import, export, categories | Kept, rebuilt and tested |
| Channel editing, headers, metadata | Kept, validated |
| Stream checking, preview, monitoring | Kept; probe rewritten to be truthful |
| Source renewal | Kept only for authorized M3U subscriptions |
| Neon Auth sign-in | Kept as email OTP; Google flow removed as unverifiable |
| Admin roles, audit, sessions | Kept, extended with owner-only actions |
| Third-party scrapers, provider catalog, embed players | Removed |
| Public SSH tunnel | Removed |
| Backup-source auto-failover | Removed (depended on scraped sources) |
| Xtream importer, logo search, cloud bundle ZIP | Removed (outside essential scope) |
| Duplicate admin pages and mock `static/api` files | Removed |

## Data compatibility

The original PostgreSQL schema is retained. `init_schema()` runs
`CREATE TABLE IF NOT EXISTS` and additive `ALTER TABLE ... ADD COLUMN IF NOT
EXISTS` statements for `playlists.share_version`, `channels.source_id` and
`provider_sources.last_error`. No table or column is dropped.
`tests/test_schema.py` drops those columns from a database that already holds
rows, re-runs the migration and verifies the rows survived.
