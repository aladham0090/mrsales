# Mr.Sales — Project Memory

Last updated: 2026-09-03

Logbook of *where we are*. Technical decisions live in `ARCHITECTURE.md`,
`SUPPLIER_INVENTORY_ARCHITECTURE.md`, and the `V1.0.0.x/` folders; full change
history is in `git log`. Maintained via the `mr-sales-memory` skill
(`.claude/skills/mr-sales-memory/SKILL.md`).

> **Two machines.** This repo is worked on from both a laptop and the
> Hostinger VPS. Always `git fetch` and reconcile before committing — the VPS
> working tree has drifted from already-pushed laptop commits before.

## Current State

Multi-tenant selling platform for small shops: FastAPI / async Postgres backend
(layered route → service → repository, strict tenant scoping, JWT dual identity
for customers vs. store users) plus a Flutter app covering both the customer
chat/shop experience and the store-owner dashboard. Core commerce, both AI
assistants (customer sales agent, owner reporting agent), and an abstract LLM
provider layer (mock for tests; Gemini via `openai_compatible` in production)
are built and working.

Shipped V1.0.0.1 → V1.0.0.5. V1.0.0.4 + V1.0.0.5 (commit `605b49c`) added:
campaigns + an AI ad writer; subscription **tier gating** (a store is `PAID`
while it holds a live ACTIVE/TRIALING subscription, `FREE` otherwise) with a
`GET /stores/me/entitlements` feature set; POS orders + cash movements; POS
shifts; delivery dispatch. DB migrations at head `b7d1e0a4c592`.

**Backend is deployed and LIVE** at `https://api.mrsales.store` — nginx →
uvicorn on `127.0.0.1:8000`, stack from `docker-compose.prod.yml` (compose
project `mrsales`), TLS via certbot, ufw allows only 22/80/443, db/redis not
publicly exposed, `DEBUG=false`, `/health` reports `environment=production`.

**Web app is deployed and LIVE** at `https://mrsales.store` (since 2026-09-03)
— the Flutter web bundle from `web-dist/` rsynced to `/var/www/mrsales-web`,
served by nginx which also reverse-proxies `/api/` to `127.0.0.1:8000`
same-origin (no CORS). `www` and all plain HTTP `301`-redirect to the apex.
One `mrsales.store` + `www.mrsales.store` SAN cert via certbot. Android's
`api.mrsales.store` path is untouched. The live vhosts are tracked in
`deploy/nginx/` (`mrsales-web.conf`, `mrsales-api.conf`,
`websocket_upgrade.conf`) — edit there, copy to the box, `nginx -t && reload`.

**Production DB seeded** (2026-09-03, `scripts/seed_prod_demo.py`): 2 customers,
1 FREE store + 1 PAID store, 5 products each, 100 units opening stock per
product. Credentials in `WEB_DEPLOYMENT.md` §5 (all `DemoPass123!`).

**Android rebrand done**: package / namespace `com.laza.laza` →
`store.mrsales.app` (commit `ee0dc20`; permanent once the first Play upload
happens), release signing wired (keystore lives only on the laptop, gitignored),
prod API URL baked in. Play publishing steps in `mobile_app/UPLOAD_GUIDE.txt`.

Test status: last full backend run was 362 passing, pre-V1.0.0.4. V1.0.0.4/5
landed with their own suites green in batches (76 in the last batch). A full
end-to-end re-run is still pending.

## In Progress

- **Mobile rebrand tail** (committed this session): removed the custom
  `LazaIcons` font, replaced with Material `Icons.*` across
  `drawer.dart` / `home_screen.dart` / `product_details.dart` /
  `search_screen.dart`; deleted `laza_icons.dart` + `LazaIcons.ttf` + the
  pubspec font block; iOS bundle id → `store.mrsales.app`.

## Recently Completed

- **Web go-live (2026-09-03, VPS session).** Pulled the `web-dist/` bundle to
  the VPS, rsynced it to `/var/www/mrsales-web`, wrote the `mrsales-web` nginx
  vhost (static root + SPA fallback + same-origin `/api/` proxy), ran `certbot
  --nginx -d mrsales.store -d www.mrsales.store --redirect`, then split the
  certbot block into three: apex serves the app (443), `www` gets its own 443
  block that `301`s to the apex, and port 80 sends apex + `www` to the HTTPS
  apex in one hop. Verified end-to-end with curl from the box (app loads,
  redirects, demo login through the proxy returns 200 + tokens, no CORS
  headers, `api.mrsales.store/health` still 200, deep-link fallback works).
  Committed the live edge config to `deploy/nginx/` and refreshed
  `web-dist/README.md`.
- `b89ba8c` — built the Flutter web release bundle on the laptop and committed
  it to `web-dist/` for the VPS to `git pull`; added `web-dist/README.md`
  (GitHub-pull deploy runbook) and `web-dist/.gitattributes` (verbatim);
  renamed web app "mr_sales" → "Mr.Sales" in `web/index.html` + `manifest.json`.
  No API/DB changes.
- Refreshed `PROJECT_MEMORY.md` + added `WEB_DEPLOYMENT.md`; fixed the stale
  Windows path in the `mr-sales-memory` skill (2026-09-03).
- Seeded the production DB with a minimal demo set; added
  `scripts/seed_prod_demo.py` (2026-09-03).
- `ee0dc20` — finalize `store.mrsales.app` package id + real prod API URL for
  the first Play release (pushed from the laptop).
- `82c7daf` — repo cleanup for GitHub publish (`github.com/aladham0090/mrsales`).
- `fa81010` — Android release signing, toolchain bump, prod API config, Play
  upload guide.
- `605b49c` — V1.0.0.4 + V1.0.0.5: campaigns, tier gating, POS orders, shifts,
  delivery dispatch.
- `b9bcded` — V1.0.0.1 UI/UX pass (orders detail, account, dark mode,
  notifications, chat product cards), shipped and live-verified.

## Next Steps

1. ~~Laptop: build the web bundle~~ **DONE** (`b89ba8c`).
2. ~~VPS: serve the bundle, nginx vhost, TLS, `www` → apex 301~~ **DONE**
   (2026-09-03 — see "Recently Completed"; `https://mrsales.store` is live).
3. **Web — remaining check:** a real browser DevTools pass on first use
   (curl covered everything else). On the next `web-dist/` rebuild: `git pull`
   on the VPS + re-run the rsync in `web-dist/README.md` step 2.
4. **Android first upload:** build the `.aab` from the current tree
   (`store.mrsales.app`, real API URL), bump `pubspec.yaml` to `1.0.0+2`,
   upload to Play **Internal testing**, then Production. Reviewer login =
   `demo-paid-store@mrsales.demo` / `DemoPass123!`.
5. Swap the Laza launcher icon before the Production rollout (cosmetic, safe
   any time; not a blocker for Internal testing).
6. Re-run the **full backend test suite** end-to-end (needs the Docker
   Postgres; only partial batches have run since V1.0.0.4).
7. Backlog, owner to prioritize: real change-password endpoint; Help & Support's
   implied third support-persona AI assistant (own RAG/MCP); `ARCHITECTURE.md`
   §15 deferrals (WhatsApp, voice, payment capture, semantic search); per-store
   agent persona; dedicated delivery-agent login/home.

## Open Questions / Waiting on Owner

- Android `applicationId` is now `store.mrsales.app` and becomes **permanent**
  after the first Play upload — confirm that's the id you want before uploading.
- Nothing else blocking.

## Standing Instructions

- Wire new work to the real API / the config already in `.env`, not mocks.
- Don't hammer the live LLM API while building — light verification only, and
  prefer checking the database directly over repeated live AI-chat round-trips.
- Ask on real business decisions rather than guessing silently.
- `flutter analyze` passing is necessary but **not sufficient** proof a UI fix
  works — a live rebuild + retest has caught regressions the analyzer missed.
- A plain static server does not reliably hard-reload a Flutter web build in the
  same tab; a fresh tab picks up a new build.
