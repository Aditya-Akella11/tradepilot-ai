# TradePilot AI - Personal Trading Assistant

A beginner-friendly stock-market learning app: live-provider market data,
plain-English indicator explanations, a per-user watchlist and portfolio,
and an AI assistant whose answers are generated from actually-computed
indicators. It never places trades and has no brokerage connection.

**Stack:** Angular 19 frontend · Python FastAPI backend · PostgreSQL ·
Redis (optional, live-quote cache only)

**Data honesty:** every price, profile, and news item comes from a real
provider (Finnhub, Tiingo, Massive/Polygon, Alpha Vantage) or from
PostgreSQL rows previously fetched from one of them. There is no offline
fallback data anywhere in the application. If a required API key is
missing, the backend returns a clear `503` configuration error naming the
missing key.

## How the data works (database-first)

- **Historical bars (up to 2026-11-30)** are fetched once (Tiingo primary,
  Massive fallback) and stored in `price_bars_daily`. Stored history is
  never re-fetched.
- **The database updates two ways:**
  1. **Nightly batch (primary):** `backend/scripts/fetch_daily.py` brings
     every known ticker up to date after the U.S. market close - see
     "Nightly updates" below.
  2. **On-search gap-fill (safety net):** when a user views a ticker and a
     completed day is missing, the backend fetches just that missing piece
     once, saves it, and logs it in `api_fetch_log`. Later views make zero
     API calls. The unique `(ticker, date)` constraint prevents duplicates.
- **Stock lists and the market overview use stored bars only:** they do not
  fetch updates for every ticker during page load. Opening a stock's detail
  fetches and stores missing history for that ticker only.
- **Incomplete days are never stored:** fetching stops at the last
  *completed* trading day (after 18:00 America/New_York). Live intraday
  quotes (Finnhub `/quote`) are served through the short Redis cache
  (1-5 min) and are never written as daily bars.
- **Searching a brand-new ticker works dynamically:** a symbol with no
  database row is validated against Finnhub (profile, then quote). Unknown
  symbols get a 404 and nothing is written. Valid symbols get a profile
  row from the real Finnhub profile, their real history is fetched and
  stored, and from then on they are part of the universe - including in
  the nightly job, which iterates tickers **from the database**, not a
  hardcoded list.

## Accounts

- Signup is by email + password, restricted to allowlisted domains, each
  with a maximum number of accounts. **The domain list lives only in the
  `ALLOWED_DOMAINS` variable in `backend/.env` on the server** (format
  `"example.com:2,example.org:1"`) - never in this code (this repo may be
  pushed to Git) and **never in the database**. The running API reads the
  variable at runtime and enforces each domain's cap by counting the
  existing user accounts with that domain in the `users` table. No user
  accounts are seeded - people sign up themselves. No domain grants
  admin by itself.
- **To change the domains:** edit `ALLOWED_DOMAINS` in `backend/.env`
  and restart the backend - that is the whole procedure, at first run and
  forever after. There is no database step and nothing to re-seed. If
  `ALLOWED_DOMAINS` is empty or unset, **signup is closed** (the API says
  so explicitly, and the signup page shows it) while existing accounts
  can still sign in.
- **The Admin page shows the domains read-only** - domain, limit, used
  and remaining spots, read live from the env configuration and the
  `users` table. It cannot add, edit, or delete domains, because there
  is nothing in the database to edit.
- **To make an admin:** after that person signs up, promote their account
  directly in the database:
  `UPDATE users SET is_admin = true WHERE email = 'person@example.com';`
- Each user's watchlist and portfolio are saved to their account only.
- **Passwords** are hashed one-way with Argon2 (`$argon2id$`) before
  storage - the `users` table stores only the hash, never the plaintext.
  Passwords are never logged, never returned by the API, and **cannot be
  recovered** - a forgotten password can only be reset, never read back.

## Before first run: backend/.env

Copy `backend/.env.example` to `backend/.env` and fill in:

| Variable | Notes |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string. Supabase example is in `.env.example` (TradingApp project, host `db.swtzewgwbacvpfunyhda.supabase.co`). For the compose database use host `db` instead of `localhost`. |
| `FINNHUB_API_KEY` | Required: live quotes, company profiles, news, economic calendar, intraday. |
| `TIINGO_API_KEY` | Required: historical daily bars (primary). |
| `MASSIVE_API_KEY` | Daily-bar fallback (formerly Polygon.io). |
| `ALPHAVANTAGE_API_KEY` | Optional verification/fallback for quotes and indicators. |
| `JWT_SECRET_KEY` | Change to a long random value in production. |
| `ALLOWED_DOMAINS` | Private signup allowlist, e.g. `"example.com:2,example.org:1"`. Read by the running API at runtime - this .env variable is the ONLY place the list exists: never in code, never in the database. Empty/unset closes signup. Changing it = edit + restart the backend. |
| `ADMIN_DOMAIN` | Optional. The one email domain whose users may open the admin Historical Signal Simulator, e.g. `admin.example.com`. Read only from this `.env` - never in code. Empty/unset disables the simulator entirely. Grants no accounts and no admin rights by itself. |
| `REDIS_URL` | Optional; empty disables the quote cache. |

Keys live only in the backend `.env`. They are never sent to Angular.

## Local development

```bash
# 1) Database: a local PostgreSQL, the compose db service, or Supabase.
# 2) Backend
cd backend
cp .env.example .env        # fill in the keys (see table above)
pip install -r requirements.txt
alembic upgrade head        # creates all tables
python -m scripts.seed      # real profiles/history only (needs API keys, see below)
uvicorn app.main:app --reload --port 8000

# 3) Frontend (separate terminal)
cd frontend
npm install
npm start                   # http://localhost:4200 (proxy.conf.json -> :8000)
```

### Seeding history (resumable)

`python -m scripts.seed` seeds market data only (signup domains are env
configuration, never seeded), walking the
ticker universe in `backend/scripts/universe.py` (Dow 30 + Nasdaq-100 +
the original 12, ~115 tickers) fetching real Finnhub profiles and real
Tiingo/Massive history (2023-01-01 to 2026-11-30) plus SPY/QQQ/DIA proxy
bars. It **skips tickers already fully seeded**, prints progress
(`n/total seeded, f failed, r remaining`), and on a provider rate limit
(429) it stops cleanly - just re-run it later and it picks up where it
left off. Free provider tiers cannot seed the whole universe in one run;
that is expected. To expand toward the full S&P 500, add the constituent
symbols to `scripts/universe.py` (a plain list) and re-run the seed.
As more tickers are prepopulated, the nightly job's volume grows with
them, because it iterates whatever is in the database.

## Nightly updates

Run after the U.S. market close (18:30 America/New_York, Mon-Fri):

```bash
cd backend && python -m scripts.fetch_daily
```

Cron example for the VPS:

```cron
CRON_TZ=America/New_York
30 18 * * 1-5  cd /opt/tradepilot && docker compose exec -T backend python -m scripts.fetch_daily >> /var/log/tradepilot-fetch.log 2>&1
```

`docker-compose.yml` also contains an optional, commented-out `fetcher`
profile that runs the same script on a daily loop - use one scheduler,
not both.

## Deploy on one small VPS

A 2 vCPU / 4 GB server is plenty. Everything runs in one place:

```bash
git clone <your repo> tradepilot && cd tradepilot
cp backend/.env.example backend/.env   # fill in keys; DATABASE_URL host = db for the compose database
docker compose up -d --build
docker compose exec backend python -m scripts.seed
# add the nightly cron line above
```

Services: `frontend` (nginx serving Angular, proxying `/api`), `backend`
(FastAPI, runs migrations on start), `db` (PostgreSQL 16, internal only),
`redis` (optional cache). Put HTTPS in front (Caddy, or nginx + certbot)
and set `COOKIE_SECURE=true` once it is live. To use Supabase instead of
the compose database, set `DATABASE_URL` in `backend/.env` to the Supabase
string and remove the `db` service dependency.

## Charts

Stock Analysis has a timeframe selector: **1D | 5D | 1M | 3M | 6M | YTD |
1Y | 5Y | All**. Ranges filter the stored daily bars (5D = last 5 trading
days, 1M ~22, 3M ~66, 6M ~126, YTD = Jan 1 of the latest year, 1Y ~252,
5Y ~1260, All = everything) and the displayed range change % is recomputed
from the first vs last close in the range. Indicator calculations always
use the full stored history. **1D** uses Finnhub 5-minute intraday candles
for the latest trading day when the plan returns them; otherwise the page
says so honestly and shows the last trading day (previous close vs last
close) instead.

## Development approach: TDD (test-driven development)

This project is developed test-first. Every feature and every rule change
follows the same cycle:

1. **Red** - write a failing test that states the expected behavior first
   (e.g. "a one-day cross scores 0", "the 11th watchlist item is rejected",
   "a simulation at date T does not change when later bars are added").
2. **Green** - implement the smallest change that makes the test pass.
3. **Refactor** - clean up with the full suite green as the safety net.

Rules that follow from this:

- No behavior change ships without a test that would have failed before it.
  The signal-scoring rules (buffers, two-close confirmation, shock hold),
  the domain caps, the watchlist cap, the simulator's no-lookahead
  guarantee, and the password-hashing guarantee are all pinned by tests,
  not by documentation alone.
- Bug fixes start with a test that reproduces the bug.
- The suite must be fully green, and the frontend production build must
  pass, before any delivery. Current state: `backend` pytest suite plus
  `cd frontend && npm run build`.

## Tests

```bash
cd backend && python -m pytest     # auth/domain caps, DB-first fetch-once,
                                   # dynamic ticker onboarding, per-user isolation
cd frontend && npm run build       # production build must pass
```


## What is stored in the database

- **Watchlist** (`watchlist_items`) = stocks you are only *watching* - no
  money in, no profit/loss. Per user it stores just the ticker and the
  date it was added. **Maximum 10 stocks per user**, enforced in the API
  (adding an 11th distinct ticker returns HTTP 400: "Watchlist is full -
  you can watch at most 10 stocks. Remove one to add another."). The
  watchlist UI shows only current price, change % and signal.
- **My Portfolio** (`portfolio_holdings`) = stocks you actually *bought*.
  Per user it stores the complete position you entered: ticker, company
  name, shares, purchase price, notes, and created/updated timestamps.
  Portfolio value and profit/loss are **NOT stored** - they are
  recalculated on every request in the backend from the stored purchase
  data + the latest stored price bar, and shown as Gain/Loss **$ and %**
  per holding and in total (total % is weighted by cost).
- Prices (`price_bars_daily`), user accounts (`users`, Argon2 hashes
  only), provider fetch audit (`api_fetch_log`), company profiles
  (`stock_profiles`) and daily rating snapshots (`signal_snapshots`) are
  stored as described in the data section above. The signup domain
  allowlist is **not** stored - it is read from `ALLOWED_DOMAINS` in
  `backend/.env` at runtime (see Accounts above).

## When indicators are displayed (timeframe rules)

Indicator values are always *calculated* from the full stored history,
but a panel is only *displayed* when the selected chart range contains
enough trading days for it to mean something. Otherwise the panel is
greyed out with the reason and a button to jump to a range that works:

| Panel | Shown when the selected range has |
|---|---|
| RSI (14) | at least 30 trading days (so: 3M and longer) |
| MACD | at least 60 trading days (so: 3M and longer) |
| Moving Averages (20-day) | at least 20 trading days (so: 1M and longer) |
| 50-day average tile | at least 50 trading days in view |
| 200-day average tile | at least 200 days of **full stored history** (not range) |
| Volume (vs 20-day average) | at least 20 trading days (so: 1M and longer) |

On 1D and 5D views all of these panels are hidden - a 14-day momentum
reading on 5 days of data would be misleading, not informative.

## How the Buy / Sell / Hold / Watch rating is calculated

The rating is a transparent score. Seven checks are scored -1, 0 or +1:

1. Price vs 20-day average
2. Price vs 50-day average
3. Price vs 200-day average (long-term trend; only scored when at least
   200 days of history are stored, otherwise it scores 0 unscored)
4. 20-day vs 50-day average (trend alignment)
5. MACD vs its signal line
6. RSI (14) zone: healthy 55-70 = +1; 45-55 = 0; weak 30-45 = -1;
   overbought 70+ = -1; oversold below 30 = +1 (possible bounce, risky)
7. Volume confirmation: volume at least 20% above its 20-day average
   confirms the latest move (+1 on an up day, -1 on a down day)

The four average comparisons (checks 1-4) use a **0.5% buffer zone**:
values within 0.5% of each other score 0 - "too close to call" - instead
of flipping on a tiny cross.

Two of the checks are additionally dampened on extreme days (see
"One-day shock protection" below): the price-vs-average checks need
**two closes** on the same side of the average before they score, the
volume check scores 0 on a day that moved 5% or more, and the RSI check
scores 0 when RSI itself jumped 15+ points in one day.

Mapping: **+3 or more = BUY**, **+1 to +2 = WATCH** (bullish-leaning),
**0 = HOLD**, **-1 to -2 = WATCH** (bearish-leaning), **-3 or less =
SELL**. Maximum score is +7 (+6 when the 200-day check is unscored).
Confidence = 55 + 6 x |score|, capped at 95 (55 when the score is 0).
Every stock's analysis page shows this breakdown factor by factor -
"Why this rating?" - with each check's reading, verdict and points.

## Signal horizon & disclaimer

Every rating is a **medium-to-long-term view (3-6 months, up to 12
months)**. The checks behind it look back from about 1 month (the
20-day average) to about 10 months (the 200-day average). The rating is
meant to be judged over a **minimum of about 3 months**, and it
typically plays out over 3-6 months - up to 12 months when the
long-term (200-day) trend is the dominant factor. Day-to-day and
week-to-week moves are intentionally ignored by this system. The
horizon label and detail are returned by the API with every rating
(`signal_breakdown.horizon_label` / `horizon_detail`) and shown next to
the signal.

**No short-term recommendation:** TradePilot does not give
day-trading, 1-day, or 1-4 week calls. The 1D and 5D chart views are
for price information only - no rating is issued for short durations
(the API returns this as `signal_breakdown.short_term_note`, and the
analysis page shows it as a banner on the 1D/5D views).

**Not a reaction to today, and no single factor decides:** the rating
is not a reaction to today's price movement - a single volatile day,
up or down, does not by itself make a stock a Buy or a Sell here, and
TradePilot does not issue "strong buy / strong sell" calls from one
day's move. The rating is a composite of 7 factors measured over 20 to
200 days; no single factor - not price, not RSI, not volume, not any
one indicator - can determine it alone. Each factor contributes at
most 1 point of the 7, and a Buy or Sell needs at least 3 factors
pointing the same way (+3 / -3). This text is also served by the API
as `signal_breakdown.single_factor_note` and shown in the breakdown
card.

The full disclaimer text also lives in **one place in the backend**
(`SIGNAL_DISCLAIMER` in `backend/app/services/indicators.py`) and is
served via the API (`signal_breakdown.disclaimer`) - the frontend never
hardcodes it. In short: the app is for education only, not financial
advice and not a personal recommendation; a label shows what the
indicator model (the admin's rules) would do with the numbers, and any
decision and any gains or losses are solely the account holder's own
responsibility. A short form of the disclaimer is in the footer of
every logged-in page. Whether the model itself is any good is a
separate question - see "How the ratings are backtested" below.

## One-day shock protection

A single extreme day must not rewrite a rating. Example: NVDA jumps
+30% in one day, or the whole market leaps (Nasdaq +6-7%, S&P +4%) -
on its own, that day changes nothing displayed. Four mechanisms:

1. **Two-close confirmation** - the price-vs-average checks (20/50/200
   day) score only when the latest close AND the previous close are
   both on the same side of the average. A cross that happened today
   only scores 0: "a second close on the same side is needed". (The
   current average value is used for both closes - a documented
   simplification.) The 20-vs-50 alignment check works the same way.
2. **Shock dampening of volume and RSI** - on a day that moved 5% or
   more, the volume check scores 0 (shock volume is not confirmation);
   if RSI jumped 15+ points in one day, the RSI check scores 0 until
   it settles.
3. **Market-wide shock detection** - if SPY or QQQ (from stored daily
   bars) moved 3% or more on their latest trading day, the day counts
   as a shock day for every stock.
4. **Rating hold with a provisional score** - on a shock day the
   detailed breakdown keeps displaying the previous trading day's
   rating (or WATCH if there is none). The new score is still computed
   and shown, clearly labeled **Provisional**, with an amber banner
   explaining the hold; it takes effect only if it holds through the
   next trading day. The dashboard summary uses the same dampened
   factor scoring (mechanisms 1-2), so it cannot flip from those
   factors on one day either; the snapshot-based hold (mechanism 4)
   applies to the detailed breakdown.

| Threshold | Value |
|---|---|
| Single-stock shock day | daily move >= 7% |
| Market shock (SPY or QQQ) | daily move >= 3% |
| Volume dampening | daily move >= 5% |
| RSI one-day jump dampening | >= 15 RSI points |
| Buffer zone on average comparisons | 0.5% |

## How the ratings are backtested

`backend/scripts/backtest.py` evaluates the model on the bars already
stored in the database - it makes **zero API calls**:

```
python -m scripts.backtest [--tickers AAPL,MSFT] [--step-days 5] [--csv backtest_report.csv]
```

Method: **walk-forward with no lookahead**. For each ticker, at each
sampled date T (starting only once at least 200 bars exist before T),
indicators and the factor score are computed from bars up to and
including T only, using the exact scoring function the live app uses
(buffers and dampening included). The rating at T is then compared
with the ticker's **actual** forward return at four horizons:

| Horizon | Trading days | Meaning |
|---|---|---|
| +21 | ~1 month | shown for information only |
| +63 | ~3 months | **primary** - matches the stated verdict horizon |
| +126 | ~6 months | **primary** - matches the stated verdict horizon |
| +252 | ~12 months | the long tail (200-day trend dominance) |

Per rating (BUY / WATCH / HOLD / SELL) the report shows the sample
count, the average forward return and the win rate at each horizon
(for SELL and bearish WATCH, "win" means the price fell), plus SPY's
average forward return over the same dates as the benchmark. It also
reports **rating stability**: rating changes per ticker-year and the
flip-flop rate (how many changes changed again at the next sample) -
the metric the buffer zones, two-close confirmation and shock hold
exist to keep low.

Honest caveat: backtested indicator performance on stored history
does not guarantee future results, excludes fees and taxes, and is
for evaluating the model - not a promise to users. (See also the
disclaimer above.)

## Admin simulator (point-in-time backtest)

The **Historical Signal Simulator** (nav: "Simulator", route
`/simulator`) is a manual verification tool: pick a ticker and a past
date and it answers two questions - *what would the app have said on
that day?* and *what actually happened afterwards?*

- **Access:** restricted to users whose email domain equals the
  `ADMIN_DOMAIN` variable in `backend/.env` (for example
  `ADMIN_DOMAIN=admin.example.com`). The domain is configured only
  there - it is never in the code - and if `ADMIN_DOMAIN` is unset the
  simulator is disabled for everyone. `GET /api/auth/me` returns only a
  `can_use_simulator` boolean (the configured domain itself is never
  exposed by the API); the frontend shows the nav link and route only
  when that boolean is true, and the backend answers 403 otherwise.
  This is separate from the signup allowlist and from `is_admin`.
- **Endpoint:** `GET /api/simulator/stock?ticker=INOD&date=2026-08-14`.
  A weekend/holiday date resolves to the latest stored trading day on
  or before it (the response carries both `requested_date` and
  `as_of_date`). The stock needs at least 200 stored bars before the
  chosen date - the error says how many bars exist and that the
  200-day factor needs 200.
- **No lookahead:** the rating, indicators and score for that date are
  computed from bars up to and including that date only, using the
  exact scoring code the live pages use (buffers, two-close
  confirmation, shock dampening/hold included), so a simulation cannot
  drift from the live logic.
- **Not recorded:** simulations never write to - or read -
  `signal_snapshots`. The previous-day comparison and the 10-day
  rating path are recomputed from sliced bars, and the breakdown's
  stability label reads "Simulated point-in-time rating - not
  recorded".
- **Forward outcomes:** "What happened after this rating" - the real
  stored prices at four horizons, with SPY over the same dates as the
  benchmark column:

| Horizon | Trading days | Meaning |
|---|---|---|
| 1 month | +21 | information only |
| 3 months | +63 | **primary** judging horizon |
| 6 months | +126 | **primary** judging horizon |
| 12 months | +252 | the long tail |

  A horizon whose future bar is not stored yet is omitted, never
  estimated. For automated, whole-universe evaluation use
  `scripts/backtest.py` (previous section); the simulator is the
  one-stock, one-date manual check of the same logic.

## Can a rating flip from BUY to SELL overnight?

Yes - rarely. The checks are binary (+1/-1), so when a price gaps across
several averages at once (for example after earnings or major news),
several factors can flip on the same day and a +3 can become a -3.
Four safeguards make that visible and rarer (the fourth is detailed
under "One-day shock protection" above):

1. **0.5% buffer zones** on the average comparisons (above), so tiny
   crosses near an average score 0 instead of flipping.
2. **Daily snapshots with a factor-level diff:** every day's rating for
   the latest bar is stored in `signal_snapshots` (one row per ticker
   per trading day), and the breakdown shows "Since last trading day:
   old rating (old score) -> new rating (new score)" plus exactly which
   factors flipped and by how much. The historical score for any ticker
   is auditable from that table.
3. **Unconfirmed flag:** a rating that changed today is labeled
   "Changed today - unconfirmed", and a swing of 4+ points is labeled
   "Large one-day change - unconfirmed, use caution" with an explanation
   box. A rating that repeats is labeled "Confirmed - same rating as
   previous trading day". Treat any brand-new rating as unconfirmed
   until it holds for a second trading day.
4. **Shock-day rating hold:** on a day that moved 7%+ (or a broad
   market shock day), the displayed rating does not change at all -
   the new score is shown as provisional until it holds through the
   next trading day.

## If a stock falls suddenly after a Buy

The rating does not reverse on one fall. It **steps down gradually
over confirmed daily closes** - BUY -> WATCH (bullish) -> HOLD ->
WATCH (bearish) -> SELL - as the seven factors switch off one by one,
and the decline is made visible while it develops, not after:

- **Two decline metrics** are computed on every breakdown:
  `five_day_return_percent` (latest close vs the close 5 trading days
  ago) and `drawdown_from_20d_high_percent` (latest close vs the
  highest close of the last 20 trading days).
- **Decline warning:** when the 5-day return is **-8% or worse**, or
  the drawdown from the 20-day high is **-10% or worse**, the
  breakdown shows a red **"Sharp decline in progress"** box above the
  factor list (`decline_note`): it states both numbers, explains the
  step-down path, notes that a single extreme day is handled by the
  shock-day hold (new score provisional), and reminds the reader that
  the app recalculates once per trading day from closing prices.
- **Rating path:** the breakdown card shows the last up to 10 daily
  ratings from `signal_snapshots` (`score_trend`), e.g.
  "Dec 1: BUY +4 -> Dec 2: BUY +3 -> Dec 3: WATCH +2", so the
  step-down is auditable day by day.
- **Portfolio visibility:** stock summaries and portfolio holdings
  carry `five_day_change_percent`; on My Portfolio, a holding down
  8%+ in 5 days gets a small red "▼ Falling: -x% in 5 days" tag - a
  tag, not an alarm modal.

This app is **end-of-day by design**: it recalculates once per trading
day from closing prices, it is not an intraday monitor, and it does
not place stop-loss or sell orders (it places no orders at all). Any
stop-loss is the account holder's own decision with their broker. See
also the disclaimer under "Signal horizon & disclaimer".

## UI color language

The app uses one consistent attention system on dark navy - color is
never the only signal (every colored value also has a + / - sign, an
arrow, or a text label):

- **Emerald green** = good news: profit/gain, positive change, BUY,
  bullish, low risk, a confirmed rating. Always with `+` and ▲.
- **Rose red** = bad news / blockers: loss, negative change, SELL,
  bearish, high risk, hard errors. Always with `-` and ▼.
- **Blue** = neutral / informational: HOLD, moderate risk, medium
  importance, links and primary actions.
- **Amber** = caution: WATCH, elevated risk, warnings (domain full,
  watchlist full, an unconfirmed rating change), high-importance events.
- **Slate/grey** = everything secondary: labels, borders, quiet text -
  so the green/red/amber elements are what the eye lands on first.

The money numbers (portfolio total value, total and per-holding
Gain/Loss, current price, range change %) are the largest, boldest
numbers on their cards, and the portfolio profit/loss card carries a
subtle green or red tint matching its sign.
