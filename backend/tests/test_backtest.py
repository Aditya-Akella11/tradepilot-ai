"""Item 9B: backtest walk-forward slicing (no lookahead) + forward returns."""
from datetime import date, timedelta

from app.models import PriceBarDaily
from scripts.backtest import forward_return, rating_at, walk_forward


def _bars(closes: list[float]) -> list[PriceBarDaily]:
    start = date(2024, 1, 2)
    return [
        PriceBarDaily(
            ticker="TEST", date=start + timedelta(days=i),
            open=c, high=c, low=c, close=c, volume=1_000_000,
        )
        for i, c in enumerate(closes)
    ]


def test_forward_return_uses_the_correct_future_bar():
    closes = [100.0, 102.0, 105.0, 110.0]
    assert forward_return(closes, 0, 2) == 5.0          # 100 -> 105
    assert forward_return(closes, 1, 2) == (110.0 - 102.0) / 102.0 * 100
    assert forward_return(closes, 2, 2) is None          # runs past the data
    assert forward_return(closes, 3, 1) is None


def test_no_lookahead_score_at_t_ignores_later_bars():
    # 260 bars: a steady uptrend, then a violent crash appended afterwards.
    uptrend = [100.0 + i * 0.5 for i in range(260)]
    bars = _bars(uptrend)
    signal_before, _bias_before, score_before = rating_at(bars[:220])

    crashed = _bars(uptrend + [40.0] * 40)
    signal_after, _bias_after, score_after = rating_at(crashed[:220])

    assert (signal_after, score_after) == (signal_before, score_before)
    # Sanity: the full crashed series really does score differently at the end
    end_signal, _b, end_score = rating_at(crashed)
    assert end_score < score_before or end_signal != signal_before


def test_walk_forward_samples_have_forward_returns_from_future_bars():
    closes = [100.0 + i for i in range(300)]  # +1 per bar, perfectly linear
    bars = _bars(closes)
    samples = walk_forward(bars, step_days=10)
    assert samples, "expected samples once 200 bars exist"
    first = samples[0]
    assert first["index"] == 199
    # close[199] = 299, close[220] = 320 -> +21d return is exactly 21/299
    assert first["forwards"][21] == (320.0 - 299.0) / 299.0 * 100
    # The last sample cannot have a +252 forward return (past stored data)
    assert samples[-1]["forwards"][252] is None
