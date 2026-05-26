---
name: mentorme-zerotouch
description: Auto-grab tracker IDs and API keys from analytics platforms (GA4, Clarity, Meta Pixel, TikTok, Klaviyo, Pinterest, Microsoft UET, Plausible) by driving a CDP-attached Chrome session, then POST them into the Ecolosophy admin's /api/integrations/<slug>/save endpoint. Triggers on: "auto-fill analytics", "ZeroTouch", "grab tracker IDs", "set up GA4 / Clarity / Meta / TikTok automatically", "fill the analytics page", or any request to populate /admin/analytics without manual copy-paste.
---

# MentorMe ZeroTouch

Drives an already-running Chrome (debug port 9222, so Apple Keychain + existing sessions work) through each analytics platform's signup → ID-extraction → POST-to-dashboard flow.

## When to use
- User asks to "set up analytics automatically", "auto-fill the IDs", "ZeroTouch", "fill /admin/analytics", or similar
- Migrating between brands and need to repopulate all tracker IDs
- A new platform was added and needs an ID grabbed

## How it works
1. Reads `config.json` (email per platform, brand name, dashboard URL)
2. Connects to Chrome via CDP on port 9222 — uses the user's existing logged-in sessions and Apple Keychain (no headless, no separate browser)
3. For each platform YAML in `platforms/`:
   - Navigates to `signup_url` or `dashboard_url`
   - Auto-fills the email field if a signup is needed
   - If a `human_handoff_trigger` selector appears (captcha, 2FA, "verify it's you"), fires a macOS notification and waits for the human to clear it
   - Walks the `id_path` steps to navigate to where the ID lives
   - Extracts and validates against `id_format_regex`
   - POSTs to `http://localhost:4321/api/integrations/<slug>/save`
4. Prints a summary: ✓ saved / ⏳ needs human / ❌ failed

## Honest limitations
- Google, Meta, TikTok force 2FA. We CAN'T bypass it. We pause and ping the human.
- Apple Keychain only works because we attach to the running Chrome (CDP) instead of spawning headless.
- Passwords are NEVER stored or read by this skill. Only the email is auto-filled. Passwords come from Keychain.
- CAPTCHA on first signup is a hard stop — human clicks it, we resume.

## Run
```bash
# 1. Start Chrome in debug mode (one time per boot)
/Users/italo/chrome-debug.sh

# 2. Run the orchestrator
cd ~/.claude/skills/mentorme-zerotouch
python3 scripts/orchestrate.py --config config.json
```

Or trigger from the admin: click "🤖 Auto-fill all (ZeroTouch)" at the top of /admin/analytics.
