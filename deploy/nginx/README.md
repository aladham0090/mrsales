deploy/nginx/
=============

Tracked copies of the **live nginx configuration** on the production VPS
(`srv1950492` / `72.60.187.36`). These are the source of truth for the
edge; edit here, then copy to the box and reload.

| File | Installed at | Purpose |
|---|---|---|
| `mrsales-api.conf`        | `/etc/nginx/sites-available/mrsales-api` | `https://api.mrsales.store` -> backend `127.0.0.1:8000` (Android path) |
| `mrsales-web.conf`        | `/etc/nginx/sites-available/mrsales-web` | `https://mrsales.store` -> Flutter web bundle + same-origin `/api/` proxy; `www` + HTTP 301 -> apex |
| `websocket_upgrade.conf`  | `/etc/nginx/conf.d/websocket_upgrade.conf` | `$connection_upgrade` map used by both vhosts |

Both `sites-available` files are symlinked into `sites-enabled/`.

Deploy a change
---------------
    # on the VPS, from the repo checkout:
    cp deploy/nginx/mrsales-web.conf       /etc/nginx/sites-available/mrsales-web
    cp deploy/nginx/mrsales-api.conf       /etc/nginx/sites-available/mrsales-api
    cp deploy/nginx/websocket_upgrade.conf /etc/nginx/conf.d/websocket_upgrade.conf
    nginx -t && systemctl reload nginx

TLS
---
Certs are issued/renewed by certbot on the VPS (not tracked):

  * `api.mrsales.store` — `certbot --nginx -d api.mrsales.store`
  * `mrsales.store` + `www.mrsales.store` — one cert,
    `certbot --nginx -d mrsales.store -d www.mrsales.store --redirect`
    (SAN cert at `/etc/letsencrypt/live/mrsales.store/`).

Renewal only swaps the cert files; it does not rewrite these server blocks.

History
-------
`mrsales-web.conf` started as one certbot-managed block covering both
`mrsales.store` and `www.mrsales.store`, then was split into three blocks so
`www` and plain HTTP issue a single 301 to the canonical apex
(`https://mrsales.store`). See `../../web-dist/README.md` for the full web
deploy runbook.
