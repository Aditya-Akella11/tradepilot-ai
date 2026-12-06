# TradePilot AI

TradePilot AI is an educational stock-market assistant that turns market
data and technical indicators into plain-language explanations. It is not
a brokerage and does not place trades.

## Features

- Stock analysis with historical charts, indicator explanations, and
  transparent ratings.
- A stock screener for filtering the full seeded universe by model signal,
  risk, sector, market capitalisation, RSI, and long-term trend.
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
