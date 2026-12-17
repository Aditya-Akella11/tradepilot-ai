# TradePilot AI

TradePilot AI is an educational stock-market assistant that turns market
data and technical indicators into plain-language explanations. It is not
a brokerage and does not place trades.

## Features

- Stock analysis with historical charts, indicator explanations, and
  transparent ratings.
- A stock screener for filtering the full seeded universe by model signal,
  risk, sector, market capitalisation, RSI, and long-term trend.
- A Fundamentals view that keeps Business Quality and peer-relative
  Valuation separate from the existing technical BUY/WATCH/HOLD/SELL rating.
- On-demand loading for individual ticker details.
- Personal watchlists with buy-price-aware "Your call" context, and
  portfolios.
- Market news, economic events, and a historical signal simulator.
- An assistant that explains computed indicators and risk factors.
- Dashboard last-visit and rating-change summaries, with an admin-only user
  activity table.

## Data and privacy

Market data comes from external providers or previously stored provider
data; the app does not invent fallback prices. Stock lists and overviews
use stored history. When a user opens a ticker, the app can retrieve and
store missing data for that ticker without refreshing the entire catalog.
Intraday quotes are short-lived and are not stored as daily history.
The app's current date follows America/New_York; test environments may
pin it to a fixed date for reproducible results.

Accounts are isolated from one another. Passwords are stored as one-way
hashes, and account-specific portfolio and watchlist information is not
shared with other users. Signup eligibility and privileged features are
controlled by the service operator.

## Ratings and charts

Ratings combine multiple technical factors and are intended as
medium-to-long-term educational signals. A single indicator or one-day
price move does not determine a rating. Short chart ranges are for price
information and do not produce short-term trading recommendations.

Historical charts and indicator calculations use stored daily prices.
Intraday charts may be unavailable depending on provider coverage.

TradePilot AI is for educational purposes only, not financial advice or a
personal recommendation. Past or backtested performance does not predict
future results. Users are responsible for their own decisions and
outcomes.

## Technology

The application uses Angular, Python FastAPI, and PostgreSQL. Market data
is supplied by external financial-data providers.

## Fundamentals

The Fundamentals screen separates three views:

- **Technical View**: the existing 7-factor technical rating.
- **Business Quality**: a 0-100 stored-data score that combines growth,
  profitability, cash generation, and financial health.
- **Valuation**: a 0-100 peer-relative score that indicates a cheaper or
  more expensive valuation versus comparable stored stocks.

Business Quality weights growth 25%, profitability 35%, cash generation
20%, and financial health 20%. Missing values are excluded and weights are
renormalized. The score is marked Insufficient data when fewer than four
quality metrics or fewer than three quality categories are available.

Valuation compares P/E, EV/EBITDA, price-to-sales, price-to-book, PEG, and
FCF yield. Negative multiples are not treated as cheap, PEG requires positive
P/E and EPS growth, and the view is marked Insufficient data with fewer than
two scorable metrics.

For each metric, the primary peer group is the same stored industry. Industry
peers are used only when at least 10 non-null values exist; otherwise peers
fall back to all stored stocks. Percentiles range from 0-100, lower debt and
valuation multiples receive inverted scores, and null values are excluded.
These are relative comparisons, not intrinsic-value estimates or DCF results.

Fundamentals are refreshed weekly and skipped when a stored row is less than
seven days old. A manual backfill from the backend directory is:

```bash
python -m scripts.refresh_fundamentals
```

Use `--force`, `--limit N`, or `--ticker SYMBOL` for targeted refreshes.
Missing provider values remain null and display as "—"; real null or negative
values are not converted to zero. The list and detail endpoints read stored
data only and do not call a live source or load full price history.

Fundamentals are for education only, not financial advice or a personal
recommendation.

## Scheduled data refresh and recovery

The nightly price workflow targets the latest completed trading day. It first
requests adjusted daily bars in multi-symbol batches of at most 100 symbols,
then requests one grouped whole-market response per missing weekday, and uses
individual history and verification requests only for final gaps. Stored
bars use split-adjusted prices consistently across these
sources. The bulk source requests consolidated market data; if that entitlement
is unavailable, it records the issue and falls through rather than substituting
single-exchange volume.

Requests are paced independently by source. Transient rate limits and server
errors receive bounded backoff with jitter, and a source that repeatedly
returns a rate limit is stopped for that run. By default, the circuit breaker
opens after two consecutive rate-limit responses; retry waits are bounded to
30 seconds with jitter. Shorter `Retry-After` values extend the wait; longer
server-specified waits stop that source for the run. The job reports per-source
attempts, outcomes, and final coverage, and
exits unsuccessfully if any known ticker is not current through the target
day. Gap filling starts with tickers
with no bars, then the stalest stored dates, and uses a persisted cursor to
rotate ties across manual retries. Current tickers are not requested again.

To recover an incomplete nightly run, inspect its incomplete ticker and source
summary, correct unavailable data entitlement/configuration in the backend
environment or repository Actions secrets, then rerun **Nightly price fetch**
with `workflow_dispatch`. The rerun resumes from PostgreSQL coverage; it does
not restart the full universe from its alphabetical beginning. Do not treat
the run as complete until its reported coverage is complete.

The weekly Fundamentals workflow fetches metrics only for existing profiles.
Missing fundamentals are processed first, followed by the oldest refresh time
and ticker; fresh rows within seven days are skipped unless a forced refresh is
requested. `--limit` processes only the highest-priority eligible rows. A
partial or rate-limited run reports database-backed coverage and exits
unsuccessfully while missing or stale rows remain.

For manual Fundamentals recovery, run **Weekly Fundamentals** with
`workflow_dispatch`, or from `backend` run:

```bash
python -m scripts.refresh_fundamentals
```

The next run naturally resumes with missing and stalest rows. Use
`--limit N` for a bounded recovery batch, `--ticker SYMBOL` for one profile,
or `--force` to refresh fresh rows intentionally. Verify that final coverage
has no remaining missing or stale fundamentals before considering recovery
complete.
