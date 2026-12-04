"""Risk must be demonstrated, not just labeled: the breakdown carries the
risk band AND the measured number behind it (average absolute daily move
over the last 25 trading days) plus a plain-English explanation of the
bands, so a user can see WHY a stock is "High risk" next to its rating."""
from datetime import date, timedelta

from app.models import PriceBarDaily
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown


def _bars(closes):
    start = date(2024, 1, 2)
    return [
        PriceBarDaily(ticker="TEST", date=start + timedelta(days=i),
                      open=c, high=c, low=c, close=c, volume=1_000_000)
        for i, c in enumerate(closes)
    ]


def _breakdown(bars):
    indicators = compute_indicators_from_bars(bars)
    return derive_signal_breakdown(float(bars[-1].close), indicators, bars)


def test_calm_stock_shows_low_risk_with_its_measured_number():
    # ~0.1% daily moves -> Low band
    closes = [100.0 + (0.1 if i % 2 == 0 else -0.1) + i * 0.05 for i in range(260)]
    b = _breakdown(_bars(closes))
    assert b.risk_level == "Low"
    assert b.avg_daily_move_percent is not None
    assert b.avg_daily_move_percent < 0.85
    assert "25 trading days" in b.risk_note
    assert "does not change" in b.risk_note  # risk is separate from the score


def test_wild_stock_shows_high_risk_with_its_measured_number():
    # ~3% daily swings -> High band
    closes = []
    price = 100.0
    for i in range(260):
        price *= 1.03 if i % 2 == 0 else 0.97
        closes.append(round(price, 2))
    b = _breakdown(_bars(closes))
    assert b.risk_level == "High"
    assert b.avg_daily_move_percent is not None
    assert b.avg_daily_move_percent >= 1.7
