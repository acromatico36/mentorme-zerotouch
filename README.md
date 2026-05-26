# MentorMe ZeroTouch

> Built by Italo Campilii · [mentorme.com](https://mentorme.com)
> Auto-fills analytics tracker IDs into the Ecolosophy admin without copy-paste.

## What it does

Drives a CDP-attached Chrome through each analytics platform's signup or login → finds the tracker ID → POSTs it to your dashboard. Built for the `/admin/analytics` page in the Ecolosophy storefront, but works with any endpoint that accepts `POST /api/integrations/<slug>/save { id }`.

## Supported platforms

| Platform | Difficulty | Auto-fill | Human needed for |
|---|---|---|---|
| Plausible | Easy | ✓ Full | none (sometimes email verify) |
| Microsoft Clarity | Easy | ✓ Full | Microsoft account 2FA on first login |
| Klaviyo | Medium | ✓ Email + signup form | Email verification click |
| Pinterest | Medium | ⚠ Login only | Pinterest 2FA, account creation |
| Microsoft UET | Hard | ⚠ Login only | Microsoft 2FA + Ads account setup |
| Google Analytics 4 | Hard | ⚠ Login only | Google 2FA (mandatory) |
| Meta Pixel | Very Hard | ⚠ Login only | Meta Business Manager + bot detection |
| TikTok Events | Very Hard | ⚠ Login only | SMS 2FA + possible ID verification |

"Full" = bot signs up, extracts ID, saves. "Login only" = bot navigates to ID page after the human has logged in; extracts and saves.

## Architecture & prior art

We surveyed the credential-grabbing automation landscape:

- **[browser-use](https://github.com/browser-use/browser-use)** — open-source AI agent loop on Playwright/CDP. 89% on WebVoyager. Best for general agent tasks but heavy for a single ID-grab.
- **[Stagehand](https://stagehand.dev) (Browserbase)** — `page.observe()` / `page.extract()` / `agent.execute()`. Best for cloud runs.
- **[Skyvern](https://github.com/Skyvern-AI/skyvern)** — claims built-in CAPTCHA + 2FA solving. Closest to "zero-touch" but cloud-only for the good parts.
- **Anchor Browser** — managed CDP browsers with anti-bot.

**Gap we fill:** None of these run against the user's *already-logged-in* local Chrome with Apple Keychain. They all spin up a fresh browser, which means re-login + 2FA every single time. ZeroTouch attaches to `chrome --remote-debugging-port=9222`, so existing sessions + Keychain auto-fill *just work*.

## Install (as Claude Code plugin)

```bash
/plugin marketplace add acromatico36/mentorme-zerotouch
/plugin install mentorme@mentorme-zerotouch
```

Or clone manually:

```bash
git clone https://github.com/acromatico36/mentorme-zerotouch.git ~/.claude/skills/mentorme-zerotouch
cd ~/.claude/skills/mentorme-zerotouch
pip install playwright requests pyyaml
playwright install chromium
cp config.example.json config.json   # fill in your emails + dashboard URL
```

## Run

```bash
# One-time per boot: start Chrome with CDP enabled
/Users/italo/chrome-debug.sh         # or: open -a "Google Chrome" --args --remote-debugging-port=9222

# Run the orchestrator
python3 scripts/orchestrate.py --config config.json --platforms ga4,clarity,plausible
```

## Config

`config.json`:

```json
{
  "brand_name": "Ecolosophy",
  "dashboard_base_url": "http://localhost:4321",
  "cdp_endpoint": "http://localhost:9222",
  "emails": {
    "ga4": "italo+ga4@acromatico.com",
    "clarity": "italo+clarity@acromatico.com",
    "plausible": "italo+plausible@acromatico.com",
    "_default": "italo@acromatico.com"
  },
  "platforms_order": ["plausible", "clarity", "klaviyo", "ga4", "meta", "tiktok", "pinterest", "uet"]
}
```

## What the orchestrator emits

```
[plausible]    ✓ saved ecolosophy.com to PUBLIC_PLAUSIBLE_DOMAIN
[clarity]      ⏳ waiting for human (2FA detected) — see Chrome window
[clarity]      ✓ saved abc123xyz to PUBLIC_CLARITY_PROJECT_ID
[ga4]          ⏳ waiting for human (Google sign-in challenge)
[ga4]          ✓ saved G-XXXXXXXXXX to PUBLIC_GA4_MEASUREMENT_ID
[meta]         ❌ Meta Business Manager needed — open events_manager manually then re-run
...
Summary: 6/8 saved · 2 need human action
```

## Limitations (no marketing — straight truth)

- We do not solve CAPTCHAs. We pause and ping you.
- We do not bypass 2FA. We pause and ping you.
- We do not store passwords. We rely on Apple Keychain via your real Chrome.
- We do not scrape Google/Meta dashboards without you being logged in first. If you're not logged in, we open the login page and wait.
- The "Full" platforms (Plausible, Clarity, Klaviyo) only stay "Full" while their signup pages don't add a captcha. If they do, they fall back to "Login only".

## License

MIT. Build whatever you want on top of this.
