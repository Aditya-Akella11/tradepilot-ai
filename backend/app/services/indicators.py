from app.models import PriceBarDaily, StockProfile
from app.schemas import (
    IndicatorExplanationOut,
    IndicatorSeriesPointOut,
    SignalBreakdownOut,
    SignalFactorOut,
    TechnicalIndicatorsOut,
)


def calculate_sma(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = []
    running_sum = 0.0
    for i, val in enumerate(values):
        running_sum += val
        if i >= period:
            running_sum -= values[i - period]
        if i >= period - 1:
            result.append(round(running_sum / period, 2))
        else:
            result.append(None)
    return result


def calculate_ema(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    k = 2.0 / (period + 1)
    ema = sum(values[:period]) / period
    result[period - 1] = ema
    for i in range(period, len(values)):
        ema = values[i] * k + ema * (1 - k)
        result[i] = ema
    return result


def calculate_rsi(closes: list[float], period: int = 14) -> list[float | None]:
    result: list[float | None] = [None] * len(closes)
    if len(closes) <= period:
        return result

    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains += diff
        else:
            losses += abs(diff)

    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        result[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        result[period] = round(100.0 - 100.0 / (1.0 + rs), 2)

    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gain = diff if diff > 0 else 0.0
        loss = abs(diff) if diff < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        if avg_loss == 0:
            result[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            result[i] = round(100.0 - 100.0 / (1.0 + rs), 2)

    return result


def calculate_macd(
    closes: list[float],
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    ema12 = calculate_ema(closes, 12)
    ema26 = calculate_ema(closes, 26)

    macd_raw: list[float | None] = []
    for a, b in zip(ema12, ema26):
        if a is None or b is None:
            macd_raw.append(None)
        else:
            macd_raw.append(round(a - b, 3))

    signal: list[float | None] = [None] * len(closes)
    histogram: list[float | None] = [None] * len(closes)

    valid_idx = next((i for i, v in enumerate(macd_raw) if v is not None), -1)
    if valid_idx != -1:
        macd_slice = [v if v is not None else 0.0 for v in macd_raw[valid_idx:]]
        sig_slice = calculate_ema(macd_slice, 9)
        for i, sig_val in enumerate(sig_slice):
            target = valid_idx + i
            macd_val = macd_raw[target]
            if sig_val is not None and macd_val is not None:
                rounded_sig = round(sig_val, 3)
                signal[target] = rounded_sig
                histogram[target] = round(macd_val - rounded_sig, 3)

    return macd_raw, signal, histogram


def explain_rsi(rsi: float) -> IndicatorExplanationOut:
    what_it_is = (
        "RSI (Relative Strength Index) measures how fast a stock has been moving up or down on a 0-100 scale, "
        "like a speed gauge for buying pressure."
    )
    if rsi >= 70:
        return IndicatorExplanationOut(
            status_label="Overbought (Hot)",
            tone="caution",
            simple_meaning=(
                f"At {rsi:.1f}, buyers have pushed this stock up quickly. Above 70 often means prices pause "
                "or cool down soon—chasing right now carries higher short-term risk."
            ),
            what_it_is=what_it_is,
        )
    if rsi <= 35:
        return IndicatorExplanationOut(
            status_label="Oversold (Weak)",
            tone="negative",
            simple_meaning=(
                f"At {rsi:.1f}, selling pressure has been heavy. Below 35 can mean the stock is beaten down "
                "or still in a downtrend—beginners usually wait for price stability first."
            ),
            what_it_is=what_it_is,
        )
    if rsi >= 52:
        return IndicatorExplanationOut(
            status_label="Healthy Uptrend",
            tone="positive",
            simple_meaning=(
                f"At {rsi:.1f}, momentum is comfortably positive without being overheated (below 70). "
                "Buyers are in steady control."
            ),
            what_it_is=what_it_is,
        )
    return IndicatorExplanationOut(
        status_label="Balanced / Neutral",
        tone="neutral",
        simple_meaning=(
            f"At {rsi:.1f}, neither buyers nor sellers are dominating. The stock is resting in a normal middle zone."
        ),
        what_it_is=what_it_is,
    )


def explain_macd(macd: float, signal: float, histogram: float) -> IndicatorExplanationOut:
    what_it_is = (
        "MACD compares a fast price trend against a slower price trend to spot when momentum is speeding up or turning."
    )
    if macd > signal and histogram > 0:
        return IndicatorExplanationOut(
            status_label="Positive Momentum",
            tone="positive",
            simple_meaning=(
                f"The MACD line ({macd:.2f}) is above its signal line ({signal:.2f}), showing upward momentum "
                "is building rather than fading."
            ),
            what_it_is=what_it_is,
        )
    if macd < signal and histogram < 0:
        return IndicatorExplanationOut(
            status_label="Weakening Momentum",
            tone="negative",
            simple_meaning=(
                f"The MACD line ({macd:.2f}) sits below its signal line ({signal:.2f}), telling beginners "
                "that downward pressure currently outweighs buying momentum."
            ),
            what_it_is=what_it_is,
        )
    return IndicatorExplanationOut(
        status_label="Turning / Flat",
        tone="neutral",
        simple_meaning=(
            f"MACD ({macd:.2f}) and its signal line ({signal:.2f}) are very close, suggesting the trend is undecided."
        ),
        what_it_is=what_it_is,
    )


def explain_moving_averages(price: float, sma20: float, sma50: float) -> IndicatorExplanationOut:
    what_it_is = (
        "Moving Averages smooth out daily price zigzags. The 20-day shows the short-term trend (~1 month), "
        "and the 50-day shows the medium-term trend (~2.5 months)."
    )
    if price > sma20 and sma20 > sma50:
        return IndicatorExplanationOut(
            status_label="Strong Uptrend Alignment",
            tone="positive",
            simple_meaning=(
                f"The price (${price:.2f}) is trading above both its 20-day (${sma20:.2f}) and 50-day (${sma50:.2f}) "
                "averages—a classic sign of a healthy upward trend."
            ),
            what_it_is=what_it_is,
        )
    if price < sma20 and sma20 < sma50:
        return IndicatorExplanationOut(
            status_label="Below Trend Support",
            tone="negative",
            simple_meaning=(
                f"The price (${price:.2f}) is below both its 20-day (${sma20:.2f}) and 50-day (${sma50:.2f}) averages, "
                "meaning sellers have controlled recent weeks."
            ),
            what_it_is=what_it_is,
        )
    return IndicatorExplanationOut(
        status_label="Mixed / Transitioning",
        tone="neutral",
        simple_meaning=(
            f"The price (${price:.2f}) sits between or near its 20-day (${sma20:.2f}) and 50-day (${sma50:.2f}) averages—"
            "a sideways or testing phase."
        ),
        what_it_is=what_it_is,
    )


def explain_volume(latest_vol: int, avg_vol: int) -> IndicatorExplanationOut:
    what_it_is = (
        "Volume counts how many shares changed hands today. High volume means strong conviction behind a move; "
        "low volume means a quieter day."
    )
    ratio = latest_vol / avg_vol if avg_vol > 0 else 1.0
    pct = round((ratio - 1.0) * 100)
    if ratio >= 1.25:
        return IndicatorExplanationOut(
            status_label=f"High Activity (+{pct}% vs avg)",
            tone="positive",
            simple_meaning=(
                f"Trading volume is {pct}% above the 20-day average, meaning active investors are paying close attention."
            ),
            what_it_is=what_it_is,
        )
    if ratio <= 0.80:
        return IndicatorExplanationOut(
            status_label=f"Quiet Trading ({pct}% vs avg)",
            tone="neutral",
            simple_meaning=(
                f"Volume is {abs(pct)}% below normal. Price moves on low volume can be less reliable."
            ),
            what_it_is=what_it_is,
        )
    return IndicatorExplanationOut(
        status_label="Normal Activity",
        tone="neutral",
        simple_meaning="Volume is right in line with its 20-day average, showing steady everyday investor interest.",
        what_it_is=what_it_is,
    )


def compute_indicators_from_bars(
    bars: list[PriceBarDaily],
    *,
    include_series: bool = True,
) -> TechnicalIndicatorsOut:
    closes = [float(b.close) for b in bars]
    sma20 = calculate_sma(closes, 20)
    sma50 = calculate_sma(closes, 50)
    sma200_series = calculate_sma(closes, 200)
    rsi14 = calculate_rsi(closes, 14)
    macd_line, macd_sig, macd_hist = calculate_macd(closes)

    series = (
        [
            IndicatorSeriesPointOut(
                date=b.date,
                close=float(b.close),
                sma20=sma20[i],
                sma50=sma50[i],
                rsi14=rsi14[i],
                macd=macd_line[i],
                macd_signal=macd_sig[i],
                macd_histogram=macd_hist[i],
                volume=int(b.volume),
            )
            for i, b in enumerate(bars)
        ]
        if include_series
        else []
    )
    latest_close = closes[-1]
    recent20 = bars[-20:] if len(bars) >= 20 else bars
    avg_vol20 = int(round(sum(int(b.volume) for b in recent20) / max(1, len(recent20))))

    latest_rsi = float(rsi14[-1] if rsi14[-1] is not None else 50.0)
    latest_macd = float(macd_line[-1] if macd_line[-1] is not None else 0.0)
    latest_sig = float(macd_sig[-1] if macd_sig[-1] is not None else 0.0)
    latest_hist = float(macd_hist[-1] if macd_hist[-1] is not None else 0.0)
    latest_sma20 = float(sma20[-1] if sma20[-1] is not None else latest_close)
    latest_sma50 = float(sma50[-1] if sma50[-1] is not None else latest_close)
    _sma200_val = sma200_series[-1] if sma200_series else None
    latest_sma200 = float(_sma200_val) if _sma200_val is not None else latest_sma50
    latest_vol = int(bars[-1].volume)

    return TechnicalIndicatorsOut(
        latest_rsi14=latest_rsi,
        latest_macd=latest_macd,
        latest_macd_signal=latest_sig,
        latest_macd_histogram=latest_hist,
        latest_sma20=latest_sma20,
        latest_sma50=latest_sma50,
        latest_sma200=latest_sma200,
        latest_volume=latest_vol,
        avg_volume20=avg_vol20,
        rsi_explanation=explain_rsi(latest_rsi),
        macd_explanation=explain_macd(latest_macd, latest_sig, latest_hist),
        moving_averages_explanation=explain_moving_averages(
            latest_close, latest_sma20, latest_sma50
        ),
        volume_explanation=explain_volume(latest_vol, avg_vol20),
        series=series,
    )


SIGNAL_HORIZON_LABEL = "Medium-to-long-term view (3-6 months, up to 12 months)"

SIGNAL_SINGLE_FACTOR_NOTE = (
    "This rating is not a reaction to today's price movement. A single volatile "
    "day - up or down - does not by itself make a stock a Buy or a Sell here, and "
    "TradePilot does not issue 'strong buy / strong sell' calls from one day's "
    "move. The rating is a composite of 7 factors measured over 20 to 200 days; "
    "no single factor - not price, not RSI, not volume, not any one indicator - "
    "can determine it alone. Each factor contributes at most 1 point of the 7, "
    "and a Buy or Sell needs at least 3 factors pointing the same way (+3 / -3)."
)

SIGNAL_SHORT_TERM_NOTE = (
    "No short-term recommendation: TradePilot does not give day-trading, 1-day, "
    "or 1-4 week calls. The 1D and 5D chart views are for price information only - "
    "no rating is issued for short durations."
)

SIGNAL_DISCLAIMER = (
    "For education only - not financial advice and not a personal recommendation. "
    "This label shows what TradePilot's indicator rules (the admin's model) would do "
    "with these numbers; it is not advice to buy or sell any security. Investing "
    "involves risk, including loss of principal, and past indicator performance does "
    "not guarantee future results. Any decision and any gains or losses are solely "
    "the account holder's own responsibility. Consider speaking to a licensed "
    "financial adviser before investing."
)


SIGNAL_METHOD = (
    "How this rating is calculated: seven checks are scored, each worth -1, 0 or +1. "
    "(1) Price vs its 20-day average, (2) price vs its 50-day average, "
    "(3) price vs its 200-day average (long-term trend, only scored when at least 200 days "
    "of history are stored), (4) the 20-day average vs the 50-day average (trend alignment), "
    "(5) MACD vs its signal line, (6) the RSI (14) momentum zone (healthy 55-70 scores +1, "
    "45-55 scores 0, weak 30-45 scores -1, overbought 70 or above scores -1, and oversold "
    "below 30 scores +1 because a bounce is possible, though risky), and "
    "(7) volume confirmation (volume at least 20% above its 20-day average confirms the "
    "latest move: +1 on an up day, -1 on a down day). "
    "To stop a rating flipping on a tiny price move, the four average comparisons use a 0.5% buffer zone: values within 0.5% of each other score 0 (too close to call). "
    "The points are added up: +3 or more = BUY, +1 to +2 = WATCH (bullish-leaning), "
    "0 = HOLD, -1 to -2 = WATCH (bearish-leaning), -3 or less = SELL. "
    "Confidence = 55 + 6 x the size of the total score, capped at 95 (55 when the score is 0), "
    "so a rating backed by more agreeing indicators shows higher confidence. "
    "This is an educational summary of historical price patterns, not financial advice."
)


BUFFER_PCT = 0.5  # values within 0.5% of each other are "too close to call"


def _cmp_factor(indicator: str, reading: str, actual: float, reference: float,
                above_text: str, below_text: str, equal_text: str = "",
                use_buffer: bool = False) -> SignalFactorOut:
    if use_buffer and reference:
        gap_pct = abs(actual - reference) / abs(reference) * 100
        if gap_pct <= BUFFER_PCT:
            return SignalFactorOut(
                indicator=indicator, reading=reading, verdict="Neutral", points=0,
                explanation=(
                    f"The two values are within the {BUFFER_PCT}% buffer zone "
                    f"({gap_pct:.2f}% apart) - too close to call, so this check "
                    "scores 0 instead of flipping on a tiny cross."
                ),
            )
    if actual > reference:
        return SignalFactorOut(indicator=indicator, reading=reading, verdict="Bullish", points=1, explanation=above_text)
    if actual < reference:
        return SignalFactorOut(indicator=indicator, reading=reading, verdict="Bearish", points=-1, explanation=below_text)
    return SignalFactorOut(indicator=indicator, reading=reading, verdict="Neutral", points=0,
                           explanation=equal_text or "The two values are equal, so this check is neutral.")


def _side(actual: float, reference: float) -> int:
    """+1 above, -1 below, 0 inside the 0.5% buffer zone."""
    if not reference:
        return 0
    gap_pct = abs(actual - reference) / abs(reference) * 100
    if gap_pct <= BUFFER_PCT:
        return 0
    return 1 if actual > reference else -1


def _two_close_factor(indicator: str, sma_label: str, sma_value: float,
                      price: float, prev_close: float,
                      above_text: str, below_text: str) -> SignalFactorOut:
    """Price-vs-average check with two-close confirmation (Item 8).

    Scores only when BOTH the latest close and the previous close are on
    the same side of the average (using the current average value for both
    closes - a documented simplification). A cross that happened today
    only scores 0 until a second close confirms it.
    """
    reading = f"Price ${price:.2f} (previous close ${prev_close:.2f}) vs {sma_label} ${sma_value:.2f}"
    latest_side = _side(price, sma_value)
    if latest_side == 0:
        return _cmp_factor(indicator, reading, price, sma_value, above_text, below_text, use_buffer=True)
    prev_side = _side(prev_close, sma_value)
    if prev_side == latest_side:
        return SignalFactorOut(
            indicator=indicator, reading=reading,
            verdict="Bullish" if latest_side > 0 else "Bearish",
            points=latest_side,
            explanation=(above_text if latest_side > 0 else below_text)
            + " Both the latest and the previous close are on the same side of this average, so the move is confirmed.",
        )
    return SignalFactorOut(
        indicator=indicator, reading=reading, verdict="Neutral", points=0,
        explanation="Price crossed this average today only - a second close on the same side is needed before this counts.",
    )


def _score_factors(price: float, indicators: TechnicalIndicatorsOut,
                   bars: list[PriceBarDaily]) -> tuple[list[SignalFactorOut], int]:
    """Score the seven named indicator checks. Returns (factors, total).

    Item 8 shock protections live here so every surface (detail, summary,
    backtest) uses the same dampened scoring: two-close confirmation on
    the price-vs-average checks, shock-day volume dampening, and one-day
    RSI-jump dampening.
    """
    sma20 = indicators.latest_sma20
    sma50 = indicators.latest_sma50
    factors: list[SignalFactorOut] = []
    prev_close = float(bars[-2].close) if len(bars) >= 2 else price
    latest_close = float(bars[-1].close) if bars else price
    daily_move_pct = ((latest_close - prev_close) / prev_close * 100) if prev_close else 0.0

    factors.append(_two_close_factor(
        "Price vs 20-day average", "20-day average", sma20, price, prev_close,
        "Price is above its 20-day average - the short-term trend is up.",
        "Price is below its 20-day average - the short-term trend is down.",
    ))
    factors.append(_two_close_factor(
        "Price vs 50-day average", "50-day average", sma50, price, prev_close,
        "Price is above its 50-day average - the medium-term trend is up.",
        "Price is below its 50-day average - the medium-term trend is down.",
    ))

    if len(bars) >= 200:
        sma200 = indicators.latest_sma200
        factors.append(_two_close_factor(
            "Price vs 200-day average (long-term trend)", "200-day average", sma200, price, prev_close,
            "Price is above its 200-day average - the long-term trend is up.",
            "Price is below its 200-day average - the long-term trend is down.",
        ))
    else:
        factors.append(SignalFactorOut(
            indicator="Price vs 200-day average (long-term trend)",
            reading=f"Only {len(bars)} days of history stored (200 needed)",
            verdict="Neutral", points=0,
            explanation="Needs 200 days of history - not enough stored data yet, so this factor is not scored.",
        ))

    # Trend alignment, with the same two-bar confirmation using the
    # per-point SMA values from the computed series when available.
    series = getattr(indicators, "series", None) or []
    align_reading = f"20-day average ${sma20:.2f} vs 50-day average ${sma50:.2f}"
    latest_align_side = _side(sma20, sma50)
    prev_align_side: int | None = None
    if len(series) >= 2:
        prev_pt = series[-2]
        if getattr(prev_pt, "sma20", None) is not None and getattr(prev_pt, "sma50", None) is not None:
            prev_align_side = _side(float(prev_pt.sma20), float(prev_pt.sma50))
    if latest_align_side == 0:
        factors.append(_cmp_factor(
            "20-day vs 50-day average (trend alignment)", align_reading, sma20, sma50,
            "The 20-day average is above the 50-day average - shorter-term momentum is stronger than the medium-term trend.",
            "The 20-day average is below the 50-day average - shorter-term momentum is weaker than the medium-term trend.",
            use_buffer=True,
        ))
    elif prev_align_side is not None and prev_align_side != latest_align_side:
        factors.append(SignalFactorOut(
            indicator="20-day vs 50-day average (trend alignment)", reading=align_reading,
            verdict="Neutral", points=0,
            explanation="The 20/50 alignment flipped only on the latest bar - a second day on the same side is needed before this counts.",
        ))
    else:
        factors.append(SignalFactorOut(
            indicator="20-day vs 50-day average (trend alignment)", reading=align_reading,
            verdict="Bullish" if latest_align_side > 0 else "Bearish",
            points=latest_align_side,
            explanation=(
                "The 20-day average is above the 50-day average - shorter-term momentum is stronger than the medium-term trend."
                if latest_align_side > 0 else
                "The 20-day average is below the 50-day average - shorter-term momentum is weaker than the medium-term trend."
            ),
        ))

    factors.append(_cmp_factor(
        "MACD vs its signal line",
        f"MACD {indicators.latest_macd:.2f} vs signal line {indicators.latest_macd_signal:.2f}",
        indicators.latest_macd, indicators.latest_macd_signal,
        "MACD is above its signal line - momentum is rising.",
        "MACD is below its signal line - momentum is falling.",
    ))

    rsi = indicators.latest_rsi14
    if 55 <= rsi < 70:
        rsi_factor = SignalFactorOut(indicator="RSI (14) momentum zone", reading=f"RSI is {rsi:.1f} (healthy zone, 55-70)",
                                     verdict="Bullish", points=1,
                                     explanation="RSI shows healthy momentum - buyers are in control without the price being overbought.")
    elif 45 <= rsi < 55:
        rsi_factor = SignalFactorOut(indicator="RSI (14) momentum zone", reading=f"RSI is {rsi:.1f} (neutral zone, 45-55)",
                                     verdict="Neutral", points=0,
                                     explanation="RSI is in the middle of its range - neither buyers nor sellers are clearly in control.")
    elif 30 <= rsi < 45:
        rsi_factor = SignalFactorOut(indicator="RSI (14) momentum zone", reading=f"RSI is {rsi:.1f} (weak zone, 30-45)",
                                     verdict="Bearish", points=-1,
                                     explanation="RSI shows weak momentum - sellers have had the upper hand recently.")
    elif rsi >= 70:
        rsi_factor = SignalFactorOut(indicator="RSI (14) momentum zone", reading=f"RSI is {rsi:.1f} (overbought, 70 or above)",
                                     verdict="Bearish", points=-1,
                                     explanation="RSI is overbought - price may be overheated after rising quickly, so extra caution is warranted.")
    else:
        rsi_factor = SignalFactorOut(indicator="RSI (14) momentum zone", reading=f"RSI is {rsi:.1f} (oversold, below 30)",
                                     verdict="Bullish", points=1,
                                     explanation="RSI is oversold - possible bounce, but risky: the price has fallen hard and could keep falling.")
    # Item 8: one-day RSI-jump dampening
    rsi_series = [pt.rsi14 for pt in series if getattr(pt, "rsi14", None) is not None]
    if len(rsi_series) >= 2:
        rsi_jump = float(rsi_series[-1]) - float(rsi_series[-2])
        if abs(rsi_jump) >= 15:
            rsi_factor = SignalFactorOut(
                indicator="RSI (14) momentum zone",
                reading=f"RSI is {rsi:.1f} (moved {rsi_jump:+.1f} points in one day)",
                verdict="Neutral", points=0,
                explanation=f"RSI jumped {abs(rsi_jump):.1f} points in one day - waiting for it to settle before scoring momentum.",
            )
    factors.append(rsi_factor)

    latest_vol = indicators.latest_volume
    avg_vol = indicators.avg_volume20
    if abs(daily_move_pct) >= 5:
        # Item 8: shock-day volume dampening
        vol_factor = SignalFactorOut(
            indicator="Volume confirmation",
            reading=f"Latest volume {latest_vol:,} on a {daily_move_pct:+.1f}% day (20-day average {avg_vol:,})",
            verdict="Neutral", points=0,
            explanation="Volume spiked on an extreme-move day - shock volume is not treated as confirmation.",
        )
    elif avg_vol > 0 and latest_vol >= 1.2 * avg_vol and latest_close >= prev_close:
        vol_factor = SignalFactorOut(indicator="Volume confirmation",
                                     reading=f"Latest volume {latest_vol:,} is at least 20% above the 20-day average {avg_vol:,}, on an up day",
                                     verdict="Bullish", points=1,
                                     explanation="High volume on an up day confirms the move - many investors participated.")
    elif avg_vol > 0 and latest_vol >= 1.2 * avg_vol and latest_close < prev_close:
        vol_factor = SignalFactorOut(indicator="Volume confirmation",
                                     reading=f"Latest volume {latest_vol:,} is at least 20% above the 20-day average {avg_vol:,}, on a down day",
                                     verdict="Bearish", points=-1,
                                     explanation="High volume on a down day confirms selling pressure - many investors participated in the drop.")
    else:
        vol_factor = SignalFactorOut(indicator="Volume confirmation",
                                     reading=f"Latest volume {latest_vol:,} vs 20-day average {avg_vol:,}",
                                     verdict="Neutral", points=0,
                                     explanation="Volume is near its 20-day average / does not confirm a move, so it adds no score.")
    factors.append(vol_factor)

    total = sum(f.points for f in factors)
    return factors, total


def _signal_for_total(total: int) -> tuple[str, str]:
    if total >= 3:
        return "BUY", "Bullish"
    if total >= 1:
        return "WATCH", "Bullish"
    if total == 0:
        return "HOLD", "Neutral"
    if total >= -2:
        return "WATCH", "Bearish"
    return "SELL", "Bearish"


def _confidence_for_total(total: int) -> int:
    if total == 0:
        return 55
    return min(95, 55 + 6 * abs(total))


def derive_signal_breakdown(price: float, indicators: TechnicalIndicatorsOut,
                            bars: list[PriceBarDaily],
                            latest_bar_date=None,
                            market_shock: bool = False,
                            market_move_pct: float | None = None,
                            with_shock_hold: bool = True) -> SignalBreakdownOut:
    """Transparent scoring behind the Buy/Sell/Hold/Watch rating.

    Item 8 shock hold: on a shock day (|daily move| >= 7%, or a broad
    market shock passed in by the caller) the displayed signal does NOT
    change on that single day. Without snapshot context here, the
    provisional displayed signal is WATCH; the snapshot enrichment in
    market_service replaces it with the previous day's rating when one
    exists. Callers that must use the plain mapping (summary/dashboard,
    backtest) pass with_shock_hold=False.
    """
    factors, total = _score_factors(price, indicators, bars)
    raw_signal, raw_bias = _signal_for_total(total)
    max_score = 7 if len(bars) >= 200 else 6
    bar_date = latest_bar_date or (bars[-1].date if bars else None)

    daily_move_pct = 0.0
    if len(bars) >= 2 and float(bars[-2].close):
        daily_move_pct = (float(bars[-1].close) - float(bars[-2].close)) / float(bars[-2].close) * 100
    is_shock_day = abs(daily_move_pct) >= 7 or bool(market_shock)

    signal, trend_bias = raw_signal, raw_bias
    shock_note: str | None = None
    if is_shock_day:
        market_part = ""
        if market_move_pct is not None:
            market_part = (
                f", with the broad market {'up' if market_move_pct >= 0 else 'down'} "
                f"~{abs(market_move_pct):.1f}% (SPY/QQQ)"
            )
        shock_note = (
            f"Extreme one-day move ({daily_move_pct:+.1f}% today{market_part}). "
            "Ratings do not change on a single shock day - the new score "
            f"({raw_signal} {total:+d}) is provisional and must hold through "
            "the next trading day to take effect."
        )
        if with_shock_hold:
            signal = "WATCH"
            trend_bias = "Bullish" if total > 0 else "Bearish" if total < 0 else "Neutral"
        else:
            shock_note = None

    # Item 12: sudden-fall metrics. A sharp decline is made VISIBLE here;
    # the rating itself still only steps down over confirmed daily closes
    # (BUY -> WATCH -> HOLD -> WATCH -> SELL) as factors switch off.
    five_day_return_percent: float | None = None
    if len(bars) >= 6 and float(bars[-6].close):
        five_day_return_percent = round(
            (float(bars[-1].close) / float(bars[-6].close) - 1) * 100, 2
        )
    drawdown_from_20d_high_percent: float | None = None
    if len(bars) >= 20:
        high20 = max(float(b.close) for b in bars[-20:])
        if high20:
            drawdown_from_20d_high_percent = round(
                (float(bars[-1].close) / high20 - 1) * 100, 2
            )
    decline_note: str | None = None
    decline_triggered = (
        (five_day_return_percent is not None and five_day_return_percent <= -8)
        or (
            drawdown_from_20d_high_percent is not None
            and drawdown_from_20d_high_percent <= -10
        )
    )
    if decline_triggered:
        facts = []
        if five_day_return_percent is not None and five_day_return_percent <= -8:
            facts.append(
                f"down {abs(five_day_return_percent):.1f}% in the last 5 trading days"
            )
        if (
            drawdown_from_20d_high_percent is not None
            and drawdown_from_20d_high_percent <= -10
        ):
            facts.append(
                f"down {abs(drawdown_from_20d_high_percent):.1f}% from its 20-day high"
            )
        decline_note = (
            "Sharp decline in progress: this stock is "
            + " (".join(facts)
            + ("). " if len(facts) > 1 else ". ")
            + "The medium-to-long-term rating does NOT reverse on one fall - it steps "
            "down over confirmed daily closes (Buy -> Watch -> Hold -> Sell) as the "
            "factors switch off one by one, and the risk level rises with volatility. "
            "If the fall is a single extreme day, the shock-day hold applies and the "
            "new score stays provisional. This app recalculates once per trading day "
            "from closing prices - it is not an intraday monitor and it does not place "
            "stop-loss or sell orders; any stop-loss is the account holder's own "
            "decision with their broker."
        )

    horizon_detail = (
        "The checks behind this rating look back from about 1 month (the 20-day "
        "average) to about 10 months (the 200-day average). The rating is meant "
        "to be judged over a MINIMUM of about 3 months, and it typically plays "
        "out over 3-6 months - up to 12 months when the long-term (200-day) "
        "trend is the dominant factor. Day-to-day and week-to-week moves are "
        "intentionally ignored by this system."
        + (f" It is calculated from daily price bars up to {bar_date}." if bar_date else "")
    )
    if raw_signal in ("WATCH", "HOLD"):
        horizon_detail += (
            " Because this rating is not a clear buy or sell, it is worth "
            "re-checking weekly, or sooner if the score changes by 2+ points."
        )
    risk_level, avg_daily_move_percent = _risk_from_bars(bars)
    if avg_daily_move_percent is not None:
        risk_note = (
            f"Risk is measured, not guessed: over the last 25 trading days this "
            f"stock moved {avg_daily_move_percent:.2f}% per day on average. Bands: "
            f"under 0.85% a day = Low, 0.85-1.20% = Moderate, 1.20-1.70% = Elevated, "
            f"1.70% or more = High. Risk does not change the Buy/Sell score - it "
            f"describes how violently the price swings, so the same rating on a "
            f"High-risk stock is a very different decision from the same rating on "
            f"a Low-risk stock."
        )
    else:
        risk_note = (
            "Risk is measured from the average daily price swing over the last "
            "25 trading days; there is not enough history stored yet to measure "
            "it for this stock. Risk does not change the Buy/Sell score."
        )
    return SignalBreakdownOut(
        total_score=total,
        min_score=-max_score,
        max_score=max_score,
        signal=signal,  # type: ignore[arg-type]
        trend_bias=trend_bias,  # type: ignore[arg-type]
        confidence_score=_confidence_for_total(total),
        method=SIGNAL_METHOD,
        horizon_label=SIGNAL_HORIZON_LABEL,
        horizon_detail=horizon_detail,
        disclaimer=SIGNAL_DISCLAIMER,
        short_term_note=SIGNAL_SHORT_TERM_NOTE,
        single_factor_note=SIGNAL_SINGLE_FACTOR_NOTE,
        raw_signal=raw_signal,
        is_shock_day=is_shock_day,
        shock_note=shock_note,
        five_day_return_percent=five_day_return_percent,
        drawdown_from_20d_high_percent=drawdown_from_20d_high_percent,
        decline_note=decline_note,
        risk_level=risk_level,
        avg_daily_move_percent=avg_daily_move_percent,
        risk_note=risk_note,
        factors=factors,
    )


def _risk_from_bars(bars: list[PriceBarDaily]) -> tuple[str, float | None]:
    """Risk band from the average absolute daily move over the last
    25 trading days. Returns (band, measured percent or None)."""
    recent = bars[-25:]
    if len(recent) < 2:
        return "Low", None
    daily_returns = [
        abs(recent[i].close - recent[i - 1].close) / max(0.01, recent[i - 1].close)
        for i in range(1, len(recent))
    ]
    avg_abs_move = sum(daily_returns) / max(1, len(daily_returns))
    if avg_abs_move >= 0.017:
        risk_level = "High"
    elif avg_abs_move >= 0.012:
        risk_level = "Elevated"
    elif avg_abs_move >= 0.0085:
        risk_level = "Moderate"
    else:
        risk_level = "Low"
    return risk_level, round(avg_abs_move * 100, 2)


def derive_signal_and_risk(
    price: float,
    indicators: TechnicalIndicatorsOut,
    bars: list[PriceBarDaily],
) -> tuple[str, str, int, str]:
    """Compute beginner signal (BUY/HOLD/WATCH/SELL), trend bias, confidence score, and risk level.

    The signal, bias and confidence all come from the transparent scoring in
    derive_signal_breakdown so every surface shows the same rating.
    """
    risk_level, _avg_move = _risk_from_bars(bars)

    breakdown = derive_signal_breakdown(price, indicators, bars, with_shock_hold=False)
    return breakdown.signal, breakdown.trend_bias, breakdown.confidence_score, risk_level


def derive_beginner_one_liner(
    ticker: str,
    price: float,
    indicators: TechnicalIndicatorsOut,
    signal: str,
    trend_bias: str,
) -> str:
    """One-line summary generated from the actually-computed indicators."""
    rsi = indicators.latest_rsi14
    sma20 = indicators.latest_sma20
    sma50 = indicators.latest_sma50
    trend = (
        "trading above both its 20-day and 50-day averages"
        if price > sma20 and price > sma50
        else "trading below both its 20-day and 50-day averages"
        if price < sma20 and price < sma50
        else "trading between its 20-day and 50-day averages"
    )
    return (
        f"{ticker} is {trend}, with RSI at {rsi:.1f}. "
        f"Current computed signal: {signal} ({trend_bias})."
    )


def derive_ai_summary(
    name: str,
    ticker: str,
    price: float,
    indicators: TechnicalIndicatorsOut,
    signal: str,
    trend_bias: str,
    risk_level: str,
) -> str:
    """Multi-sentence summary generated from computed indicators only."""
    rsi = indicators.latest_rsi14
    macd = indicators.latest_macd
    macd_sig = indicators.latest_macd_signal
    sma20 = indicators.latest_sma20
    sma50 = indicators.latest_sma50
    macd_text = "above" if macd >= macd_sig else "below"
    return (
        f"{name} ({ticker}) last closed at ${price:.2f}. The price is "
        f"{'above' if price >= sma20 else 'below'} its 20-day average (${sma20:.2f}) and "
        f"{'above' if price >= sma50 else 'below'} its 50-day average (${sma50:.2f}). "
        f"RSI (14) is {rsi:.1f} ({indicators.rsi_explanation.status_label}), and MACD ({macd:.2f}) is "
        f"{macd_text} its signal line ({macd_sig:.2f}). Together these computed indicators give a "
        f"{signal} signal with a {trend_bias} bias and {risk_level} risk. "
        "This is educational analysis of historical price data, not financial advice."
    )


def derive_key_points(price: float, indicators: TechnicalIndicatorsOut) -> list[str]:
    """Factual positive signals - only statements that are actually true."""
    points: list[str] = []
    if price > indicators.latest_sma20:
        points.append(f"Price (${price:.2f}) is above the 20-day average (${indicators.latest_sma20:.2f}).")
    if price > indicators.latest_sma50:
        points.append(f"Price (${price:.2f}) is above the 50-day average (${indicators.latest_sma50:.2f}).")
    if indicators.latest_sma20 > indicators.latest_sma50:
        points.append("The 20-day average is above the 50-day average (short-term trend stronger than medium-term).")
    if indicators.latest_macd >= indicators.latest_macd_signal:
        points.append(f"MACD ({indicators.latest_macd:.2f}) is at or above its signal line ({indicators.latest_macd_signal:.2f}).")
    if 50 <= indicators.latest_rsi14 < 70:
        points.append(f"RSI ({indicators.latest_rsi14:.1f}) is in a positive zone without being overbought (below 70).")
    if indicators.latest_volume > indicators.avg_volume20:
        points.append("Latest volume is above its 20-day average, showing active participation in the move.")
    return points


def derive_risk_warnings(
    price: float,
    indicators: TechnicalIndicatorsOut,
    bars: list[PriceBarDaily],
    risk_level: str,
) -> list[str]:
    """Factual risk warnings derived from computed indicators and volatility."""
    warnings: list[str] = []
    if indicators.latest_rsi14 >= 70:
        warnings.append(
            f"RSI is {indicators.latest_rsi14:.1f} (above 70): the stock has risen quickly and short-term pullback risk is higher."
        )
    if indicators.latest_rsi14 <= 35:
        warnings.append(
            f"RSI is {indicators.latest_rsi14:.1f} (below 35): selling pressure has been heavy and the trend is weak."
        )
    if price < indicators.latest_sma50:
        warnings.append(
            f"Price (${price:.2f}) is below the 50-day average (${indicators.latest_sma50:.2f}), so the medium-term trend is not yet positive."
        )
    if indicators.latest_macd < indicators.latest_macd_signal:
        warnings.append("MACD is below its signal line, meaning momentum is currently weakening.")
    if risk_level in ("Elevated", "High"):
        warnings.append(
            f"Measured day-to-day price swings put this stock in the {risk_level} risk band - position sizing matters more here."
        )
    recent = bars[-2:] if len(bars) >= 2 else bars
    if len(recent) == 2 and recent[0].close:
        day_move = abs(recent[1].close - recent[0].close) / recent[0].close * 100
        if day_move >= 3:
            warnings.append(f"The latest session moved {day_move:.1f}%, a large single-day move.")
    if not warnings:
        warnings.append("No indicator-based warning is currently triggered; normal market risk still applies to any single stock.")
    return warnings


def derive_opportunities(
    price: float,
    indicators: TechnicalIndicatorsOut,
    signal: str,
) -> list:
    """Entry/watch scenarios whose trigger levels are the real computed averages."""
    from app.schemas import OpportunityScenarioOut

    sma20 = indicators.latest_sma20
    sma50 = indicators.latest_sma50
    rsi = indicators.latest_rsi14
    scenarios = []
    if signal == "BUY":
        scenarios.append(OpportunityScenarioOut(
            type="Buying Opportunity",
            title="Trend-following entry zone",
            description="The computed signal is BUY: price is above its key averages with supportive momentum. Beginners often split purchases into smaller steps instead of buying all at once.",
            trigger_price_range=f"While price holds above the 20-day average (${sma20:.2f})",
        ))
    if price > sma20:
        scenarios.append(OpportunityScenarioOut(
            type="Patience Zone",
            title="Watch for a pullback toward the 20-day average",
            description="If the price dips toward the 20-day average and holds there, that level has acted as short-term support in the stored history.",
            trigger_price_range=f"Near ${sma20:.2f} (20-day average)",
        ))
    if price < sma20:
        scenarios.append(OpportunityScenarioOut(
            type="Watch Zone",
            title="Wait for a reclaim of the 20-day average",
            description="The price is below its 20-day average. A move back above that level, with RSI improving, would be the first sign the short-term trend is repairing.",
            trigger_price_range=f"Above ${sma20:.2f} (20-day average)",
        ))
    if price < sma50:
        scenarios.append(OpportunityScenarioOut(
            type="Watch Zone",
            title="Medium-term trend check at the 50-day average",
            description="The 50-day average is the medium-term line in the sand. Beginners usually wait for evidence the price can hold above it before treating the trend as positive.",
            trigger_price_range=f"Above ${sma50:.2f} (50-day average)",
        ))
    if rsi >= 70:
        scenarios.append(OpportunityScenarioOut(
            type="Patience Zone",
            title="Avoid chasing an overbought RSI",
            description="RSI is above 70. Waiting for momentum to cool usually offers calmer entry prices than buying into a spike.",
            trigger_price_range="RSI back below 70",
        ))
    return scenarios


def generate_assistant_answer(
    profile: StockProfile,
    price: float,
    change_percent: float,
    signal: str,
    trend_bias: str,
    risk_level: str,
    indicators: TechnicalIndicatorsOut,
    question: str,
    risk_warnings: list[str] | None = None,
) -> str:
    """Beginner-friendly answers generated from computed indicators only."""
    q = question.lower()
    rsi = indicators.latest_rsi14
    sma20 = indicators.latest_sma20
    sma50 = indicators.latest_sma50
    macd = indicators.latest_macd
    macd_sig = indicators.latest_macd_signal

    if any(k in q for k in ("buy", "right now", "enter")):
        if signal == "BUY":
            return (
                f"For {profile.name} ({profile.ticker}), the computed signal is {signal} ({trend_bias}). "
                f"Price (${price:.2f}) is holding above its 20-day average (${sma20:.2f}) and RSI is {rsi:.1f}, "
                "which shows steady positive momentum. Beginners often split purchases into smaller steps rather than buying all at once. "
                "Note: educational analysis only, not financial advice."
            )
        if signal == "WATCH":
            return (
                f"{profile.ticker} currently shows a WATCH signal ({trend_bias}). With RSI at {rsi:.1f}, "
                "buying right after a run-up increases short-term pullback risk. Patient beginners often wait for a calmer dip "
                f"near the 20-day average (${sma20:.2f})."
            )
        if signal == "HOLD":
            return (
                f"{profile.ticker} has a HOLD / Neutral signal with RSI at {rsi:.1f}. Momentum is resting sideways - there is no urgent "
                f"reason to panic-sell, and new buyers can wait for a clean move above ${sma20:.2f}."
            )
        return (
            f"{profile.ticker} carries a SELL / Caution signal ({trend_bias}). Price (${price:.2f}) sits below "
            f"its 20-day (${sma20:.2f}) and 50-day (${sma50:.2f}) averages. Beginners generally avoid catching a falling trend until "
            "the price climbs back above its 20-day average."
        )

    if any(k in q for k in ("risk", "safe", "warning")):
        warnings = " ".join(risk_warnings or [])
        return (
            f"{profile.ticker} is rated {risk_level} Risk based on its measured price swings. Key warnings: {warnings} "
            "A good beginner habit is keeping higher-volatility stocks as a smaller slice of a diversified portfolio."
        )

    if any(k in q for k in ("30 second", "summary", "chart", "explain")):
        macd_pos = "above" if macd >= macd_sig else "below"
        return (
            f"{profile.ticker} in 30 seconds: Latest stored close is ${price:.2f} ({change_percent:+.2f}% vs the previous close). "
            f"Signal is {signal} ({trend_bias}), RSI is {rsi:.1f}, and MACD ({macd:.2f}) is {macd_pos} "
            f"its signal line ({macd_sig:.2f}). The 20-day average is ${sma20:.2f} and the 50-day average is ${sma50:.2f}."
        )

    if any(k in q for k in ("portfolio", "diversif", "fit")):
        return (
            f"{profile.name} is in the {profile.sector} sector with {risk_level} Risk and a {profile.dividend_yield} "
            "dividend yield (provider fundamentals). Beginners typically balance growth stocks with defensive sectors like consumer staples or healthcare."
        )

    return (
        f"Analysis for {profile.name} ({profile.ticker}): Signal is {signal} ({trend_bias}) with {risk_level} Risk. "
        f"Price ${price:.2f} vs 20-day average ${sma20:.2f} and 50-day average ${sma50:.2f}; RSI {rsi:.1f}; "
        f"MACD {macd:.2f} vs signal {macd_sig:.2f}. Ask me about buying, risk, or a 30-second summary for more detail."
    )
