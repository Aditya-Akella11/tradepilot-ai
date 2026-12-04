"""Item 7: buffer zones + signal snapshots (flip explanation / stability)."""
from datetime import date
from types import SimpleNamespace

from sqlalchemy import func, select

from app.models import PriceBarDaily, SignalSnapshot
from app.services.indicators import _score_factors


def _fake_indicators(**over):
    base = dict(
        latest_sma20=100.3, latest_sma50=90.0, latest_sma200=80.0,
        latest_macd=1.5, latest_macd_signal=1.0,
        latest_rsi14=60.0, latest_volume=1_000_000, avg_volume20=1_000_000,
    )
    base.update(over)
    return SimpleNamespace(**base)


def test_buffer_zone_scores_zero_when_price_within_half_percent_of_sma20():
    bars = [SimpleNamespace(close=99.0), SimpleNamespace(close=100.0)]
    factors, _total = _score_factors(100.0, _fake_indicators(), bars)
    f = next(x for x in factors if x.indicator == "Price vs 20-day average")
    # 100.0 vs 100.3 is a 0.30% gap - inside the 0.5% buffer zone
    assert f.points == 0
    assert f.verdict == "Neutral"
    assert "buffer zone" in f.explanation

    # Outside the buffer the same check scores normally
    factors2, _ = _score_factors(100.0, _fake_indicators(latest_sma20=98.0), bars)
    f2 = next(x for x in factors2 if x.indicator == "Price vs 20-day average")
    assert f2.points == 1


def test_snapshot_flow_explains_change_on_new_bar_day(client, db_session_factory):
    res = client.post(
        "/api/auth/signup",
        json={"email": "stable@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    first = client.get("/api/market/stocks/SHOP")
    assert first.status_code == 200
    b1 = first.json()["signal_breakdown"]
    assert b1["previous_score"] is None
    assert b1["previous_signal"] is None
    assert b1["previous_date"] is None
    assert b1["score_change"] is None
    assert b1["flipped_factors"] == []
    assert b1["stability_label"] == "First rating for this stock"

    with db_session_factory() as db:
        snaps = list(db.scalars(select(SignalSnapshot).where(SignalSnapshot.ticker == "SHOP")).all())
        assert len(snaps) == 1
        first_date = snaps[0].bar_date
        assert snaps[0].total_score == b1["total_score"]

        # Simulate the next trading day: a large gap down across the averages
        db.add(PriceBarDaily(
            ticker="SHOP", date=date(2026, 12, 2),
            open=45.0, high=46.0, low=39.0, close=40.0, volume=5_000_000,
        ))
        db.commit()

    second = client.get("/api/market/stocks/SHOP")
    assert second.status_code == 200
    b2 = second.json()["signal_breakdown"]
    assert b2["previous_date"] == str(first_date)
    assert b2["previous_score"] == b1["total_score"]
    assert b2["previous_signal"] == b1["signal"]
    assert b2["score_change"] == b2["total_score"] - b1["total_score"]
    assert b2["score_change"] < 0
    assert len(b2["flipped_factors"]) >= 1
    for f in b2["flipped_factors"]:
        assert f["previous_points"] != f["current_points"]
    assert b2["stability_label"] in (
        "Changed today - unconfirmed",
        "Large one-day change - unconfirmed, use caution",
        # Item 8: the gap down is a >=7% shock day, so the rating is held
        # and the label reflects the hold instead
        "Shock day - rating held, provisional score unconfirmed",
    )
    if b2["is_shock_day"]:
        assert b2["signal"] == b1["signal"]  # held, not flipped
        assert b2["raw_signal"] != b1["signal"]
        assert b2["shock_note"]
    elif abs(b2["score_change"]) >= 4 and b2["signal"] != b1["signal"]:
        assert b2["stability_label"] == "Large one-day change - unconfirmed, use caution"
        assert b2["stability_warning"] is not None

    with db_session_factory() as db:
        count = db.scalar(
            select(func.count(SignalSnapshot.id)).where(SignalSnapshot.ticker == "SHOP")
        )
        assert count == 2

    # A repeat request on the same bar day is idempotent (no third snapshot,
    # and it still compares against the previous trading day, not itself)
    third = client.get("/api/market/stocks/SHOP")
    b3 = third.json()["signal_breakdown"]
    assert b3["previous_date"] == str(first_date)
    assert b3["total_score"] == b2["total_score"]
    with db_session_factory() as db:
        count = db.scalar(
            select(func.count(SignalSnapshot.id)).where(SignalSnapshot.ticker == "SHOP")
        )
        assert count == 2
