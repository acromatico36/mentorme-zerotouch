#!/usr/bin/env python3
"""
MentorMe ZeroTouch orchestrator.

Connects to a CDP-attached Chrome on port 9222, walks each platform YAML, extracts
the analytics ID, validates it, and POSTs to the dashboard.

Honest about what we can and can't automate — see README.md "Limitations".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:
    sys.stderr.write("Missing dependency: pip install pyyaml\n")
    sys.exit(1)

try:
    import requests  # type: ignore
except ImportError:
    sys.stderr.write("Missing dependency: pip install requests\n")
    sys.exit(1)

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout  # type: ignore
except ImportError:
    sys.stderr.write("Missing dependency: pip install playwright && playwright install chromium\n")
    sys.exit(1)


ROOT = Path(__file__).resolve().parent.parent
PLATFORMS_DIR = ROOT / "platforms"
STATUS_FILE = ROOT / ".status.json"

# ─────────────────────────────────────────────────────────────────────


def notify(title: str, message: str) -> None:
    """Pop a macOS notification so the user knows action is needed."""
    try:
        subprocess.run(
            [
                "osascript",
                "-e",
                f'display notification "{message}" with title "{title}"',
            ],
            check=False,
            capture_output=True,
        )
    except Exception:
        pass


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def write_status(status: dict[str, Any]) -> None:
    try:
        STATUS_FILE.write_text(json.dumps(status, indent=2), encoding="utf-8")
    except Exception:
        pass


def update_platform_status(slug: str, state: str, message: str = "") -> None:
    existing: dict[str, Any] = {}
    if STATUS_FILE.exists():
        try:
            existing = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    platforms = existing.get("platforms", {})
    platforms[slug] = {"state": state, "message": message, "ts": int(time.time())}
    existing["platforms"] = platforms
    existing["updated_at"] = int(time.time())
    write_status(existing)


# ─────────────────────────────────────────────────────────────────────


def attach_browser(cdp_endpoint: str):
    """Attach to the user's running Chrome via CDP so Apple Keychain + sessions work."""
    pw = sync_playwright().start()
    try:
        browser = pw.chromium.connect_over_cdp(cdp_endpoint)
    except Exception as exc:
        pw.stop()
        raise RuntimeError(
            f"Could not attach to Chrome at {cdp_endpoint}. "
            f"Run /Users/italo/chrome-debug.sh first. Underlying error: {exc}"
        )
    if not browser.contexts:
        ctx = browser.new_context()
    else:
        ctx = browser.contexts[0]
    return pw, browser, ctx


def detect_handoff(page, triggers: list[str], timeout_ms: int = 500) -> str | None:
    """Return the trigger string if any handoff selector/text is currently visible."""
    for trig in triggers or []:
        try:
            loc = page.locator(trig).first
            if loc.is_visible(timeout=timeout_ms):
                return trig
        except Exception:
            continue
    return None


def wait_for_human(page, slug: str, display: str, trigger: str, max_wait_seconds: int = 600) -> bool:
    """Block until the handoff trigger disappears or `post_login_wait_for` appears."""
    notify(
        f"ZeroTouch · {display}",
        f"Action needed in Chrome (trigger: {trigger[:40]}). I'll resume when you're done.",
    )
    print(f"[{slug}]      ⏳ waiting for human ({trigger[:60]})")
    update_platform_status(slug, "human_waiting", f"trigger: {trigger[:80]}")
    deadline = time.time() + max_wait_seconds
    while time.time() < deadline:
        time.sleep(2.5)
        try:
            loc = page.locator(trigger).first
            if not loc.is_visible(timeout=500):
                print(f"[{slug}]      ✓ human cleared the gate, resuming")
                return True
        except Exception:
            return True
    print(f"[{slug}]      ❌ timed out waiting for human ({max_wait_seconds}s)")
    return False


def auto_fill_email(page, selector: str, email: str) -> bool:
    try:
        loc = page.locator(selector).first
        if loc.is_visible(timeout=2000):
            loc.fill(email)
            return True
    except Exception:
        return False
    return False


def walk_id_path(page, steps: list[dict[str, Any]], handoff_triggers: list[str], slug: str, display: str) -> str | None:
    """Execute each navigation step; return the extracted raw ID string (unvalidated)."""
    for step in steps:
        # Check for human-handoff at every step.
        trig = detect_handoff(page, handoff_triggers)
        if trig:
            if not wait_for_human(page, slug, display, trig):
                return None

        if "goto" in step:
            page.goto(step["goto"], wait_until="domcontentloaded", timeout=30000)
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except PWTimeout:
                pass
        elif "wait_for" in step:
            try:
                page.locator(step["wait_for"]).first.wait_for(timeout=15000)
            except PWTimeout:
                print(f"[{slug}]      ⚠ wait_for timed out: {step['wait_for'][:60]}")
        elif "click" in step:
            try:
                page.locator(step["click"]).first.click(timeout=8000)
            except Exception as exc:
                print(f"[{slug}]      ⚠ click failed: {step['click'][:60]} — {exc}")
        elif "extract_regex" in step:
            html = page.content()
            match = re.search(step["extract_regex"], html)
            if match:
                return match.group(0)
            # Also try plain text:
            try:
                text = page.locator("body").inner_text(timeout=2000)
                match = re.search(step["extract_regex"], text)
                if match:
                    return match.group(0)
            except Exception:
                pass
            return None
        elif "extract_attribute" in step:
            cfg = step["extract_attribute"]
            try:
                val = page.locator(cfg["selector"]).first.get_attribute(cfg["attribute"], timeout=4000)
                if val:
                    return val
            except Exception:
                pass
            if cfg.get("fallback_regex"):
                html = page.content()
                match = re.search(cfg["fallback_regex"], html)
                if match:
                    return match.group(0)
            return None

    return None


def post_to_dashboard(base_url: str, slug: str, raw_id: str) -> tuple[bool, str]:
    url = f"{base_url.rstrip('/')}/api/integrations/{slug}/save"
    try:
        r = requests.post(url, json={"id": raw_id}, timeout=10)
        data: dict[str, Any] = {}
        try:
            data = r.json()
        except Exception:
            pass
        if r.ok and data.get("ok", True):
            return True, data.get("message", f"saved {raw_id}")
        return False, data.get("error", f"HTTP {r.status_code}: {r.text[:120]}")
    except requests.RequestException as exc:
        return False, f"POST failed: {exc}"


# ─────────────────────────────────────────────────────────────────────


def process_platform(ctx, cfg: dict[str, Any], plat: dict[str, Any]) -> dict[str, Any]:
    slug = plat["name"]
    display = plat.get("display", slug)
    email = cfg.get("emails", {}).get(slug) or cfg.get("emails", {}).get("_default", "")

    print(f"[{slug}]      → {display}")
    update_platform_status(slug, "running", "navigating")

    page = ctx.new_page()
    try:
        # Step 1: try the dashboard URL first; if logged in, we skip signup entirely.
        dashboard_url = plat.get("dashboard_url") or plat.get("signup_url")
        page.goto(dashboard_url, wait_until="domcontentloaded", timeout=30000)
        try:
            page.wait_for_load_state("networkidle", timeout=6000)
        except PWTimeout:
            pass

        # Detect human-handoff trigger up-front (login form, captcha, etc.)
        trig = detect_handoff(page, plat.get("human_handoff_triggers", []))
        if trig:
            # Try auto-fill the email if a selector is provided.
            email_sel = plat.get("email_field_selector")
            if email_sel and email:
                auto_fill_email(page, email_sel, email)
            if not wait_for_human(page, slug, display, trig):
                update_platform_status(slug, "needs_human", "timeout waiting for 2FA/captcha")
                return {"slug": slug, "ok": False, "needs_human": True, "message": "human handoff timed out"}

        # Step 2: walk the id_path and extract.
        raw = walk_id_path(page, plat.get("id_path", []), plat.get("human_handoff_triggers", []), slug, display)
        if not raw:
            update_platform_status(slug, "failed", "could not extract ID — log in first or run manually")
            print(f"[{slug}]      ❌ couldn't extract ID — log in to {dashboard_url} first, then re-run")
            return {"slug": slug, "ok": False, "message": "no ID found"}

        # Validate format.
        fmt = plat.get("id_format_regex")
        if fmt and not re.match(fmt, raw):
            print(f"[{slug}]      ⚠ extracted '{raw}' didn't match {fmt}; sending anyway")
        else:
            print(f"[{slug}]      ✓ extracted {raw}")

        # POST to dashboard.
        ok, msg = post_to_dashboard(cfg["dashboard_base_url"], slug, raw)
        if ok:
            update_platform_status(slug, "saved", f"id={raw}")
            print(f"[{slug}]      ✓ saved {raw} → {plat.get('save_to_env', 'env')}")
        else:
            update_platform_status(slug, "save_failed", msg)
            print(f"[{slug}]      ❌ save failed: {msg}")
        return {"slug": slug, "ok": ok, "id": raw, "message": msg}
    finally:
        try:
            page.close()
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description="MentorMe ZeroTouch orchestrator")
    ap.add_argument("--config", default=str(ROOT / "config.json"), help="path to config.json")
    ap.add_argument("--platforms", help="comma-separated subset (default: all from config.platforms_order)")
    args = ap.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        ex = ROOT / "config.example.json"
        sys.stderr.write(f"Config not found: {config_path}. Copy {ex} to {config_path} and edit.\n")
        return 2

    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    cdp = cfg.get("cdp_endpoint", "http://localhost:9222")
    order = cfg.get("platforms_order", [])
    if args.platforms:
        order = [p.strip() for p in args.platforms.split(",") if p.strip()]

    # Load YAMLs.
    plats: list[dict[str, Any]] = []
    for slug in order:
        yml = PLATFORMS_DIR / f"{slug}.yaml"
        if not yml.exists():
            sys.stderr.write(f"⚠ skipping {slug}: no platforms/{slug}.yaml\n")
            continue
        plats.append(load_yaml(yml))

    if not plats:
        sys.stderr.write("No platforms to process.\n")
        return 2

    write_status({"started_at": int(time.time()), "platforms": {}, "running": True})
    print(f"ZeroTouch starting · {len(plats)} platforms · CDP {cdp}")

    try:
        pw, browser, ctx = attach_browser(cdp)
    except RuntimeError as exc:
        print(f"❌ {exc}")
        write_status({"running": False, "error": str(exc)})
        return 1

    saved = needs_human = failed = 0
    results: list[dict[str, Any]] = []
    try:
        for plat in plats:
            res = process_platform(ctx, cfg, plat)
            results.append(res)
            if res.get("ok"):
                saved += 1
            elif res.get("needs_human"):
                needs_human += 1
            else:
                failed += 1
    finally:
        try:
            pw.stop()
        except Exception:
            pass

    summary = (
        f"Summary: {saved}/{len(plats)} saved · "
        f"{needs_human} need human · {failed} failed"
    )
    print(summary)

    final = {"running": False, "finished_at": int(time.time()), "summary": summary, "results": results}
    existing = {}
    if STATUS_FILE.exists():
        try:
            existing = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    existing.update(final)
    write_status(existing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
