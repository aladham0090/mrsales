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

- **Web deployment — Option 2 (same-origin API proxy, no CORS).** `mrsales.store`
  serves the Flutter web bundle *and* reverse-proxies `/api/` to the backend,
  so the web app calls its own origin and CORS never applies. Android is
  unchanged. App-side change is committed (`api_config.dart` web release builds
  return `Uri.base.resolve('/api/v1')`; native keeps
  `https://api.mrsales.store/api/v1`).
  **Web bundle is now built and committed** (`b89ba8c`): `flutter build web
  --release` output lives in `web-dist/` (verbatim via `web-dist/.gitattributes`,
  `.js.symbols` stripped). Verified: no `api.mrsales.store`/`CHANGEME` strings
  in `main.dart.js`; `<title>Mr.Sales</title>`; `manifest.json`/`favicon`/
  `icons/`/`assets/` all present (first build attempt was truncated — 24 files,
  no `assets/`; the clean rebuild has 60). **Remaining work is VPS-only** and is
  in **`web-dist/README.md`** (GitHub-pull variant: `git pull` + rsync into
  `/var/www/mrsales-web`, `mrsales-web` nginx vhost, `certbot -d mrsales.store
  -d www.mrsales.store`, split `www` → apex 301). `WEB_DEPLOYMENT.md` is the
  scp-based companion. Flutter is not on the VPS, so future rebuilds are on the
  laptop then re-committed to `web-dist/`.
- **Mobile rebrand tail** (committed this session): removed the custom
  `LazaIcons` font, replaced with Material `Icons.*` across
  `drawer.dart` / `home_screen.dart` / `product_details.dart` /
  `search_screen.dart`; deleted `laza_icons.dart` + `LazaIcons.ttf` + the
  pubspec font block; iOS bundle id → `store.mrsales.app`.

## Recently Completed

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

1. ~~Laptop: build the web bundle~~ **DONE** (`b89ba8c`, in `web-dist/`).
2. **VPS:** follow `web-dist/README.md` — `git pull`, rsync `web-dist/` →
   `/var/www/mrsales-web/`, create the `mrsales-web` nginx vhost, `certbot -d
   mrsales.store -d www.mrsales.store`, split `www` → apex 301.
3. **Verify** web and Android both work against the one backend
   (`web-dist/README.md` "Verify" section / `WEB_DEPLOYMENT.md` §3).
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
