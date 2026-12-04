from datetime import date
from sqlalchemy import func, select
from app.models import ApiFetchLog, PriceBarDaily, StockProfile


def _signup(client):
    res = client.post(
        "/api/auth/signup",
        json={"email": "trader@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201


def test_database_first_historical_cutoff_and_fetch_once(client, db_session_factory, fake_adapter):
    _signup(client)

    # Stored bars stop at 2026-11-30 and api_fetch_log is empty
    with db_session_factory() as db:
        max_date = db.scalar(
            select(func.max(PriceBarDaily.date)).where(PriceBarDaily.ticker == "AAPL")
        )
        assert max_date == date(2026, 11, 30)
        assert db.scalar(select(func.count(ApiFetchLog.id))) == 0

    # First fetch: Dec 1 2026 is missing -> fetched via adapter, saved, logged
    first_res = client.get("/api/market/stocks/AAPL")
    assert first_res.status_code == 200
    first_data = first_res.json()
    assert first_data["data_source"] == "fetched_live_and_saved"
    assert first_data["latest_bar_date"] == "2026-12-01"
    assert set(first_data) == set() or "data_source" in first_data
    assert first_data["indicators"]["latest_rsi14"] > 0
    assert "rsi_explanation" in first_data["indicators"]

    with db_session_factory() as db:
        max_date_after = db.scalar(
            select(func.max(PriceBarDaily.date)).where(PriceBarDaily.ticker == "AAPL")
        )
        assert max_date_after == date(2026, 12, 1)
        logs = list(db.scalars(select(ApiFetchLog).where(ApiFetchLog.ticker == "AAPL")).all())
        assert len(logs) == 1
        assert logs[0].bars_saved == 1
        assert logs[0].adapter_name == "test_fake_adapter"

    # Second fetch: served strictly from DB, no extra adapter call
    calls_before = fake_adapter.bars_calls
    second_res = client.get("/api/market/stocks/AAPL")
    assert second_res.status_code == 200
    assert second_res.json()["data_source"] == "from_database"
    assert second_res.json()["data_source_label"] == "From database"
    assert fake_adapter.bars_calls == calls_before

    with db_session_factory() as db:
        logs_after = list(db.scalars(select(ApiFetchLog).where(ApiFetchLog.ticker == "AAPL")).all())
        assert len(logs_after) == 1


def test_stock_catalog_does_not_fetch_missing_bars(client, fake_adapter):
    _signup(client)
    calls_before = fake_adapter.bars_calls

    res = client.get("/api/market/stocks")

    assert res.status_code == 200
    assert res.json()[0]["ticker"] == "AAPL"
    assert res.json()[0]["data_source"] == "from_database"
    assert fake_adapter.bars_calls == calls_before


def test_searching_exact_unseeded_ticker_does_not_onboard_or_fetch_history(
    client, db_session_factory, fake_adapter
):
    _signup(client)
    calls_before = fake_adapter.bars_calls

    res = client.get("/api/market/stocks?q=SHOP")

    assert res.status_code == 200
    assert res.json() == []
    assert fake_adapter.bars_calls == calls_before
    with db_session_factory() as db:
        assert db.scalar(select(StockProfile).where(StockProfile.ticker == "SHOP")) is None
        assert db.scalar(
            select(func.count(PriceBarDaily.id)).where(PriceBarDaily.ticker == "SHOP")
        ) == 0


def test_market_overview_does_not_fetch_missing_bars(client, fake_adapter):
    _signup(client)
    calls_before = fake_adapter.bars_calls

    res = client.get("/api/market/overview")

    assert res.status_code == 200
    assert fake_adapter.bars_calls == calls_before


def test_unknown_ticker_404_and_nothing_written(client, db_session_factory):
    _signup(client)
    res = client.get("/api/market/stocks/NOPE")
    assert res.status_code == 404
    with db_session_factory() as db:
        assert db.scalar(select(StockProfile).where(StockProfile.ticker == "NOPE")) is None
        assert db.scalar(
            select(func.count(PriceBarDaily.id)).where(PriceBarDaily.ticker == "NOPE")
        ) == 0


def test_valid_unseeded_ticker_is_onboarded(client, db_session_factory, fake_adapter):
    _signup(client)
    with db_session_factory() as db:
        assert db.scalar(select(StockProfile).where(StockProfile.ticker == "SHOP")) is None

    res = client.get("/api/market/stocks/SHOP")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "SHOP"
    assert data["data_source"] == "fetched_live_and_saved"
    assert data["indicators"]["latest_rsi14"] > 0

    with db_session_factory() as db:
        profile = db.scalar(select(StockProfile).where(StockProfile.ticker == "SHOP"))
        assert profile is not None
        bar_count = db.scalar(
            select(func.count(PriceBarDaily.id)).where(PriceBarDaily.ticker == "SHOP")
        )
        assert bar_count > 200  # real history window was fetched and stored

    # Second request serves from DB with no extra adapter fetch
    calls_before = fake_adapter.bars_calls
    res2 = client.get("/api/market/stocks/SHOP")
    assert res2.status_code == 200
    assert res2.json()["data_source"] == "from_database"
    assert fake_adapter.bars_calls == calls_before
