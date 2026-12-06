# Product Updates

## Current UI hosting

- The UI is hosted on a Render Static Site, with `/api/*` proxied to the
  backend. GitHub Pages is retired.
- Production API requests use relative `/api` URLs.

## Previous GitHub Pages deployment (retired)

- The GitHub Pages copy and its deployment workflow have been retired. The
  current UI is the Render Static Site described above.

## December 2026

- Moved the requested Angular component templates into sibling
  `.component.html` files; the component TypeScript files now hold only
  component logic and metadata.
- Removed the GitHub Pages workflow and added a weekday 23:30 UTC nightly
  price-fetch workflow with manual dispatch. Provider credentials and the
  database URL are read from GitHub Actions secrets.
- Added the Stock Screener page and `/api/market/screener` endpoint. It filters
  and sorts stored stock profiles and daily bars, reuses the app's indicator
  and rating calculations, and never fetches provider data or fills ticker
  history during a screener request. Numeric market-cap values are stored in
  billions for server-side filters and sorting.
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
