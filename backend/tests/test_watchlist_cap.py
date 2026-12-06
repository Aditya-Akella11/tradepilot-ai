"""The watchlist cap remains 10 items per user."""
from app.routers.watchlist import MAX_WATCHLIST_PER_USER

TICKERS_10 = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "KO", "JPM", "JNJ", "AMD"]


def test_watchlist_cap_of_10_and_idempotent_readd(client):
    res = client.post(
        "/api/auth/signup",
        json={"email": "watcher@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201
    assert MAX_WATCHLIST_PER_USER == 10

    for ticker in TICKERS_10:
        r = client.post("/api/watchlist", json={"ticker": ticker})
        assert r.status_code == 201, ticker

    assert len(client.get("/api/watchlist").json()) == 10

    # The 11th distinct ticker is rejected with the exact full message
    full = client.post("/api/watchlist", json={"ticker": "NFLX"})
    assert full.status_code == 400
    assert full.json()["detail"] == (
        "Watchlist is full - you can watch at most 10 stocks. "
        "Remove one to add another."
    )
    assert len(client.get("/api/watchlist").json()) == 10

    # Re-adding an existing ticker at the cap still succeeds, no duplicate
    again = client.post("/api/watchlist", json={"ticker": "AAPL"})
    assert again.status_code == 201
    items = client.get("/api/watchlist").json()
    assert len(items) == 10
    assert [i["ticker"] for i in items].count("AAPL") == 1

    # Existing watchlist rows remain without a user-entered buy price.
    for item in items:
        assert item["buy_price"] is None
        assert item["pnl_percent"] is None
        assert item["position_band"] is None
        assert item["your_call"] is None
