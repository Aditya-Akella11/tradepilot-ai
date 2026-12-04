"""Item 4: portfolio gains are calculated in the backend from the stored
purchase data + the latest stored price bar - hand-checked here exactly.

Fixture bars (inserted directly, so no provider fetch happens):
- SHOP: 2026-11-30 close 95.00, 2026-12-01 close 100.00 (latest)
- MSFT: 2026-11-30 close 55.00, 2026-12-01 close 50.00 (latest)

Holdings:
- SHOP 10 shares @ 80.00  -> cost 800.00,  value 1000.00, P/L +200.00 (+25.00%), day +50.00
- MSFT 20 shares @ 62.50  -> cost 1250.00, value 1000.00, P/L -250.00 (-20.00%), day -100.00
Totals: value 2000.00, cost 2050.00, P/L -50.00 (-2.44%), day change -50.00
"""
from datetime import date

from app.models import PriceBarDaily, StockProfile


def _insert_profile_and_bars(db, ticker, name, bars):
    db.add(StockProfile(
        ticker=ticker, name=name, sector="Technology",
        market_cap="$1.0B", pe_ratio="20.0x", dividend_yield="0.00%",
        exchange="NASDAQ", currency="USD", web_url="",
    ))
    for day, close in bars:
        db.add(PriceBarDaily(
            ticker=ticker, date=day, open=close, high=close + 1, low=close - 1,
            close=close, volume=1_000_000,
        ))
    db.commit()


def test_portfolio_math_exact(client, db_session_factory):
    with db_session_factory() as db:
        _insert_profile_and_bars(db, "SHOP", "Shop Test Corp", [
            (date(2026, 11, 30), 95.0), (date(2026, 12, 1), 100.0),
        ])
        _insert_profile_and_bars(db, "MSFT", "Msft Test Corp", [
            (date(2026, 11, 30), 55.0), (date(2026, 12, 1), 50.0),
        ])

    res = client.post(
        "/api/auth/signup",
        json={"email": "investor@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    r1 = client.post("/api/portfolio", json={
        "ticker": "SHOP", "shares": 10, "purchase_price": 80.0,
    })
    assert r1.status_code == 201
    r2 = client.post("/api/portfolio", json={
        "ticker": "MSFT", "shares": 20, "purchase_price": 62.5,
    })
    assert r2.status_code == 201

    summary = client.get("/api/portfolio").json()
    by_ticker = {h["ticker"]: h for h in summary["holdings"]}

    shop = by_ticker["SHOP"]
    assert shop["current_price"] == 100.0
    assert shop["cost_basis"] == 800.0
    assert shop["market_value"] == 1000.0
    assert shop["profit_loss"] == 200.0
    assert shop["profit_loss_percent"] == 25.0
    assert shop["day_change_value"] == 50.0

    msft = by_ticker["MSFT"]
    assert msft["current_price"] == 50.0
    assert msft["cost_basis"] == 1250.0
    assert msft["market_value"] == 1000.0
    assert msft["profit_loss"] == -250.0
    assert msft["profit_loss_percent"] == -20.0
    assert msft["day_change_value"] == -100.0

    assert summary["total_value"] == 2000.0
    assert summary["total_cost"] == 2050.0
    assert summary["total_profit_loss"] == -50.0
    assert summary["total_profit_loss_percent"] == -2.44
    assert summary["day_change"] == -50.0
    assert summary["holdings_count"] == 2
