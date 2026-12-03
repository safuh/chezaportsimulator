# Chezaport identity and browser observation

A bounded, read-only browser test for the owned site:

`https://chezaport-web.onrender.com`

## What it does

- Launches up to three concurrent browser contexts: desktop Chromium, Android-emulated Chromium, and a real Firefox engine.
- Varies user-agent, viewport, locale, timezone, colour scheme, touch capability, and device scale factor where supported.
- Visits only the public homepage, `/docs`, and `/privacy`; it does not log in, submit forms, or interact with betting, payment, or account workflows.
- Uses ordinary browser networking through Kali's current connection.
- Records HTTP status, Cloudflare Ray ID, cache status, server header, Render request ID, and browser-side identity values.
- Adds `X-Test-Run-ID` and `X-Test-Profile` request headers for correlation in trusted server logs.
- Writes JSON and Markdown reports under `reports/`.

## Run on Kali

```bash
cd /home/harry/AceCode/chezaportsimulator
.venv/bin/python identity_simulator.py
```

Optional bounded settings:

```bash
.venv/bin/python identity_simulator.py --concurrency 2 --pages-per-profile 2
```

Limits are enforced: concurrency 1–3 and pages per profile 1–3. System Chromium is expected at `/usr/bin/chromium`; install the Playwright Firefox engine with `.venv/bin/playwright install firefox`. No root privileges are required.

## Important identity distinction

All browser profiles in one run use the same Kali network egress. Changing a browser user-agent, viewport, language, timezone, MAC address, or private LAN address does **not** create a different public IP. MAC addresses and private LAN IPs are not visible to the remote application across the Internet.

The report separates configured identity, browser-observed identity, edge-observed metadata, and the client public IP received by the server. The last item is not exposed in a normal browser response and requires trusted Cloudflare/application logs.

The `CF-Ray` suffix is an edge-location code, not a visitor IP or a precise user location. The Render request ID identifies a request, not a person or device.

## Server-side capture required for actual IP correlation

The app must log the incoming `CF-Connecting-IP` (or the verified proxy's documented client-IP header), `User-Agent`, `X-Test-Run-ID`, `X-Test-Profile`, `CF-Ray`, and application request ID. Only trust `CF-Connecting-IP` when requests to the origin are restricted to Cloudflare or otherwise verified as coming through the trusted proxy; otherwise a direct client may forge proxy headers.

An illustrative FastAPI middleware is in `fastapi_identity_middleware_example.py`. It is an integration example, not automatically active in the deployed application. Keep identity logs access-controlled, define a short retention period, and disclose relevant analytics in the site's privacy notice.

## Existing script

`multi_identity_camoufox.sh` has been replaced with a safe launcher. The previous version attempted to create network namespaces and MAC addresses using hard-coded `eth0`, `192.168.1.0/24`, and gateway values. Those did not match this Kali machine's observed active network (`wlan0`, `172.17.88.0/24)), and local MAC/IP changes would not provide independent public IPs.

## Latest baseline observation

See the latest generated report in `reports/`. The first bounded run used three concurrent synthetic profiles and made nine page navigations. All nine returned HTTP 200. Cloudflare was the visible edge and the responses included Cloudflare Ray IDs and Render request IDs. No server-side client IP was available in those responses, so the report does not claim to have captured three different public IPs.
