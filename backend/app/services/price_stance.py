import math
from typing import Literal

from app.schemas import PriceStanceOut


STANCE_MATRIX = {
    ("BUY", "ahead"): (
        "Hold",
        "The model rates this a buy and your price is already in profit. The model would hold and let the position run.",
    ),
    ("BUY", "even"): (
        "Hold",
        "The model rates this a buy and you're about even. The model would hold here; whether to add is a personal decision.",
    ),
    ("BUY", "behind"): (
        "Hold",
        "You're behind on your price, but the model rates this a buy. The model would hold rather than sell into weakness.",
    ),
    ("WATCH_BULLISH", "ahead"): (
        "Hold",
        "The model is mildly positive and you're ahead. The model would hold, but wouldn't add at higher prices without stronger confirmation.",
    ),
    ("WATCH_BULLISH", "even"): (
        "Watch",
        "The model is mildly positive at your price. The model would watch for the trend to confirm before acting.",
    ),
    ("WATCH_BULLISH", "behind"): (
        "Hold",
        "You're behind, and the model is only mildly positive. The model would hold and watch for confirmation rather than add now.",
    ),
    ("HOLD", "ahead"): (
        "Hold",
        "You're ahead and the model is neutral. The model would simply hold; nothing is signalled either way.",
    ),
    ("HOLD", "even"): (
        "Hold",
        "At your price the model is neutral. The model would hold and wait for a clearer signal.",
    ),
    ("HOLD", "behind"): (
        "Hold",
        "You're behind and the model is neutral. The model would hold, but there is no positive signal to add more.",
    ),
    ("WATCH_BEARISH", "ahead"): (
        "Hold",
        "You're ahead, but the model is turning negative. The model would protect the gain and watch closely rather than hold blindly.",
    ),
    ("WATCH_BEARISH", "even"): (
        "Watch",
        "The model is mildly negative at your price. The model would lean towards reducing, and would not add.",
    ),
    ("WATCH_BEARISH", "behind"): (
        "Watch",
        "You're behind and the model is mildly negative. The model would watch for further weakness rather than add.",
    ),
    ("SELL", "ahead"): (
        "Sell",
        "You're ahead, but the model rates this a sell. The model would exit with the gain rather than risk giving it back.",
    ),
    ("SELL", "even"): (
        "Sell",
        "At your price the model rates this a sell. The model would exit rather than wait.",
    ),
    ("SELL", "behind"): (
        "Sell",
        "You're behind and the model rates this a sell. The model would exit rather than wait for a recovery that is not being signalled.",
    ),
}


def compute_price_stance(
    signal: str,
    outlook: str,
    latest_close: float,
    buy_price: float | None,
    risk_level: str,
    five_day_change_percent: float | None,
    rating_held_by_shock: bool,
    avg_daily_move_percent: float | None = None,
    mode: Literal["bought", "considering"] = "bought",
    sma200: float | None = None,
) -> PriceStanceOut | None:
    if buy_price is None:
        return None
    if (
        not math.isfinite(buy_price)
        or not math.isfinite(latest_close)
        or buy_price <= 0
        or latest_close <= 0
    ):
        raise ValueError("buy_price and latest_close must be greater than zero")

    raw_pnl_percent = (latest_close - buy_price) / buy_price * 100
    pnl_percent = raw_pnl_percent
    position_band = (
        "ahead" if raw_pnl_percent >= 3
        else "behind" if raw_pnl_percent <= -3
        else "even"
    )
    if mode == "bought":
        if position_band == "ahead":
            position_line = f"You're ahead +{pnl_percent:.1f}% on your price"
        elif position_band == "behind":
            position_line = f"You're behind {pnl_percent:.1f}% on your price"
        else:
            position_line = "You're about even with your price"
    elif buy_price < latest_close:
        price_gap_percent = (latest_close - buy_price) / latest_close * 100
        position_line = (
            f"That price is {price_gap_percent:.1f}% below the latest close"
        )
    elif buy_price > latest_close:
        price_gap_percent = (buy_price - latest_close) / latest_close * 100
        position_line = (
            f"That price is {price_gap_percent:.1f}% above the latest close"
        )
    else:
        position_line = "That price is about the latest close"

    trend_note = ""
    if sma200 is not None:
        if buy_price > sma200:
            trend_note = (
                "Your price is above the 200-day average - in line with the "
                "long-term trend."
            )
        elif buy_price < sma200:
            trend_note = (
                "Your price is below the 200-day average - against the "
                "long-term trend."
            )
    if signal == "WATCH":
        rating = (
            "WATCH_BEARISH" if outlook == "Bearish"
            else "WATCH_BULLISH" if outlook == "Bullish"
            else "HOLD"
        )
    else:
        rating = signal
    headline, explanation = STANCE_MATRIX[(rating, position_band)]

    if position_band == "ahead":
        pnl_reason = f"You're +{pnl_percent:.1f}% ahead of your buy price"
    elif position_band == "behind":
        pnl_reason = f"You're {pnl_percent:.1f}% behind your buy price"
    else:
        pnl_reason = f"You're about even with your buy price ({pnl_percent:+.1f}%)"
    reasons = [f"Model rating is {signal}", pnl_reason]

    if risk_level in {"Elevated", "High"}:
        risk_reason = f"{risk_level} risk"
        if avg_daily_move_percent is not None:
            risk_reason += f" - {avg_daily_move_percent:.1f}% average daily move"
        reasons.append(risk_reason)
    if five_day_change_percent is not None and five_day_change_percent <= -8:
        reasons.append(f"Down {abs(five_day_change_percent):.1f}% in the last 5 days")
    if rating_held_by_shock:
        reasons.append("Rating held - shock day; the new score is provisional")

    return PriceStanceOut(
        position_band=position_band,
        pnl_percent=pnl_percent,
        stance_headline=headline,
        stance_explanation=explanation,
        reasons=reasons,
        position_line=position_line,
        trend_note=trend_note,
    )
