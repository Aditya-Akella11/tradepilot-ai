# Product Updates

## Current UI hosting

- The UI is hosted on a Render Static Site, with `/api/*` proxied to the
  backend. GitHub Pages is retired.
- Production API requests use relative `/api` URLs.

## Previous GitHub Pages deployment (retired)

- Frontend API URLs now use environment files: local development defaults to
  relative `/api` requests, while production uses the Render backend URL.
- Angular's production configuration replaces `environment.ts` with
  `environment.prod.ts`.
- Added a GitHub Pages workflow that builds with the `/tradepilot-ai/` base
  href and copies `index.html` to `404.html` for SPA routes and refreshes.
- Backend deployment remains configuration-only: set Render
  `CORS_ORIGINS=https://aditya-akella11.github.io`, `COOKIE_SECURE=true`, and
  `COOKIE_SAMESITE=none`.

## December 2026

- The seed ticker universe now includes the S&P 500 component symbols alongside
  the Dow 30, Nasdaq-100, and original TradePilot tickers.
- Stock search reuses cached summaries, shows available stock basics while
  details load, and caches recently viewed details to avoid repeat requests.
- Stock Analysis adds a "Your price" card that applies the current 3-6 month
  model rating to an entered bought/considering price using the BUY, bullish
  WATCH, HOLD, bearish WATCH, and SELL matrix across ahead/even/behind bands.
  The price exists only in component memory, is never sent or persisted, and
  cannot change the seven-factor score, rating, or indicators; the card retains
  the model's risk and existing disclaimer.
- The app shows a full-screen spinner while the session is initialized, avoiding
  an empty first screen.
- Stock catalogs and market overviews use stored prices without refreshing
  every ticker during page load.
- Opening an individual ticker retrieves only that ticker's missing market
  data; valid unlisted ticker symbols can be requested directly.
- The app's current date defaults to today's date in America/New_York, with
  an optional fixed-date override for reproducible testing.
- Account data remains isolated by user, and signup and privileged access
  remain controlled by the service operator.
- Stock ratings include clearer risk explanations and safeguards against
  overreacting to a single volatile day.
