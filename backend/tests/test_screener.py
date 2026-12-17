from datetime import date, timedelta

from sqlalchemy import delete, func, select

from app.models import ApiFetchLog, PriceBarDaily, SignalSnapshot, StockProfile
from app.services import screener_service
from app.services.read_cache import market_read_cache


def _signup(client):
    response = client.post(
        "/api/auth/signup",
        json={"email": "screener@beta.example", "password": "Password123!"},
    )
    assert response.status_code == 201


def _business_days(count: int) -> list[date]:
    result = []
    current = date(2025, 1, 1)
    while len(result) < count:
        if current.weekday() < 5:
            result.append(current)
        current += timedelta(days=1)
    return result


def _seed_screener_stocks(db_session_factory):
    stocks = [
        ("ALP", "Alpha Technology", "Technology", 150.0, 220, lambda i: 100 + i * 0.5, 100_000),
        ("BET", "Beta Health", "Healthcare", 50.0, 220, lambda i: 220 - i * 0.5, 100_000),
        ("GAM", "Gamma Systems", "Technology", 8.0, 220, lambda i: 100.0, 100_000),
        ("DEL", "Delta Industrial", "Industrials", 1.0, 220, lambda i: 100 + (3 if i % 2 else -3), 100_000),
        ("EPS", "Epsilon Consumer", "Consumer Staples", 0.5, 150, lambda i: 100 + i * 0.1, 100_000),
    ]
    with db_session_factory() as db:
        db.execute(delete(PriceBarDaily))
        db.execute(delete(SignalSnapshot))
        db.execute(delete(StockProfile))

        bars = []
        for ticker, name, sector, cap, bar_count, close_for, volume in stocks:
            profile = StockProfile(
                ticker=ticker,
                name=name,
                sector=sector,
                market_cap=f"${cap:.1f}B",
                pe_ratio="20.0x",
                dividend_yield="0.50%",
            )
            if hasattr(profile, "market_cap_billions"):
                profile.market_cap_billions = cap
            db.add(profile)
            for index, bar_date in enumerate(_business_days(bar_count)):
                close = close_for(index)
                bars.append(PriceBarDaily(
                    ticker=ticker,
                    date=bar_date,
                    open=close,
                    high=close + 1,
                    low=close - 1,
                    close=close,
                    volume=volume,
                ))
        db.add_all(bars)
        db.commit()


def _get_items(client, **params):
    response = client.get("/api/market/screener", params={"page_size": 100, **params})
    assert response.status_code == 200
    return response.json()


def test_each_screener_filter_alone_matches_its_criteria(
    client, db_session_factory
):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    cases = [
        ({"signal": "BUY"}, lambda row: row["signal"] == "BUY"),
        ({"trend_bias": "Bullish"}, lambda row: row["trend_bias"] == "Bullish"),
        ({"risk_levels": "High"}, lambda row: row["risk_level"] == "High"),
        ({"sector": "Technology"}, lambda row: row["sector"] == "Technology"),
        ({"min_market_cap": 100}, lambda row: row["ticker"] == "ALP"),
        ({"max_market_cap": 2}, lambda row: row["ticker"] in {"DEL", "EPS"}),
        ({"rsi_min": 80}, lambda row: row["rsi"] >= 80),
        ({"rsi_max": 20}, lambda row: row["rsi"] <= 20),
        (
            {"trend_position": "above_sma200"},
            lambda row: row["price_vs_sma200_percent"] > 0,
        ),
        (
            {"trend_position": "below_sma200"},
            lambda row: row["price_vs_sma200_percent"] < 0,
        ),
    ]
    for params, predicate in cases:
        result = _get_items(client, **params)
        assert result["total"] > 0
        assert all(predicate(row) for row in result["items"]), params


def test_screener_signal_filter_is_single_select(client, db_session_factory):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    buys = _get_items(client, signal="BUY")
    assert buys["total"] > 0
    assert all(row["signal"] == "BUY" for row in buys["items"])

    comma_separated = client.get(
        "/api/market/screener",
        params={"signal": "BUY,SELL"},
    )
    repeated = client.get(
        "/api/market/screener",
        params=[("signal", "BUY"), ("signal", "SELL")],
    )
    assert comma_separated.status_code == 400
    assert repeated.status_code == 400


def test_screener_combines_filters_with_and(client, db_session_factory):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    result = _get_items(
        client,
        signal="BUY",
        sector="Technology",
        min_market_cap=100,
        trend_position="above_sma200",
    )

    assert [row["ticker"] for row in result["items"]] == ["ALP"]


def test_screener_sorts_score_and_market_cap_in_both_directions(
    client, db_session_factory
):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    score_desc = _get_items(client, sort="score", direction="desc")
    score_asc = _get_items(client, sort="score", direction="asc")
    assert [row["ticker"] for row in score_desc["items"]] == [
        row["ticker"] for row in reversed(score_asc["items"])
    ]

    cap_desc = _get_items(client, sort="market_cap", direction="desc")
    cap_asc = _get_items(client, sort="market_cap", direction="asc")
    assert [row["ticker"] for row in cap_desc["items"]] == ["ALP", "BET", "GAM", "DEL", "EPS"]
    assert [row["ticker"] for row in cap_asc["items"]] == ["EPS", "DEL", "GAM", "BET", "ALP"]

    for sort, key in [
        ("change_percent", "change_percent"),
        ("price", "price"),
        ("ticker", "ticker"),
        ("rsi", "rsi"),
    ]:
        ascending = _get_items(client, sort=sort, direction="asc")
        descending = _get_items(client, sort=sort, direction="desc")
        assert [row[key] for row in ascending["items"]] == sorted(
            row[key] for row in ascending["items"]
        )
        assert [row[key] for row in descending["items"]] == sorted(
            (row[key] for row in descending["items"]), reverse=True
        )

    sma_desc = _get_items(
        client, sort="price_vs_sma200_percent", direction="desc"
    )
    sma_values = [row["price_vs_sma200_percent"] for row in sma_desc["items"]]
    assert sma_values == sorted(
        (value for value in sma_values if value is not None), reverse=True
    ) + [value for value in sma_values if value is None]


def test_screener_paginates_items_and_keeps_total(client, db_session_factory):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    first = client.get("/api/market/screener", params={"page": 1, "page_size": 2})
    second = client.get("/api/market/screener", params={"page": 2, "page_size": 2})

    assert first.status_code == second.status_code == 200
    first_data, second_data = first.json(), second.json()
    assert first_data["total"] == second_data["total"] == 5
    assert first_data["page"] == 1
    assert second_data["page"] == 2
    assert first_data["page_size"] == second_data["page_size"] == 2
    assert len(first_data["items"]) == len(second_data["items"]) == 2
    assert not {
        row["ticker"] for row in first_data["items"]
    }.intersection(row["ticker"] for row in second_data["items"])


def test_screener_search_matches_ticker_and_name_case_insensitively(
    client, db_session_factory
):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    ticker_match = _get_items(client, q="alp")
    name_match = _get_items(client, q="gAmMa")

    assert [row["ticker"] for row in ticker_match["items"]] == ["ALP"]
    assert [row["ticker"] for row in name_match["items"]] == ["GAM"]


def test_screener_trend_filter_excludes_stocks_without_200_bars(
    client, db_session_factory
):
    _seed_screener_stocks(db_session_factory)
    _signup(client)

    result = _get_items(client, trend_position="above_sma200")

    assert "EPS" not in {row["ticker"] for row in result["items"]}
    assert all(row["price_vs_sma200_percent"] is not None for row in result["items"])


def test_screener_returns_derived_values_and_makes_no_provider_calls(
    client, db_session_factory, fake_adapter
):
    _seed_screener_stocks(db_session_factory)
    _signup(client)
    calls_before = fake_adapter.bars_calls
    with db_session_factory() as db:
        logs_before = db.scalar(select(func.count(ApiFetchLog.id)))

    catalog_response = client.get("/api/market/stocks")
    result = _get_items(client)

    assert catalog_response.status_code == 200
    assert result["total"] == 5
    catalog_by_ticker = {
        row["ticker"]: row for row in catalog_response.json()
    }
    assert fake_adapter.bars_calls == calls_before
    with db_session_factory() as db:
        assert db.scalar(select(func.count(ApiFetchLog.id))) == logs_before
    for item in result["items"]:
        assert isinstance(item["score"], int)
        assert -7 <= item["score"] <= 7
        assert isinstance(item["rsi"], (int, float))
        assert "price_vs_sma200_percent" in item
        assert item["latest_bar_date"] is not None
        assert item["signal"] == catalog_by_ticker[item["ticker"]]["signal"]
        assert item["risk_level"] == catalog_by_ticker[item["ticker"]]["risk_level"]
    assert result["sectors"] == [
        "Consumer Staples", "Healthcare", "Industrials", "Technology"
    ]


def test_screener_reuses_base_summaries_across_filter_changes(
    db_session_factory, monkeypatch
):
    _seed_screener_stocks(db_session_factory)
    market_read_cache.clear()
    original_loader = screener_service._load_bars_for_tickers
    calls = []

    def counting_loader(db, tickers):
        calls.append(tuple(tickers))
        return original_loader(db, tickers)

    monkeypatch.setattr(screener_service, "_load_bars_for_tickers", counting_loader)
    arguments = {
        "signal": None,
        "trend_bias": set(),
        "risk_levels": set(),
        "sector": None,
        "min_market_cap": None,
        "max_market_cap": None,
        "rsi_min": None,
        "rsi_max": None,
        "trend_position": None,
        "q": "",
        "sort": "ticker",
        "direction": "asc",
        "page": 1,
        "page_size": 100,
    }

    with db_session_factory() as db:
        screener_service.get_stock_screener(db, **arguments)
        screener_service.get_stock_screener(
            db, **{**arguments, "sector": "Technology"}
        )

    assert len(calls) == 1
