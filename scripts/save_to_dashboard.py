#!/usr/bin/env python3
"""
Manually POST a single ID to the Ecolosophy admin /api/integrations/<slug>/save endpoint.

Usage:
    python3 scripts/save_to_dashboard.py --slug ga4 --id G-XXXXXXXXXX
"""

from __future__ import annotations

import argparse
import sys

try:
    import requests  # type: ignore
except ImportError:
    sys.stderr.write("Missing dependency: pip install requests\n")
    sys.exit(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--id", required=True, dest="tracker_id")
    ap.add_argument("--base", default="http://localhost:4321", help="dashboard base URL")
    args = ap.parse_args()

    url = f"{args.base.rstrip('/')}/api/integrations/{args.slug}/save"
    r = requests.post(url, json={"id": args.tracker_id}, timeout=10)
    print(f"HTTP {r.status_code}")
    try:
        print(r.json())
    except Exception:
        print(r.text[:500])
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main())
