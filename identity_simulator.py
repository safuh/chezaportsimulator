#!/usr/bin/env python3
"""Bounded, transparent browser-identity exercise for an owned website.

Uses separate Chromium contexts (synthetic profiles), one local network egress,
public read-only pages only, and records edge response metadata. It does not
rotate/forge public IPs, submit forms, authenticate, or evade bot controls.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import random
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright

PROFILES = [
    {
        "id": "synthetic-desktop-chromium",
        "engine": "chromium",
        "ua": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
        "viewport": {"width": 1440, "height": 900},
        "locale": "en-KE",
        "timezone_id": "Africa/Nairobi",
        "color_scheme": "light",
    },
    {
        "id": "synthetic-mobile-android-chromium",
        "engine": "chromium",
        "ua": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Mobile Safari/537.36",
        "viewport": {"width": 412, "height": 915},
        "locale": "en-GB",
        "timezone_id": "Europe/London",
        "color_scheme": "dark",
        "is_mobile": True,
        "has_touch": True,
        "device_scale_factor": 2.625,
    },
    {
        "id": "synthetic-tablet-firefox",
        "engine": "firefox",
        "ua": None,
        "viewport": {"width": 1024, "height": 768},
        "locale": "sw-KE",
        "timezone_id": "Africa/Nairobi",
        "color_scheme": "light",
    },
]
ALLOWED_PATHS = {"/", "/docs", "/privacy"}


def run_profile(profile: dict, base_url: str, pages_per_profile: int, run_id: str) -> dict:
    started = time.time()
    result = {
        "profile": profile["id"],
        "browser_engine": profile["engine"].capitalize(),
        "configured_identity": profile,
        "observed_browser": {},
        "requests": [],
        "errors": [],
    }
    origin = urlparse(base_url)
    with sync_playwright() as p:
        engine_name = profile["engine"]
        browser_type = getattr(p, engine_name)
        launch_options = {"headless": True}
        if engine_name == "chromium":
            launch_options.update(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        browser = browser_type.launch(**launch_options)
        context_options = {
            "viewport": profile["viewport"],
            "locale": profile["locale"],
            "timezone_id": profile["timezone_id"],
            "color_scheme": profile["color_scheme"],
            "extra_http_headers": {"X-Test-Run-ID": run_id, "X-Test-Profile": profile["id"]},
        }
        if profile.get("ua"):
            context_options["user_agent"] = profile["ua"]
        if profile.get("is_mobile"):
            context_options.update(
                is_mobile=True,
                has_touch=profile.get("has_touch", True),
                device_scale_factor=profile.get("device_scale_factor", 2),
            )
        context = browser.new_context(**context_options)
        page = context.new_page()
        def record_response(response):
            try:
                parsed = urlparse(response.url)
                if parsed.netloc == origin.netloc and parsed.path in ALLOWED_PATHS:
                    h = response.headers
                    result["requests"].append({
                        "url": response.url, "status": response.status,
                        "test_run_id": response.request.headers.get("x-test-run-id"),
                        "test_profile": response.request.headers.get("x-test-profile"),
                        "elapsed_ms": round((time.time() - started) * 1000, 1),
                        "cf_ray": h.get("cf-ray"), "cf_cache_status": h.get("cf-cache-status"),
                        "edge_server": h.get("server"), "application_request_id": h.get("x-request-id"),
                        "render_instance_hint": h.get("rndr-id"),
                    })
            except Exception as exc:
                result["errors"].append(f"response capture: {exc}")
        page.on("response", record_response)
        try:
            for index, path in enumerate(["/", "/docs", "/privacy"][:pages_per_profile]):
                target = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
                response = page.goto(target, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(random.randint(900, 1700))
                if index == 0:
                    result["observed_browser"] = page.evaluate("""() => ({
                        userAgent: navigator.userAgent, platform: navigator.platform,
                        language: navigator.language, languages: navigator.languages,
                        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                        screen: {width: screen.width, height: screen.height, pixelRatio: devicePixelRatio},
                        hardwareConcurrency: navigator.hardwareConcurrency,
                        maxTouchPoints: navigator.maxTouchPoints,
                        userAgentData: navigator.userAgentData ? {
                            brands: navigator.userAgentData.brands,
                            mobile: navigator.userAgentData.mobile,
                            platform: navigator.userAgentData.platform
                        } : null
                    })""")
                page.mouse.wheel(0, random.randint(250, 650))
                page.wait_for_timeout(random.randint(500, 1100))
                if response is not None and not response.ok:
                    result["errors"].append(f"{path}: HTTP {response.status}")
        except Exception as exc:
            result["errors"].append(str(exc))
        finally:
            context.close()
            browser.close()
    result["duration_seconds"] = round(time.time() - started, 2)
    result["public_ip_observed_by_site"] = "NOT AVAILABLE from browser response; requires trusted server-side edge/app log"
    result["network_note"] = "All profiles share this Kali machine's normal public egress IP unless the network itself changes."
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="https://chezaport-web.onrender.com")
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--pages-per-profile", type=int, default=3)
    parser.add_argument("--output-dir", default="reports")
    args = parser.parse_args()
    if args.concurrency < 1 or args.concurrency > 3:
        parser.error("--concurrency must be between 1 and 3")
    if args.pages_per_profile < 1 or args.pages_per_profile > 3:
        parser.error("--pages-per-profile must be between 1 and 3")
    parsed = urlparse(args.url)
    if parsed.scheme != "https" or parsed.netloc != "chezaport-web.onrender.com":
        parser.error("This initial harness is restricted to https://chezaport-web.onrender.com")
    if not shutil.which("chromium"):
        parser.error("System Chromium is required (expected /usr/bin/chromium)")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = Path(args.output_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    profiles = PROFILES[:args.concurrency]
    started = datetime.now(timezone.utc).isoformat()
    run_id = uuid.uuid4().hex
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(lambda p: run_profile(p, args.url, args.pages_per_profile, run_id), profiles))
    statuses = [r["status"] for profile in results for r in profile["requests"]]
    report = {
        "title": "Chezaport synthetic browser identity observation",
        "started_at_utc": started, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "target": args.url, "test_run_id": run_id, "profiles": len(results),
        "concurrency": args.concurrency, "pages_per_profile_max": args.pages_per_profile,
        "request_count": len(statuses),
        "status_summary": {str(code): statuses.count(code) for code in sorted(set(statuses))},
        "public_ip_conclusion": "Not captured by this browser-only test. Cloudflare/app server-side logs are required to identify the client IP actually received.",
        "profiles_results": results,
        "limitations": [
            "Synthetic browser fingerprints are test labels, not real people or verified physical devices.",
            "Browser profiles use real browser engines, but emulated viewports and device signals do not represent physical devices.",
            "The three profiles use one Kali network egress; no public-IP rotation or IP spoofing is performed.",
            "MAC addresses and private LAN addresses are not forwarded to the public website.",
            "Cloudflare response headers identify edge/request metadata, not necessarily the origin's complete client identity.",
            "For definitive captured IP and forwarded-header analysis, add server-side logging of CF-Connecting-IP, True-Client-IP (if configured), X-Forwarded-For, User-Agent, request ID, and this test's X-Test-Run-ID.",
        ],
    }
    json_path = outdir / f"identity-report-{stamp}.json"
    md_path = outdir / f"identity-report-{stamp}.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [
        "# Chezaport synthetic identity observation",
        f"\n- Started: {report['started_at_utc']}",
        f"- Finished: {report['finished_at_utc']}",
        f"- Target: {args.url}", f"- Test run ID: {run_id}",
        f"- Concurrent profiles: {args.concurrency}",
        f"- Requests recorded: {report['request_count']}",
        f"- HTTP statuses: {report['status_summary']}",
        "\n## Identity observations",
    ]
    for item in results:
        configured_ua = item["configured_identity"].get("ua") or "Browser-engine default"
        lines += [f"\n### {item['profile']}", f"- Browser engine: {item['browser_engine']}", f"- Configured UA: {configured_ua}", f"- Browser-observed UA: {item.get('observed_browser', {}).get('userAgent', 'not available')}", f"- Browser timezone: {item.get('observed_browser', {}).get('timezone', 'not available')}", f"- Duration: {item['duration_seconds']}s", f"- Site-observed public IP: {item['public_ip_observed_by_site']}"]
        for req in item["requests"]:
            lines.append(f"- {req['url']} → HTTP {req['status']}; edge={req['edge_server']}; cf-ray={req['cf_ray']}; app-request-id={req['application_request_id']}")
        for error in item["errors"]:
            lines.append(f"- Error: {error}")
    lines += ["\n## Interpretation", report["public_ip_conclusion"], "\nThe browser profiles are concurrent synthetic clients, not independent public-IP visitors. Each request carries X-Test-Run-ID and X-Test-Profile for correlation in trusted application logs. Add server-side edge/application telemetry before treating an IP or forwarded-header value as captured identity.", "\n## Limitations"]
    lines += [f"- {item}" for item in report["limitations"]]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"json_report": str(json_path), "markdown_report": str(md_path), "request_count": report["request_count"], "status_summary": report["status_summary"]}, indent=2))


if __name__ == "__main__":
    main()
