from datetime import date, timedelta
import logging
import math

from sqlalchemy import event, select

from app.models import PriceBarDaily, StockProfile
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.market_service import _load_bars, _summary_from_bars
from app.services.screener_service import get_stock_screener


BAR_CAP = 260


def _seed_cap_ticker(db_session_factory, ticker, count, offset=0):
    with db_session_factory() as db:
        db.add(StockProfile(
            ticker=ticker,
            name=f"{ticker} history test",
            sector="Technology",
            market_cap="$10.0B",
            market_cap_billions=10.0,
            pe_ratio="20.0x",
            dividend_yield="0.50%",
        ))
        start = date(2020, 1, 1)
        db.add_all([
            PriceBarDaily(
                ticker=ticker,
                date=start + timedelta(days=index),
                open=100 + offset + index * 0.02,
                high=101 + offset + index * 0.02,
                low=99 + offset + index * 0.02,
                close=100 + offset + index * 0.02 + math.sin(index / 9),
                volume=1_000_000 + index,
            )
            for index in range(count)
        ])
        db.commit()


def test_summary_bar_loader_returns_only_the_latest_260_bars(db_session_factory):
    _seed_cap_ticker(db_session_factory, "CAP", 1000)

    with db_session_factory() as db:
        bars = _load_bars(db, "CAP")

    assert len(bars) == BAR_CAP
    assert not isinstance(bars[0], PriceBarDaily)
    assert bars[0].date == date(2020, 1, 1) + timedelta(days=1000 - BAR_CAP)
    assert bars[-1].date == date(2020, 1, 1) + timedelta(days=999)


def test_screener_indicator_values_match_full_history_baseline(db_session_factory):
    _seed_cap_ticker(db_session_factory, "BASE", 1000)
    _seed_cap_ticker(db_session_factory, "BASE2", 1000, offset=25)
    with db_session_factory() as db:
        baselines = {}
        for ticker in ("BASE", "BASE2"):
            profile = db.scalar(
                select(StockProfile).where(StockProfile.ticker == ticker)
            )
            full_bars = list(db.scalars(
                select(PriceBarDaily)
                .where(PriceBarDaily.ticker == ticker)
                .order_by(PriceBarDaily.date.asc())
            ).all())
            baseline_indicators = compute_indicators_from_bars(
                full_bars, include_series=False,
            )
            baseline_breakdown = derive_signal_breakdown(
                full_bars[-1].close,
                baseline_indicators,
                full_bars,
                full_bars[-1].date,
                with_shock_hold=False,
            )
            baseline_summary = _summary_from_bars(
                profile,
                full_bars,
                "from_database",
                indicators=baseline_indicators,
                breakdown=baseline_breakdown,
            )
            baselines[ticker] = (
                baseline_indicators, baseline_breakdown, baseline_summary,
            )
        result = get_stock_screener(
            db,
            signal=None,
            trend_bias=set(),
            risk_levels=set(),
            sector=None,
            min_market_cap=None,
            max_market_cap=None,
            rsi_min=None,
            rsi_max=None,
            trend_position=None,
            q="BASE",
            sort="ticker",
            direction="asc",
            page=1,
            page_size=25,
        )

    assert {item.ticker for item in result.items} == {"BASE", "BASE2"}
    for item in result.items:
        baseline_indicators, baseline_breakdown, baseline_summary = baselines[item.ticker]
        assert item.signal == baseline_summary.signal
        assert item.score == baseline_breakdown.total_score
        assert item.rsi == baseline_indicators.latest_rsi14
        assert item.price_vs_sma200_percent == (
            (baseline_summary.price - baseline_indicators.latest_sma200)
            / baseline_indicators.latest_sma200
            * 100
        )


def test_screener_and_overview_log_loaded_bar_counts(
    client, db_session_factory, caplog
):
    response = client.post(
        "/api/auth/signup",
        json={"email": "barlogs@beta.example", "password": "Password123!"},
    )
    assert response.status_code == 201
    caplog.set_level(logging.INFO)
    engine = db_session_factory.kw["bind"]
    bar_loading_queries = []
    cache_version_queries = []

    def capture_bar_query(
        _connection, _cursor, statement, _parameters, _context, _executemany
    ):
        normalized = statement.lower()
        if "price_bars_daily" not in normalized:
            return
        if "row_number" in normalized:
            bar_loading_queries.append(statement)
        elif "max(price_bars_daily.id)" in normalized:
            cache_version_queries.append(statement)

    event.listen(engine, "before_cursor_execute", capture_bar_query)
    try:
        screener = client.get("/api/market/screener", params={"q": "AAPL"})
        screener_bar_queries = len(bar_loading_queries)
        screener_version_queries = len(cache_version_queries)
        bar_loading_queries.clear()
        cache_version_queries.clear()
        overview = client.get("/api/market/overview")
        overview_bar_queries = len(bar_loading_queries)
        overview_version_queries = len(cache_version_queries)
    finally:
        event.remove(engine, "before_cursor_execute", capture_bar_query)

    assert screener.status_code == overview.status_code == 200
    assert screener_bar_queries == overview_bar_queries == 1
    assert screener_version_queries == overview_version_queries == 1
    assert "screener loaded" in caplog.text.lower()
    assert "market overview loaded" in caplog.text.lower()
    assert "bar rows" in caplog.text.lower()
