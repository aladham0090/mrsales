Mr.Sales — WEB DEPLOYMENT (serve the Flutter web app from the same VPS)
======================================================================
Written 2026-09-03. Companion to UPLOAD_GUIDE.txt (that one is the Android
.aab + backend VPS guide; this one is only about putting the **web** build
online at mrsales.store).

Goal: one backend serves BOTH clients —
  * Android          -> https://api.mrsales.store/api/v1   (unchanged)
  * Web (browser)    -> https://mrsales.store               (this doc)

Chosen approach: **Option 2 — same-origin API proxy, no CORS.**
`mrsales.store` serves the Flutter web bundle AND reverse-proxies
`mrsales.store/api/` to the backend on `127.0.0.1:8000`. The web app calls its
own origin, so there is no cross-origin request and CORS never enters the
picture. `CORS_ALLOW_ORIGINS` in `.env` is irrelevant to web and is left
untouched. The Android path does not change at all.


-------------------------------------------------------------------------------
 0. CURRENT STATE (2026-09-03)
-------------------------------------------------------------------------------
  * Backend is LIVE:  https://api.mrsales.store  (nginx -> uvicorn 127.0.0.1:8000,
    stack from docker-compose.prod.yml, project name `mrsales`, TLS via certbot,
    ufw allows only 22/80/443, DB migrated to head, DEBUG=false,
    environment=production).
  * DNS already resolves to the VPS 72.60.187.36:
        mrsales.store        A      72.60.187.36
        www.mrsales.store    CNAME  mrsales.store.
        api.mrsales.store    A      72.60.187.36
  * TLS cert exists ONLY for api.mrsales.store. Nothing yet for the apex/www.
  * nginx vhosts: `mrsales-api` (the API) + the stock `default` site.
  * There is NO web build on the VPS, and Flutter is NOT installed there.
    The web bundle must be built on the laptop and uploaded.
  * The app code change for Option 2 is DONE and committed:
    `mobile_app/lib/api/api_config.dart` — web release builds now return
    `Uri.base.resolve('/api/v1')` (same-origin, absolute); native still uses
    `https://api.mrsales.store/api/v1`.


-------------------------------------------------------------------------------
 1. LAPTOP — build the web bundle
-------------------------------------------------------------------------------
  cd mobile_app
  flutter clean && flutter pub get
  flutter build web --release

  - No --dart-define needed: the `kIsWeb` branch in ApiConfig.baseUrl handles
    it. (If you ever want to force it: --dart-define=API_BASE_URL=/api/v1 is
    NOT valid here — package:http needs an absolute URL — use a full origin
    like --dart-define=API_BASE_URL=https://mrsales.store/api/v1 instead.)
  - Output: mobile_app/build/web/
  - Optional: set <title>Mr.Sales</title> in mobile_app/web/index.html first
    (it currently says "mr_sales"). Also drop a real favicon/icons if wanted.

  Upload to the VPS:
      scp -r mobile_app/build/web/* root@72.60.187.36:/var/www/mrsales-web/
  (or hand the folder to the assistant as a zip and it will place it).


-------------------------------------------------------------------------------
 2. VPS — serve it  (assistant does this once the build is uploaded)
-------------------------------------------------------------------------------
 2.1  Web root
      mkdir -p /var/www/mrsales-web
      # copy build/web/* here
      chown -R www-data:www-data /var/www/mrsales-web

 2.2  nginx vhost  /etc/nginx/sites-available/mrsales-web

      NOTE (2026-09-03): this is now LIVE. The deployed config is tracked at
      deploy/nginx/mrsales-web.conf — copy that rather than hand-retyping the
      block below. It differs: it is post-certbot (listen 443 + TLS lines) and
      www / plain-HTTP are split into their own 301->apex server blocks. The
      block below is kept only as the pre-TLS starting point.

      server {
          server_name mrsales.store www.mrsales.store;
          root /var/www/mrsales-web;
          index index.html;

          # Same-origin API proxy -> backend. No CORS needed.
          location /api/ {
              proxy_pass         http://127.0.0.1:8000/api/;
              proxy_http_version 1.1;
              proxy_set_header   Host              $host;
              proxy_set_header   X-Real-IP         $remote_addr;
              proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
              proxy_set_header   X-Forwarded-Proto $scheme;
              proxy_set_header   Upgrade           $http_upgrade;
              proxy_set_header   Connection        $connection_upgrade;
              proxy_read_timeout 75s;
              client_max_body_size 4m;   # keep in step with the API vhost / app
          }

          # SPA fallback — every non-file path serves index.html.
          location / {
              try_files $uri $uri/ /index.html;
          }

          # Flutter caching: never cache the shell / SW, long-cache the rest.
          location = /index.html                 { add_header Cache-Control "no-cache"; }
          location = /flutter_service_worker.js   { add_header Cache-Control "no-cache"; }
          location = /flutter_bootstrap.js        { add_header Cache-Control "no-cache"; }

          # Same hardening headers as the API vhost.
          add_header X-Content-Type-Options nosniff;
          add_header X-Frame-Options DENY;
          add_header Referrer-Policy no-referrer;

          listen 80;
      }

 2.3  Enable + TLS
      ln -s /etc/nginx/sites-available/mrsales-web /etc/nginx/sites-enabled/
      nginx -t && systemctl reload nginx
      certbot --nginx -d mrsales.store -d www.mrsales.store
      #  -> issues the cert, rewrites the vhost to listen 443 ssl,
      #     adds the 80 -> 443 redirect. Auto-renew is already wired.

 2.4  Canonical host
      Make www 301-redirect to the apex (decision 2026-09-03: apex is
      canonical). certbot leaves both on one server block; split out a
      dedicated `server { server_name www.mrsales.store; return 301
      https://mrsales.store$request_uri; }` after it runs.


-------------------------------------------------------------------------------
 3. VERIFY
-------------------------------------------------------------------------------
  [ ] https://mrsales.store loads the Flutter app.
  [ ] https://www.mrsales.store 301-redirects to https://mrsales.store.
  [ ] In browser devtools -> Network: a login POST goes to
      https://mrsales.store/api/v1/auth/customer/login, returns 200, with NO
      OPTIONS preflight and NO Access-Control-* headers (same-origin).
  [ ] Log in as demo-customer-1@mrsales.demo / DemoPass123! — data loads,
      both demo stores browse, cart works.
  [ ] https://api.mrsales.store/health still 200 (Android path intact).
  [ ] Deep-link refresh: open https://mrsales.store/<some in-app route> and
      hard-reload — SPA fallback serves the app, not a 404.


-------------------------------------------------------------------------------
 4. UPDATES LATER
-------------------------------------------------------------------------------
  Rebuild on the laptop (`flutter build web --release`), re-upload
  build/web/* into /var/www/mrsales-web/ (replace contents), done — no nginx
  change. The `no-cache` on index.html + the service worker means browsers
  pick up the new build on next load.


-------------------------------------------------------------------------------
 5. DEMO ACCOUNTS ON PRODUCTION  (seeded 2026-09-03)
-------------------------------------------------------------------------------
  Customers (POST /api/v1/auth/customer/login):
      demo-customer-1@mrsales.demo / DemoPass123!
      demo-customer-2@mrsales.demo / DemoPass123!
  Stores (POST /api/v1/auth/store/login):
      demo-free-store@mrsales.demo / DemoPass123!   (FREE tier, 5 products)
      demo-paid-store@mrsales.demo / DemoPass123!   (PAID tier, 5 products)
  Re-seed / reset:  scripts/seed_prod_demo.py  — run INSIDE the api container
      docker cp scripts/seed_prod_demo.py mrsales-api-1:/srv/scripts/
      docker exec mrsales-api-1 python scripts/seed_prod_demo.py
  It deletes+recreates ONLY @mrsales.demo accounts and '[DEMO] ' stores.
