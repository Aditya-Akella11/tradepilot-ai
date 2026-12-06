import pytest

from app.services.price_stance import compute_price_stance


MATRIX = [
    ("BUY", "Bullish", "ahead", "Hold",
     "The model rates this a buy and your price is already in profit. The model would hold and let the position run."),
    ("BUY", "Bullish", "even", "Hold",
     "The model rates this a buy and you're about even. The model would hold here; whether to add is a personal decision."),
    ("BUY", "Bullish", "behind", "Hold",
     "You're behind on your price, but the model rates this a buy. The model would hold rather than sell into weakness."),
    ("WATCH", "Bullish", "ahead", "Hold",
     "The model is mildly positive and you're ahead. The model would hold, but wouldn't add at higher prices without stronger confirmation."),
    ("WATCH", "Bullish", "even", "Watch",
     "The model is mildly positive at your price. The model would watch for the trend to confirm before acting."),
    ("WATCH", "Bullish", "behind", "Hold",
     "You're behind, and the model is only mildly positive. The model would hold and watch for confirmation rather than add now."),
    ("HOLD", "Neutral", "ahead", "Hold",
     "You're ahead and the model is neutral. The model would simply hold; nothing is signalled either way."),
    ("HOLD", "Neutral", "even", "Hold",
     "At your price the model is neutral. The model would hold and wait for a clearer signal."),
    ("HOLD", "Neutral", "behind", "Hold",
     "You're behind and the model is neutral. The model would hold, but there is no positive signal to add more."),
    ("WATCH", "Bearish", "ahead", "Hold",
     "You're ahead, but the model is turning negative. The model would protect the gain and watch closely rather than hold blindly."),
    ("WATCH", "Bearish", "even", "Watch",
     "The model is mildly negative at your price. The model would lean towards reducing, and would not add."),
    ("WATCH", "Bearish", "behind", "Watch",
     "You're behind and the model is mildly negative. The model would watch for further weakness rather than add."),
    ("SELL", "Bearish", "ahead", "Sell",
     "You're ahead, but the model rates this a sell. The model would exit with the gain rather than risk giving it back."),
    ("SELL", "Bearish", "even", "Sell",
     "At your price the model rates this a sell. The model would exit rather than wait."),
    ("SELL", "Bearish", "behind", "Sell",
     "You're behind and the model rates this a sell. The model would exit rather than wait for a recovery that is not being signalled."),
]


@pytest.mark.parametrize(
    ("signal", "outlook", "band", "headline", "explanation"),
    MATRIX,
)
def test_price_stance_matches_every_rating_and_position_band(
    signal, outlook, band, headline, explanation
):
    latest_close = {"ahead": 103, "even": 102.9, "behind": 97}[band]

    stance = compute_price_stance(
        signal=signal,
        outlook=outlook,
        latest_close=latest_close,
        buy_price=100,
        risk_level="Low",
        five_day_change_percent=0,
        rating_held_by_shock=False,
    )

    assert stance.position_band == band
    assert stance.stance_headline == headline
    assert stance.stance_explanation == explanation
    assert stance.stance_headline in {"Hold", "Watch", "Sell"}


def test_price_stance_uses_exact_three_percent_band_boundaries():
    ahead = compute_price_stance(
        "BUY", "Bullish", 103, 100, "Low", 0, False
    )
    behind = compute_price_stance(
        "BUY", "Bullish", 97, 100, "Low", 0, False
    )
    almost_ahead = compute_price_stance(
        "BUY", "Bullish", 102.9, 100, "Low", 0, False
    )

    assert ahead.position_band == "ahead"
    assert behind.position_band == "behind"
    assert almost_ahead.position_band == "even"


def test_price_stance_reasons_only_include_applicable_conditions():
    ordinary = compute_price_stance(
        "SELL", "Bearish", 87.6, 100, "Moderate", -7.9, False
    )
    elevated = compute_price_stance(
        "SELL", "Bearish", 87.6, 100, "Elevated", -8, False,
        avg_daily_move_percent=1.6,
    )
    shock = compute_price_stance(
        "SELL", "Bearish", 87.6, 100, "High", -9.2, True,
        avg_daily_move_percent=2.1,
    )

    assert ordinary.reasons == [
        "Model rating is SELL",
        "You're -12.4% behind your buy price",
    ]
    assert elevated.reasons == [
        "Model rating is SELL",
        "You're -12.4% behind your buy price",
        "Elevated risk - 1.6% average daily move",
        "Down 8.0% in the last 5 days",
    ]
    assert shock.reasons == [
        "Model rating is SELL",
        "You're -12.4% behind your buy price",
        "High risk - 2.1% average daily move",
        "Down 9.2% in the last 5 days",
        "Rating held - shock day; the new score is provisional",
    ]


def test_price_stance_returns_none_without_a_buy_price():
    assert compute_price_stance(
        "BUY", "Bullish", 100, None, "Low", 0, False
    ) is None


def test_price_stance_returns_mode_specific_position_line_and_sma200_note():
    bought = compute_price_stance(
        "BUY", "Bullish", 105, 100, "Low", 0, False,
        mode="bought", sma200=95,
    )
    considering = compute_price_stance(
        "BUY", "Bullish", 100, 110, "Low", 0, False,
        mode="considering", sma200=105,
    )
    no_sma200 = compute_price_stance(
        "BUY", "Bullish", 105, 100, "Low", 0, False,
        mode="bought", sma200=None,
    )

    assert bought.position_line == "You're ahead +5.0% on your price"
    assert bought.trend_note == (
        "Your price is above the 200-day average - in line with the long-term trend."
    )
    assert considering.position_line == "That price is 10.0% above the latest close"
    assert considering.trend_note == (
        "Your price is above the 200-day average - in line with the long-term trend."
    )
    assert no_sma200.trend_note == ""


def test_price_stance_position_line_handles_even_and_below_sma200():
    stance = compute_price_stance(
        "HOLD", "Neutral", 101, 100, "Low", 0, False,
        mode="bought", sma200=105,
    )

    assert stance.position_line == "You're about even with your price"
    assert stance.trend_note == (
        "Your price is below the 200-day average - against the long-term trend."
    )


@pytest.mark.parametrize("price", [0, -1, float("nan"), float("inf")])
def test_price_stance_rejects_invalid_prices(price):
    with pytest.raises(ValueError):
        compute_price_stance(
            "BUY", "Bullish", 100, price, "Low", 0, False
        )
