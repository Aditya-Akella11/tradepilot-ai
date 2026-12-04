"""Admin Historical Signal Simulator (Item 11).

Point-in-time manual backtest: "what would the app have said about
ticker X on date D - and what happened after?" Everything is computed
from bars stored in the database, sliced at the requested date, using
the SAME indicator and factor-scoring functions the live pages use, so
a simulation can never drift from the live logic.

Guarantees:
- No lookahead: indicators, score and rating for date D are computed
  from bars up to and including D only. (Forward outcomes, by design,
  read later bars - that is the "what happened after" half of the tool.)
- Not recorded: simulations never write to signal_snapshots and never
  read it either. The previous-trading-day comparison and the rating
  path are recomputed from sliced bars, and the stability label says
  so: "Simulated point-in-time rating - not recorded".
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import PriceBarDaily
from app.schemas import ForwardOutcomeOut, ScoreTrendPointOut, SimulatorOut
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.market_service import (
    TickerNotFoundError,
    _load_bars,
    ensure_stock_profile,
    ensure_ticker_bars_up_to_today,
    is_valid_ticker_format,
)

HORIZONS: list[tuple[int, str]] = [
    (21, "1 month"),
    (63, "3 months"),
    (126, "6 months"),
    (252, "12 months"),
]
MIN_BARS = 200  # the 200-day average factor needs 200 bars of history
SIM_STABILITY_LABEL = "Simulated point-in-time rating - not recorded"


class SimulatorTickerNotFound(Exception):
    """Unknown/invalid ticker (nothing was onboarded or stored)."""


class SimulatorNoBars(Exception):
    """No stored bars on or before the requested date."""


class SimulatorInsufficientHistory(Exception):
    """Fewer than MIN_BARS bars exist on or before the resolved date."""

    def __init__(self, ticker: str, count: int, as_of: date):
        self.count = count
        super().__init__(
            f"Only {count} daily bars are stored for {ticker} on or before "
            f"{as_of.isoformat()} - the simulator needs at least {MIN_BARS} bars "
            f"before the chosen date because the 200-day average factor requires "
            f"{MIN_BARS} days of history. Pick a later date."
        )


def _market_shock_as_of(
    proxy_bars: list[list[PriceBarDaily]], as_of: date
) -> tuple[bool, float | None]:
    """Point-in-time broad-market shock check from stored SPY/QQQ bars
    sliced at as_of (same >= 3% rule as the live shock protection)."""
    moves: list[float] = []
    for bars in proxy_bars:
        sliced = [b for b in bars if b.date <= as_of]
        if len(sliced) >= 2 and float(sliced[-2].close):
            moves.append(
                (float(sliced[-1].close) - float(sliced[-2].close))
                / float(sliced[-2].close)
                * 100
            )
    if not moves:
        return False, None
    biggest = max(moves, key=abs)
    return abs(biggest) >= 3, biggest


def _forward_outcomes(
    bars: list[PriceBarDaily], base_idx: int, base_close: float
) -> list[ForwardOutcomeOut]:
    """Real forward returns from stored bars; horizons whose future bar
    is not stored yet are omitted, never estimated."""
    outcomes: list[ForwardOutcomeOut] = []
    for days, label in HORIZONS:
        future_idx = base_idx + days
        if future_idx < len(bars) and base_close:
            future_close = float(bars[future_idx].close)
            outcomes.append(
                ForwardOutcomeOut(
                    horizon_label=label,
                    trading_days=days,
                    future_date=bars[future_idx].date,
                    future_price=round(future_close, 2),
                    return_percent=round((future_close / base_close - 1) * 100, 2),
                )
            )
    return outcomes


def simulate_stock(db: Session, ticker: str, requested_date: date) -> SimulatorOut:
    norm = ticker.strip().upper()
    if not is_valid_ticker_format(norm):
        raise SimulatorTickerNotFound(norm)
    try:
        profile = ensure_stock_profile(db, norm)
    except TickerNotFoundError as exc:
        raise SimulatorTickerNotFound(norm) from exc

    bars, _source = ensure_ticker_bars_up_to_today(db, norm)
    if not bars:
        raise SimulatorTickerNotFound(norm)

    # Resolve the requested date to the actual trading day: the latest
    # stored bar date on or before it (weekends/holidays step back).
    as_of_idx: int | None = None
    for i, b in enumerate(bars):
        if b.date <= requested_date:
            as_of_idx = i
        else:
            break
    if as_of_idx is None:
        raise SimulatorNoBars(
            f"No stored daily bars for {norm} on or before "
            f"{requested_date.isoformat()} - the earliest stored bar is "
            f"{bars[0].date.isoformat()}. Pick a date inside the stored history."
        )

    history = bars[: as_of_idx + 1]
    as_of = history[-1].date
    if len(history) < MIN_BARS:
        raise SimulatorInsufficientHistory(norm, len(history), as_of)

    spy_bars = _load_bars(db, "SPY")
    qqq_bars = _load_bars(db, "QQQ")
    market_shock, market_move = _market_shock_as_of([spy_bars, qqq_bars], as_of)

    # Walk the last up to 11 trading days ending at as_of, recomputing
    # each day's breakdown from its own slice. The extra (11th) day
    # seeds the shock-day hold / previous-day comparison for the first
    # day of the visible 10-day rating path. The shock hold mirrors the
    # live rule: on a shock day the displayed rating stays at the
    # previous day's rating when the provisional score disagrees.
    start = max(0, len(history) - 11)
    displayed_signal: str | None = None
    displayed_bias: str | None = None
    prev_breakdown = None
    prev_displayed_signal: str | None = None
    current_breakdown = None
    current_indicators = None
    current_displayed: tuple[str, str] | None = None
    trend: list[ScoreTrendPointOut] = []

    for j in range(start, len(history)):
        sliced = history[: j + 1]
        indicators = compute_indicators_from_bars(sliced)
        price = float(sliced[-1].close)
        is_last = j == len(history) - 1
        breakdown = derive_signal_breakdown(
            price,
            indicators,
            sliced,
            sliced[-1].date,
            market_shock=market_shock if is_last else False,
            market_move_pct=market_move if is_last else None,
            with_shock_hold=True,
        )
        if (
            breakdown.is_shock_day
            and displayed_signal is not None
            and displayed_signal != breakdown.raw_signal
        ):
            disp = (displayed_signal, displayed_bias or breakdown.trend_bias)
        elif breakdown.is_shock_day and displayed_signal is None:
            disp = (breakdown.signal, breakdown.trend_bias)  # provisional WATCH
        else:
            disp = (breakdown.raw_signal, breakdown.trend_bias)

        if j >= len(history) - 10:
            trend.append(
                ScoreTrendPointOut(
                    date=sliced[-1].date, score=breakdown.total_score, signal=disp[0]
                )
            )
        if is_last:
            current_breakdown = breakdown
            current_indicators = indicators
            current_displayed = disp
        else:
            prev_breakdown = breakdown
            prev_displayed_signal = disp[0]
        displayed_signal, displayed_bias = disp

    assert current_breakdown is not None and current_displayed is not None

    updates: dict = {
        "signal": current_displayed[0],
        "trend_bias": current_displayed[1],
        "stability_label": SIM_STABILITY_LABEL,
        "stability_warning": None,
        "score_trend": trend,
    }
    if prev_breakdown is not None:
        change = current_breakdown.total_score - prev_breakdown.total_score
        prev_factors = {f.indicator: f for f in prev_breakdown.factors}
        flipped = []
        for f in current_breakdown.factors:
            pf = prev_factors.get(f.indicator)
            if pf is not None and pf.points != f.points:
                from app.schemas import FlippedFactorOut

                flipped.append(
                    FlippedFactorOut(
                        indicator=f.indicator,
                        previous_points=pf.points,
                        current_points=f.points,
                        explanation=(
                            f"{f.indicator} changed from {pf.points:+d} to "
                            f"{f.points:+d}: {f.explanation}"
                        ),
                    )
                )
        updates.update(
            previous_date=history[-2].date,
            previous_score=prev_breakdown.total_score,
            previous_signal=prev_displayed_signal,
            score_change=change,
            flipped_factors=flipped,
        )
        if current_breakdown.is_shock_day and current_displayed[0] != current_breakdown.raw_signal:
            updates["stability_warning"] = (
                "Shock day (simulated): the rating shown is the previous trading "
                "day's rating, held under the shock-day rule - the new score is "
                "provisional. Simulations are not recorded in the signal history."
            )
        elif prev_displayed_signal is not None and current_displayed[0] != prev_displayed_signal:
            updates["stability_warning"] = (
                "This simulated rating differs from the previous trading day's "
                "simulated rating. In the live app a changed rating is treated as "
                "unconfirmed until it holds for a second trading day. Simulations "
                "are not recorded in the signal history."
            )

    breakdown = current_breakdown.model_copy(update=updates)

    close_price = float(history[-1].close)
    prev_close = float(history[-2].close)
    day_change_percent = (
        round((close_price / prev_close - 1) * 100, 2) if prev_close else 0.0
    )

    spy_forward: list[ForwardOutcomeOut] = []
    spy_idx: int | None = None
    for i, b in enumerate(spy_bars):
        if b.date <= as_of:
            spy_idx = i
        else:
            break
    if spy_idx is not None:
        spy_forward = _forward_outcomes(spy_bars, spy_idx, float(spy_bars[spy_idx].close))

    return SimulatorOut(
        ticker=norm,
        company_name=profile.name,
        requested_date=requested_date,
        as_of_date=as_of,
        close_price=round(close_price, 2),
        day_change_percent=day_change_percent,
        indicators=current_indicators,
        signal_breakdown=breakdown,
        forward_outcomes=_forward_outcomes(bars, as_of_idx, close_price),
        spy_forward=spy_forward,
    )
