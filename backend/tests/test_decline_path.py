"""Item 12: sudden-fall handling / rating deterioration path.

A stock that starts falling after a BUY must deteriorate gradually and
visibly: decline metrics + a plain-English decline note on the
breakdown, a rating path (score_trend) built from the daily snapshots,
and a 5-day change figure on summaries/holdings so a falling position
is visible from My Portfolio.
"""
from datetime import date, timedelta

from app.models import PriceBarDaily
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown


def _bars(closes: list[float]) -> list[PriceBarDaily]:
    start = date(2024, 1, 2)
    return [
        PriceBarDaily(
            ticker="TEST", date=start + timedelta(days=i),
            open=c, high=c, low=c, close=c, volume=1_000_000,
        )
        for i, c in enumerate(closes)
    ]


def _breakdown(bars):
    indicators = compute_indicators_from_bars(bars)
    return derive_signal_breakdown(float(bars[-1].close), indicators, bars)


def test_first_hard_down_day_is_not_a_sell_and_decline_is_explained():
    # 260 bars of steady uptrend -> a strong score (>= +3, BUY territory)
    uptrend = [100.0 + i * 0.4 for i in range(260)]
    before = _breakdown(_bars(uptrend))
    assert before.total_score >= 3

    # One hard down day: -10% close
    crashed = uptrend + [round(uptrend[-1] * 0.90, 2)]
    b = _breakdown(_bars(crashed))

    # The displayed rating does NOT jump to SELL on the first fall -
    # the shock-day hold keeps it provisional (WATCH without a snapshot).
    assert b.is_shock_day is True
    assert b.signal != "SELL"
    assert b.signal == "WATCH"

    # The decline is visible and explained
    assert b.five_day_return_percent is not None
    assert b.five_day_return_percent <= -8
    assert b.drawdown_from_20d_high_percent is not None
    assert b.drawdown_from_20d_high_percent <= -10
    assert b.decline_note is not None
    assert "Sharp decline in progress" in b.decline_note
    assert "steps" in b.decline_note and "Watch" in b.decline_note
    assert "not an intraday monitor" in b.decline_note
    assert "stop-loss" in b.decline_note

    # Two more declining closes: the score steps DOWN from where it was -
    # deterioration is gradual, driven by confirmed closes.
    step2 = crashed + [round(crashed[-1] * 0.97, 2)]
    step3 = step2 + [round(step2[-1] * 0.97, 2)]
    b3 = _breakdown(_bars(step3))
    assert b3.total_score < before.total_score
    assert b3.decline_note is not None


def test_calm_uptrend_has_no_decline_note():
    bars = _bars([100.0 + i * 0.4 for i in range(260)])
    b = _breakdown(bars)
    assert b.decline_note is None
    assert b.five_day_return_percent is not None
    assert b.five_day_return_percent > 0
    # Latest close IS the 20-day high on a steady uptrend
    assert b.drawdown_from_20d_high_percent == 0.0
    assert b.drawdown_from_20d_high_percent >= -10


def test_score_trend_returns_prior_snapshots_in_date_order(client, db_session_factory):
    res = client.post(
        "/api/auth/signup",
        json={"email": "trend@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    first = client.get("/api/market/stocks/SHOP")
    assert first.status_code == 200
    b1 = first.json()["signal_breakdown"]
    assert len(b1["score_trend"]) == 1
    assert b1["score_trend"][0]["signal"] == b1["signal"]
    assert b1["score_trend"][0]["score"] == b1["total_score"]

    with db_session_factory() as db:
        db.add(PriceBarDaily(
            ticker="SHOP", date=date(2026, 12, 2),
            open=45.0, high=46.0, low=39.0, close=40.0, volume=5_000_000,
        ))
        db.commit()

    second = client.get("/api/market/stocks/SHOP")
    assert second.status_code == 200
    body = second.json()
    trend = body["signal_breakdown"]["score_trend"]
    assert len(trend) == 2
    assert trend[0]["date"] < trend[1]["date"]  # oldest -> newest
    assert trend[0]["signal"] == b1["signal"]
    assert trend[0]["score"] == b1["total_score"]
    assert trend[1]["signal"] == body["signal_breakdown"]["signal"]
    assert trend[1]["score"] == body["signal_breakdown"]["total_score"]
    assert trend[1]["date"] == "2026-12-02"
    # The summary payload carries the 5-day change too (Item 12)
    assert isinstance(body["five_day_change_percent"], float)


def test_portfolio_holding_carries_five_day_change(client):
    res = client.post(
        "/api/auth/signup",
        json={"email": "holder@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201
    added = client.post(
        "/api/portfolio",
        json={"ticker": "AAPL", "shares": 2, "purchase_price": 150.0},
    )
    assert added.status_code == 201
    holding = added.json()["holdings"][0]
    assert holding["ticker"] == "AAPL"
    assert isinstance(holding["five_day_change_percent"], float)


def test_decline_note_triggered_by_drawdown_only_does_not_claim_a_5_day_fall():
    # DVLT-shaped pattern (found in live verification 2026-12-04): the stock
    # spiked to a 20-day high 4 bars ago, then fell >10% from that high, but
    # versus 5 bars ago it is sharply UP. The note must cite only the
    # drawdown - it must not claim the stock fell over the last 5 days.
    closes = [10.0] * 240 + [12.0, 15.0, 24.0, 23.0, 22.0, 21.0]
    b = _breakdown(_bars(closes))
    assert b.five_day_return_percent is not None
    assert b.five_day_return_percent > 0
    assert b.drawdown_from_20d_high_percent is not None
    assert b.drawdown_from_20d_high_percent <= -10
    assert b.decline_note is not None
    assert "20-day high" in b.decline_note
    assert "last 5 trading days" not in b.decline_note
