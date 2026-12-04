"""Item 1: the Buy/Sell/Hold/Watch rating must be a transparent score."""
from app.services.indicators import _signal_for_total


def _expected_signal(total: int) -> str:
    if total >= 3:
        return "BUY"
    if total >= 1:
        return "WATCH"
    if total == 0:
        return "HOLD"
    if total >= -2:
        return "WATCH"
    return "SELL"


def test_stock_detail_contains_consistent_signal_breakdown(client):
    res = client.post(
        "/api/auth/signup",
        json={"email": "scorer@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    detail = client.get("/api/market/stocks/SHOP")
    assert detail.status_code == 200
    data = detail.json()

    # SMA200 is present in the indicators payload
    assert "latest_sma200" in data["indicators"]
    assert data["indicators"]["latest_sma200"] > 0

    breakdown = data["signal_breakdown"]
    factors = breakdown["factors"]
    assert len(factors) == 7  # the seven named indicator checks

    # Factor points sum exactly to the reported total
    assert sum(f["points"] for f in factors) == breakdown["total_score"]

    # Score range is symmetric and matches whether SMA200 was scored
    assert breakdown["min_score"] == -breakdown["max_score"]
    assert breakdown["max_score"] in (6, 7)

    # The signal matches the documented mapping for that total, everywhere
    assert breakdown["signal"] == _expected_signal(breakdown["total_score"])
    assert breakdown["signal"] == data["signal"]
    assert breakdown["signal"] == _signal_for_total(breakdown["total_score"])[0]
    assert breakdown["trend_bias"] == data["trend_bias"]
    assert breakdown["confidence_score"] == data["confidence_score"]

    # Confidence follows the documented transparent formula
    total = breakdown["total_score"]
    expected_confidence = 55 if total == 0 else min(95, 55 + 6 * abs(total))
    assert breakdown["confidence_score"] == expected_confidence

    # Item 6/9: horizon + disclaimer are always present (corrected model)
    assert breakdown["horizon_label"] == "Medium-to-long-term view (3-6 months, up to 12 months)"
    assert breakdown["horizon_detail"]
    assert "3-6 months" in breakdown["horizon_detail"]
    assert "MINIMUM" in breakdown["horizon_detail"]
    assert "No short-term recommendation" in breakdown["short_term_note"]
    # Item 10: not a reaction to today / no single factor decides
    assert breakdown["single_factor_note"]
    assert "not a reaction to today's price movement" in breakdown["single_factor_note"]
    assert "7 factors" in breakdown["single_factor_note"]
    assert breakdown["disclaimer"]
    assert "not financial advice" in breakdown["disclaimer"]

    # Item 8: raw signal is the plain mapping of the total; on a normal
    # (non-shock) day the displayed signal equals it
    assert breakdown["raw_signal"] == _expected_signal(breakdown["total_score"])
    if not breakdown["is_shock_day"]:
        assert breakdown["signal"] == breakdown["raw_signal"]
        assert breakdown["shock_note"] is None

    # The method text names the indicators and the mapping, for the UI
    method = breakdown["method"]
    for word in ("RSI", "MACD", "200-day", "BUY", "HOLD", "WATCH", "SELL"):
        assert word in method

    # Every factor carries a reading, a verdict and an explanation
    for f in factors:
        assert f["verdict"] in ("Bullish", "Bearish", "Neutral")
        assert f["points"] in (-1, 0, 1)
        assert f["reading"]
        assert f["explanation"]
