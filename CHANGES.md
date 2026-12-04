# CHANGES - TradePilot AI completion pass

## Signup domains are now env-only - never stored in the database (Dec 4, 2026)

Supersedes the earlier DB-managed design described further below.

- **Allowlist source:** the running API reads the signup allowlist ONLY
  from the `ALLOWED_DOMAINS` variable in `backend/.env` (parsed fresh on
  every request via `app.config.get_allowed_domains()`). Per-domain caps
  are enforced by counting existing accounts in the `users` table.
  Signup concurrency stays safe without a domain row to lock: on
  PostgreSQL the signup transaction takes a per-domain advisory lock
  (`pg_advisory_xact_lock`), and locks the domain's existing user rows;
  SQLite serializes writers within the transaction.
- **Signup closed when unconfigured:** if `ALLOWED_DOMAINS` is empty or
  unset, signup returns 403 "Signup is closed: no signup domains are
  configured on this server...", `GET /api/auth/domains` returns an
  empty list, and the signup page says signup is closed (existing
  accounts can still sign in).
- **Database:** the `AllowedEmailDomain` model is deleted and Alembic
  migration `20261201_0003` DROPS the `allowed_email_domains` table on
  existing deployments (inspector-guarded, reversible; the downgrade
  recreates the empty table, rows are not restored). The app performs
  zero reads/writes of that table at runtime - a test asserts the table
  does not even exist in the test database while signup works from env.
- **Seed:** `scripts/seed.py` no longer seeds domains at all (the
  `seed_domains`/`load_allowed_domains` functions and the
  `allowed_domains.local.json` fallback are removed); it prints that
  domains come from `ALLOWED_DOMAINS` env and seeds market data only.
  `seed_database()` no longer returns a `domains_created` count.
- **Admin:** `GET /api/admin/domains` returns the env list read-only
  (domain, limit, used, remaining). POST/PATCH/DELETE return 400:
  "Domains are configured in the server .env file (ALLOWED_DOMAINS),
  not in the database..." The Angular Admin page is a read-only list
  with that explanation; add/edit/delete controls and the matching
  `MarketService` methods are removed. The signup page's availability
  list works unchanged from the same env data (`DomainAvailabilityOut`
  no longer carries a database `id`/`is_active`).
- **Tests (TDD):** the suite now configures domains via the settings
  object (the same override pattern as `ADMIN_DOMAIN`) instead of
  inserting DB rows. New/rewritten tests:
  `test_domains_are_not_stored_in_the_database`,
  `test_seed_does_not_store_domains`,
  `test_signup_closed_when_allowed_domains_not_configured`,
  `test_domain_cap_of_one_enforced_by_user_count`,
  `test_admin_domains_are_read_only_env_config` (replaces
  `test_admin_domain_management_permissions`). Full suite: 39 passed.
- **Deployer note:** existing deployments must run `alembic upgrade
  head` (drops the table) and MUST have `ALLOWED_DOMAINS` set in
  `backend/.env` - after this change the old database rows no longer
  have any effect, so a deployment that only had domains in the DB will
  have signup closed until the variable is set.

## Final verification round (Dec 4, 2026)

- Verified end-to-end on real data (Tiingo bars 2023-01-03 → 2026-11-30):
  the app's ratings matched an independent pandas implementation exactly
  for INOD (SELL −4), DVLT (SELL −4), BYND (WATCH −2), AAPL (BUY +5),
  GTLB (WATCH −1), including SMA 20/50/200 values.
- Bug found by that verification and fixed test-first: the decline note
  could cite a positive 5-day return as a "fall" when the note was
  triggered by the 20-day-high drawdown alone (the DVLT pattern). The note
  now cites only the metric(s) that actually triggered it
  (`test_decline_note_triggered_by_drawdown_only_does_not_claim_a_5_day_fall`).
- Risk is now demonstrated, not just labeled: every signal breakdown
  carries `risk_level`, `avg_daily_move_percent` (average absolute daily
  move over the last 25 trading days) and `risk_note` explaining the bands
  (Low <0.85%/day, Moderate 0.85–1.20%, Elevated 1.20–1.70%, High ≥1.70%)
  and that risk does not change the score. The breakdown card shows a
  "Risk: High · x.xx%/day" chip in the risk color next to the rating.
  Pinned by `tests/test_risk_display.py`.

## Development approach: TDD

This project follows test-driven development (see the "Development
approach: TDD" section in README.md): failing test first, smallest
implementation that passes, refactor with the suite green. No behavior
change ships without a test that would have failed before it, and the
full backend suite plus the frontend production build must be green
before any delivery.

Everything below was done on top of the Antigravity final version. The app
shell/routing and four missing pages were built, all offline placeholder
market data was removed, and real provider adapters were implemented.

## ⚠️ Before first run - you must do this

1. Create `backend/.env` from `backend/.env.example` and set:
   - `DATABASE_URL` - PostgreSQL. Supabase (TradingApp, us-east-1) format:
     `postgresql+psycopg://postgres:<password>@db.swtzewgwbacvpfunyhda.supabase.co:5432/postgres`
     (replace `<password>`; for the docker-compose database use host `db`).
   - `FINNHUB_API_KEY` and `TIINGO_API_KEY` (required), `MASSIVE_API_KEY`
     (fallback), `ALPHAVANTAGE_API_KEY` (optional). Keys are read only by
     the Python backend from this file - never by Angular, never hardcoded.
     If a required key is missing, the API returns `503` naming the key.
2. Create the tables: `cd backend && alembic upgrade head`
   (the backend Docker image also runs this on start).
3. Seed: `python -m scripts.seed` - fetches REAL Finnhub profiles +
   REAL Tiingo/Massive history (2023-01-01 → 2026-11-30) for the ticker
   universe. It is resumable and rate-limit aware: re-run it until the
   summary shows 0 remaining. (Signup domains are NOT seeded - set
   `ALLOWED_DOMAINS` in `.env`; see the env-only entry at the top.)
4. Sign up with an allowlisted email, then (for admin) promote yourself in
   the database: `UPDATE users SET is_admin = true WHERE email = '...';`
   No accounts are seeded, and no domain grants admin automatically.
   The allowlist itself is not in this file or anywhere in the code -
   see "Privacy: domains out of the code" below.

## Market data: placeholder data removed, live adapters added

- `backend/app/adapters/market_data.py` - REWRITTEN. The previous offline
  adapter, its deterministic price generator, fabricated per-stock prose
  (summaries, bullish points, risk warnings, opportunities), invented
  index/trend/news/economic-event content are all deleted. New:
  `TiingoAdapter` (historical daily bars, primary), `FinnhubAdapter`
  (live quote, company profile + fundamentals, general news, economic
  calendar, 5-min intraday candles), `MassiveAdapter` (daily aggregates
  fallback), `AlphaVantageAdapter` (quote/bars fallback + verification),
  and `LiveMarketDataAdapter` composing them. Missing key →
  `ProviderConfigurationError` (HTTP 503 via `backend/app/main.py`);
  provider failure → HTTP 502. Nothing ever falls back to invented data.
- `backend/app/config.py` - provider-mode setting and the unused
  Twelve Data key removed; added `FINNHUB/TIINGO/MASSIVE/ALPHAVANTAGE`
  keys, `HISTORY_START_DATE`; `REFERENCE_TODAY` kept.
- `backend/app/models.py` + `backend/alembic/versions/20261201_0001_initial_schema.py` -
  `stock_profiles` no longer stores fabricated prose columns; it stores
  real Finnhub profile fields (name, industry, market cap, P/E, dividend
  yield, exchange, currency, web URL).
- `backend/app/services/indicators.py` - assistant answers, one-liners,
  summaries, positive-signal points, risk warnings, and opportunities are
  now GENERATED at request time from the computed RSI/MACD/MA/volume and
  measured volatility (new `derive_*` helpers). No per-stock prose remains.
- `backend/app/services/market_service.py` - REWRITTEN around live data:
  - Indices are SPY/QQQ/DIA **ETF proxies**, labeled as such, computed
    from stored daily bars; daily trends, breadth, and sector moves are
    computed from the tracked stocks actually in the database.
  - News/economic events come from Finnhub; if an endpoint returns
    nothing or is not on the plan, the response carries empty lists plus
    an honest `provider_label`/`status_label`.
  - **Completed-days rule:** fetches stop at the last completed trading
    day (18:00 America/New_York). Intraday quotes are only ever cached
    briefly in Redis, never stored as daily bars.
  - **Dynamic ticker onboarding:** `ensure_stock_profile` validates a new
    symbol against Finnhub (profile, then quote). Unknown symbol → 404
    "Ticker not found", nothing written. Valid symbol → real profile row
    + real history fetched/stored/logged, then normal detail is returned.
    Ticker format validated (1-5 letters, optional `.X` like `BRK.B`).
  - New `get_intraday` for the 1D chart (Finnhub candles; honest
    `available: false` when the plan returns none).
- `backend/app/routers/market.py` - new `GET /stocks/{ticker}/intraday`;
  search (`GET /stocks?q=`) onboards an exact new ticker dynamically;
  404 wording fixed; assistant response no longer carries placeholder flags.
- `backend/app/routers/portfolio.py` - the endpoint that created preset
  starter holdings was DELETED; holdings are valued from stored bars
  (`has_market_quote` replaces the old flag).
- `backend/app/routers/watchlist.py` - adding a ticker validates/onboards
  it via the live providers; unknown symbols get a clear 404.
- `backend/app/schemas.py` - all placeholder-data flags removed from every
  response model; news/economic-event models now match real Finnhub
  fields; intraday models added.
- `backend/app/main.py` - description/health updated; 503/502 handlers
  for provider configuration/request errors; health reports which keys
  are configured (booleans only).
- `backend/.env.example` - rewritten: Supabase connection-string example,
  the four provider keys, completed-day notes.

## Seed + nightly updates

- `backend/scripts/seed.py` - REWRITTEN. Seeds ONLY the allowlisted
  domains, loaded from a private source outside the code (see the
  privacy update below - the list is deliberately not recorded here).
  No users, holdings, or watchlists are seeded. Market seeding fetches
  real data (see above), skips already-seeded tickers, prints progress,
  and stops cleanly on rate limits so it can be resumed.
- `backend/scripts/universe.py` - NEW. Seed universe = Dow 30 +
  Nasdaq-100 + the original 12 (~115 unique tickers, public index
  constituent symbols). Expandable to the full S&P 500 by adding symbols
  to the plain list and re-running the seed.
- `backend/scripts/fetch_daily.py` - NEW. Nightly batch: iterates tickers
  FROM THE DATABASE (profiles + distinct stored bar tickers, so
  user-onboarded tickers and the index proxies stay updated), fetches
  only missing completed days, saves idempotently, logs to
  `api_fetch_log`. Cron example (18:30 America/New_York, Mon-Fri) is in
  the script header, the README, and docker-compose comments. Nightly
  volume grows as more tickers are prepopulated/onboarded.

## Frontend (Angular)

- `frontend/src/app/app.component.*` - REWRITTEN: the default Angular
  starter placeholder is replaced by the TradePilot shell (dark-navy
  sidebar/top navigation: Dashboard, Stock Analysis, AI Assistant,
  My Portfolio, Market News, Admin when admin, logged-in email, Sign out).
- `frontend/src/app/app.routes.ts` - was EMPTY; now routes `/login`
  (guest guard), `/dashboard`, `/analysis`, `/analysis/:ticker`,
  `/assistant`, `/portfolio`, `/news`, `/admin` (auth guard), with
  sensible redirects.
- `frontend/src/app/app.config.ts` - now actually provides HttpClient
  with the credentials interceptor (it was missing, so API calls could
  not have worked at runtime).
- NEW pages (all wired to the existing backend endpoints):
  - `features/assistant/` - AI Assistant: signal/trend/risk verdict,
    indicator-generated summary, positive signals, risk warnings,
    opportunities, key indicator tiles, preset + custom questions via
    `assistant-ask`.
  - `features/portfolio/` - My Portfolio: totals, profit/loss, full
    add/edit/delete CRUD.
  - `features/news/` - Market News: Finnhub news + economic events with
    provider/status line and honest empty states.
  - `features/admin/` - Admin/Settings: domain list/add/edit/delete and
    provider fetch logs; non-admins see how admin promotion works.
- `features/auth/` - seeded-account credential cards DELETED; replaced
  with a note to sign up using an allowlisted domain. All placeholder
  wording removed; the domain list (with real limits) comes from the API.
- `features/dashboard/` - placeholder wording removed ("Portfolio
  Value", "Latest Session Move", index cards labeled "ETF proxy",
  breadth labeled "tracked stocks", provider label shown).
- `features/analysis/` + `shared/components/lightweight-charts.component.ts` -
  timeframe selector is now **1D | 5D | 1M | 3M | 6M | YTD | 1Y | 5Y | All**
  (default 6M). Ranges filter stored daily bars; the displayed range
  change % is recomputed (first vs last close); indicator panels always
  use the full history. 1D loads Finnhub intraday candles and falls back
  with the honest label "Intraday not available on current API plan -
  showing last trading day" when none are returned. Search shows
  "We couldn't find that ticker - check the symbol and try again" on 404
  and a first-time loading note while a new ticker's history is fetched
  and stored. Also fixed: the page used `@else if (...; as x)`, which
  Angular only allows on the primary `@if` - the original page could not
  compile (same fix applied in the new pages).
- `core/models/api.models.ts` / `core/services/market.service.ts` -
  models updated to the real API shapes; intraday + assistant response
  types added; the starter-portfolio client method was removed with its
  backend endpoint.
- `shared/components/signal-badge.component.ts` - source-badge tooltip
  now describes the live fetch-and-save flow.

## Deployment

- `frontend/Dockerfile` + `frontend/nginx.conf` - NEW: multi-stage build,
  nginx serves the Angular app with SPA fallback and proxies `/api` to
  the backend.
- `docker-compose.yml` (repo root) - NEW: one small VPS - `frontend`,
  `backend`, `db` (PostgreSQL 16, internal only), `redis` (optional);
  nightly-cron documentation and an optional commented-out `fetcher`
  profile (off by default; use one scheduler, not both).
- `backend/Dockerfile` - no longer runs the seed on every container start
  (migrations still run); seeding is an explicit one-time/resumable step.
- `backend/requirements.txt` - added `tzdata` (timezone data for the
  completed-trading-day calculation in slim images).
- `README.md` (repo root) - NEW: architecture, data rules, accounts and
  admin promotion, .env table, local dev, resumable seeding, nightly
  updates, one-VPS deployment, chart timeframes, tests.

## Tests

- `backend/tests/conftest.py` - fixtures no longer rely on seeded users or
  seeded market data: tests insert their own reserved `.example` domains;
  an AAPL profile +
  stored bars are inserted as fixtures; the live adapter is replaced by a
  deterministic fake adapter (test infrastructure only).
- `backend/tests/test_auth_domains.py` - cap test uses a reserved test
  domain with limit 2 inserted by the fixtures; the admin user is created directly
  in the test database (the documented production promotion path), not
  seeded by the app.
- `backend/tests/test_market_db_first.py` - DB-first fetch-once flow
  verified against the fake adapter; NEW tests: unknown ticker → 404 with
  zero rows written; valid unseeded ticker (SHOP) → profile + history
  onboarded, second request served from the database with no extra
  adapter call.
- `backend/tests/test_portfolio_isolation.py` - uses reserved test-domain
  accounts; asserts real quote flag on holdings.
- Result at that round: `python -m pytest` → 8 passed. `npm run build` → success.

## Update — Home screen ticker limit
- Dashboard (home) stock list is capped at 6 tickers in every view, including when a Buy/Sell/Hold/Watch signal filter is selected (previously a filter could list every matching ticker). The full tracked universe remains available in Stock Analysis, and signal tile counts still reflect all tracked stocks.


## Update - Ratings you can audit (Items 1, 6, 7)

- **Transparent signal scoring** (`backend/app/services/indicators.py`):
  the Buy/Sell/Hold/Watch rating is now a documented score from seven
  named checks (-1/0/+1 each): price vs 20/50/200-day averages, 20-day vs
  50-day alignment, MACD vs signal, RSI zone, volume confirmation.
  Mapping: +3 or more BUY, +1/+2 WATCH (bullish), 0 HOLD, -1/-2 WATCH
  (bearish), -3 or less SELL. Confidence = 55 + 6 x |score| (cap 95).
  `TechnicalIndicatorsOut` gained `latest_sma200`; `StockDetailOut`
  gained `signal_breakdown` (factors with readings/verdicts/points, the
  method text, horizon, disclaimer, and the day-over-day change fields).
  A shared "Why this rating?" card renders the breakdown on Stock
  Analysis and on the AI Assistant page.
- **Timeframe-gated indicator panels** (Stock Analysis): RSI needs 30+
  trading days in the selected range, MACD 60+, moving averages 20+
  (50-day tile 50+, 200-day tile needs 200 days of full stored history),
  volume 20+. Below that, the panel is greyed out with the reason and a
  button to jump to the shortest enabling range - no misleading numbers.
  Indicator charts now follow the selected timeframe (previously fixed).
- **Horizon + disclaimer**: every breakdown carries
  `horizon_label` "Medium-term view (1-3 months)", a `horizon_detail`
  naming the basis and the latest bar date (plus a weekly re-check note
  for WATCH/HOLD), and the full `disclaimer` text from the single backend
  constant `SIGNAL_DISCLAIMER`. The app shell shows the short disclaimer
  in a persistent footer; Dashboard carries the horizon note and a
  one-line disclaimer under its signals section.
- **Flip safeguards**: the four average comparisons use a 0.5% buffer
  zone (within 0.5% scores 0, "too close to call"). New table
  `signal_snapshots` (Alembic `20261201_0002`, unique ticker+bar_date):
  `get_stock_detail` upserts the latest day's rating and enriches the
  breakdown with previous date/score/signal, score change, the list of
  flipped factors, a stability label (First rating / Confirmed /
  Changed today - unconfirmed / Large one-day change - unconfirmed, use
  caution) and a warning box for changes. The breakdown card renders all
  of it. New tests: `test_signal_breakdown.py`, `test_signal_stability.py`.

## Update - Watchlist cap + Portfolio clarity (Items 2, 4)

- **Watchlist maximum 10 per user** (`backend/app/routers/watchlist.py`,
  `MAX_WATCHLIST_PER_USER = 10`): adding an 11th distinct ticker returns
  HTTP 400 "Watchlist is full - you can watch at most 10 stocks. Remove
  one to add another." Re-adding an existing ticker stays idempotent.
  Dashboard shows the "x / 10" count, disables the add control at the
  cap, and shows the full message; `MarketService` surfaces API errors
  via `watchlistError` (also shown on Stock Analysis). Test:
  `test_watchlist_cap.py` (also asserts watchlist items carry only
  id/ticker/created_at - no money fields).
- **Watchlist vs Portfolio separation**: the watchlist shows only price,
  change % and signal (watching, no money in). My Portfolio shows, per
  holding, shares, purchase price, current price, cost basis, market
  value, Gain/Loss $ and %, and day change; totals show total value,
  total cost, total Gain/Loss $ and % (cost-weighted) and day change $.
  Table headers were renamed to say exactly that ("Purchase Price",
  "Current Price", "Cost Basis", "Market Value", "Gain / Loss",
  "Day Change"). Gains are calculated in the backend per request, never
  stored. Test: `test_portfolio_math.py` hand-checks a gaining and a
  losing holding and all totals exactly.

## Update - Privacy: domains out of the code, passwords (Item 3)

- **No real domain is hardcoded anywhere in this repo.** The seed script
  loads the allowlist from `ALLOWED_DOMAINS` in `backend/.env`
  (`"example.com:2,example.org:1"`) or from the gitignored
  `backend/allowed_domains.local.json`; with neither configured it warns
  and seeds zero domains. `backend/app/config.py` gained the
  `allowed_domains` setting + `parse_allowed_domains` helper. Tests use
  reserved `.example` domains inserted by the fixtures (the `.test` TLD
  is rejected by the app's own email validation, so `.example` is used).
  `.gitignore` (root + backend) covers `.env`, `*.local.json` and
  `allowed_domains.local.json`. The auth page placeholder is now
  `you@example.com`. After seeding, domains live only in the server's
  `.env` and in the database (managed via the Admin page).
- **Passwords**: Argon2 (`$argon2id$`) one-way hashing was already in
  place and is now covered by an explicit test: the stored value is not
  the plaintext, starts with `$argon2id$`, login verifies against it, a
  wrong password fails, and no response contains the password or hash.
  `UserOut` has no password/hash fields.

## Update - UI color language (Item 5)

- Consistent semantic colors across Dashboard, Portfolio, Analysis,
  Assistant, Watchlist and News: emerald = gain/BUY/bullish/low risk
  (always with `+` and an up arrow), rose = loss/SELL/bearish/high risk
  and hard errors (always with `-` and a down arrow), blue = HOLD/
  neutral/medium, amber = WATCH/caution/warnings, slate = quiet
  secondary text. Signal and risk badges already followed this system;
  change values on Dashboard/Analysis/Assistant/Portfolio now pair every
  color with a sign and an arrow, the Portfolio total Gain/Loss card and
  the Analysis/Assistant verdict sections carry a subtle tint/glow in
  the matching color, and economic-event importance chips are colored by
  level (High rose, Medium blue, Low slate). See "UI color language" in
  README.md.

## Update - Shock protection, corrected horizon, backtesting, no-single-factor note (Items 8, 9, 10)

**Item 8 - one-day shock protection.** A single extreme day (e.g. NVDA
+30%, or Nasdaq +6-7% / S&P +4%) can no longer rewrite a rating:
- Two-close confirmation: the price-vs-20/50/200-day-average checks (and
  the 20-vs-50 alignment) score only when the latest AND previous closes
  are on the same side of the average; a today-only cross scores 0.
- Dampening: the volume check scores 0 on any day that moved >= 5%
  ("shock volume is not treated as confirmation"); the RSI check scores
  0 when RSI jumped >= 15 points in one day.
- Shock-day rating hold: a day is a shock day when the stock moved
  >= 7%, or SPY/QQQ moved >= 3% (checked from stored bars). The detailed
  breakdown then keeps displaying the previous day's rating (WATCH if
  none) and shows the new score as **Provisional** in an amber banner.
  New API fields: `raw_signal`, `is_shock_day`, `shock_note`. The
  dashboard summary uses the same dampened factors.

**Item 9 - corrected horizon + backtesting.** The "1-3 months" label
was wrong: the factors look back ~1 to ~10 months. `horizon_label` is
now "Medium-to-long-term view (3-6 months, up to 12 months)" and
`horizon_detail` states the ~3-month MINIMUM explicitly. New
`short_term_note` field states there are NO short-term recommendations
(no day-trading / 1-day / 1-4 week calls; 1D/5D views are price
information only) - shown as a banner on the analysis page's 1D/5D
views and in small print on the Assistant page. New
`backend/scripts/backtest.py`: walk-forward, no-lookahead backtest over
stored DB bars only (zero API calls), forward returns at +21/+63/+126/
+252 trading days vs SPY, primary horizons +63/+126, plus a rating
stability / flip-flop report; `--csv` writes `backtest_report.csv`.

**Item 10 - not a reaction to today.** New `single_factor_note` field
in every breakdown: the rating is a 7-factor composite over 20-200
days, no single factor can decide it, and a Buy/Sell needs at least 3
factors aligned (+3/-3). Shown as a calm info note in the breakdown
card and in short form in the Dashboard signals note.

Tests: backend suite is 19 passing (added: two-close confirmation,
shock volume dampening, shock-day hold, backtest no-lookahead +
forward-return math; horizon assertions updated to the corrected
model). Frontend production build passes.

## Update - Admin simulator + sudden-fall path (Items 11, 12)

**Item 11 - Historical Signal Simulator (admin domain only).**
Manual point-in-time backtest: "what would the app have said about
ticker X on date D - and what happened after?"
- Access: new backend setting `admin_domain`, read ONLY from the
  `ADMIN_DOMAIN` variable in `backend/.env` (no domain is hardcoded
  anywhere; `.env.example` shows `admin.example.com` as a placeholder).
  Empty = simulator disabled for everyone. A logged-in user whose
  email domain matches gets access; everyone else gets a 403 with a
  clear message. `GET /api/auth/me` now returns `can_use_simulator`
  (boolean only - the configured domain is never exposed).
- New endpoint `GET /api/simulator/stock?ticker=&date=`
  (`backend/app/routers/simulator.py`, logic in
  `backend/app/services/simulator_service.py`). The date resolves to
  the latest stored trading day on or before it (`requested_date` +
  `as_of_date` in the response). Fewer than 200 stored bars before the
  date is a friendly 400 naming the bar count and the 200-day rule;
  unknown tickers and pre-history dates are friendly 404s.
- Point-in-time purity: indicators/score/rating are computed from bars
  sliced at `as_of_date` with the same live scoring functions
  (`compute_indicators_from_bars`, `derive_signal_breakdown`) -
  including buffers, two-close confirmation and the shock-day hold
  (the previous day's rating for the hold/comparison is recomputed
  from slices). Simulations NEVER write to or read `signal_snapshots`;
  the stability label reads "Simulated point-in-time rating - not
  recorded". A test proves the simulated result is byte-identical
  after all later bars are replaced with a crash.
- Response (`SimulatorOut`): close + day change on the date, full
  indicators, full signal breakdown, and `forward_outcomes` /
  `spy_forward` at +21/+63/+126/+252 trading days (horizons past the
  stored data are omitted, never estimated).
- Frontend: new `/simulator` page (nav link + route guard keyed on
  `can_use_simulator`; the backend 403 is the real enforcement) with a
  ticker + date form, the shared breakdown component, and a "What
  happened after this rating" table with the SPY benchmark column.

**Item 12 - sudden-fall handling / deterioration path.** A BUY that
starts falling deteriorates gradually and visibly - BUY -> WATCH ->
HOLD -> WATCH -> SELL over confirmed daily closes, never BUY -> SELL
in one day:
- Every breakdown now carries `five_day_return_percent`,
  `drawdown_from_20d_high_percent` and `decline_note`. The note is set
  when the 5-day return is <= -8% or the drawdown from the 20-day
  high is <= -10%: it states both numbers, explains the step-down,
  the shock-hold for a single extreme day, and that the app is
  end-of-day only - no intraday monitoring, no stop-loss/order
  placement. The breakdown card renders it in a red warning box above
  the factor list.
- `score_trend`: the last up to 10 daily ratings from
  `signal_snapshots`, rendered in the breakdown card as a "Rating
  path" line (e.g. "Dec 1: BUY +4 -> Dec 2: BUY +3 -> Dec 3: WATCH
  +2") with signal colors.
- `five_day_change_percent` added to stock summaries and portfolio
  holdings; My Portfolio shows a small red "▼ Falling: -x% in 5 days"
  tag on holdings down 8%+ in 5 days.

Tests: backend suite is 32 passing (added: simulator access
200/403/disabled, weekend resolution, forward-outcome math incl. SPY,
no-lookahead + not-recorded, insufficient-history and unknown-ticker
errors; decline first-day-not-a-SELL + decline note, calm-fixture no
note, score_trend ordering, portfolio 5-day field). Frontend
production build passes.
