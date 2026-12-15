# ZEMYIPTV - IPTV playlist studio

A self-hosted manager for IPTV playlists. It imports M3U sources, keeps channel
metadata, verifies that streams really play, and serves subscription URLs that
work in TiviMate, VLC, Kodi and other IPTV players.

The stack is intentionally small: Python 3 (standard-library HTTP server), Neon
Postgres, Neon Auth and a static browser panel. No Node build, no queue, no
extra service.

## Features

- **Playlists**: create, rename, duplicate and delete. Set an EPG URL. Every
  playlist has a hosted subscription URL and a downloadable `.m3u` / `.m3u8`.
- **Channel import**: M3U/M3U8 from a URL, a file or pasted text. Preview first,
  pick categories, skip duplicates by stream URL. HTTP user-agent and referrer
  headers are preserved.
- **Channel management**: edit name, stream URL, logo, EPG id/name, channel
  number, category and headers. Rename or delete categories. Search, filter and
  sort large lists with server-side pagination. Select rows to check, enable,
  disable or delete them in one request.
- **Truthful stream checks**: a check only reports *online* when a media segment
  is downloadable and looks like video. HTML error pages, 403s, empty manifests
  and unresolvable hosts are reported as offline. Signed links that have expired
  are reported as offline, and a stale check never claims a stream is live.
- **Monitoring**: on-demand or scheduled checks with bounded concurrency, response
  time, last error, health history and per-channel progress.
- **Sources**: subscription URLs that can be synced into a playlist. A sync adds
  new channels and refreshes changed URLs. A failed sync keeps the last stored
  URL. Enabled sources refresh on a schedule.
- **Source finder**: find live stream links by channel name. Single channel deep
  search, bulk search of up to 100 names, and a GitHub & web tab. Televizio.live
  resolution works over plain HTTP; GitHub playlists can be inspected and
  imported; web search uses DuckDuckGo plus optional GitHub code search
  (`GITHUB_TOKEN`).
- **Administration**: Neon Auth email-code sign-in, server-side sessions,
  admin allowlist, audit log, session limit and revocable share links.

## Interface

The panel is a compact dark admin app: fixed sidebar, 24 px content padding, the
Inter/system font stack and one blue accent. Every colour is a token at the top
of `static/styles.css` (`--bg`, `--sidebar`, `--surface`, `--accent`, status
colours). There are no gradients, glass effects or decorative cards.

A playlist opens with three tabs: **Channels**, **Categories** and **Playlist
settings**. The channel table supports selection, bulk check/enable/disable/delete,
search and filters. Editing opens a side panel; the stream preview opens on demand.
The sidebar collapses on desktop and slides over the content on small screens.

## Architecture

| File | Role |
| --- | --- |
| `app.py` | HTTP server, routing, cookies/CSRF, HLS proxy, schedulers |
| `services.py` | Playlist, channel, source, monitoring and job logic |
| `db.py` | Connection pool, schema, additive migrations |
| `auth.py` | Neon Auth proxy, token verification, sessions, permissions |
| `net.py` | SSRF-guarded fetching and truthful stream probing |
| `m3u.py` | M3U parsing, deduplication and export |
| `source_finder.py` | Source finder: Televizio, GitHub, web and bulk search |
| `liveness.py` | Signed-link expiry and status freshness rules |
| `static/` | Single-page panel: `index.html`, `app.js`, `styles.css` |
| `tests/` | Unit, API, migration and browser tests |

The panel calls a JSON API with an HttpOnly session cookie. IPTV players fetch
`/m3u/<playlist>.m3u?key=...` without a browser session. The key is an HMAC of
the playlist id and its `share_version`; rotating the version revokes old links.

## Setup

Requires Python 3.11+ and a PostgreSQL database.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill DATABASE_URL and NEON_AUTH_BASE_URL
python app.py
```

Open `http://localhost:8765` (or `PORT`). The database schema is created on
start; only additive changes are applied.

### Neon Auth and the first admin

Sign-in uses Neon Auth email one-time codes. Create the account in Neon Auth
first, then grant admin access once from the server:

```bash
python scripts/grant_admin.py list
python scripts/grant_admin.py grant you@example.com owner
```

Every later grant can be done in **Administration** in the panel. There is no
password stored by this application.

### Environment

See `.env.example`. The important variables:

- `DATABASE_URL` - Postgres connection string (required).
- `NEON_AUTH_BASE_URL` - Neon Auth endpoint (required for sign-in).
- `PUBLIC_BASE_URL` - public origin used in subscription links.
- `ZEMY_ADMIN_SECRET` - stable secret for share links; changing it revokes them.
- `STREAM_CHECK_HOURS` / `SOURCE_REFRESH_HOURS` - schedule intervals (0 disables).
- `CHECK_WORKERS` - concurrent stream probes per check (default 3, max 32).
- `RUN_SCHEDULER=0` - disable background jobs entirely.
- `GITHUB_TOKEN` - optional token for GitHub code search in the Source finder.
  Repository search, web search and Televizio work without it.

## Subscription links

For a playlist, the panel shows:

```
https://your-host/m3u/<playlist-id>.m3u?key=<hmac>
https://your-host/m3u/<playlist-id>.m3u8?key=<hmac>
```

Use **Rotate subscription link** to invalidate one playlist, or **Settings >
Rotate all subscription links** to invalidate all of them. Downloads are served
from the panel and include only enabled channels.

## Scheduled work

Two in-process jobs run when enabled:

1. **Health checks** every `STREAM_CHECK_HOURS` (default 6). They run only when
   the last check is older than the interval.
2. **Source refresh** every `SOURCE_REFRESH_HOURS` (default 6) for enabled M3U
   sources used by a playlist.

Both take a Postgres advisory lock, so overlapping instances do not run the
same job twice. On hosts that sleep when idle, the jobs resume on the next wake
up. Set `RUN_SCHEDULER=0` if an external cron should call the API instead.

### Running the jobs from the command line

`jobs.py` runs the same two jobs without a web server, against the same
database. Use it on a big runner (for example GitHub Actions) and keep the web
host small with `RUN_SCHEDULER=0`.

```bash
# check every enabled channel once
DATABASE_URL='postgres://...' python jobs.py check-channels

# re-sync enabled M3U sources not synced in the last 5 hours
DATABASE_URL='postgres://...' python jobs.py refresh-sources --max-age-hours 5
```

Each run prints one summary line, for example
`check-channels: checked=120 ok=96 failed=20 unknown=4 workers=8 duration=74.2s`,
and exits non-zero on a real failure (no database, a raised error, or every
source sync failing). It takes the same advisory lock as the app, so a run
that overlaps a live scheduler prints `skipped` and exits 0.

`.github/workflows/jobs.yml` runs `check-channels` every 6 hours and
`refresh-sources` every 6 hours (offset by 20 minutes) on `ubuntu-latest`, with
`timeout-minutes: 30` and a `zemy-jobs` concurrency group. It needs one
repository secret:

- **`DATABASE_URL`** - the Neon connection string. GitHub: **Settings > Secrets
  and variables > Actions > New repository secret**.

Use **Actions > ZEMYIPTV scheduled jobs > Run workflow** to start it by hand.
The runner uses `CHECK_WORKERS=8`; the small web host uses the default 3.

### Hourly stream-link renewal

A provider signs its stream links and they stop working after about an hour, so
the links must be renewed hourly. GitHub defers an hourly schedule on a quiet
repository (runs arrived 15 hours apart), so the main trigger is a **Northflank
cron job** in the same project. It runs the same image with one command:

```bash
python cloud_renew.py
```

It needs no build step of its own and no extra file: `Dockerfile` already copies
`cloud_renew.py`, `renew.py` and `jobs.py`, and `requirements.txt` is enough.
**Playwright is not needed in the cron container.** The browser is only an
optional fallback for a subscription URL that refuses a plain HTTP fetch; the
image has no Chromium, the plain fetch is tried first, and a failed fetch leaves
every stored link unchanged. The GitHub workflow keeps Chromium, so it still acts
as the fallback for such a provider.

Set these variables on the cron job (copy the values from the web service):

| Variable | Why |
| --- | --- |
| `DATABASE_URL` | The Neon connection string. The run exits 2 without it. |
| `ZEMY_ADMIN_SECRET` | Not used by the renewer, but keep it equal to the web service so a share link never differs between them. |
| `PUBLIC_BASE_URL` | Same public origin as the web service. |
| `NEON_AUTH_BASE_URL` | Not used by the renewer; copy it so the job matches the service exactly. |
| `RENEW_EXPORT=0` | Optional. Skips writing `output/*.m3u` on a container that throws its disk away. The panel serves playlists from the database. |
| `RENEW_PROBE_WORKERS=4` | Optional. Lower than 8 on a 0.2 vCPU plan. |

Do not copy `RUN_SCHEDULER` as `1`. `cloud_renew.py` never starts the in-app
scheduler; keep `RUN_SCHEDULER=0` on the web service.

A run behaves like this:

- It takes the `zemy:renew` Postgres advisory lock. If another run holds it, it
  prints `cloud_renew: skipped, another run holds the lock zemy:renew` and exits 0.
- If no linked channel has an expiring link, it prints
  `cloud_renew: nothing to renew` and exits 0.
- It reads the channel table a page at a time (`RENEW_CANDIDATE_BATCH`, default
  200 rows), so it stays small on a 512 MB container.
- It exits 1 only on a real failure, such as a database write error. A source
  that cannot be fetched is reported and the stored links are left alone.

## Deploy

- **Render**: `render.yaml` is ready. Set the secret environment variables in
  the dashboard. Health check: `/api/health`.
- **Docker**: `docker build -t zemyiptv . && docker run -p 8080:8080 --env-file .env zemyiptv`.
- **Fly.io**: `fly.toml` uses the same image and health check.

No persistent disk is needed; all state is in Postgres. Optional dependencies
are not used, so the image is small and starts fast.

## Tests

```bash
pip install -r requirements-dev.txt
playwright install --with-deps chromium   # only for the browser test
pytest
```

`pgserver` starts a temporary PostgreSQL server for the test run, so no real
database is touched. The browser test drives the real UI: create a playlist,
import a channel, check it against a local test stream, edit it and delete it.
Without Playwright/browsers, that test is skipped.

## Security notes

- Every user-supplied URL is fetched only after resolving to a public address;
  redirects are checked again. The HLS proxy is restricted to signed-in admins.
- Mutating requests require a same-origin request and `X-Requested-With`; the
  session cookie is HttpOnly and `SameSite=Strict`.
- SQL is parameterised. Output is escaped in the browser; the app sends no
  unescaped user data.
- Share links are HMAC-protected and revocable. They expose only one playlist,
  not signed stream URLs or account data.
- Secrets stay on the server. Only `NEON_AUTH_*` values the server needs are
  configured, and the browser never learns the Neon Auth base URL.

## Features removed in this overhaul

These were removed on purpose: they were unreliable, unauthorized, or
duplicated a simpler path. Existing database rows are not deleted.

| Removed | Reason |
| --- | --- |
| smotret.tv, tvnow.st, theDaddy and other site scrapers | Unauthorized access, frequent breakage, required headless Chromium |
| Televizo live (restored in the Source finder) | Page-to-player resolution now runs over plain HTTP, without headless Chromium |
| YouTube / RuTube / Dailymotion source search | Scraping and unlicensed streams; high maintenance |
| 25k provider catalog sync and bundled stream lists | Stale links, large memory use, not owned by the user |
| Auto-failover backup promotion and backup-source UI | Depended on scraped sources; could silently change a working URL |
| Xtream Codes importer | Narrow convenience; M3U import covers the same data |
| Public SSH tunnels (localhost.run, pinggy) and `/watch` provider embeds | Security risk; hosting already provides a public URL |
| Logo search catalogs and SVG logo generation | External catalog drift; logos are now an editable field |
| Google sign-in | The old flow could not be verified end-to-end; email codes are reliable |
| Cloud bundle ZIP download | Not needed when playlists are served by the app |
| Separate admin pages and duplicate stylesheets | Replaced by one panel and one stylesheet |

## Limitations

- Live sign-in with Neon Auth must be verified against your Neon project; tests
  cover the session and permission layers but not a real email delivery.
- Some DRM-protected or token-bound streams cannot play in a browser preview
  even though an IPTV player can play them.
- The scheduler runs inside the web process. On a free host that sleeps, checks
  do not run while the service is asleep. On a small host, set
  `RUN_SCHEDULER=0` and let `.github/workflows/jobs.yml` do the work.
- The in-browser preview loads hls.js from jsDelivr. If that CDN is blocked, the
  preview shows an error but external IPTV players are unaffected.
