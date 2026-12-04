"""Item 8: one-day shock protection.

(a) two-close confirmation - a cross that happened today only scores 0
(b) shock-day volume dampening - a >=5% day with huge volume scores 0
(c) shock-day rating hold - a >=7% day cannot change the displayed rating
"""
from datetime import date
from types import SimpleNamespace

from sqlalchemy import select

from app.models import PriceBarDaily, SignalSnapshot
from app.services.indicators import _score_factors


def _fake_indicators(**over):
    base = dict(
        latest_sma20=100.0, latest_sma50=90.0, latest_sma200=80.0,
        latest_macd=1.5, latest_macd_signal=1.0,
        latest_rsi14=60.0, latest_volume=1_000_000, avg_volume20=1_000_000,
    )
    base.update(over)
    return SimpleNamespace(**base)


def _factor(factors, name):
    return next(x for x in factors if x.indicator == name)


def test_one_day_cross_scores_zero_until_second_close():
    # Yesterday's close (95) was below the SMA20 (100); today's close (105)
    # jumped above it. Only the latest close crossed -> factor must be 0.
    bars = [SimpleNamespace(close=95.0), SimpleNamespace(close=105.0)]
    factors, _ = _score_factors(105.0, _fake_indicators(), bars)
    f = _factor(factors, "Price vs 20-day average")
    assert f.points == 0
    assert f.verdict == "Neutral"
    assert "crossed this average today only" in f.explanation

    # With yesterday's close also above the average, the same check scores +1
    bars2 = [SimpleNamespace(close=103.0), SimpleNamespace(close=105.0)]
    factors2, _ = _score_factors(105.0, _fake_indicators(), bars2)
    assert _factor(factors2, "Price vs 20-day average").points == 1


def test_shock_day_volume_is_not_confirmation():
    # +10% day with 2x average volume: normally +1, dampened to 0 on a shock move
    bars = [SimpleNamespace(close=100.0), SimpleNamespace(close=110.0)]
    ind = _fake_indicators(latest_volume=2_000_000, avg_volume20=1_000_000)
    factors, _ = _score_factors(110.0, ind, bars)
    f = _factor(factors, "Volume confirmation")
    assert f.points == 0
    assert "shock volume is not treated as confirmation" in f.explanation

    # The same volume on a normal (+2%) up day still confirms
    bars2 = [SimpleNamespace(close=100.0), SimpleNamespace(close=102.0)]
    factors2, _ = _score_factors(102.0, ind, bars2)
    assert _factor(factors2, "Volume confirmation").points == 1


def test_shock_day_holds_previous_rating(client, db_session_factory):
    res = client.post(
        "/api/auth/signup",
        json={"email": "shock@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    first = client.get("/api/market/stocks/SHOP")
    assert first.status_code == 200
    b1 = first.json()["signal_breakdown"]
    assert b1["is_shock_day"] is False  # Dec 1 move is small in the fixtures

    with db_session_factory() as db:
        snap = db.scalar(select(SignalSnapshot).where(SignalSnapshot.ticker == "SHOP"))
        assert snap is not None
        prev_close = float(db.scalar(
            select(PriceBarDaily).where(PriceBarDaily.ticker == "SHOP")
            .order_by(PriceBarDaily.date.desc()).limit(1)
        ).close)
        # Pretend yesterday's rating was a strong SELL
        snap.signal = "SELL"
        snap.trend_bias = "Bearish"
        snap.total_score = -5
        # Next trading day: an +8% shock jump
        shock_close = round(prev_close * 1.08, 2)
        db.add(PriceBarDaily(
            ticker="SHOP", date=date(2026, 12, 2),
            open=prev_close, high=shock_close, low=prev_close,
            close=shock_close, volume=3_000_000,
        ))
        db.commit()

    second = client.get("/api/market/stocks/SHOP")
    assert second.status_code == 200
    b2 = second.json()["signal_breakdown"]
    assert b2["is_shock_day"] is True
    assert b2["shock_note"]
    # The displayed rating is HELD at yesterday's rating...
    assert b2["signal"] == "SELL"
    # ...while the raw score maps to something different, shown as provisional
    assert b2["raw_signal"] != "SELL"
    from app.services.indicators import _signal_for_total
    assert b2["raw_signal"] == _signal_for_total(b2["total_score"])[0]
    assert b2["stability_label"] == "Shock day - rating held, provisional score unconfirmed"
