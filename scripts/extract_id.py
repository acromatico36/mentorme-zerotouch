#!/usr/bin/env python3
"""
Stand-alone single-platform ID extractor. Useful for debugging one platform without
running the whole orchestration loop.

Usage:
    python3 scripts/extract_id.py --platform ga4 --cdp http://localhost:9222
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Reuse orchestrator helpers.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from orchestrate import attach_browser, load_yaml, process_platform, PLATFORMS_DIR  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True, help="platform slug (matches platforms/<slug>.yaml)")
    ap.add_argument("--cdp", default="http://localhost:9222")
    ap.add_argument("--email", default="italo@acromatico.com")
    ap.add_argument("--dashboard", default="http://localhost:4321")
    args = ap.parse_args()

    yml = PLATFORMS_DIR / f"{args.platform}.yaml"
    if not yml.exists():
        sys.stderr.write(f"No platform spec: {yml}\n")
        return 2
    plat = load_yaml(yml)

    cfg = {
        "dashboard_base_url": args.dashboard,
        "emails": {"_default": args.email},
    }

    pw, _browser, ctx = attach_browser(args.cdp)
    try:
        result = process_platform(ctx, cfg, plat)
    finally:
        pw.stop()
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
