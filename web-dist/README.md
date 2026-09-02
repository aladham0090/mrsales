Mr.Sales — web-dist/
====================

This directory holds the **compiled Flutter web bundle** (`flutter build web
--release` output). It is committed to the repo so the VPS can `git pull` it
instead of needing scp or a Flutter install.

  * Built from: `mobile_app/` on the laptop (Flutter 3.47.1).
  * Regenerate: see "Updating" below. Do NOT hand-edit files in here.
  * The web app talks to a **same-origin** `/api/v1` (no CORS). It is served
    by the same nginx that reverse-proxies `/api/` to the backend on
    `127.0.0.1:8000`. See the top-level `WEB_DEPLOYMENT.md` for the full
    rationale.


-------------------------------------------------------------------------------
 VPS deploy (GitHub-pull variant of WEB_DEPLOYMENT.md §2)
-------------------------------------------------------------------------------
Run these on the VPS (72.60.187.36) as root. The backend + api.mrsales.store
are already live and are NOT touched by any of this.

 1. Get the code / bundle onto the box (first time):

      cd /opt
      git clone https://github.com/aladham0090/mrsales.git      # or your existing clone
      cd mrsales

    On later updates, just:

      cd /opt/mrsales && git pull

 2. Publish the bundle into the web root:

      mkdir -p /var/www/mrsales-web
      rsync -a --delete /opt/mrsales/web-dist/ /var/www/mrsales-web/
      # (exclude this README if you like; harmless if left)
      chown -R www-data:www-data /var/www/mrsales-web

 3. nginx vhost  ->  /etc/nginx/sites-available/mrsales-web
    (identical to WEB_DEPLOYMENT.md §2.2, with the websocket map guarded —
     the app does not use websockets today, so the Upgrade/Connection lines
     are harmless-but-optional; keep them only if a `map $http_upgrade
     $connection_upgrade` block exists in /etc/nginx/nginx.conf, otherwise
     drop those two proxy_set_header lines.)

      server {
          server_name mrsales.store www.mrsales.store;
          root /var/www/mrsales-web;
          index index.html;

          # Same-origin API proxy -> backend. No CORS.
          location /api/ {
              proxy_pass         http://127.0.0.1:8000/api/;
              proxy_http_version 1.1;
              proxy_set_header   Host              $host;
              proxy_set_header   X-Real-IP         $remote_addr;
              proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
              proxy_set_header   X-Forwarded-Proto $scheme;
              proxy_read_timeout 75s;
              client_max_body_size 4m;
          }

          # SPA fallback.
          location / { try_files $uri $uri/ /index.html; }

          location = /index.html               { add_header Cache-Control "no-cache"; }
          location = /flutter_service_worker.js  { add_header Cache-Control "no-cache"; }
          location = /flutter_bootstrap.js       { add_header Cache-Control "no-cache"; }

          add_header X-Content-Type-Options nosniff;
          add_header X-Frame-Options DENY;
          add_header Referrer-Policy no-referrer;

          listen 80;
      }

 4. Enable + TLS:

      ln -s /etc/nginx/sites-available/mrsales-web /etc/nginx/sites-enabled/
      nginx -t && systemctl reload nginx
      certbot --nginx -d mrsales.store -d www.mrsales.store

 5. Canonical host — www 301 -> apex. After certbot runs, split www into its
    own server block:

      server {
          listen 443 ssl;
          server_name www.mrsales.store;
          ssl_certificate     /etc/letsencrypt/live/mrsales.store/fullchain.pem;
          ssl_certificate_key /etc/letsencrypt/live/mrsales.store/privkey.pem;
          return 301 https://mrsales.store$request_uri;
      }

    nginx -t && systemctl reload nginx


-------------------------------------------------------------------------------
 Updating (laptop side)
-------------------------------------------------------------------------------
  cd mobile_app
  flutter build web --release
  # then on the laptop, from repo root:
  rm -rf web-dist && mkdir web-dist
  cp -r mobile_app/build/web/* web-dist/
  # restore this README (it is tracked):
  git checkout web-dist/README.md
  git add web-dist && git commit -m "web-dist: rebuild <reason>"
  git push

  On the VPS: git pull && rsync step 2 above. Browsers pick up the new build
  on next load (no-cache on index.html + the service worker).


-------------------------------------------------------------------------------
 Verify (WEB_DEPLOYMENT.md §3)
-------------------------------------------------------------------------------
  [ ] https://mrsales.store loads the app.
  [ ] https://www.mrsales.store 301s to https://mrsales.store.
  [ ] DevTools Network: login POST -> https://mrsales.store/api/v1/auth/...
      returns 200, NO OPTIONS preflight, NO Access-Control-* headers.
  [ ] Log in demo-customer-1@mrsales.demo / DemoPass123! — data loads.
  [ ] https://api.mrsales.store/health still 200 (Android path intact).
  [ ] Deep-link hard-reload on an in-app route -> app, not 404.
